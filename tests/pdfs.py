"""Build small PDFs in code, so tests need no binary fixtures."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pymupdf

LEFT, RIGHT, SIZE, PITCH = 72.0, 540.0, 11.0, 14.0
"""Text area, body font size, and line pitch of a Letter page with 1-inch margins."""

LOREM = (
    "Layout reconstruction keeps the structure of the source document intact so that "
    "the converted file reads naturally, wraps where it should, and remains easy to edit "
    "after conversion without fighting stray breaks, tables, or columns."
)


def text_width(text: str, font: str = "helv", size: float = SIZE) -> float:
    return pymupdf.get_text_length(text, fontname=font, fontsize=size)


def wrap(text: str, width: float, font: str = "helv", size: float = SIZE) -> list[str]:
    """Greedy word wrap of text into lines no wider than width."""
    lines, current = [], ""
    for word in text.split():
        candidate = f"{current} {word}".strip()
        if current and text_width(candidate, font, size) > width:
            lines.append(current)
            current = word
        else:
            current = candidate
    return [*lines, current]


def spaced_text(
    page: pymupdf.Page, x: float, y: float, text: str, spacing: float, size: float = SIZE
) -> None:
    """Write text with its baseline at y, setting character spacing with the PDF's
    Tc operator."""
    page.insert_font(fontname="helv")
    page.insert_text((0, 0), " ")
    content = f"BT /helv {size} Tf {spacing} Tc {x} {page.rect.height - y} Td ({text}) Tj ET"
    page.parent.update_stream(page.get_contents()[-1], content.encode())


def place_image(
    page: pymupdf.Page,
    entries: str,
    data: bytes,
    matrix: tuple[float, ...],
    mask: tuple[str, bytes] | None = None,
    before: str = "",
) -> None:
    """Draw an image given as PDF dictionary entries and stream data, on a page
    with no other images. matrix places it in PDF coordinates, which go up from
    the bottom of the page. mask is the entries and data of the image that
    entries refers to as MASK, and before is content to put ahead of the image."""
    doc = page.parent
    if mask is not None:
        entries = entries.replace("MASK", f"{_add_image(doc, *mask)} 0 R")
    image = _add_image(doc, entries, data)
    page.insert_text((0, 0), " ")  # Gives the page a content stream of its own.
    doc.xref_set_key(page.xref, "Resources", f"<</XObject <</Im {image} 0 R>>>>")
    content = f"{before} q {' '.join(map(str, matrix))} cm /Im Do Q"
    doc.update_stream(page.get_contents()[-1], content.encode())


def _add_image(doc: pymupdf.Document, entries: str, data: bytes) -> int:
    xref = doc.get_new_xref()
    doc.update_object(xref, f"<</Type /XObject /Subtype /Image {entries}>>")
    # PyMuPDF would replace the filter of data that is already compressed.
    doc.update_stream(xref, data, compress="/Filter" not in entries)
    if "/DCTDecode" in entries:
        doc.xref_set_key(xref, "Filter", "/DCTDecode")
    return xref


def build_pdf(
    directory: Path,
    draw: Callable[[pymupdf.Page, int], None],
    pages: int = 1,
    name: str = "input.pdf",
) -> str:
    """Create a PDF of Letter-size pages, calling draw(page, index) on each."""
    path = Path(directory) / name
    doc = pymupdf.open()
    for index in range(pages):
        draw(doc.new_page(width=612, height=792), index)
    doc.save(path)
    doc.close()
    return str(path)


def build_damaged_pdf(directory: Path, pages: int = 3, name: str = "damaged.pdf") -> str:
    """A PDF whose page 1 (counting from 0) holds a JPEG cut off partway. MuPDF
    draws the page, but Word's image reader raises on it. Every page has text."""
    path = Path(directory) / name
    doc = _numbered_pages(pages)
    picture = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 60, 60))
    picture.clear_with(120)
    jpeg = picture.tobytes("jpeg")
    doc[1].insert_image((100, 200, 300, 400), stream=jpeg)
    xref = doc[1].get_images()[0][0]
    doc.update_stream(xref, jpeg[:200], compress=False)
    doc.xref_set_key(xref, "Filter", "/DCTDecode")
    doc.save(path)
    doc.close()
    return str(path)


def build_pdf_with_missing_page(directory: Path, pages: int = 3) -> str:
    """A PDF that claims one page more than it has, so the last cannot be opened."""
    path = Path(directory) / "missing.pdf"
    doc = _numbered_pages(pages)
    tree = int(doc.xref_get_key(doc.pdf_catalog(), "Pages")[1].split()[0])
    doc.xref_set_key(tree, "Count", str(pages + 1))
    doc.save(path)
    doc.close()
    return str(path)


def build_pdf_with_unwritable_text(directory: Path) -> str:
    """Three pages, of which page 1 (counting from 0) says one of its letters is
    U+FFFE, a character that XML, and so a .docx, cannot hold."""
    path = Path(directory) / "unwritable.pdf"
    doc = pymupdf.open()
    for index, font in enumerate(("helv", "cour", "helv")):
        doc.new_page().insert_text((LEFT, 72), f"Page {index + 1} content", fontname=font)
    cmap = doc.get_new_xref()
    doc.update_object(cmap, "<<>>")
    doc.update_stream(
        cmap,
        b"/CIDInit /ProcSet findresource begin 12 dict begin begincmap\n"
        b"/CMapName /Bad def /CMapType 2 def\n"
        b"1 begincodespacerange <00> <ff> endcodespacerange\n"
        b"1 beginbfchar <50> <FFFE> endbfchar endcmap end end",
        new=True,
    )
    doc.xref_set_key(doc.get_page_fonts(1)[0][0], "ToUnicode", f"{cmap} 0 R")
    doc.save(path)
    doc.close()
    return str(path)


def _numbered_pages(count: int) -> pymupdf.Document:
    doc = pymupdf.open()
    for index in range(count):
        doc.new_page(width=612, height=792).insert_text((LEFT, 72), f"Page {index + 1} content")
    return doc
