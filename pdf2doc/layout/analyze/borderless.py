"""Find tables the PDF set out without borders, from how their text lines up.

A table without borders is a run of lines whose text falls into the same
columns: x-ranges with a gap between them that no line crosses. To tell it
apart from other aligned text:

- it has at least three columns, since two columns of aligned text (a title
  with a date, a label with a value) read as well as tab-aligned lines;
- a line that starts with a bullet or a list number is a list item, never a
  table row;
- a run whose columns are all wide enough to be running text is left to
  column detection, so the lines of a multi-column article stay paragraphs;
- a run with a column whose lines mostly stand alone, such as running text
  beside a table, is not a table.

Each line of the run becomes one row of the table.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from itertools import pairwise
from statistics import median

from pdf2doc.layout.analyze.paragraphs import build_paragraphs
from pdf2doc.layout.config import LayoutConfig
from pdf2doc.layout.model import (
    DEFAULT_PITCH,
    LINE_DESCENT,
    Paragraph,
    Row,
    Segment,
    TableBlock,
    TableBox,
    TableCell,
)

_LIST_NUMBER = re.compile(r"\(?(\d{1,3}|[A-Za-z]|[ivxlcdm]{1,6})[.)]")
"""A list item's number or letter, such as "1.", "b)", or "(iv)"."""

_Range = tuple[float, float]


@dataclass
class BorderlessTables:
    """The tables without borders on a page, and the rows outside them."""

    tables: list[TableBlock]
    rows: list[Row]


def find_borderless_tables(rows: list[Row], config: LayoutConfig) -> BorderlessTables:
    """Find the tables without borders among rows, which are in reading
    order."""
    tables: list[TableBlock] = []
    rest: list[Row] = []
    start = 0
    while start < len(rows):
        run = _run(rows, start, config)
        columns = _columns(run, config) if run else None
        if columns is None:
            rest.append(rows[start])
            start += 1
            continue
        tables.append(_table(run, columns, config))
        start += len(run)
    return BorderlessTables(tables, rest)


def _run(rows: list[Row], start: int, config: LayoutConfig) -> list[Row]:
    """The lines from start that could form a table: lines close together
    that are not list items and have no floating picture, beginning and ending
    with a line split into several pieces."""
    if not _is_split(rows[start]) or rows[start].floats:
        return []
    run = [rows[start]]
    for row in rows[start + 1 :]:
        last = run[-1]
        gap = row.baseline - last.baseline
        if _ends_run(row) or gap > config.table_max_row_gap * max(row.size, last.size):
            break
        run.append(row)
    while not _is_split(run[-1]):
        run.pop()
    return run


def _is_split(row: Row) -> bool:
    return len(row.segments) >= 2 and not _is_list_item(row)


def _is_list_item(row: Row) -> bool:
    return row.bullet is not None or bool(_LIST_NUMBER.fullmatch(row.segments[0].text.strip()))


def _ends_run(row: Row) -> bool:
    """A list item, or a line with a picture floating beside it, which a table
    row cannot carry."""
    return _is_list_item(row) or bool(row.floats)


def _columns(run: list[Row], config: LayoutConfig) -> list[_Range] | None:
    """The x-ranges of the run's columns, or None if the run is not a table."""
    if sum(_is_split(row) for row in run) < config.table_min_rows:
        return None
    size = median(row.size for row in run)
    columns: list[_Range] = []
    for x0, x1 in sorted((seg.x0, seg.x1) for row in run for seg in row.segments):
        if columns and x0 - columns[-1][1] < config.table_column_gap * size:
            columns[-1] = (columns[-1][0], max(columns[-1][1], x1))
        else:
            columns.append((x0, x1))
    if len(columns) < config.table_min_columns:
        return None
    if all(x1 - x0 >= config.column_min_width * size for x0, x1 in columns):
        return None
    for column in columns:
        if column[1] - column[0] < config.table_min_column_width * size:
            return None
        lines = [row for row in run if any(_inside(seg, column) for seg in row.segments)]
        filled = sum(
            any(_inside(seg, column) and _has_word(seg) for seg in r.segments) for r in lines
        )
        if filled < config.table_min_column_rows:
            return None
        shared = sum(_is_split(row) for row in lines)
        if shared <= config.table_min_shared * len(lines):
            return None
    return columns


def _has_word(segment: Segment) -> bool:
    """Whether the segment holds letters or digits, not only marks such as a
    box's edge read as "|"."""
    return any(char.isalnum() for char in segment.text)


def _inside(segment: Segment, column: _Range) -> bool:
    return column[0] <= segment.x0 and segment.x1 <= column[1]


def _table(run: list[Row], columns: list[_Range], config: LayoutConfig) -> TableBlock:
    """A table with one row per line of run. Each row is as tall as the
    distance to the line above, so the table is as tall as in the PDF; each
    column ends just right of its widest text."""
    col_edges = [columns[0][0], *(x1 + config.table_cell_slack for _, x1 in columns)]
    pitches = [b.baseline - a.baseline for a, b in pairwise(run)]
    pitches.insert(0, min([DEFAULT_PITCH * run[0].size, *pitches[:1]]))
    row_edges = [
        row.baseline - (1 - LINE_DESCENT) * pitch for row, pitch in zip(run, pitches, strict=True)
    ]
    row_edges.append(run[-1].baseline + LINE_DESCENT * pitches[-1])
    grid = [
        [[seg for seg in row.segments if _inside(seg, column)] for column in columns] for row in run
    ]

    cells: list[TableCell] = []
    paragraphs: dict[tuple[int, int], list[Paragraph]] = {}
    for c, column in enumerate(columns):
        x0, x1 = col_edges[c], col_edges[c + 1]
        alignment = _alignment([line[c] for line in grid if line[c]], column, config)
        for r, (row, pitch) in enumerate(zip(run, pitches, strict=True)):
            segments = grid[r][c]
            spans = [span for seg in segments for span in seg.spans]
            cells.append(TableCell(r, c, 1, 1, x0, row_edges[r], x1, row_edges[r + 1], spans))
            if segments:
                line = Row(segments, row.baseline, row.size)
                paragraphs[(r, c)] = [_paragraph(line, pitch, x0, column, alignment, config)]

    box = TableBox(
        x0=col_edges[0],
        y0=row_edges[0],
        x1=col_edges[-1],
        y1=row_edges[-1],
        col_edges=col_edges,
        row_edges=row_edges,
        cells=sorted(cells, key=lambda cell: (cell.row, cell.col)),
    )
    return TableBlock(box, paragraphs, bordered=False)


def _alignment(cells: list[list[Segment]], column: _Range, config: LayoutConfig) -> str | None:
    """How the column's text is aligned: "left", "right", or "center" when
    every cell lines up that way, else None."""
    if any(len(cell) > 1 for cell in cells):
        return None
    pieces = [cell[0] for cell in cells]
    tolerance = config.edge_tolerance
    if all(piece.x0 - column[0] <= tolerance for piece in pieces):
        return "left"
    if all(column[1] - piece.x1 <= tolerance for piece in pieces):
        return "right"
    middle = (column[0] + column[1]) / 2
    if all(abs((piece.x0 + piece.x1) / 2 - middle) <= config.center_tolerance for piece in pieces):
        return "center"
    return None


def _paragraph(
    line: Row,
    pitch: float,
    left: float,
    column: _Range,
    alignment: str | None,
    config: LayoutConfig,
) -> Paragraph:
    """The paragraph for one cell, which starts at left. Text in a column with
    one alignment is set that way; other text keeps its exact place."""
    if alignment is None:
        (paragraph,) = build_paragraphs([line], left, column[1], config)
        if not paragraph.tab_stops:
            paragraph.alignment = "left"
            paragraph.left_indent = line.x0 - left
    elif alignment == "right":
        paragraph = Paragraph([line], is_bullet=False, alignment="right")
    else:
        paragraph = Paragraph([line], is_bullet=False, alignment=alignment)
        paragraph.left_indent = column[0] - left
    paragraph.line_pitch = pitch
    return paragraph
