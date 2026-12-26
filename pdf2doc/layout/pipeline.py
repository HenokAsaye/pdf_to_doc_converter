"""Run the layout steps: extract → analyze → paginate → render, to a .docx or
to the text of the tables."""

from __future__ import annotations

import logging
from collections import Counter
from collections.abc import Callable, Iterator, Sequence
from typing import BinaryIO, TypeVar

import pymupdf

from pdf2doc.errors import ConversionError, PageErrors, describe, page_failed
from pdf2doc.layout.analyze import (
    Extent,
    Running,
    SectionPlan,
    assign_spacing,
    bottom_margin,
    find_running,
    header_footer,
    join_hyphenated,
    layout_page,
    page_edges,
    page_extent,
    paginate,
    plan_sections,
    shared_top,
    widen_to_running,
    without_running,
)
from pdf2doc.layout.analyze.pagination import DEFAULT_MARGIN
from pdf2doc.layout.config import DEFAULT_CONFIG, LayoutConfig
from pdf2doc.layout.debug import write_debug_pdf, write_layout_json
from pdf2doc.layout.extract import OcrMode, page_as_image, read_info
from pdf2doc.layout.model import (
    DEFAULT_EDGE_DISTANCE,
    Block,
    BodyFont,
    ColumnsBlock,
    DocumentInfo,
    DocumentSetup,
    Margins,
    PageContent,
    PageCounts,
    PageFailure,
    PageFrame,
    PageLayout,
    Section,
    TableBlock,
    TableRows,
)
from pdf2doc.layout.parallel import extract_contents
from pdf2doc.layout.render import render, table_rows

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
    debug_pdf: str | BinaryIO | None = None,
    layout_file: str | None = None,
) -> PageCounts:
    """Convert the given pages of document to output (a path or a writable
    binary stream); return the page counts. ocr controls OCR (see OcrMode).

    With workers > 1 and source (the PDF's path or bytes) given, the pages are
    extracted in that many worker processes, which speeds up long documents;
    the output is identical to a single-process run. on_progress, if given, is
    called as pages are extracted (see layout.parallel.extract_contents).

    A page that fails in any step is logged as a warning, listed in the counts,
    and kept as an image of itself; with strict it raises ConversionError.

    debug_pdf and layout_file, if given, are where to write the layout that was
    found, as a PDF and as JSON (see layout.debug)."""
    indexes = list(page_indexes)
    extracted = extract_contents(
        document, indexes, config, ocr, workers, source, password, on_progress, strict
    )
    sizes = [(c.width, c.height) for c in extracted if isinstance(c, PageContent)]
    size = sizes[0] if sizes else _DEFAULT_SIZE
    failures: dict[int, str] = {}

    def replace_page(position: int, reason: str) -> PageContent:
        failures[position] = reason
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
            sections = _write(contents, info, output, config)
            break
        except PageErrors as exc:
            # Pages share margins, fonts, and paragraphs that run from one to
            # the next, so the document is laid out again without the bad ones.
            for position, error in sorted(exc.errors.items()):
                if strict or position in failures:
                    message = page_failed(indexes[position], describe(error))
                    raise ConversionError(f"{message}.") from error
                contents[position] = replace_page(position, describe(error))
    try:
        if debug_pdf is not None:
            write_debug_pdf(document, indexes, contents, sections, failures, debug_pdf)
        if layout_file is not None:
            write_layout_json(indexes, sections, layout_file)
    except Exception as exc:
        raise ConversionError(
            f"The .docx was written, but not the debug output: {describe(exc)}"
        ) from exc
    return PageCounts(
        converted=len(contents) - len(failures),
        ocr=sum(content.from_ocr for content in contents),
        failed=tuple(indexes[position] for position in sorted(failures)),
    )


def read_tables(
    document: pymupdf.Document,
    page_indexes: Sequence[int],
    config: LayoutConfig = DEFAULT_CONFIG,
    ocr: OcrMode = OcrMode.AUTO,
    workers: int = 1,
    source: str | bytes | None = None,
    password: str | None = None,
    on_progress: Callable[[int, int], None] | None = None,
    strict: bool = False,
    borderless: bool = False,
) -> list[TableRows]:
    """The text of the tables build_docx would write for the given pages, in
    order. Tables without borders are left out unless borderless is set. The
    other arguments are those of build_docx.

    A page that fails is logged as a warning and its tables are left out; with
    strict it raises ConversionError."""
    indexes = list(page_indexes)
    extracted = extract_contents(
        document, indexes, config, ocr, workers, source, password, on_progress, strict
    )
    pages: dict[int, PageContent] = {}
    for index, content in zip(indexes, extracted, strict=True):
        if isinstance(content, PageFailure):
            _warn_tables_left_out(index, content.reason)
        else:
            pages[index] = content
    while pages:
        contents = list(pages.values())
        try:
            sections = _layout(contents, _body_font(contents).size, config)
        except PageErrors as exc:
            # As in build_docx, the rest is laid out again without the bad pages.
            remaining = list(pages)
            for position, error in sorted(exc.errors.items()):
                index = remaining[position]
                if strict:
                    raise ConversionError(f"{page_failed(index, describe(error))}.") from error
                _warn_tables_left_out(index, describe(error))
                del pages[index]
            continue
        return [
            table_rows(block, config)
            for section in sections
            for page in section.pages
            for block in _table_blocks(page.blocks)
            if block.bordered or borderless
        ]
    return []


def _warn_tables_left_out(index: int, reason: str) -> None:
    _logger.warning("%s; its tables were left out.", page_failed(index, reason))


def _table_blocks(blocks: list[Block]) -> Iterator[TableBlock]:
    """The tables among blocks, including those inside columns."""
    for block in blocks:
        if isinstance(block, TableBlock):
            yield block
        elif isinstance(block, ColumnsBlock):
            for column in block.columns:
                yield from _table_blocks(column.blocks)


def _write(
    contents: list[PageContent], info: DocumentInfo, output: str | BinaryIO, config: LayoutConfig
) -> list[Section]:
    """Lay the pages out, write them to output, and return the layout; or raise
    PageErrors and write nothing."""
    body = _body_font(contents)
    sections = _layout(contents, body.size, config)
    setup = DocumentSetup(body=body, font_classes=_font_classes(contents), info=info)
    render(sections, setup, output, config)
    return sections


def _layout(contents: list[PageContent], body_size: float, config: LayoutConfig) -> list[Section]:
    sections: list[Section] = []
    errors: dict[int, Exception] = {}
    start = 0
    number = 1
    for run in _same_size_runs(contents):
        try:
            found, number = _layout_run(run, body_size, number, config)
            sections += found
        except PageErrors as exc:
            errors.update({start + position: error for position, error in exc.errors.items()})
        start += len(run)
    if errors:
        raise PageErrors(errors)
    if config.join_hyphenated:
        join_hyphenated(sections, config)
    return sections


def _each_page(step: Callable[[_In], _Out], pages: list[_In], start: int = 0) -> list[_Out]:
    """Run step on every page, then raise PageErrors if it failed on any. start
    is the position of the first page."""
    results: list[_Out] = []
    errors: dict[int, Exception] = {}
    for position, page in enumerate(pages, start):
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


def _layout_run(
    contents: list[PageContent], body_size: float, number: int, config: LayoutConfig
) -> tuple[list[Section], int]:
    """Lay out consecutive pages of one size, with margins taken from where
    their content sits, as one section or more if their headers and footers
    change. number is the page number the first page gets if the PDF shows none;
    return it for the page after the last, too."""
    edges = _each_page(lambda content: page_edges(content, config), contents)
    running = find_running(edges, body_size, config)
    bodies = [without_running(*page) for page in zip(contents, running, strict=True)]
    extents = _each_page(page_extent, bodies)
    found = [extent for extent in extents if extent is not None]
    left = max(0.0, min((e.left for e in found), default=DEFAULT_MARGIN))
    right_gap = max(0.0, min((e.right_gap for e in found), default=DEFAULT_MARGIN))
    left, right_gap = widen_to_running(left, right_gap, contents[0].width, running, config)
    pages = _each_page(lambda c: layout_page(c, left, c.width - right_gap, config), bodies)
    for page, found_running in zip(pages, running, strict=True):
        if found_running is not None:
            page.header_end = found_running.header_end
            page.footer_end = found_running.footer_end

    sections = []
    for plan in plan_sections(running, extents, config):
        offset = plan.number_offset
        printed = number if offset is None else plan.start + offset
        section = _layout_section(plan, pages, extents, left, right_gap, printed, config)
        section.first_number = printed if printed != number else None
        sections.append(section)
        number = printed + len(section.pages)
    return sections, number


def _layout_section(
    plan: SectionPlan,
    all_pages: list[PageLayout],
    all_extents: list[Extent | None],
    left: float,
    right_gap: float,
    number: int,
    config: LayoutConfig,
) -> Section:
    """Place the pages of plan between their header and footer, and decide how
    they flow into each other. number is the first page's number."""
    pages = all_pages[plan.start : plan.stop]
    extents = all_extents[plan.start : plan.stop]
    width, height = pages[0].width, pages[0].height
    frames = [_frame(running, left, width - right_gap, config) for running in plan.frames]
    header, header_end = _place_headers(frames)
    footer, footer_top = _place_footers(frames, height)

    first_tops = [page.blocks[0].top for page in pages if page.blocks]
    top = max(header_end, min(first_tops)) if first_tops else max(header_end, DEFAULT_MARGIN)
    _each_page(lambda page: assign_spacing(page.blocks, top), pages, plan.start)
    bottom = bottom_margin(extents, config, footer_top)
    paginate(pages, extents, bottom, right_gap, config)
    top = shared_top(pages, top, config)
    _each_page(lambda page: assign_spacing(page.blocks, _first_top(page, top)), pages, plan.start)

    first_frame = None if plan.first is None else frames.pop(0)
    if len(frames) == 2 and (number + (first_frame is not None)) % 2 == 0:
        frames.reverse()
    return Section(
        pages=pages,
        margins=Margins(
            left, max(0.0, right_gap - config.right_margin_slack), top, bottom, header, footer
        ),
        frame=frames[0],
        first_frame=first_frame,
        even_frame=frames[1] if len(frames) == 2 else None,
    )


def _first_top(page: PageLayout, top: float) -> float:
    """Where the first block of page can start: below the end of the paragraph that
    goes on from the page before, if there is one."""
    return top + page.continued.height if page.continued else top


def _frame(running: Running, left: float, right: float, config: LayoutConfig) -> PageFrame:
    return PageFrame(
        header=header_footer(running.header, left, right, config),
        footer=header_footer(running.footer, left, right, config),
    )


def _place_headers(frames: list[PageFrame]) -> tuple[float, float]:
    """Space the headers' lines from where the highest one starts. Return that
    distance from the top of the page, and the one where the lowest ends."""
    headers = [frame.header.blocks for frame in frames if frame.header.blocks]
    if not headers:
        return DEFAULT_EDGE_DISTANCE, 0.0
    top = max(0.0, min(blocks[0].top for blocks in headers))
    return top, max(assign_spacing(blocks, top) for blocks in headers)


def _place_footers(frames: list[PageFrame], height: float) -> tuple[float, float]:
    """Space the footers' lines. Return how far from the bottom of the page the
    lowest footer ends, where Word aligns them all, and how far up from it the
    tallest reaches."""
    footers = [frame.footer.blocks for frame in frames if frame.footer.blocks]
    if not footers:
        return DEFAULT_EDGE_DISTANCE, 0.0
    ends = [assign_spacing(blocks, blocks[0].top) for blocks in footers]
    distance = max(0.0, height - max(ends))
    tallest = max(end - blocks[0].top for blocks, end in zip(footers, ends, strict=True))
    return distance, distance + tallest


def _body_font(contents: list[PageContent]) -> BodyFont:
    """The font family and size that cover the most text."""
    weights: Counter[tuple[str, float]] = Counter()
    for content in contents:
        for span in content.all_spans():
            if not span.font.is_symbol:
                weights[(span.font.family, round(span.size * 2) / 2)] += len(span.text)
    if not weights:
        return _DEFAULT_BODY
    (family, size), _ = weights.most_common(1)[0]
    return BodyFont(family=family, size=size)


def _font_classes(contents: list[PageContent]) -> dict[str, str]:
    classes: dict[str, str] = {}
    for content in contents:
        for span in content.all_spans():
            if not span.font.is_symbol:
                classes.setdefault(span.font.family, span.font.font_class)
    return classes
