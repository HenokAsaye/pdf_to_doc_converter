"""The samples and the demo that show new users what pdf2doc does."""

from __future__ import annotations

import re
import shutil

import pymupdf
import pytest
from docx import Document

from examples import demo
from pdf2doc.layout.extract import ocr


def test_samples_are_a_text_page_and_a_picture_of_one():
    with pymupdf.open(demo.FOLDER / "report.pdf") as report:
        assert "Spring Garden Report" in report[0].get_text()
    with pymupdf.open(demo.FOLDER / "scan.pdf") as scan:
        assert scan[0].get_text().strip() == ""
        assert len(scan[0].get_images()) == 1


@pytest.mark.skipif(shutil.which("tesseract") is None, reason="Tesseract engine not installed")
def test_demo_converts_the_text_page_and_the_scan(tmp_path, capsys):
    pytest.importorskip("pytesseract")

    assert demo.main(tmp_path / "converted") == 0

    printed = capsys.readouterr().out
    assert "169 words taken from the PDF, 1 table(s)" in printed
    assert "words read with OCR" in printed
    read, total = re.search(r"OCR read (\d+) of the report's (\d+) words", printed).groups()
    assert int(read) >= 0.95 * int(total)
    for name in ("report", "scan"):
        document = Document(tmp_path / "converted" / f"{name}.docx")
        assert document.paragraphs[0].text == "Spring Garden Report"


def test_demo_without_tesseract_converts_the_text_page_and_says_what_to_install(
    tmp_path, capsys, monkeypatch
):
    monkeypatch.setattr(ocr, "_is_installed", lambda: False)

    assert demo.main(tmp_path) == 1

    assert "Not converted: OCR needs the Tesseract engine" in capsys.readouterr().out
    assert [path.name for path in tmp_path.iterdir()] == ["report.docx"]


def test_accuracy_lists_what_was_misread(capsys):
    demo.show_accuracy("one two three four five".split(), "one tvvo three five © six".split())

    printed = capsys.readouterr().out
    assert "OCR read 3 of the report's 5 words correctly." in printed
    assert "Misread: 'two' as 'tvvo'" in printed
    assert "Missed:  'four'" in printed
    assert "Added:   '© six'" in printed
