"""Convert the two sample PDFs and show what was in them before and after.

    python examples/demo.py

report.pdf has real text. scan.pdf is a picture of the same page, so OCR has to
read it, and its result can be checked against the report's text.
"""

from __future__ import annotations

import sys
from collections.abc import Sequence
from difflib import SequenceMatcher
from pathlib import Path

import pymupdf
from docx import Document
from docx.oxml.ns import qn
from docx.text.paragraph import Paragraph

from pdf2doc import ConversionError, convert

FOLDER = Path(__file__).parent


def main(output: Path = FOLDER / "converted") -> int:
    """Convert the samples into the folder output. Return the exit code."""
    output.mkdir(parents=True, exist_ok=True)
    try:
        report = show_conversion(FOLDER / "report.pdf", output / "report.docx")
        scan = show_conversion(FOLDER / "scan.pdf", output / "scan.docx")
    except ConversionError as error:
        print(f"  Not converted: {error}")
        return 1
    show_accuracy(report, scan)
    print("\nOpen each PDF beside its .docx to compare the layout.")
    return 0


def show_conversion(pdf: Path, docx: Path) -> list[str]:
    """Convert pdf, print what it held before and after, and return the words of
    the .docx."""
    print(f"{pdf.name}")
    with pymupdf.open(pdf) as document:
        text = " ".join(page.get_text() for page in document)
        pictures = sum(len(page.get_images()) for page in document)
    print(f"  Before: {count_words(text.split())} words of text, {pictures} picture(s)")

    result = convert(pdf, docx)
    words = docx_words(docx)
    tables = len(Document(docx).tables)
    how = "read with OCR" if result.ocr_pages else "taken from the PDF"
    print(f"  After:  {count_words(words)} words {how}, {tables} table(s)")
    print(f"  Saved:  {docx}\n")
    return words


def docx_words(docx: Path) -> list[str]:
    """The words of a .docx in reading order, including those in tables."""
    paragraphs = Document(docx).element.body.iter(qn("w:p"))
    return [word for item in paragraphs for word in Paragraph(item, None).text.split()]


def count_words(words: Sequence[str]) -> int:
    """How many of words have a letter or digit, unlike a bullet."""
    return sum(any(char.isalnum() for char in word) for word in words)


def show_accuracy(expected: Sequence[str], read: Sequence[str]) -> None:
    """Print how many of the expected words OCR read, and what it got wrong."""
    changes = SequenceMatcher(None, expected, read, autojunk=False).get_opcodes()
    right = sum(end - start for kind, start, end, _, _ in changes if kind == "equal")
    print(f"OCR read {right} of the report's {len(expected)} words correctly.")
    for kind, start, end, read_start, read_end in changes:
        before, after = " ".join(expected[start:end]), " ".join(read[read_start:read_end])
        if kind == "replace":
            print(f"  Misread: '{before}' as '{after}'")
        elif kind == "delete":
            print(f"  Missed:  '{before}'")
        elif kind == "insert":
            print(f"  Added:   '{after}', before '{' '.join(expected[start : start + 3])}'")


if __name__ == "__main__":
    sys.exit(main())
