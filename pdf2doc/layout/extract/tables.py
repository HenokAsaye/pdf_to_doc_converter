"""Tables drawn with lines: their grid, the text in each cell, the lines along
each cell's sides, its shading, and the tables drawn inside it."""

from __future__ import annotations

import pymupdf

from pdf2doc.layout.config import LayoutConfig
from pdf2doc.layout.extract.drawings import Edge, Fill
from pdf2doc.layout.geometry import Box, overlap
from pdf2doc.layout.model import Border, RotatedLine, Rule, Span, TableBox, TableCell

_GRID = Border(0.5, None)
"""The thin black line drawn along every side of a table whose lines cannot be
read, such as lines drawn as the outlines of filled shapes."""

# PyMuPDF 2.x detects tables with a layout model that runs on many cores by
# default (use_layout=True), which is slow and leaves no cores for extracting
# pages in parallel. We only need its line-based grid detection, so we turn the
# model off. The argument does not exist before PyMuPDF 2.x, where the line
# strategy is already the default, so we detect support once and fall back.
_use_layout_off: dict[str, bool] | None = None


def _find_tables(page: pymupdf.Page):
    global _use_layout_off
    if _use_layout_off is None:
        try:
            tables = page.find_tables(use_layout=False)
            _use_layout_off = {"use_layout": False}
            return tables
        except TypeError:
            _use_layout_off = {}
    return page.find_tables(**_use_layout_off)


def find_tables(
    page: pymupdf.Page,
    spans: list[Span],
    edges: tuple[list[Edge], list[Edge]],
    fills: list[Fill],
    config: LayoutConfig,
) -> list[TableBox]:
    """Tables drawn with lines on the page, with the spans that fall in each
    cell. A table drawn inside a cell of another is put in that cell."""
    tables = []
    for found in _find_tables(page).tables:
        boxes = [
            cell
            for row in found.rows
            for cell in row.cells
            if cell is not None
            and cell[2] - cell[0] >= config.min_cell_side
            and cell[3] - cell[1] >= config.min_cell_side
        ]
        table = _build(boxes, spans, edges, fills, config)
        if table is not None:
            tables.append(table)
    return _nest(tables, config)


def _build(
    boxes: list[Box],
    spans: list[Span],
    edges: tuple[list[Edge], list[Edge]],
    fills: list[Fill],
    config: LayoutConfig,
) -> TableBox | None:
    """The table whose cells are boxes, or None if they do not make one.

    Boxes inside a larger box are the cells of a table drawn inside that cell,
    reported with the outer table's when its lines touch the cell's sides.
    """
    margin = config.edge_merge
    inner = [b for b in boxes if any(_box_in(b, other, margin) for other in boxes)]
    boxes = [b for b in boxes if b not in inner]
    if len(boxes) < 2:
        return None
    col_edges = _cluster([v for c in boxes for v in (c[0], c[2])], config)
    row_edges = _cluster([v for c in boxes for v in (c[1], c[3])], config)
    if len(col_edges) < 2 or len(row_edges) < 2:
        return None
    snapped_cols, snapped_rows = _snap_outer_edges(col_edges, row_edges, *edges)
    grid = (snapped_cols, snapped_rows)
    placed = [_snap_box(box, (col_edges, row_edges), grid, config) for box in boxes]
    placed += _uncovered(placed, grid, config)
    cells = []
    for box in placed:
        cell = _table_cell(box, snapped_cols, snapped_rows, spans)
        held = [b for b in inner if _box_in(b, box, margin)]
        nested = _build(held, spans, edges, fills, config) if held else None
        if nested is not None:
            cell.tables.append(nested)
            cell.spans = [s for s in cell.spans if not contains_span(nested, s)]
        cells.append(cell)
    table = TableBox(
        x0=snapped_cols[0],
        y0=snapped_rows[0],
        x1=snapped_cols[-1],
        y1=snapped_rows[-1],
        col_edges=snapped_cols,
        row_edges=snapped_rows,
        cells=cells,
    )
    _style(table, edges, fills, config)
    return table


def _uncovered(
    boxes: list[Box], grid: tuple[list[float], list[float]], config: LayoutConfig
) -> list[Box]:
    """A box for each slot of the grid that no box covers, so its text is not
    lost. PyMuPDF 1.x leaves out cells with an outer side the PDF does not
    draw."""
    cols, rows = grid
    covered = set()
    for x0, y0, x1, y1 in boxes:
        c0, c1 = _nearest(cols, x0), _nearest(cols, x1)
        r0, r1 = _nearest(rows, y0), _nearest(rows, y1)
        covered.update((r, c) for r in range(r0, r1) for c in range(c0, c1))
    return [
        (cols[c], rows[r], cols[c + 1], rows[r + 1])
        for r in range(len(rows) - 1)
        for c in range(len(cols) - 1)
        if (r, c) not in covered
        and cols[c + 1] - cols[c] >= config.min_cell_side
        and rows[r + 1] - rows[r] >= config.min_cell_side
    ]


def _box_in(box: Box, other: Box, margin: float) -> bool:
    """Whether box lies inside other, a larger box."""
    return (
        _box_area(box) < _box_area(other)
        and other[0] - margin <= box[0]
        and other[1] - margin <= box[1]
        and box[2] <= other[2] + margin
        and box[3] <= other[3] + margin
    )


def _box_area(box: Box) -> float:
    return (box[2] - box[0]) * (box[3] - box[1])


def _style(
    table: TableBox,
    edges: tuple[list[Edge], list[Edge]],
    fills: list[Fill],
    config: LayoutConfig,
) -> None:
    """Set the lines along each cell's sides and each cell's shading."""
    vertical, horizontal = edges
    margin = config.edge_merge
    inside = [
        f
        for f in fills
        if f.x0 >= table.x0 - margin
        and f.y0 >= table.y0 - margin
        and f.x1 <= table.x1 + margin
        and f.y1 <= table.y1 + margin
    ]
    for cell in table.cells:
        cell.top = _border(horizontal, cell.y0, cell.x0, cell.x1, config)
        cell.bottom = _border(horizontal, cell.y1, cell.x0, cell.x1, config)
        cell.left = _border(vertical, cell.x0, cell.y0, cell.y1, config)
        cell.right = _border(vertical, cell.x1, cell.y0, cell.y1, config)
        cell.shading = _shading(cell, inside, config)
    if not any(_is_styled(cell) for cell in table.cells):
        for cell in table.cells:
            cell.top = cell.left = cell.bottom = cell.right = _GRID


def _border(
    edges: list[Edge], position: float, start: float, end: float, config: LayoutConfig
) -> Border | None:
    """The widest line along a cell's side, which lies at position from start
    to end, if drawn lines cover enough of the side."""
    along = [
        edge
        for edge in edges
        if edge.border is not None
        and abs(edge.position - position) <= config.edge_merge
        and overlap(edge.start, edge.end, start, end) > 0
    ]
    covered, reach = 0.0, start
    for edge in sorted(along, key=lambda e: e.start):
        covered += overlap(max(edge.start, reach), edge.end, start, end)
        reach = max(reach, edge.end)
    if covered < config.min_border_cover * (end - start):
        return None
    return max((edge.border for edge in along), key=lambda border: border.width)


def _shading(cell: TableCell, fills: list[Fill], config: LayoutConfig) -> str | None:
    """The color of the last fill painted over most of the cell, or None if
    there is none or it is white, like the page."""
    area = _area(cell)
    color = None
    for fill in fills:
        covered = overlap(fill.x0, fill.x1, cell.x0, cell.x1) * overlap(
            fill.y0, fill.y1, cell.y0, cell.y1
        )
        if covered >= config.min_shading_cover * area:
            color = fill.color
    return None if color == "FFFFFF" else color


def _is_styled(cell: TableCell) -> bool:
    sides = (cell.top, cell.left, cell.bottom, cell.right)
    return cell.shading is not None or any(side is not None for side in sides)


def _nest(tables: list[TableBox], config: LayoutConfig) -> list[TableBox]:
    """Put each table that lies inside a cell of another table into the
    innermost such cell, taking its text out of the cell's own; return the
    tables that are in no cell."""
    outer = []
    for table in tables:
        cells = [
            cell
            for other in tables
            if other is not table
            for cell in other.cells
            if _encloses(cell, table, config.edge_merge)
        ]
        if not cells:
            outer.append(table)
            continue
        cell = min(cells, key=_area)
        cell.tables.append(table)
        cell.spans = [s for s in cell.spans if not contains_span(table, s)]
    return outer


def _encloses(cell: TableCell, table: TableBox, margin: float) -> bool:
    return (
        cell.x0 - margin <= table.x0
        and cell.y0 - margin <= table.y0
        and table.x1 <= cell.x1 + margin
        and table.y1 <= cell.y1 + margin
    )


def _area(cell: TableCell) -> float:
    return (cell.x1 - cell.x0) * (cell.y1 - cell.y0)


def place_in_cells(tables: list[TableBox], rotated: list[RotatedLine]) -> list[RotatedLine]:
    """Move each vertical line (rotated 90 or 270 degrees) that sits inside a
    table cell into that cell, so it becomes a vertical cell rather than a
    label floating over the table. Return the lines left outside any cell."""
    remaining = []
    for line in rotated:
        cell = _cell_at(tables, line) if line.rotation in (90, 270) else None
        if cell is None:
            remaining.append(line)
            continue
        cell.spans.extend(line.spans)
        cell.rotation = line.rotation
    return remaining


def _cell_at(tables: list[TableBox], line: RotatedLine) -> TableCell | None:
    """The innermost cell that holds the middle of line."""
    cx, cy = (line.x0 + line.x1) / 2, (line.y0 + line.y1) / 2
    cells = [
        cell
        for table in tables
        for cell in table.all_cells()
        if cell.x0 <= cx <= cell.x1 and cell.y0 <= cy <= cell.y1
    ]
    return min(cells, key=_area, default=None)


def contains_span(table: TableBox, span: Span) -> bool:
    return table.x0 <= span.center_x <= table.x1 and table.y0 <= span.center_y <= table.y1


def contains_rule(table: TableBox, rule: Rule, config: LayoutConfig) -> bool:
    margin = config.edge_merge
    return (
        table.y0 - margin <= rule.y <= table.y1 + margin
        and rule.x0 >= table.x0 - margin
        and rule.x1 <= table.x1 + margin
    )


def _snap_outer_edges(
    col_edges: list[float],
    row_edges: list[float],
    vertical: list[Edge],
    horizontal: list[Edge],
) -> tuple[list[float], list[float]]:
    """Move a table's outer edges onto the nearest drawn border line.

    PyMuPDF reports interior grid lines exactly but can clip the outer
    boundary to the text inside the table.
    """
    x0, x1, y0, y1 = col_edges[0], col_edges[-1], row_edges[0], row_edges[-1]
    height = y1 - y0
    down = [e.position for e in vertical if overlap(e.start, e.end, y0, y1) >= 0.5 * height]
    new_x0 = max((x for x in down if x <= x0 + 1.0), default=x0)
    new_x1 = min((x for x in down if x >= x1 - 1.0), default=x1)

    width = new_x1 - new_x0
    across = [
        e.position for e in horizontal if overlap(e.start, e.end, new_x0, new_x1) >= 0.5 * width
    ]
    new_y0 = max((y for y in across if y <= y0 + 1.0), default=y0)
    new_y1 = min((y for y in across if y >= y1 - 1.0), default=y1)

    return [new_x0, *col_edges[1:-1], new_x1], [new_y0, *row_edges[1:-1], new_y1]


def _snap_box(
    box: Box,
    grid: tuple[list[float], list[float]],
    snapped: tuple[list[float], list[float]],
    config: LayoutConfig,
) -> Box:
    """Move the sides of a cell that lie on the table's outer edge onto the
    snapped outer edge."""
    (cols, rows), (snapped_cols, snapped_rows) = grid, snapped
    x0, y0, x1, y1 = box
    merge = config.edge_merge
    return (
        snapped_cols[0] if abs(x0 - cols[0]) <= merge else x0,
        snapped_rows[0] if abs(y0 - rows[0]) <= merge else y0,
        snapped_cols[-1] if abs(x1 - cols[-1]) <= merge else x1,
        snapped_rows[-1] if abs(y1 - rows[-1]) <= merge else y1,
    )


def _table_cell(
    box: Box, col_edges: list[float], row_edges: list[float], spans: list[Span]
) -> TableCell:
    x0, y0, x1, y1 = box
    col, col_end = _nearest(col_edges, x0), _nearest(col_edges, x1)
    row, row_end = _nearest(row_edges, y0), _nearest(row_edges, y1)
    inside = [s for s in spans if x0 <= s.center_x <= x1 and y0 <= s.center_y <= y1]
    return TableCell(
        row=row,
        col=col,
        row_span=max(1, row_end - row),
        col_span=max(1, col_end - col),
        x0=x0,
        y0=y0,
        x1=x1,
        y1=y1,
        spans=inside,
    )


def _cluster(values: list[float], config: LayoutConfig) -> list[float]:
    edges: list[float] = []
    for value in sorted(values):
        if edges and value - edges[-1] <= config.edge_merge:
            continue
        edges.append(value)
    return edges


def _nearest(edges: list[float], value: float) -> int:
    return min(range(len(edges)), key=lambda i: abs(edges[i] - value))
