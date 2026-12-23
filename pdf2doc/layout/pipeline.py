"""Run the layout steps: extract → analyze → paginate → render."""

from __future__ import annotations

import logging
from collections import Counter
from collections.abc import Callable, Iterator, Sequence
from typing import BinaryIO, TypeVar

import pymupdf

from pdf2doc.errors import ConversionError, PageErrors, describe, page_failed
from pdf2doc.layout.analyze import (
    assign_spacing,
    bottom_margin,
    layout_page,
    page_extent,
    paginate,
)
from pdf2doc.layout.analyze.pagination import DEFAULT_MARGIN
from pdf2doc.layout.config import DEFAULT_CONFIG, LayoutConfig
from pdf2doc.layout.extract import OcrMode, page_as_image, read_info
from pdf2doc.layout.model import (
    BodyFont,
    DocumentInfo,
    DocumentSetup,
    Margins,
    PageContent,
    PageCounts,
    PageFailure,
    Section,
    Span,
)
from pdf2doc.layout.parallel import extract_contents
from pdf2doc.layout.render import render

_DEFAULT_BODY = BodyFont(family="Calibri", size=11.0)
_DEFAULT_SIZE = (612.0, 792.0)

_logger = logging.getLogger(__name__)

_In = TypeVar("_In")
_Out = TypeVar("_Out")


def build_docx(
    document: pymupdf.Document,
    page_indexes: Sequence[int],
    output: str | BinaryIO,
    config: LayoutConfig = DEFAULT_CONFIG,
    ocr: OcrMode = OcrMode.AUTO,
    workers: int = 1,
    source: str | bytes | None = None,
    password: str | None = None,
    on_progress: Callable[[int, int], None] | None = None,
    strict: bool = False,
) -> PageCounts:
    """Convert the given pages of document to output (a path or a writable
    binary stream); return the page counts. ocr controls OCR (see OcrMode).

    With workers > 1 and source (the PDF's path or bytes) given, the pages are
    extracted in that many worker processes, which speeds up long documents;
    the output is identical to a single-process run. on_progress, if given, is
    called as pages are extracted (see layout.parallel.extract_contents).

    A page that fails in any step is logged as a warning, listed in the counts,
    and kept as an image of itself; with strict it raises ConversionError."""
    indexes = list(page_indexes)
    extracted = extract_contents(
        document, indexes, config, ocr, workers, source, password, on_progress, strict
    )
    sizes = [(c.width, c.height) for c in extracted if isinstance(c, PageContent)]
    size = sizes[0] if sizes else _DEFAULT_SIZE
    failed: set[int] = set()

    def replace_page(position: int, reason: str) -> PageContent:
        failed.add(position)
        content = page_as_image(document, indexes[position], size, config)
        outcome = "left blank" if content.image is None else "kept as an image"
        _logger.warning("%s; it was %s.", page_failed(indexes[position], reason), outcome)
        return content

    contents = [
        replace_page(position, content.reason) if isinstance(content, PageFailure) else content
        for position, content in enumerate(extracted)
    ]
    info = read_info(document)
    while True:
        try:
            _write(contents, info, output, config)
            break
        except PageErrors as exc:
            # Pages share margins, fonts, and paragraphs that run from one to
            # the next, so the document is laid out again without the bad ones.
            for position, error in sorted(exc.errors.items()):
                if strict or position in failed:
                    message = page_failed(indexes[position], describe(error))
                    raise ConversionError(f"{message}.") from error
                contents[position] = replace_page(position, describe(error))
    return PageCounts(
        converted=len(contents) - len(failed),
        ocr=sum(content.from_ocr for content in contents),
        failed=tuple(indexes[position] for position in sorted(failed)),
    )


def _write(
    contents: list[PageContent], info: DocumentInfo, output: str | BinaryIO, config: LayoutConfig
) -> None:
    """Lay the pages out and write them to output, or raise PageErrors and write
    nothing."""
    sections = _layout(contents, config)
    setup = DocumentSetup(
        body=_body_font(contents), font_classes=_font_classes(contents), info=info
    )
    render(sections, setup, output, config)


def _layout(contents: list[PageContent], config: LayoutConfig) -> list[Section]:
    sections: list[Section] = []
    errors: dict[int, Exception] = {}
    start = 0
    for run in _same_size_runs(contents):
        try:
            sections.append(_layout_section(run, config))
        except PageErrors as exc:
            errors.update({start + position: error for position, error in exc.errors.items()})
        start += len(run)
    if errors:
        raise PageErrors(errors)
    return sections


def _each_page(step: Callable[[_In], _Out], pages: list[_In]) -> list[_Out]:
    """Run step on every page, then raise PageErrors if it failed on any."""
    results: list[_Out] = []
    errors: dict[int, Exception] = {}
    for position, page in enumerate(pages):
        try:
            results.append(step(page))
        except Exception as exc:
            errors[position] = exc
    if errors:
        raise PageErrors(errors)
    return results


def _same_size_runs(contents: list[PageContent]) -> list[list[PageContent]]:
    """Split the pages into runs of consecutive pages of the same size."""
    runs: list[list[PageContent]] = []
    for content in contents:
        if runs and (runs[-1][0].width, runs[-1][0].height) == (content.width, content.height):
            runs[-1].append(content)
        else:
            runs.append([content])
    return runs


def _layout_section(contents: list[PageContent], config: LayoutConfig) -> Section:
    """Lay out consecutive pages of one size, with margins taken from where
    their content sits."""
    extents = _each_page(page_extent, contents)
    found = [extent for extent in extents if extent is not None]
    left = max(0.0, min((e.left for e in found), default=DEFAULT_MARGIN))
    right_gap = max(0.0, min((e.right_gap for e in found), default=DEFAULT_MARGIN))

    pages = _each_page(lambda c: layout_page(c, left, c.width - right_gap, config), contents)
    first_tops = [page.blocks[0].top for page in pages if page.blocks]
    top = max(0.0, min(first_tops)) if first_tops else DEFAULT_MARGIN
    _each_page(lambda page: assign_spacing(page.blocks, top), pages)

    bottom = bottom_margin(extents, config)
    paginate(pages, extents, bottom, right_gap, config)
    return Section(pages=pages, margins=Margins(left, right_gap, top, bottom))


def _all_spans(content: PageContent) -> Iterator[Span]:
    """Every span on the page, including the text inside table cells."""
    yield from content.spans
    for table in content.tables:
        for cell in table.all_cells():
            yield from cell.spans


def _body_font(contents: list[PageContent]) -> BodyFont:
    """The font family and size that cover the most text."""
    weights: Counter[tuple[str, float]] = Counter()
    for content in contents:
        for span in _all_spans(content):
            if not span.font.is_symbol:
                weights[(span.font.family, round(span.size * 2) / 2)] += len(span.text)
    if not weights:
        return _DEFAULT_BODY
    (family, size), _ = weights.most_common(1)[0]
    return BodyFont(family=family, size=size)


def _font_classes(contents: list[PageContent]) -> dict[str, str]:
    classes: dict[str, str] = {}
    for content in contents:
        for span in _all_spans(content):
            if not span.font.is_symbol:
                classes.setdefault(span.font.family, span.font.font_class)
    return classes
