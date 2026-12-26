"""Charts, diagrams, logos, and shapes drawn as vector paths.

Word has no equivalent for most of them, so the drawings that belong together
are grouped into a region of the page, which is kept as an image.

Rules, table lines, and boxes behind text are drawn as paths too, and must not
turn the text around them into an image. Only shapes, and rectangles without
text, start a region. Lines and text boxes that touch a region, such as a
chart's axes or a flowchart's nodes, then become part of it.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, field

import pymupdf

from pdf2doc.layout.config import LayoutConfig
from pdf2doc.layout.geometry import (
    Box,
    area,
    box_of,
    contains,
    contains_center,
    expand,
    intersection,
    union,
)
from pdf2doc.layout.model import Picture, TableBox


@dataclass
class Artwork:
    """A page's visible drawings, by the part they can play in a graphic."""

    shapes: list[Box] = field(default_factory=list)
    """Curves, slanted lines, and filled outlines."""
    blocks: list[Box] = field(default_factory=list)
    """Rectangles without text on them, such as the bars of a chart."""
    lines: list[Box] = field(default_factory=list)
    """Straight horizontal and vertical strokes."""
    text_boxes: list[Box] = field(default_factory=list)
    """Frames and backgrounds of text or pictures."""


def read_artwork(
    paths: list[dict], page_box: Box, contents: list[Box], config: LayoutConfig
) -> Artwork:
    """Sort the page's paths, as page.get_drawings(extended=True) lists them.
    Contents are the boxes of the page's text and pictures."""
    artwork = Artwork()
    for path, clip in _clipped(paths, page_box):
        if not _has_ink(path):
            continue
        stroke = (path.get("width") or 0.0) / 2 if path.get("color") else 0.0
        if _is_lines(path, config):
            segments = (intersection(expand(_item_box(i), stroke), clip) for i in path["items"])
            artwork.lines += [segment for segment in segments if segment is not None]
            continue
        box = intersection(expand(tuple(path["rect"]), stroke), clip)
        if box is None or area(box) >= config.graphic_max_page_cover * area(page_box):
            continue
        if not is_boxy(path):
            artwork.shapes.append(box)
        elif any(contains_center(box, c) or contains_center(c, box) for c in contents):
            artwork.text_boxes.append(box)
        else:
            artwork.blocks.append(box)
    return artwork


def is_chart_grid(table: TableBox, artwork: Artwork, config: LayoutConfig) -> bool:
    """Whether the lines taken for a table are part of a graphic, such as the
    gridlines of a chart: shapes reach across them, and few cells hold text."""
    filled = sum(bool(cell.spans or cell.tables) for cell in table.cells)
    if filled > config.graphic_max_filled_cells * len(table.cells):
        return False
    inside = box_of(table)
    return any(
        contains_center(inside, shape) and _reaches_grid(shape, table) for shape in artwork.shapes
    ) or any(
        contains_center(inside, block)
        and _reaches_grid(block, table)
        and not _fills_cells(block, table, config)
        for block in artwork.blocks
    )


def find_graphics(
    artwork: Artwork,
    texts: list[Box],
    pictures: list[Picture],
    tables: list[TableBox],
    page_box: Box,
    config: LayoutConfig,
) -> list[Box]:
    """The regions of the page that hold graphics, with the pictures they
    overlap and the labels in and around them."""
    taken = [expand(box_of(table), config.edge_merge) for table in tables]
    seeds, lines, text_boxes = (
        [box for box in boxes if not any(contains_center(table, box) for table in taken)]
        for boxes in (artwork.shapes + artwork.blocks, artwork.lines, artwork.text_boxes)
    )
    regions = []
    for region in _group(seeds, lines, text_boxes, config):
        if min(region[2] - region[0], region[3] - region[1]) < config.min_graphic_side:
            continue
        if _text_cover(region, texts) > config.graphic_max_text_cover:
            continue
        overlapped = [box_of(p) for p in pictures if intersection(region, box_of(p))]
        region = _with_labels(union([region, *overlapped]), texts, config)
        if sum(contains_center(region, text) for text in texts) <= config.graphic_max_texts:
            regions.append(region)
    on_page = (intersection(region, page_box) for region in _merge(regions, 0.0))
    return [region for region in on_page if region is not None]


def render_graphic(page: pymupdf.Page, region: Box, config: LayoutConfig) -> Picture:
    """An image of everything drawn in region, text included."""
    pixmap = page.get_pixmap(clip=pymupdf.Rect(region), dpi=config.image_dpi)
    return Picture(*region, pixmap.tobytes("png"))


def _clipped(paths: list[dict], page_box: Box) -> Iterator[tuple[dict, Box]]:
    """Each path that draws something, with the area it is clipped to. A clip
    applies to the paths after it that are nested deeper."""
    clips: list[tuple[int, Box]] = []
    for path in paths:
        while clips and clips[-1][0] >= path["level"]:
            clips.pop()
        outer = clips[-1][1] if clips else page_box
        if path["type"] == "clip":
            nothing = (*outer[:2], *outer[:2])
            clips.append((path["level"], intersection(outer, tuple(path["scissor"])) or nothing))
        elif path["type"] != "group":
            yield path, outer


def _has_ink(path: dict) -> bool:
    """Whether the path shows on a white page."""
    inks = (
        (path.get("color"), path.get("stroke_opacity")),
        (path.get("fill"), path.get("fill_opacity")),
    )
    return any(color and min(color) < 1.0 and opacity != 0 for color, opacity in inks)


def _is_lines(path: dict, config: LayoutConfig) -> bool:
    """Whether the path draws nothing but horizontal and vertical lines."""
    rect, items = path["rect"], path["items"]
    if min(rect.width, rect.height) <= config.max_edge_thickness:
        return True
    if path.get("fill") and any(item[0] == "l" for item in items):
        return False
    return all(_is_line(item, config) for item in items)


def _is_line(item: tuple, config: LayoutConfig) -> bool:
    """Whether the item is a straight side, or a rectangle thin enough to be
    one."""
    if item[0] == "l":
        return _is_straight(item)
    return item[0] == "re" and min(item[1].width, item[1].height) <= config.max_edge_thickness


def is_boxy(path: dict) -> bool:
    """Whether the path is a rectangle, perhaps with rounded corners: straight
    sides make up at least half of its outline."""
    items = path["items"]
    if any(item[0] in ("re", "qu") for item in items):
        return True
    sides = [item for item in items if item[0] == "l"]
    if path.get("fill"):  # Filling closes the outline with a side of its own.
        sides.append(("l", items[-1][-1], items[0][1]))
    length = sum(abs(start - end) for _, start, end in filter(_is_straight, sides))
    return length >= path["rect"].width + path["rect"].height


def _is_straight(line: tuple) -> bool:
    """Whether a line item is horizontal or vertical."""
    return min(abs(line[1].x - line[2].x), abs(line[1].y - line[2].y)) <= 1.0


def _item_box(item: tuple) -> Box:
    """The box around one item of a path."""
    if item[0] in ("re", "qu"):
        return tuple(item[1].rect if item[0] == "qu" else item[1])
    return union((p.x, p.y, p.x, p.y) for p in item[1:])


def _reaches_grid(box: Box, table: TableBox) -> bool:
    """Whether box touches or crosses a line of the table's grid."""
    x0, y0, x1, y1 = box
    return any(x0 <= x <= x1 for x in table.col_edges) or any(
        y0 <= y <= y1 for y in table.row_edges
    )


def _fills_cells(box: Box, table: TableBox, config: LayoutConfig) -> bool:
    """Whether box covers whole cells, as their shading does."""
    sides = ((box[0::2], table.col_edges), (box[1::2], table.row_edges))
    return all(
        any(abs(side - edge) <= config.edge_merge for edge in edges)
        for pair, edges in sides
        for side in pair
    )


def _group(
    seeds: list[Box], lines: list[Box], text_boxes: list[Box], config: LayoutConfig
) -> list[Box]:
    """Regions of seeds close to each other, with the lines and text boxes
    that touch them. A text box around a whole region is a panel behind it, not
    part of it."""
    regions = _merge(seeds, config.graphic_gap)
    while True:
        reach = [expand(region, config.edge_merge) for region in regions]
        joined = {line for line in lines if any(intersection(line, r) for r in reach)}
        joined |= {
            box
            for box in text_boxes
            if any(intersection(box, r) for r in reach)
            and not any(contains(box, region) for region in regions)
        }
        if not joined:
            return regions
        lines = [line for line in lines if line not in joined]
        text_boxes = [box for box in text_boxes if box not in joined]
        regions = _merge([*regions, *sorted(joined)], config.graphic_gap)


def _merge(boxes: list[Box], gap: float) -> list[Box]:
    """Join boxes at most gap apart until all that are left are further
    apart."""
    merged: list[Box] = []
    for box in boxes:
        while near := [other for other in merged if intersection(expand(box, gap), other)]:
            merged = [other for other in merged if other not in near]
            box = union([box, *near])
        merged.append(box)
    return merged


def _text_cover(region: Box, texts: list[Box]) -> float:
    """Share of region that text covers."""
    shared = (intersection(region, text) for text in texts)
    return sum(area(box) for box in shared if box is not None) / area(region)


def _with_labels(region: Box, texts: list[Box], config: LayoutConfig) -> Box:
    """Region grown to hold the text in it whole and the labels around it, such
    as those of a chart's axes, which would lose their place as text."""
    while True:
        labels = [t for t in texts if contains_center(region, t) or _is_label(t, region, config)]
        grown = union([region, *labels])
        if grown == region:
            return region
        region = grown


def _is_label(text: Box, region: Box, config: LayoutConfig) -> bool:
    """Whether text is short and sits right beside region."""
    width, height = text[2] - text[0], text[3] - text[1]
    share = config.graphic_max_label
    if width > share * (region[2] - region[0]) or height > share * (region[3] - region[1]):
        return False
    x, y = (text[0] + text[2]) / 2, (text[1] + text[3]) / 2
    level = region[0] <= x <= region[2] or region[1] <= y <= region[3]
    return level and intersection(expand(region, config.graphic_label_gap), text) is not None
