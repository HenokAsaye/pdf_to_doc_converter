"""Convert every document with both libraries, and score the results."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
from collections.abc import Callable, Sequence
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import psutil
import pymupdf

from benchmarks.corpus import CORPUS
from benchmarks.docx_reader import read_docx
from benchmarks.metrics import page_count_score, structure_scores, text_scores, visual_score
from benchmarks.writer import Truth

LIBRARIES = ("pdf2doc", "pdf2docx")
ROOT = Path(__file__).parents[1]
MEGABYTE = 1024 * 1024
CONVERSION_TIMEOUT = 300
RENDERING_TIMEOUT = 600
PARALLEL = min(4, os.cpu_count() or 1)
"""How many files to render or score at once. Conversions run one at a time, so that
they do not slow each other down while they are timed."""
DPI = 72
"""Resolution at which pages are compared: enough to tell words apart, but not the
shapes of letters, since the .docx may be shown in another font."""

NOTHING_RIGHT = {
    "visual": 0.0,
    "character_errors": 1.0,
    "reading_order": 0.0,
    "page_count": 0.0,
    "paragraphs": 0.0,
    "tables": 0.0,
    "cells": 0.0,
    "images": 0.0,
}
"""The scores of a document that a library made no usable .docx of."""


class BenchmarkError(Exception):
    """The benchmark cannot run here."""


@dataclass
class Conversion:
    """One document converted by one library."""

    library: str
    kind: str
    document: str
    scores: dict[str, float] = field(default_factory=dict)
    problem: str | None = None
    """What went wrong, if anything did."""


@dataclass(frozen=True)
class _Run:
    seconds: float
    memory: float
    peak: float
    failed_pages: tuple[int, ...]


def run(
    folder: Path,
    kinds: Sequence[str],
    repeat: int,
    soffice: str,
    say: Callable[[str], None] = lambda message: None,
) -> list[Conversion]:
    """Run the benchmark on the given document types, keeping its files in folder."""
    for name in ("pdf", "converted"):
        shutil.rmtree(folder / name, ignore_errors=True)
        (folder / name).mkdir(parents=True)

    truths: dict[str, Truth] = {}
    conversions = []
    for kind in kinds:
        say(f"Converting: {kind}")
        for name, build in CORPUS[kind].items():
            pdf = folder / "pdf" / f"{name}.pdf"
            truths[name] = build(pdf)
            for library in LIBRARIES:
                conversion = Conversion(library, kind, name)
                _convert(conversion, pdf, _docx(folder, conversion), repeat, truths[name])
                conversions.append(conversion)

    say("Rendering the .docx files with LibreOffice")
    render(sorted((folder / "converted").glob("*.docx")), soffice)

    say("Scoring")
    documents = [item.document for item in conversions]
    with ProcessPoolExecutor(PARALLEL) as pool:
        return list(
            pool.map(
                _score,
                conversions,
                [folder / "pdf" / f"{name}.pdf" for name in documents],
                [_docx(folder, item) for item in conversions],
                [truths[name] for name in documents],
            )
        )


def _docx(folder: Path, conversion: Conversion) -> Path:
    return folder / "converted" / f"{conversion.document}.{conversion.library}.docx"


def _convert(conversion: Conversion, pdf: Path, docx: Path, repeat: int, truth: Truth) -> None:
    """Convert pdf repeat times, and keep the best time and memory: anything above
    them comes from what else the computer was doing."""
    runs = []
    try:
        for _ in range(repeat):
            runs.append(_run_worker(conversion.library, pdf, docx))
    except _WorkerFailed as failure:
        docx.unlink(missing_ok=True)
        conversion.problem = str(failure)
        return
    conversion.scores |= {
        "seconds": min(item.seconds for item in runs) / truth.pages,
        "memory": min(item.memory for item in runs) / truth.pages,
        "peak_memory": min(item.peak for item in runs),
    }
    if runs[-1].failed_pages:
        pages = ", ".join(str(index + 1) for index in runs[-1].failed_pages)
        conversion.problem = f"could not convert page {pages}"


class _WorkerFailed(Exception):
    pass


def _run_worker(library: str, pdf: Path, docx: Path) -> _Run:
    command = [sys.executable, "-m", "benchmarks.worker", library, str(pdf), str(docx)]
    log = docx.with_suffix(".log")
    with log.open("w+", encoding="utf-8") as errors:
        process = subprocess.Popen(
            command, cwd=ROOT, stdout=subprocess.PIPE, stderr=errors, encoding="utf-8"
        )
        peak = _watch_memory(process)
        printed, _ = process.communicate()
        errors.seek(0)
        messages = errors.read().strip().splitlines()
    if peak is None:
        raise _WorkerFailed(f"took over {CONVERSION_TIMEOUT} seconds")
    if process.returncode != 0:
        raise _WorkerFailed(messages[-1] if messages else f"exit code {process.returncode}")
    # The libraries may print messages of their own first.
    result = json.loads(printed.strip().splitlines()[-1])
    grown = max(0, peak - result["memory"])
    return _Run(result["seconds"], grown / MEGABYTE, peak / MEGABYTE, tuple(result["failed_pages"]))


def _watch_memory(process: subprocess.Popen) -> int | None:
    """Wait for process, and return the most memory in bytes that it and the programs
    it started, such as Tesseract, took together. Stop it and return None if it
    takes too long."""
    peak, deadline = 0, time.monotonic() + CONVERSION_TIMEOUT
    watched = psutil.Process(process.pid)
    while process.poll() is None:
        if time.monotonic() > deadline:
            process.kill()
            return None
        total = 0
        try:
            for item in (watched, *watched.children(recursive=True)):
                total += item.memory_info().rss
        except psutil.Error:
            pass  # One of them has just ended.
        peak = max(peak, total)
        time.sleep(0.005)
    return peak


def render(files: Sequence[Path], soffice: str) -> None:
    """Write each .docx as a PDF beside it. All must be in one folder. A file that
    LibreOffice cannot open gets no PDF."""
    if not files:
        return
    shares = [files[start::PARALLEL] for start in range(min(PARALLEL, len(files)))]
    with ThreadPoolExecutor(PARALLEL) as pool:
        messages = list(
            pool.map(_render_share, shares, range(len(shares)), [soffice] * len(shares))
        )
    if not any(path.with_suffix(".pdf").exists() for path in files):
        raise BenchmarkError(
            f"LibreOffice rendered nothing. It said: {messages[0]}\n"
            "LibreOffice installed as a snap can only read files in your home folder, "
            "outside hidden folders; choose such a folder with --output."
        )


def _render_share(files: Sequence[Path], number: int, soffice: str) -> str:
    """Render files in one LibreOffice, and return what it printed."""
    # Each needs a profile of its own, also to run while the user has LibreOffice open.
    profile = files[0].parents[1].resolve() / "libreoffice" / str(number)
    command = [soffice, f"-env:UserInstallation={profile.as_uri()}", "--headless"]
    command += ["--convert-to", "pdf", "--outdir", str(files[0].parent.resolve())]
    command += [str(path.resolve()) for path in files]
    try:
        done = subprocess.run(command, capture_output=True, text=True, timeout=RENDERING_TIMEOUT)
    except subprocess.TimeoutExpired:
        raise BenchmarkError(f"LibreOffice took over {RENDERING_TIMEOUT} seconds.") from None
    return (done.stderr or done.stdout).strip()


def _score(conversion: Conversion, pdf: Path, docx: Path, truth: Truth) -> Conversion:
    """Fill in the scores of conversion, and return it."""
    rendered = docx.with_suffix(".pdf")
    if docx.exists() and not rendered.exists():
        conversion.problem = "LibreOffice cannot open the .docx"
    conversion.scores["converted"] = float(conversion.problem is None)
    if not rendered.exists():
        conversion.scores |= NOTHING_RIGHT
        return conversion
    output = read_docx(docx)
    errors, order = text_scores(truth, output)
    pages = page_images(rendered)
    conversion.scores |= {
        "visual": visual_score(page_images(pdf), pages),
        "character_errors": errors,
        "reading_order": order,
        "page_count": page_count_score(truth.pages, len(pages)),
        **structure_scores(truth, output),
    }
    return conversion


def page_images(pdf: Path) -> list[np.ndarray]:
    """The pages of pdf as gray images."""
    images = []
    with pymupdf.open(pdf) as document:
        for page in document:
            pixels = page.get_pixmap(dpi=DPI, colorspace=pymupdf.csGRAY)
            image = np.frombuffer(pixels.samples, dtype=np.uint8)
            images.append(image.reshape(pixels.height, pixels.stride)[:, : pixels.width])
    return images


def find_soffice() -> str:
    """The command that runs LibreOffice."""
    on_mac = "/Applications/LibreOffice.app/Contents/MacOS/soffice"
    for name in (os.environ.get("SOFFICE"), "soffice", "libreoffice", on_mac):
        if name and (path := shutil.which(name)):
            return path
    raise BenchmarkError(
        "LibreOffice was not found. Install it (sudo apt install libreoffice-writer), "
        "or set SOFFICE to the path of its soffice program."
    )
