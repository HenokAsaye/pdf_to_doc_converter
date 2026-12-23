"""Raster images placed on the page."""

from __future__ import annotations

import math

import pymupdf

from pdf2doc.layout.config import LayoutConfig
from pdf2doc.layout.model import PageContent, Picture

_DOCX_IMAGE_TYPES = frozenset({"png", "jpeg", "jpg", "gif", "bmp", "tiff", "tif"})


def extract_picture(page: pymupdf.Page, block: dict, config: LayoutConfig) -> Picture | None:
    """Turn an image block into a Picture, re-rendering formats Word cannot embed."""
    x0, y0, x1, y1 = block["bbox"]
    if x1 - x0 < config.min_image_side or y1 - y0 < config.min_image_side:
        return None
    data = block.get("image")
    if not data or str(block.get("ext", "")).lower() not in _DOCX_IMAGE_TYPES:
        clip = pymupdf.Rect(x0, y0, x1, y1)
        data = page.get_pixmap(clip=clip, dpi=config.image_dpi).tobytes("png")
    return Picture(x0, y0, x1, y1, data)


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
        data = page.get_pixmap(dpi=max(1, int(dpi))).tobytes("png")
        image = Picture(0.0, 0.0, width, height, data)
    except Exception:
        pass  # Whatever broke the page may break drawing it too.
    return PageContent(width, height, spans=[], rules=[], pictures=[], tables=[], image=image)
