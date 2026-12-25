"""Words split at line ends are rejoined on request."""

from __future__ import annotations

import pymupdf
import pytest
from docx import Document

from pdf2doc import ConversionError, Converter, LayoutConfig, convert, extract_tables
from pdf2doc.cli import main
from tests.pdfs import LEFT, build_pdf

PARAGRAPH = (
    "This paragraph has enough words on every line to reach the right margin with a conver-",
    "sion that goes on, and then more words that fill the second line and end with well-",
    "known words.",
)
CELL = ("A long conver-", "sion is a well-", "known one")


@pytest.fixture
def split_pdf(tmp_path) -> str:
    """A paragraph and a table cell, both with words split at line ends."""

    def draw(page: pymupdf.Page, _: int) -> None:
        for i, line in enumerate(PARAGRAPH):
            page.insert_text((LEFT, 100 + i * 14), line, fontsize=11)
        for x in (LEFT, 170, 300):
            page.draw_line((x, 200), (x, 260))
        for y in (200, 260):
            page.draw_line((LEFT, y), (300, y))
        for i, line in enumerate(CELL):
            page.insert_text((LEFT + 6, 216 + i * 14), line, fontsize=11)

    return build_pdf(tmp_path, draw)


def _text(docx) -> str:
    """The text of the first paragraph and of the first table cell."""
    document = Document(docx)
    return f"{document.paragraphs[0].text} {document.tables[0].cell(0, 0).text}"


def test_hyphens_are_kept_by_default(split_pdf, tmp_path):
    convert(split_pdf, tmp_path / "out.docx")

    assert _text(tmp_path / "out.docx") == "".join(PARAGRAPH) + " " + "".join(CELL)


def test_split_words_are_joined_and_real_hyphens_kept(split_pdf, tmp_path):
    convert(split_pdf, tmp_path / "out.docx", join_hyphenated=True)

    text = _text(tmp_path / "out.docx")
    assert text.count("conversion") == 2
    assert text.count("well-known") == 2


def test_tables_are_read_with_joined_words(split_pdf):
    [[[cell, _]]] = extract_tables(split_pdf, join_hyphenated=True)

    assert cell == "A long conversion is a well-known one"


def test_option_can_be_set_in_the_config(split_pdf, tmp_path):
    words = tmp_path / "words.txt"
    words.write_text("wellknown\n")
    config = LayoutConfig(join_hyphenated=True, word_list=str(words))

    [[[cell, _]]] = extract_tables(split_pdf, config=config)

    assert cell == "A long conversion is a wellknown one"


def test_missing_word_list_is_reported(split_pdf, tmp_path):
    config = LayoutConfig(word_list=str(tmp_path / "missing.txt"))

    with pytest.raises(ConversionError, match="Word list not found"):
        convert(split_pdf, tmp_path / "out.docx", config=config)


def test_commands_join_words_with_the_flag(split_pdf, tmp_path, capsys):
    output = tmp_path / "out.docx"

    assert main([split_pdf, "-o", str(output), "--join-hyphenated"]) == 0
    assert "conversion" in _text(output)
    capsys.readouterr()

    assert main(["table", split_pdf, "--join-hyphenated"]) == 0
    assert "A long conversion is a well-known one" in capsys.readouterr().out


def test_converter_takes_the_pdf2docx_option(split_pdf, tmp_path):
    converter = Converter(split_pdf)

    converter.convert(tmp_path / "out.docx", delete_end_line_hyphen=True)
    [[[cell, _]]] = converter.extract_tables(delete_end_line_hyphen=True)

    assert "well-known" in _text(tmp_path / "out.docx")
    assert "conversion" in _text(tmp_path / "out.docx")
    assert cell == "A long conversion is a well-known one"


def test_pdf2docx_engine_uses_its_own_option(split_pdf, tmp_path):
    pytest.importorskip("pdf2docx")

    convert(split_pdf, tmp_path / "out.docx", engine="pdf2docx", join_hyphenated=True)

    paragraphs = " ".join(p.text for p in Document(tmp_path / "out.docx").paragraphs)
    assert "conversion that goes on" in paragraphs
