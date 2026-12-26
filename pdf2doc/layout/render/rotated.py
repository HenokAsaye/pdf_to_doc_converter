"""Rotated text. Word can turn the text of a table cell or a text box by 90 degrees
either way, so text among the rest is drawn in a one-cell table, and a label beside it
in a text box; text at other angles is kept upright so it is not lost."""

from __future__ import annotations

from docx.enum.table import WD_ROW_HEIGHT_RULE
from docx.enum.text import WD_LINE_SPACING
from docx.shared import Pt

from pdf2doc.layout.config import LayoutConfig
from pdf2doc.layout.model import BodyFont, RotatedLine, RotatedTextBlock
from pdf2doc.layout.render.oxml import add_text_box, cell_text_direction, set_table_indent
from pdf2doc.layout.render.spacer import space_above
from pdf2doc.layout.render.text import render_runs

# Cell text direction that makes each rotation read in its PDF direction.
CELL_DIRECTION = {90: "btLr", 270: "tbRl"}
_BOX_DIRECTION = {90: "vert270", 270: "vert"}

LABEL_SLACK = 0.1
"""Extra length of a label's text box, as a share of the text's, for a font that is wider
in Word."""


def render_label(paragraph, line: RotatedLine, body: BodyFont) -> None:
    """Add line to paragraph as a text box at its place on the page, moving no text."""
    slack = LABEL_SLACK * (line.y1 - line.y0)
    y0, y1 = max(0.0, line.y0 - slack), line.y1  # Text that reads up starts at the bottom.
    if line.rotation == 270:
        y0, y1 = line.y0, line.y1 + slack
    inside = add_text_box(paragraph, (line.x0, y0, line.x1, y1), _BOX_DIRECTION[line.rotation])
    fmt = inside.paragraph_format
    fmt.space_before = fmt.space_after = Pt(0)
    fmt.line_spacing = Pt(line.x1 - line.x0)
    fmt.line_spacing_rule = WD_LINE_SPACING.EXACTLY
    render_runs(inside, line.spans, body)


def render_rotated(document, block: RotatedTextBlock, body: BodyFont, config: LayoutConfig) -> None:
    line = block.line
    direction = CELL_DIRECTION.get(line.rotation)
    if direction is None:
        _render_upright(document, block, body)
        return

    space_above(document, block.space_before, block.page_break_before)
    table = document.add_table(rows=1, cols=1)
    table.autofit = False
    cell = table.cell(0, 0)
    cell.width = Pt(max(1.0, line.x1 - line.x0))
    row = table.rows[0]
    row.height = Pt(max(1.0, line.y1 - line.y0))
    row.height_rule = WD_ROW_HEIGHT_RULE.AT_LEAST
    cell_text_direction(cell, direction)

    paragraph = cell.paragraphs[0]
    paragraph.paragraph_format.space_before = Pt(0)
    paragraph.paragraph_format.space_after = Pt(0)
    render_runs(paragraph, line.spans, body)
    set_table_indent(table, block.left_indent)


def _render_upright(document, block: RotatedTextBlock, body: BodyFont) -> None:
    """Text Word cannot turn (180 degrees or an odd angle) is kept horizontal,
    so it is present even though its direction is lost."""
    space_above(document, block.space_before, block.page_break_before)
    paragraph = document.add_paragraph()
    fmt = paragraph.paragraph_format
    fmt.space_before = Pt(0)
    fmt.space_after = Pt(0)
    if block.left_indent:
        fmt.left_indent = Pt(block.left_indent)
    render_runs(paragraph, block.line.spans, body)
