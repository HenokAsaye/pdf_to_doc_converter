"""Tables, with or without borders, and side-by-side columns laid out as a
table without borders. A table's cells keep the lines along their sides, their
shading, and the tables inside them."""

from __future__ import annotations

from itertools import pairwise

from docx.enum.table import WD_ROW_HEIGHT_RULE
from docx.enum.text import WD_LINE_SPACING
from docx.shared import Pt

from pdf2doc.layout.config import LayoutConfig
from pdf2doc.layout.model import (
    CELL_PADDING,
    BodyFont,
    ColumnsBlock,
    Margins,
    Paragraph,
    PictureBlock,
    RuleBlock,
    TableBlock,
    TableBox,
    TableCell,
)
from pdf2doc.layout.render.graphics import render_picture, render_rule
from pdf2doc.layout.render.oxml import (
    cell_borders,
    cell_shading,
    cell_text_direction,
    remove_cell_margins,
    set_table_indent,
)
from pdf2doc.layout.render.rotated import CELL_DIRECTION
from pdf2doc.layout.render.spacer import ends_with_table, space_above
from pdf2doc.layout.render.text import render_paragraph, render_runs


def render_table(
    document, block: TableBlock, body: BodyFont, margins: Margins, config: LayoutConfig
) -> None:
    box = block.table
    space_above(document, block.space_before, block.page_break_before)
    row_count, col_count = len(box.row_edges) - 1, len(box.col_edges) - 1
    table = document.add_table(rows=row_count, cols=col_count)
    table.autofit = False
    widths = [Pt(b - a) for a, b in pairwise(box.col_edges)]
    if not block.bordered:
        remove_cell_margins(table)
    for column, width in zip(table.columns, widths, strict=True):
        column.width = width
    for row_index, row in enumerate(table.rows):
        height = box.row_edges[row_index + 1] - box.row_edges[row_index]
        row.height = Pt(max(0.0, height - _line_above(box, row_index)))
        row.height_rule = WD_ROW_HEIGHT_RULE.AT_LEAST
        for col_index, cell in enumerate(row.cells):
            cell.width = widths[col_index]
    # Word measures the indent to the text in the first cell, not to the table's side.
    padding = CELL_PADDING if block.bordered else 0.0
    set_table_indent(table, max(0.0, box.x0 - margins.left + padding))

    for cell in box.cells:
        target = table.cell(cell.row, cell.col)
        if cell.row_span > 1 or cell.col_span > 1:
            corner = table.cell(cell.row + cell.row_span - 1, cell.col + cell.col_span - 1)
            target = target.merge(corner)
        _style(table, cell)
        direction = CELL_DIRECTION.get(cell.rotation)
        if direction is not None:
            cell_text_direction(target, direction)
            render_runs(target.paragraphs[0], cell.spans, body)
            continue
        items = block.cells.get((cell.row, cell.col), [])
        inside = Margins(left=cell.x0 + CELL_PADDING, right=0.0, top=0.0, bottom=0.0)
        for item in items:
            if isinstance(item, TableBlock):
                render_table(target, item, body, inside, config)
                target._tc.remove(target.paragraphs[-1]._p)  # python-docx adds one after it
            else:
                render_paragraph(target, item, body, config)
        if items and not target.paragraphs[0].text:
            target._tc.remove(target.paragraphs[0]._p)
        elif not items and not block.bordered:
            _fit_empty(target.paragraphs[0], cell.y1 - cell.y0)
        if ends_with_table(target):
            space_above(target, 0.0, False)  # Word needs a paragraph to end a cell


def _line_above(box: TableBox, row: int) -> float:
    """The width of the line along the top of row, which Word adds to the least height
    a row is given."""
    return max((cell.top.width for cell in box.cells if cell.row == row and cell.top), default=0.0)


def _style(table, cell: TableCell) -> None:
    """Draw the cell's lines and shading on each row it spans: the left and
    right sides on every row, the top on the first and the bottom on the last."""
    last = cell.row + cell.row_span - 1
    for row in range(cell.row, last + 1):
        tc = _grid_tc(table, row, cell.col)
        sides = {
            "top": cell.top if row == cell.row else None,
            "left": cell.left,
            "bottom": cell.bottom if row == last else None,
            "right": cell.right,
        }
        cell_borders(tc, sides)
        if cell.shading is not None:
            cell_shading(tc, cell.shading)


def _grid_tc(table, row: int, col: int):
    """The cell element of row that covers grid column col."""
    start = 0
    for tc in table.rows[row]._tr.tc_lst:
        if start <= col < start + tc.grid_span:
            return tc
        start += tc.grid_span
    raise IndexError(col)


def _fit_empty(paragraph, height: float) -> None:
    """Make an empty cell's paragraph exactly as tall as its row, so it
    cannot make the row taller than in the PDF."""
    fmt = paragraph.paragraph_format
    fmt.space_after = Pt(0)
    fmt.line_spacing = Pt(height)
    fmt.line_spacing_rule = WD_LINE_SPACING.EXACTLY


def render_columns(
    document, block: ColumnsBlock, body: BodyFont, margins: Margins, config: LayoutConfig
) -> None:
    """Lay the columns side by side in one table row without borders, so each
    keeps its own text and its place on the page."""
    space_above(document, block.space_before, block.page_break_before)
    table = document.add_table(rows=1, cols=len(block.columns))
    table.autofit = False
    set_table_indent(table, max(0.0, block.columns[0].x0 - margins.left))
    remove_cell_margins(table)
    for column, grid, cell in zip(block.columns, table.columns, table.rows[0].cells, strict=True):
        grid.width = cell.width = Pt(column.x1 - column.x0)
        inside = Margins(left=column.x0, right=0.0, top=0.0, bottom=0.0)
        for item in column.blocks:
            if isinstance(item, Paragraph):
                render_paragraph(cell, item, body, config)
            elif isinstance(item, TableBlock):
                render_table(cell, item, body, inside, config)
                cell._tc.remove(cell.paragraphs[-1]._p)  # python-docx adds one after it
            elif isinstance(item, PictureBlock):
                render_picture(cell, item)
            elif isinstance(item, RuleBlock):
                render_rule(cell, item)
        if column.blocks:
            cell._tc.remove(cell.paragraphs[0]._p)
        if ends_with_table(cell):
            space_above(cell, 0.0, False)  # Word needs a paragraph to end a cell
