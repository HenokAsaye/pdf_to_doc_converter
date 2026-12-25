"""Pages with a /Rotate setting, turned to how a reader displays them.

PyMuPDF gives text, drawings, and images where they were before the page was
turned, but renders the page after. Writing the turn into the page's content
makes the two agree, so no other step has to know about page rotation.
"""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from contextlib import contextmanager

import pymupdf

from pdf2doc.layout.extract.diagnostics import silent_mupdf
from pdf2doc.layout.model import PageContent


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
        _apply_rotation(copy[0])
        yield copy[0]


@contextmanager
def page_copies(
    document: pymupdf.Document, indexes: Sequence[int], contents: Sequence[PageContent]
) -> Iterator[pymupdf.Document]:
    """A document with a copy of each page at indexes, on which the coordinates
    of its content in contents hold. A page that cannot be opened is blank."""
    with silent_mupdf(), pymupdf.open("pdf", document.tobytes()) as copy:
        readable = [index for index in indexes if _can_open(copy, index)]
        copy.select(readable)
        copy.bake()
        for position, (index, content) in enumerate(zip(indexes, contents, strict=True)):
            if index not in readable:
                copy.new_page(position, width=content.width, height=content.height)
                continue
            page = copy[position]
            page.set_rotation((page.rotation + content.turn) % 360)
            _apply_rotation(page)
        yield copy


def _can_open(document: pymupdf.Document, index: int) -> bool:
    try:
        document.load_page(index)
    except Exception:
        return False
    return True


def _apply_rotation(page: pymupdf.Page) -> None:
    """Write the page's rotation into its content, and make what a reader shows
    of the page the whole page."""
    _crop(page)
    page.remove_rotation()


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
