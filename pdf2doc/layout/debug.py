"""Show the layout the engine found: drawn over the PDF's pages, or as JSON.

Both use the layout that was written to the .docx, so they show what led to it.
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from dataclasses import fields, is_dataclass
from enum import Enum
from typing import Any, BinaryIO

import pymupdf

from pdf2doc.errors import page_failed, page_number
from pdf2doc.layout.extract import page_copies
from pdf2doc.layout.geometry import Box, box_of, expand, union
from pdf2doc.layout.model import (
    Block,
    ColumnsBlock,
    PageContent,
    PageLayout,
    Paragraph,
    PictureBlock,
    RotatedLine,
    RotatedTextBlock,
    Row,
    RuleBlock,
    Section,
    TableBlock,
)

_NUMBER_SIZE = 5.0
_TEXT_SIZE = 7.0
_LINE_HEIGHT = 9.0
_MARGIN = 6.0
_PANEL_WIDTH = 190.0
"""Width of the panel added right of each page, which lists its blocks."""
_KEY_HEIGHT = 26.0
"""Height of the strip added below each page for its status and the color key."""
_WHITE = (1.0, 1.0, 1.0)
_BLACK = (0.0, 0.0, 0.0)

_Text = tuple[str, "_Kind | None"]
"""Words in the color, and on the layer, of a kind, or in black."""


class _Kind(Enum):
    """What can be drawn, each with its name in the key and its color. Each is a
    layer of the PDF, which a reader can hide."""

    RUNNING = ("Header or footer", (0.0, 0.6, 0.6))
    SPAN = ("Text span", (0.6, 0.6, 0.6))
    ROW = ("Row", (0.95, 0.55, 0.0))
    PARAGRAPH = ("Paragraph", (0.1, 0.3, 0.9))
    COLUMN = ("Column", (0.5, 0.2, 0.8))
    TABLE = ("Table", (0.0, 0.55, 0.15))
    RULE = ("Rule", (0.9, 0.1, 0.1))
    PICTURE = ("Picture", (0.85, 0.1, 0.65))
    ROTATED = ("Rotated text", (0.5, 0.35, 0.1))

    def __init__(self, title: str, color: tuple[float, float, float]) -> None:
        self.title = title
        self.color = color


def write_debug_pdf(
    document: pymupdf.Document,
    indexes: Sequence[int],
    contents: Sequence[PageContent],
    sections: Sequence[Section],
    failures: dict[int, str],
    output: str | BinaryIO,
) -> None:
    """Write a copy of the pages at indexes to output, with what was found on
    each drawn over it. contents and sections are what was extracted from those
    pages and the layout made of it; failures gives, by position in indexes, why
    a page could not be converted."""
    pages = [page for section in sections for page in section.pages]
    with page_copies(document, indexes, contents) as copy:
        layers = {kind: copy.add_ocg(kind.title) for kind in _Kind}
        for position, (content, layout) in enumerate(zip(contents, pages, strict=True)):
            following = pages[position + 1] if position + 1 < len(pages) else None
            drawing = _Drawing(copy[position], layers)
            drawing.add_page(content, layout, following)
            drawing.finish(_status(indexes[position], content, failures.get(position)))
        copy.save(output, garbage=3, deflate=True)


def write_layout_json(indexes: Sequence[int], sections: Sequence[Section], path: str) -> None:
    """Write the layout to path as JSON: the page indexes, and the sections with
    everything in them. Each object names its type in "type"; see layout/model.py."""
    layout = {"pages": list(indexes), "sections": _as_json(sections)}
    with open(path, "w", encoding="utf-8") as file:
        json.dump(layout, file, ensure_ascii=False, indent=2)


def _as_json(value: Any) -> Any:
    if is_dataclass(value):
        named = {field.name: _as_json(getattr(value, field.name)) for field in fields(value)}
        return {"type": type(value).__name__, **named}
    if isinstance(value, dict):  # a table's cells, by row and column
        return {",".join(map(str, key)): _as_json(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_as_json(item) for item in value]
    if isinstance(value, bytes):
        return f"<{len(value)} bytes>"
    return value


def _status(index: int, content: PageContent, failure: str | None) -> str:
    if failure is not None:
        return page_failed(index, failure)
    source = "read by OCR" if content.from_ocr else "text from the PDF"
    turned = f", turned {content.turn} degrees" if content.turn else ""
    return f"Page {page_number(index)}, {source}{turned}"


class _Drawing:
    """Draws the layout of one page over it. Blocks get a number on the page, in
    reading order, and a description in the panel beside it, where it covers no
    text."""

    def __init__(self, page: pymupdf.Page, layers: dict[_Kind, int]) -> None:
        self._page = page
        self._width, self._height = page.rect.width, page.rect.height
        self._layers = layers
        self._notes: list[_Text] = []
        media = page.mediabox
        page.set_mediabox((media.x0, media.y0 - _KEY_HEIGHT, media.x1 + _PANEL_WIDTH, media.y1))
        self._shape = page.new_shape()
        # What the page's crop box had hidden must not show in the added space.
        right, bottom = self._width + _PANEL_WIDTH, self._height + _KEY_HEIGHT
        self._shape.draw_rect((self._width, 0, right, bottom))
        self._shape.draw_rect((0, self._height, right, bottom))
        self._shape.finish(color=None, fill=_WHITE)
        self._shape.draw_rect((0, 0, self._width, self._height))
        self._shape.finish(width=0.3, color=_BLACK)

    def add_page(
        self, content: PageContent, layout: PageLayout, following: PageLayout | None
    ) -> None:
        """Draw content, then the blocks of layout made from it. following is the
        next page's layout, where the last paragraph may go on."""
        if layout.header_end:
            self._shade(_Kind.RUNNING, (0, 0, self._width, layout.header_end))
        if layout.footer_end:
            top = self._height - layout.footer_end
            self._shade(_Kind.RUNNING, (0, top, self._width, self._height))
        rotated = [span for line in content.rotated for span in line.spans]
        for span in (*content.all_spans(), *rotated):
            self._box(_Kind.SPAN, box_of(span))
        for rule in content.rules:
            self._line(_Kind.RULE, (rule.x0, rule.y), (rule.x1, rule.y), width=1.5)
        for picture in content.pictures:
            x0, y0, x1, y1 = box_of(picture)
            self._box(_Kind.PICTURE, (x0, y0, x1, y1))
            self._line(_Kind.PICTURE, (x0, y0), (x1, y1))
            self._line(_Kind.PICTURE, (x0, y1), (x1, y0))

        if layout.continued is not None:
            self._add_paragraph(layout.continued, "end of the paragraph on the page before")
        self._add_blocks(layout.blocks, following.continued if following else None)
        for line in layout.labels:
            self._add_rotated(line)

    def finish(self, status: str) -> None:
        """Write the descriptions, the status, and the color key."""
        step = min(_LINE_HEIGHT, (self._height - _MARGIN) / max(len(self._notes), 1))
        for line, note in enumerate(self._notes, start=1):
            self._write([note], self._width + _MARGIN, line * step, _PANEL_WIDTH, step)
        width = self._width + _PANEL_WIDTH
        self._write([(status, None)], _MARGIN, self._height + 10, width)
        key: list[_Text] = [(f"{kind.title}    ", kind) for kind in _Kind]
        self._write(key, _MARGIN, self._height + 20, width)
        self._shape.commit()

    def _add_blocks(self, blocks: list[Block], continuation: Paragraph | None = None) -> None:
        """Draw blocks. continuation holds the rows that the last of them has on
        the next page."""
        for block in blocks:
            if isinstance(block, Paragraph):
                self._add_paragraph(block, _describe(block), continuation)
            elif isinstance(block, TableBlock):
                self._add_table(block, _describe_table(block))
            elif isinstance(block, ColumnsBlock):
                for place, column in enumerate(block.columns, start=1):
                    box = (column.x0, block.y0, column.x1, block.y1)
                    self._box(_Kind.COLUMN, box)
                    self._number(_Kind.COLUMN, box, f"column {place} of {len(block.columns)}")
                    self._add_blocks(column.blocks)
            elif isinstance(block, PictureBlock):
                for picture in block.pictures:
                    self._number(_Kind.PICTURE, box_of(picture), "picture")
            elif isinstance(block, RuleBlock):
                self._number(_Kind.RULE, box_of(block.rule), "rule")
            elif isinstance(block, RotatedTextBlock):
                self._add_rotated(block.line)

    def _add_rotated(self, line: RotatedLine) -> None:
        box = box_of(line)
        self._box(_Kind.ROTATED, box)
        self._number(_Kind.ROTATED, box, f"text turned {line.rotation} degrees")

    def _add_paragraph(
        self,
        paragraph: Paragraph,
        description: str | None,
        continuation: Paragraph | None = None,
    ) -> None:
        """Draw paragraph and its rows, without those of continuation."""
        elsewhere = {id(row) for row in continuation.rows} if continuation else set()
        rows = [row for row in paragraph.rows if id(row) not in elsewhere]
        box = expand(union(map(_row_box, rows)), 1.0)
        for row in rows:
            self._box(_Kind.ROW, _row_box(row))
        self._box(_Kind.PARAGRAPH, box)
        if description is not None:
            goes_on = ", continues on the next page" if len(rows) < len(paragraph.rows) else ""
            self._number(_Kind.PARAGRAPH, box, description + goes_on)
        for floating in (floating for row in rows for floating in row.floats):
            self._number(_Kind.PICTURE, box_of(floating.picture), "picture beside the text")

    def _add_table(self, block: TableBlock, description: str) -> None:
        for cell in block.table.cells:
            self._box(_Kind.TABLE, box_of(cell))
        self._box(_Kind.TABLE, box_of(block.table), width=1.2)
        self._number(_Kind.TABLE, box_of(block.table), description)
        for item in (item for items in block.cells.values() for item in items):
            if isinstance(item, Paragraph):
                self._add_paragraph(item, None)
            else:
                self._add_table(item, f"{_describe_table(item)}, inside a cell")

    def _shade(self, kind: _Kind, box: Box) -> None:
        self._shape.draw_rect(box)
        self._shape.finish(
            width=0.5,
            color=kind.color,
            fill=kind.color,
            fill_opacity=0.12,
            oc=self._layers[kind],
        )

    def _box(self, kind: _Kind, box: Box, width: float = 0.5) -> None:
        self._shape.draw_rect(box)
        self._shape.finish(width=width, color=kind.color, oc=self._layers[kind])

    def _line(
        self,
        kind: _Kind,
        start: tuple[float, float],
        end: tuple[float, float],
        width: float = 0.5,
    ) -> None:
        self._shape.draw_line(start, end)
        self._shape.finish(width=width, color=kind.color, oc=self._layers[kind])

    def _number(self, kind: _Kind, box: Box, description: str) -> None:
        """Give what is in box the next number, and list it in the panel."""
        number = str(len(self._notes) + 1)
        self._notes.append((f"{number}  {description}", kind))
        x, y = box[0] - pymupdf.get_text_length(number, fontsize=_NUMBER_SIZE) - 1, box[1]
        if kind is _Kind.COLUMN:
            x = box[0]  # Above the column, clear of the number of its first block.
        else:
            y += _NUMBER_SIZE
        self._write([(number, kind)], max(x, 0.0), max(y - 1, _NUMBER_SIZE), size=_NUMBER_SIZE)

    def _write(
        self,
        texts: list[_Text],
        x: float,
        y: float,
        width: float | None = None,
        size: float = _TEXT_SIZE,
    ) -> None:
        """Write texts one after another, at size or smaller to stay within width
        with a margin on each side."""
        size = min(size, _TEXT_SIZE)
        if width is not None:
            needed = pymupdf.get_text_length("".join(text for text, _ in texts), fontsize=size)
            size *= min(1.0, (width - 2 * _MARGIN) / needed)
        for text, kind in texts:
            self._shape.insert_text(
                (x, y),
                text,
                fontsize=size,
                color=kind.color if kind else _BLACK,
                oc=self._layers[kind] if kind else 0,
            )
            x += pymupdf.get_text_length(text, fontsize=size)


def _describe(paragraph: Paragraph) -> str:
    details = ["list item" if paragraph.is_bullet else "paragraph", paragraph.alignment]
    if paragraph.tab_stops:
        details.append(f"{len(paragraph.tab_stops)} tab stop(s)")
    if paragraph.border is not None:
        details.append("rule below")
    return ", ".join(details)


def _describe_table(block: TableBlock) -> str:
    kind = "table" if block.bordered else "table without borders"
    return f"{kind}, {len(block.table.row_edges) - 1} x {len(block.table.col_edges) - 1}"


def _row_box(row: Row) -> Box:
    spans = [span for segment in row.segments for span in segment.spans]
    if row.bullet is not None:
        spans.append(row.bullet)
    return union(map(box_of, spans))
