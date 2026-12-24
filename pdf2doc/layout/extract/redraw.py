"""Draw one image of a page by itself.

Some images cannot go into a .docx as the PDF stores them: they are turned or
flipped on the page, see-through, in CMYK or a spot color, or simply too large.
MuPDF draws such an image just as it does on the page, but without the text and
shapes around it.
"""

from __future__ import annotations

import math

import pymupdf
from pymupdf import mupdf

from pdf2doc.layout.config import LayoutConfig

_JPEG_QUALITY = 95


def redraw(block: dict, config: LayoutConfig) -> bytes:
    """The part of an image block (see text_blocks) that is on the page, upright
    and in RGB, as a JPEG if it was one, or else as a PNG."""
    box, matrix = pymupdf.Rect(block["bbox"]), pymupdf.Matrix(block["transform"])
    tilted = _is_tilted(matrix, config)
    width, height = _size(block, tilted, config)
    matrix *= pymupdf.Matrix(1, 0, 0, 1, -box.x0, -box.y0)
    matrix *= pymupdf.Matrix(width / box.width, height / box.height)

    # Drawn straight onto a Pixmap, the colors would come out wrong.
    drawing = mupdf.fz_new_display_list(mupdf.FzRect(0, 0, width, height))
    device = mupdf.fz_new_list_device(drawing)
    _draw(block["source"], mupdf.FzMatrix(*matrix), device)
    mupdf.fz_close_device(device)

    see_through = tilted or is_transparent(block["source"])
    pixmap = pymupdf.DisplayList(drawing).get_pixmap(alpha=see_through)
    if block["ext"] == "jpeg" and not see_through:
        return pixmap.tobytes("jpeg", jpg_quality=_JPEG_QUALITY)
    return pixmap.tobytes("png")


def is_transparent(source: mupdf.FzImage) -> bool:
    """Whether the page can show through an image."""
    return bool(source.mask().m_internal or source.m_internal.use_colorkey)


def _draw(source: mupdf.FzImage, matrix: mupdf.FzMatrix, device: mupdf.FzDevice) -> None:
    """Draw source where matrix places it. MuPDF leaves applying its mask to us."""
    mask = source.mask()
    if mask.m_internal:
        everywhere = mupdf.FzRect(mupdf.FzRect.Fixed_INFINITE)
        mupdf.fz_clip_image_mask(device, mask, matrix, everywhere)
    colors = mupdf.FzColorParams(mupdf.fz_default_color_params)
    mupdf.fz_fill_image(device, source, matrix, 1.0, colors)
    if mask.m_internal:
        mupdf.fz_pop_clip(device)


def _is_tilted(matrix: pymupdf.Matrix, config: LayoutConfig) -> bool:
    """Whether the image's sides are slanted, so that it does not fill its box."""
    straight = max(abs(matrix.b), abs(matrix.c)) <= config.image_max_shift
    sideways = max(abs(matrix.a), abs(matrix.d)) <= config.image_max_shift
    return not (straight or sideways)


def _size(block: dict, tilted: bool, config: LayoutConfig) -> tuple[int, int]:
    """The width and height in pixels that keep the resolution of the image, or
    of its mask if that is finer, up to config.image_max_pixels."""
    box, matrix = pymupdf.Rect(block["bbox"]), pymupdf.Matrix(block["transform"])
    columns, rows = block["width"], block["height"]
    mask = block["source"].mask()
    if mask.m_internal:
        columns, rows = max(columns, mask.w()), max(rows, mask.h())
    # How far one pixel of the image reaches across and down the page.
    across = math.hypot(matrix.a / columns, matrix.c / rows)
    down = math.hypot(matrix.b / columns, matrix.d / rows)
    if tilted:  # Slanted edges look jagged in the few pixels of a coarse image.
        finest = 72 / config.image_dpi
        across, down = min(across, finest), min(down, finest)
    width, height = box.width / across, box.height / down
    shrink = min(1.0, math.sqrt(config.image_max_pixels / (width * height)))
    return max(1, round(width * shrink)), max(1, round(height * shrink))
