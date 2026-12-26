"""Turn scores into tables that read well both in a terminal and on GitHub."""

from __future__ import annotations

import os
import platform
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from importlib.metadata import version
from pathlib import Path
from statistics import fmean

from benchmarks.runner import LIBRARIES, Conversion

START, END = "<!-- results: start -->", "<!-- results: end -->"
"""The lines of docs/BENCHMARK.md that the results go between."""


@dataclass(frozen=True)
class Metric:
    key: str
    title: str
    unit: str = "%"
    more_is_better: bool = True

    def show(self, value: float | None) -> str:
        if value is None:
            return "failed"
        if self.unit == "%":
            return f"{value * 100:.1f}"
        return f"{value:.2f}" if self.unit == "s" else f"{value:.0f}"

    def better(self, one: float | None, other: float | None) -> int:
        """0 or 1 for the better value, or -1 if they look the same when shown."""
        if self.show(one) == self.show(other):
            return -1
        if one is None or other is None:
            return int(one is None)
        return int((other > one) == self.more_is_better)


QUALITY = (
    Metric("visual", "Visual match"),
    Metric("character_errors", "Character errors", more_is_better=False),
    Metric("reading_order", "Reading order"),
    Metric("page_count", "Page count"),
    Metric("paragraphs", "Paragraphs"),
    Metric("tables", "Tables"),
    Metric("cells", "Table cells"),
    Metric("images", "Images"),
)
RUNNING = (
    Metric("converted", "Converted without errors"),
    Metric("seconds", "Time per page", "s", more_is_better=False),
    Metric("memory", "Memory per page", "MB", more_is_better=False),
    Metric("peak_memory", "Peak memory", "MB", more_is_better=False),
)
METRICS = QUALITY + RUNNING


def average(conversions: Iterable[Conversion], library: str, metric: Metric) -> float | None:
    """The mean score of library, or None if it has none because all its conversions
    failed."""
    values = [
        item.scores[metric.key]
        for item in conversions
        if item.library == library and metric.key in item.scores
    ]
    return fmean(values) if values else None


def results(conversions: Sequence[Conversion]) -> str:
    """All results as Markdown."""
    kinds = list(dict.fromkeys(item.kind for item in conversions))
    documents = len({item.document for item in conversions})
    one, other = LIBRARIES
    parts = [
        f"### All {documents} documents",
        _overall(conversions),
        *_without_scans(conversions),
        f"### By document type\n\nEach cell is {one} / {other}.",
        _by_kind(conversions, kinds, QUALITY[:4]),
        _by_kind(conversions, kinds, QUALITY[4:]),
        _by_kind(conversions, kinds, RUNNING),
        _tally(conversions, kinds),
    ]
    problems = [item for item in conversions if item.problem]
    if problems:
        parts.append(
            "### Errors\n\n"
            + "\n".join(f"- {item.library}, `{item.document}`: {item.problem}" for item in problems)
        )
    return "\n\n".join(parts)


def _without_scans(conversions: Sequence[Conversion]) -> list[str]:
    """The scores of the documents with real text. pdf2docx cannot read scans, which
    would hide how close the two are on everything else."""
    others = [item for item in conversions if item.kind != "Scans"]
    if len(others) in (0, len(conversions)):
        return []
    documents = len({item.document for item in others})
    return [f"### The {documents} documents that are not scans", _overall(others)]


def _overall(conversions: Sequence[Conversion]) -> str:
    rows = []
    for metric in METRICS:
        values = [average(conversions, library, metric) for library in LIBRARIES]
        better = metric.better(*values)
        winner = "same" if better < 0 else LIBRARIES[better]
        rows.append([_title(metric), *map(metric.show, values), winner])
    return _table(["Metric", *LIBRARIES, "Better"], rows)


def _by_kind(
    conversions: Sequence[Conversion], kinds: Sequence[str], metrics: Sequence[Metric]
) -> str:
    rows = []
    for kind in kinds:
        chosen = [item for item in conversions if item.kind == kind]
        cells = (
            " / ".join(metric.show(average(chosen, library, metric)) for library in LIBRARIES)
            for metric in metrics
        )
        rows.append([kind, *cells])
    return _table(["Document type", *map(_title, metrics)], rows)


def _tally(conversions: Sequence[Conversion], kinds: Sequence[str]) -> str:
    wins = [0, 0, 0]
    for kind in kinds:
        chosen = [item for item in conversions if item.kind == kind]
        for metric in METRICS:
            wins[metric.better(*(average(chosen, name, metric) for name in LIBRARIES))] += 1
    one, other, same = wins
    return (
        f"Of these {sum(wins)} comparisons, {LIBRARIES[0]} is better in {one}, "
        f"{LIBRARIES[1]} in {other}, and {same} are the same."
    )


def _title(metric: Metric) -> str:
    return f"{metric.title} ({metric.unit}){'' if metric.more_is_better else ' ↓'}"


def _table(header: Sequence[str], rows: Sequence[Sequence[str]]) -> str:
    """A Markdown table with its columns lined up, all but the first to the right."""
    widths = [max(len(row[i]) for row in (header, *rows)) for i in range(len(header))]

    def line(cells: Sequence[str]) -> str:
        first, *others = zip(cells, widths, strict=True)
        texts = [first[0].ljust(first[1]), *(text.rjust(width) for text, width in others)]
        return f"| {' | '.join(texts)} |"

    rule = ["-" * widths[0], *("-" * (width - 1) + ":" for width in widths[1:])]
    return "\n".join([line(header), line(rule), *map(line, rows)])


def environment(soffice_version: str, tesseract_version: str) -> str:
    """What the benchmark ran on."""
    packages = ", ".join(
        f"{name} {version(package)}"
        for name, package in (
            ("pdf2doc", "pdf2doc-layout"),
            ("pdf2docx", "pdf2docx"),
            ("PyMuPDF", "PyMuPDF"),
        )
    )
    return (
        f"{packages}, {soffice_version}, Tesseract {tesseract_version}, "
        f"Python {platform.python_version()} on {platform.system()} {platform.machine()} "
        f"with {os.cpu_count()} processors."
    )


def update_page(page: Path, text: str) -> None:
    """Replace the results in page."""
    content = page.read_text(encoding="utf-8")
    before, start, rest = content.partition(START)
    _, end, after = rest.partition(END)
    if not (start and end):
        raise ValueError(f"{page} has no lines '{START}' and '{END}' to put the results between.")
    page.write_text(f"{before}{START}\n\n{text}\n\n{END}{after}", encoding="utf-8")
