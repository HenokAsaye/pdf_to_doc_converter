"""Step 1: read positioned text, rules, links, images, vector graphics,
and tables from a PDF page."""

from __future__ import annotations

import pymupdf

from pdf2doc.layout.config import LayoutConfig
from pdf2doc.layout.extract.diagnostics import silent_mupdf
from pdf2doc.layout.extract.drawings import apply_underlines, find_edges, find_fills, find_rules
from pdf2doc.layout.extract.graphics import (
    find_graphics,
    is_chart_grid,
    read_artwork,
    render_graphic,
)
from pdf2doc.layout.extract.images import extract_picture, page_as_image
from pdf2doc.layout.extract.letters import read_char_spacings
from pdf2doc.layout.extract.marks import clear_shaded, find_marks
from pdf2doc.layout.extract.metadata import read_info
from pdf2doc.layout.extract.ocr import (
    OcrMode,
    check_language,
    ensure_available,
    read_scan,
    recognize_page,
)
from pdf2doc.layout.extract.rotation import as_displayed, page_copies
from pdf2doc.layout.extract.scan import Scan, find_scan
from pdf2doc.layout.extract.tables import (
    contains_rule,
    contains_span,
    find_tables,
    place_in_cells,
)
from pdf2doc.layout.extract.text import (
    Link,
    link_markers,
    read_text,
    text_blocks,
    upright_spans,
    uri_links,
)
from pdf2doc.layout.geometry import Box, Placed, box_of, contains, contains_center
from pdf2doc.layout.model import PageContent, RotatedLine, Span, TableBox

__all__ = ["OcrMode", "check_language", "extract_page", "page_as_image", "page_copies", "read_info"]


def extract_page(
    page: pymupdf.Page, config: LayoutConfig, ocr: OcrMode = OcrMode.AUTO
) -> PageContent:
    """Extract the content of one PDF page.

    ocr controls optical character recognition (see OcrMode): in AUTO a scanned
    page has its image read as text, and text drawn over the scan in its margins
    is kept as it is; FORCE reads every page's image; OFF never does. A page that
    OCR finds to be a picture rather than text keeps its image, and one whose
    text runs sideways or upside down is turned upright.
    """
    links = uri_links(page)
    with silent_mupdf(), as_displayed(page) as shown:
        return _extract(shown, links, config, ocr)


def _extract(
    page: pymupdf.Page, links: list[Link], config: LayoutConfig, ocr: OcrMode
) -> PageContent:
    paths = page.get_drawings(extended=True)
    drawings = [path for path in paths if path["type"] not in ("clip", "group")]
    edges, fills = find_edges(drawings, config), find_fills(drawings, config)

    blocks = text_blocks(page)
    marks = find_marks(upright_spans(blocks), edges[1], drawings, config)
    spans, icons, image_blocks, rotated = read_text(
        blocks, links, marks, read_char_spacings(page), config
    )
    spans.extend(link_markers(spans, icons, links, config))
    pictures = [p for p in (extract_picture(page, b, config) for b in image_blocks) if p]

    rules = [rule for rule in find_rules(drawings, config) if not marks.is_strike(rule)]
    rules = apply_underlines(spans, rules)
    page_box = tuple(page.rect)
    texts = [box_of(text) for text in (*spans, *rotated)]
    artwork = read_artwork(paths, page_box, [*texts, *map(box_of, pictures)], config)
    # The edges of highlights look like table lines.
    table_paths = marks.without_highlights(drawings) if marks.highlights else None
    tables = find_tables(page, spans, edges, fills, config, table_paths)
    tables = [table for table in tables if not is_chart_grid(table, artwork, config)]
    if tables:
        spans = [s for s in spans if not any(contains_span(t, s) for t in tables)]
        rules = [r for r in rules if not any(contains_rule(t, r, config) for t in tables)]
        rotated = place_in_cells(tables, rotated)
        clear_shaded(tables)

    width, height = page.rect.width, page.rect.height
    recognized = None
    scan = None
    if ocr is OcrMode.FORCE:
        ensure_available(config.ocr_language)
        recognized = recognize_page(page, pictures, config)
    elif scan := find_scan(page, [tuple(block["bbox"]) for block in image_blocks], config):
        recognized = read_scan(page, scan, pictures, _text_chars(spans, tables), ocr, config)
    if recognized is not None:
        keep = scan is not None and not recognized.has_stamps
        width, height = recognized.width, recognized.height
        spans = recognized.spans + [s for s in spans if keep and _is_stamp(s, scan)]
        rotated = [line for line in rotated if keep and _is_stamp(line, scan)]
        pictures = recognized.pictures
        rules, tables = [], []
    else:
        texts = [box_of(text) for text in (*spans, *rotated)]
        graphics = find_graphics(artwork, texts, pictures, tables, page_box, config)
        spans, rules, pictures, tables, rotated = (
            [item for item in items if not _is_drawn(item, graphics)]
            for items in (spans, rules, pictures, tables, rotated)
        )
        pictures += [render_graphic(page, region, config) for region in graphics]

    return PageContent(
        width=width,
        height=height,
        spans=spans,
        rules=rules,
        pictures=pictures,
        tables=tables,
        rotated=rotated,
        from_ocr=recognized is not None and recognized.from_ocr,
        turn=0 if recognized is None else recognized.turn,
    )


def _is_stamp(text: Span | RotatedLine, scan: Scan) -> bool:
    x, y = (text.x0 + text.x1) / 2, (text.y0 + text.y1) / 2
    return any(x0 <= x <= x1 and y0 <= y <= y1 for x0, y0, x1, y1 in scan.stamps)


def _is_drawn(item: Placed, graphics: list[Box]) -> bool:
    """Whether the image of a graphic already shows item."""
    within = contains if isinstance(item, TableBox) else contains_center
    return any(within(region, box_of(item)) for region in graphics)


def _text_chars(spans: list[Span], tables: list[TableBox]) -> int:
    """How many characters the page yields from its text layer."""
    total = sum(len(span.text.strip()) for span in spans)
    for table in tables:
        for cell in table.all_cells():
            total += sum(len(span.text.strip()) for span in cell.spans)
    return total
