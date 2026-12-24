"""Raster images placed on the page."""

from __future__ import annotations

import math

import pymupdf
from pymupdf import mupdf

from pdf2doc.layout.config import LayoutConfig
from pdf2doc.layout.extract.diagnostics import silent_mupdf
from pdf2doc.layout.extract.redraw import is_transparent, redraw
from pdf2doc.layout.model import PageContent, Picture

_DOCX_IMAGE_TYPES = frozenset({"png", "jpeg", "jpg", "gif", "bmp", "tiff", "tif"})

_SWATCHES = (
    (0, 0, 0),
    (128, 128, 128),
    (255, 255, 255),
    (255, 0, 0),
    (0, 255, 0),
    (0, 0, 255),
)
"""Colors that tell whether a color space is close to the one Word assumes."""

_UNIT = pymupdf.Rect(0, 0, 1, 1)
"""The square that an image's transform places on the page."""


def extract_picture(page: pymupdf.Page, block: dict, config: LayoutConfig) -> Picture | None:
    """Turn an image block (see text_blocks) into a Picture that looks as it does
    on the page."""
    x0, y0, x1, y1 = block["bbox"]
    if x1 - x0 < config.min_image_side or y1 - y0 < config.min_image_side:
        return None
    if block["source"].m_internal.imagemask:
        # A stencil has no colors of its own; the page paints them through it.
        clip = pymupdf.Rect(x0, y0, x1, y1)
        data = page.get_pixmap(clip=clip, dpi=config.image_dpi).tobytes("png")
    elif _shows_as_stored(block, config):
        data = block["image"]
    else:
        data = redraw(block, config)
    return Picture(x0, y0, x1, y1, data)


def _shows_as_stored(block: dict, config: LayoutConfig) -> bool:
    """Whether Word shows the image's own bytes as the PDF does."""
    source = block["source"]
    return (
        bool(block["image"])
        and block["ext"] in _DOCX_IMAGE_TYPES
        and block["width"] * block["height"] <= config.image_max_pixels
        and not is_transparent(source)
        and not (block["ext"] == "jpeg" and source.m_internal.use_decode)
        and _is_upright(block, config)
        and _has_standard_colors(source, config)
    )


def _is_upright(block: dict, config: LayoutConfig) -> bool:
    """Whether the image is neither turned, flipped, nor cut off by the page's edge."""
    matrix = pymupdf.Matrix(block["transform"])
    cut_off = [abs(a - b) for a, b in zip(_UNIT * matrix, block["bbox"], strict=True)]
    shift = max(abs(matrix.b), abs(matrix.c), *cut_off)
    return matrix.a > 0 and matrix.d > 0 and shift <= config.image_max_shift


def _has_standard_colors(source: mupdf.FzImage, config: LayoutConfig) -> bool:
    """Whether the image's color values mean the same as plain gray or RGB ones,
    which is how Word reads them."""
    space = pymupdf.Colorspace(source.colorspace())
    if space.n not in (1, 3):
        return False
    plain = pymupdf.csGRAY if space.n == 1 else pymupdf.csRGB
    shown, expected = _swatches(space), _swatches(plain)
    return all(
        abs(a - b) <= config.image_color_tolerance for a, b in zip(shown, expected, strict=True)
    )


def _swatches(space: pymupdf.Colorspace) -> bytes:
    """The RGB values of _SWATCHES, stored as colors of space."""
    stored = pymupdf.Pixmap(space, (0, 0, len(_SWATCHES), 1), False)
    for x, color in enumerate(_SWATCHES):
        stored.set_pixel(x, 0, color[: space.n])
    return pymupdf.Pixmap(pymupdf.csRGB, stored).samples


def page_as_image(
    document: pymupdf.Document, index: int, size: tuple[float, float], config: LayoutConfig
) -> PageContent:
    """The page as one picture of itself, to stand in for a page that could not
    be converted. A page too damaged to draw is left blank, and one that cannot
    even be opened gets the given size."""
    width, height = size
    image = None
    try:
        page = document[index]
        width, height = page.rect.width, page.rect.height
        dpi = min(config.image_dpi, math.sqrt(config.page_image_max_pixels / (width * height)) * 72)
        with silent_mupdf():
            data = page.get_pixmap(dpi=max(1, int(dpi))).tobytes("png")
        image = Picture(0.0, 0.0, width, height, data)
    except Exception:
        pass  # Whatever broke the page may break drawing it too.
    return PageContent(width, height, spans=[], rules=[], pictures=[], tables=[], image=image)
