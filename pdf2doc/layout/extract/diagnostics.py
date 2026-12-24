"""What MuPDF prints about a PDF while reading it."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager

import pymupdf


@contextmanager
def silent_mupdf() -> Iterator[None]:
    """Keep MuPDF from printing errors, such as for an image too large to decode.
    It carries on after those; the ones that stop it are still raised."""
    shown = pymupdf.TOOLS.mupdf_display_errors()
    pymupdf.TOOLS.mupdf_display_errors(False)
    try:
        yield
    finally:
        pymupdf.TOOLS.mupdf_display_errors(shown)
