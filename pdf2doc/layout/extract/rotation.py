"""Pages with a /Rotate setting, turned to how a reader displays them.

PyMuPDF gives text, drawings, and images where they were before the page was
turned, but renders the page after. Writing the turn into the page's content
makes the two agree, so no other step has to know about page rotation.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager

import pymupdf


@contextmanager
def as_displayed(page: pymupdf.Page) -> Iterator[pymupdf.Page]:
    """page itself, or for a rotated page a copy that looks the same without a
    rotation. The copy lasts as long as the context and has no usable links."""
    if not page.rotation:
        yield page
        return
    with _single_page(page) as copy:
        # Not every PyMuPDF version turns annotations along with the page, so
        # they become part of its content first.
        copy.bake()
        _crop(copy[0])
        copy[0].remove_rotation()
        yield copy[0]


def _single_page(page: pymupdf.Page) -> pymupdf.Document:
    """A new document with only page in it."""
    document = page.parent
    if any(not layer["on"] for layer in document.get_ocgs().values()):
        # A copied page forgets which layers are hidden, so copy the document.
        copy = pymupdf.open("pdf", document.tobytes())
        copy.select([page.number])
        return copy
    copy = pymupdf.open()
    copy.insert_pdf(document, from_page=page.number, to_page=page.number, links=False)
    return copy


def _crop(page: pymupdf.Page) -> None:
    """Make the visible part of page the whole page, since PyMuPDF misplaces the
    crop box when it removes a rotation."""
    crop, top = page.cropbox, page.mediabox.y1
    # The crop box is measured from the top of the page, the media box from the bottom.
    page.set_mediabox(pymupdf.Rect(crop.x0, top - crop.y1, crop.x1, top - crop.y0))
