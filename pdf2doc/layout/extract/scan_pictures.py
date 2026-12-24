"""Recover isolated illustrations from a searchable scan without running OCR."""

from __future__ import annotations

import math
from collections import Counter
from collections.abc import Iterator

import pymupdf

from pdf2doc.layout.config import LayoutConfig
from pdf2doc.layout.model import Picture

Cell = tuple[int, int]
EdgeTiles = dict[Cell, tuple[int, int]]
"""Edge pixels across and down the page, for each tile that has enough of them."""


def scan_pictures(
    page: pymupdf.Page,
    raster: pymupdf.Rect,
    blocked: list[pymupdf.Rect],
    config: LayoutConfig,
) -> list[Picture] | None:
    """Crop high-contrast, self-contained areas away from known OCR words.

    A flattened raster does not label its photos or drawings. Use edges in
    both directions, outside the recorded text boxes, as evidence of a picture;
    broad paper gradients and simple rules are not.

    Returns None when dropping the scan could lose a picture: one touches the
    scan margin or overlaps editable text, so it has no clean crop, or the page
    cannot be analyzed. Boxes and table borders around text are not pictures.
    """
    raster = raster & page.rect
    if raster.is_empty:
        return []
    scale = min(
        config.ocr_embedded_picture_analysis_dpi / 72,
        config.ocr_embedded_picture_max_side / max(raster.width, raster.height),
    )
    tile = round(config.ocr_embedded_picture_tile * scale)
    if tile < 3:
        return None
    matrix = pymupdf.Matrix(scale, scale)
    pix = page.get_pixmap(matrix=matrix, clip=raster, colorspace=pymupdf.csGRAY)
    width, height = pix.width, pix.height
    mask = bytearray(width * height)
    for bound in blocked:
        pad = config.ocr_embedded_picture_text_padding
        rect = ((bound + (-pad, -pad, pad, pad)) * matrix).irect
        x0, x1 = max(0, rect.x0 - pix.x), min(width, rect.x1 - pix.x)
        if x0 >= x1:
            continue
        strip = b"\x01" * (x1 - x0)
        for y in range(max(0, rect.y0 - pix.y), min(height, rect.y1 - pix.y)):
            mask[y * width + x0 : y * width + x1] = strip

    columns, rows = width // tile, height // tile
    edge_min = tile**2 * config.ocr_embedded_picture_edge_share
    active = _edges(pix.samples, mask, width, columns, rows, tile, edge_min, config)
    min_tiles = config.ocr_embedded_picture_min_tiles
    paper = Counter(pix.samples).most_common(1)[0][0]
    boxes, outlines = [], []
    for cells in _components(active):
        horizontal, vertical = map(sum, zip(*cells.values(), strict=True))
        if min(horizontal, vertical) < edge_min * min_tiles:
            continue
        xs, ys = zip(*cells, strict=True)
        left, right, top, bottom = min(xs), max(xs), min(ys), max(ys)
        span_x, span_y = right - left + 1, bottom - top + 1
        if min(span_x, span_y) < min_tiles:
            continue
        pixels = (left * tile, top * tile, (right + 1) * tile, (bottom + 1) * tile)
        box = pymupdf.Rect(
            (pixels[0] + pix.x) / scale,
            (pixels[1] + pix.y) / scale,
            (pixels[2] + pix.x) / scale,
            (pixels[3] + pix.y) / scale,
        )
        sparse = len(cells) < span_x * span_y * config.ocr_embedded_picture_component_share
        at_margin = left == 1 or top == 1 or right == columns - 2 or bottom == rows - 2
        clean = not at_margin and not any(box.intersects(bound) for bound in blocked)
        if clean and not sparse:
            boxes.append(box)
            continue
        mixed = sum(min(counts) >= edge_min for counts in cells.values()) / len(cells)
        ink = _ink_share(pix.samples, mask, width, pixels, paper, config)
        if (
            mixed < config.ocr_embedded_ruled_mixed_share
            and ink < config.ocr_embedded_ruled_ink_share
        ):
            continue  # A box or table border around text.
        if not sparse:
            return None
        outlines.append(box)  # A scanner shadow, or the outline of a large figure.

    crops = []
    for box in sorted(boxes, key=lambda bound: -bound.get_area()):
        if any(box.intersects(prior) for prior in crops):
            continue  # An enclosing outline and its interior are one picture.
        crops.append(box)
    if any(box.intersects(outline) for box in crops for outline in outlines):
        return None  # The crop may be only part of the figure.
    return [
        Picture(
            box.x0,
            box.y0,
            box.x1,
            box.y1,
            _crop_png(page, box, config),
        )
        for box in sorted(crops, key=lambda bound: (bound.y0, bound.x0))
    ]


def _crop_png(page: pymupdf.Page, box: pymupdf.Rect, config: LayoutConfig) -> bytes:
    """Use normal picture resolution, bounded by the larger OCR raster budget."""
    max_dpi = 72 * math.sqrt(config.ocr_max_pixels / box.get_area())
    dpi = max(1, min(config.image_dpi, int(max_dpi)))
    return page.get_pixmap(clip=box, dpi=dpi).tobytes("png")


def _ink_share(
    samples: bytes,
    mask: bytearray,
    width: int,
    box: tuple[int, int, int, int],
    paper: int,
    config: LayoutConfig,
) -> float:
    """The share of box, outside the text, that differs from the paper's shade."""
    contrast = config.ocr_embedded_picture_contrast
    x0, y0, x1, y1 = box
    shown = [
        samples[i]
        for y in range(y0, y1)
        for i in range(y * width + x0, y * width + x1)
        if not mask[i]
    ]
    return sum(abs(shade - paper) >= contrast for shade in shown) / max(1, len(shown))


def _edges(
    samples: bytes,
    mask: bytearray,
    width: int,
    columns: int,
    rows: int,
    tile: int,
    edge_min: float,
    config: LayoutConfig,
) -> EdgeTiles:
    active = {}
    threshold = config.ocr_embedded_picture_contrast
    for row in range(1, rows - 1):
        for column in range(1, columns - 1):
            dx = dy = 0
            for y in range(row * tile, (row + 1) * tile):
                i0 = y * width + column * tile
                for i in range(i0, i0 + tile):
                    if mask[i]:
                        continue
                    if not (mask[i - 1] or mask[i + 1]):
                        dx += abs(samples[i - 1] - samples[i + 1]) >= threshold
                    if not (mask[i - width] or mask[i + width]):
                        dy += abs(samples[i - width] - samples[i + width]) >= threshold
            if max(dx, dy) >= edge_min:
                active[column, row] = (dx, dy)
    return active


def _components(active: EdgeTiles) -> Iterator[EdgeTiles]:
    """Yield 8-connected groups of edge tiles."""
    while active:
        seed, counts = active.popitem()
        cells = {seed: counts}
        pending = [seed]
        for x, y in pending:
            for ny in range(y - 1, y + 2):
                for nx in range(x - 1, x + 2):
                    if (nx, ny) in active:
                        cells[nx, ny] = active.pop((nx, ny))
                        pending.append((nx, ny))
        yield cells
