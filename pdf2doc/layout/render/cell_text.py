"""The text of a table's cells, for reading tables without writing a .docx."""

from __future__ import annotations

from pdf2doc.layout.config import LayoutConfig
from pdf2doc.layout.model import Paragraph, Span, TableBlock, TableCell, TableRows
from pdf2doc.layout.render.text import plain_text


def table_rows(block: TableBlock, config: LayoutConfig) -> TableRows:
    """The table's rows of cell text. A merged cell's text is in its top-left
    slot, and the other slots it covers are None."""
    box = block.table
    rows: TableRows = [[None] * (len(box.col_edges) - 1) for _ in box.row_edges[1:]]
    for cell in box.cells:
        rows[cell.row][cell.col] = _cell_text(cell, block, config)
    return rows


def _cell_text(cell: TableCell, block: TableBlock, config: LayoutConfig) -> str:
    """The cell's paragraphs, one per line."""
    if cell.rotation:
        return _vertical_text(cell.spans)
    items = block.cells.get((cell.row, cell.col), [])
    return "\n".join(_item_text(item, config) for item in items)


def _vertical_text(spans: list[Span]) -> str:
    """The text of a vertical cell, whose lines stand side by side."""
    text = ""
    previous: Span | None = None
    for span in spans:
        if previous is not None and not previous.x0 <= span.center_x <= previous.x1:
            text = f"{text.rstrip()} "
        text += span.text
        previous = span
    return text.strip()


def _item_text(item: Paragraph | TableBlock, config: LayoutConfig) -> str:
    """A paragraph's text, or a table inside a cell as lines of tab-separated
    text."""
    if isinstance(item, Paragraph):
        return plain_text(item.rows, config)
    return "\n".join("\t".join(text or "" for text in row) for row in table_rows(item, config))
