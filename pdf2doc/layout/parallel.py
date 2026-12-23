"""Extract pages to PageContent, optionally across worker processes.

Extraction (reading text, images, and tables, and any OCR) is the slow part
of a conversion and is independent per page, so a long document can extract
its pages in several processes at once. Analysis and rendering stay in the
calling process, so the resulting .docx is identical to a single-process run.

A PyMuPDF Document cannot cross a process boundary, so each worker reopens the
PDF from its path or bytes (ConversionJob.source) and extracts its own slice
of pages. The "spawn" start method gives each worker a clean interpreter,
which avoids inheriting the parent's open document or OCR runtime threads.
"""

from __future__ import annotations

import multiprocessing
from collections.abc import Callable, Sequence
from concurrent.futures import ProcessPoolExecutor

import pymupdf

from pdf2doc.errors import ConversionError, describe, page_failed
from pdf2doc.layout.config import LayoutConfig
from pdf2doc.layout.extract import OcrMode, extract_page
from pdf2doc.layout.model import PageContent, PageFailure

_Task = tuple["str | bytes", "str | None", list[int], LayoutConfig, OcrMode, bool]


def extract_contents(
    document: pymupdf.Document,
    page_indexes: Sequence[int],
    config: LayoutConfig,
    ocr: OcrMode,
    workers: int = 1,
    source: str | bytes | None = None,
    password: str | None = None,
    on_progress: Callable[[int, int], None] | None = None,
    strict: bool = False,
) -> list[PageContent | PageFailure]:
    """Extract each of page_indexes to a PageContent, in page order.

    With workers > 1 and a source to reopen, the pages are divided among that
    many worker processes; otherwise they are extracted in this process from
    the already-open document. The result is the same either way.

    A page that cannot be extracted gives a PageFailure in its place, or raises
    ConversionError when strict.

    on_progress, if given, is called with how many pages are done and the
    total, once before the first page and again as each page (or, with
    workers > 1, each worker's chunk of pages) finishes.
    """
    indexes = list(page_indexes)
    total = len(indexes)
    if on_progress:
        on_progress(0, total)
    if workers <= 1 or source is None or total < 2:
        contents = []
        for done, index in enumerate(indexes, start=1):
            contents.append(_extract(document, index, config, ocr, strict))
            if on_progress:
                on_progress(done, total)
        return contents
    return _extract_in_processes(
        indexes, config, ocr, workers, source, password, on_progress, strict
    )


def _extract(
    document: pymupdf.Document, index: int, config: LayoutConfig, ocr: OcrMode, strict: bool
) -> PageContent | PageFailure:
    try:
        return extract_page(document[index], config, ocr)
    except ConversionError:
        raise  # Not this page's fault, such as OCR that is not installed.
    except Exception as exc:
        if strict:
            raise ConversionError(f"{page_failed(index, describe(exc))}.") from exc
        return PageFailure(describe(exc))


def _extract_in_processes(
    indexes: list[int],
    config: LayoutConfig,
    ocr: OcrMode,
    workers: int,
    source: str | bytes,
    password: str | None,
    on_progress: Callable[[int, int], None] | None,
    strict: bool,
) -> list[PageContent | PageFailure]:
    chunks = _chunk(indexes, workers)
    tasks: list[_Task] = [(source, password, chunk, config, ocr, strict) for chunk in chunks]
    context = multiprocessing.get_context("spawn")
    contents: list[PageContent | PageFailure] = []
    done = 0
    # ProcessPoolExecutor, unlike a bare Pool, raises instead of blocking
    # forever when a worker dies or when a script has no __main__ guard.
    with ProcessPoolExecutor(max_workers=len(tasks), mp_context=context) as pool:
        for chunk_contents in pool.map(_extract_chunk, tasks):
            contents.extend(chunk_contents)
            done += len(chunk_contents)
            if on_progress:
                on_progress(done, len(indexes))
    return contents


def _chunk(indexes: list[int], workers: int) -> list[list[int]]:
    """Split indexes into at most `workers` contiguous, near-equal chunks."""
    count = min(workers, len(indexes))
    size, extra = divmod(len(indexes), count)
    chunks, start = [], 0
    for position in range(count):
        stop = start + size + (1 if position < extra else 0)
        chunks.append(indexes[start:stop])
        start = stop
    return chunks


def _extract_chunk(task: _Task) -> list[PageContent | PageFailure]:
    source, password, indexes, config, ocr, strict = task
    document = _reopen(source, password)
    try:
        return [_extract(document, index, config, ocr, strict) for index in indexes]
    finally:
        document.close()


def _reopen(source: str | bytes, password: str | None) -> pymupdf.Document:
    if isinstance(source, str):
        document = pymupdf.open(source)
    else:
        document = pymupdf.open(stream=source, filetype="pdf")
    if password is not None and document.needs_pass:
        document.authenticate(password)
    return document
