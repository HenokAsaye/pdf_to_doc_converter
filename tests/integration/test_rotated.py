"""Rotated and vertical text is kept and reads in the PDF's direction."""

from __future__ import annotations

import pymupdf
import pytest
from docx import Document
from docx.oxml.ns import qn


def _direction(cell) -> str | None:
    ppr = cell._tc.tcPr
    element = None if ppr is None else ppr.find(qn("w:textDirection"))
    return None if element is None else element.get(qn("w:val"))


def _cells(path):
    return {cell.text: _direction(cell) for table in Document(path).tables for cell in table._cells}


@pytest.fixture
def labelled_pdf(tmp_path) -> str:
    path = tmp_path / "labels.pdf"
    doc = pymupdf.open()
    page = doc.new_page(width=400, height=400)
    page.insert_text((120, 200), "Body text", fontsize=12)
    page.insert_text((40, 300), "Reads up", fontsize=11, rotate=90)
    page.insert_text((360, 100), "Reads down", fontsize=11, rotate=270)
    doc.save(path)
    doc.close()
    return str(path)


def _labels(document) -> dict[str, tuple[str, float, float]]:
    """The text boxes by their text: how it is turned, and where the box is."""
    found = {}
    for drawing in document.element.body.iter(qn("w:drawing")):
        text = "".join(t.text for t in drawing.iter(qn("w:t")))
        (direction,) = (e.get("vert") for e in drawing.iter() if e.tag.endswith("}bodyPr"))
        x, y = (int(e.text) / 12700 for e in drawing.iter(qn("wp:posOffset")))
        found[text] = (direction, x, y)
    return found


def test_labels_beside_the_text_stand_at_their_place_and_move_nothing(labelled_pdf, tmp_path):
    from pdf2doc.api import convert

    output = tmp_path / "labels.docx"
    convert(labelled_pdf, str(output))

    document = Document(str(output))
    labels = _labels(document)
    direction, x, _ = labels["Reads up"]
    assert direction == "vert270" and 28 <= x <= 40
    direction, x, y = labels["Reads down"]
    assert direction == "vert" and 355 <= x <= 365 and 95 <= y <= 101
    assert document.tables == []
    assert [p.text for p in document.paragraphs] == ["Body text"]


def test_label_among_the_text_is_a_table_cell(tmp_path):
    from pdf2doc.api import convert

    pdf = tmp_path / "among.pdf"
    doc = pymupdf.open()
    page = doc.new_page(width=400, height=400)
    page.insert_text((60, 60), "Text across the whole width of the page", fontsize=12)
    page.insert_text((150, 200), "Reads up", fontsize=11, rotate=90)
    page.insert_text((60, 300), "More text below it", fontsize=12)
    doc.save(pdf)
    doc.close()
    output = tmp_path / "among.docx"

    convert(str(pdf), str(output))

    assert _cells(str(output))["Reads up"] == "btLr"
    assert _labels(Document(str(output))) == {}


def test_page_with_only_vertical_text_stays_one_page(tmp_path):
    from pdf2doc.api import convert

    pdf = tmp_path / "sideways.pdf"
    doc = pymupdf.open()
    doc.new_page(width=400, height=400).insert_text((60, 60), "First page", fontsize=12)
    page = doc.new_page(width=400, height=400)
    for x in range(80, 200, 15):
        page.insert_text((x, 350), f"A long line of sideways text at {x}", rotate=90)
    doc.new_page(width=400, height=400).insert_text((60, 60), "Last page", fontsize=12)
    doc.save(pdf)
    doc.close()
    output = tmp_path / "sideways.docx"

    convert(str(pdf), str(output))

    document = Document(str(output))
    assert len(_labels(document)) == 8
    breaks = [p.paragraph_format.page_break_before for p in document.paragraphs]
    assert breaks == [None, True, True]


def test_horizontal_text_is_untouched_alongside_vertical_text(labelled_pdf, tmp_path):
    from pdf2doc.api import convert

    output = tmp_path / "labels.docx"
    convert(labelled_pdf, str(output))

    paragraphs = [p.text for p in Document(str(output)).paragraphs if p.text]
    assert "Body text" in paragraphs


def test_vertical_header_inside_a_table_cell_stays_in_the_cell(tmp_path):
    from pdf2doc.api import convert

    pdf = tmp_path / "table.pdf"
    doc = pymupdf.open()
    page = doc.new_page(width=400, height=400)
    xs, ys = (80, 140, 300), (100, 160, 220)
    for x in xs:
        page.draw_line((x, ys[0]), (x, ys[-1]), width=0.8)
    for y in ys:
        page.draw_line((xs[0], y), (xs[-1], y), width=0.8)
    page.insert_text((118, 155), "Year", fontsize=10, rotate=90)  # vertical header cell
    page.insert_text((150, 125), "Revenue", fontsize=10)  # normal cell
    doc.save(pdf)
    doc.close()
    output = tmp_path / "table.docx"

    convert(str(pdf), str(output))

    document = Document(str(output))
    assert len(document.tables) == 1  # the header did not become a separate table
    cells = {cell.text: _direction(cell) for cell in document.tables[0]._cells}
    assert cells["Year"] == "btLr"
    assert cells["Revenue"] is None


def test_upside_down_text_is_kept_without_a_cell_direction(tmp_path):
    from pdf2doc.api import convert

    pdf = tmp_path / "flipped.pdf"
    doc = pymupdf.open()
    page = doc.new_page(width=400, height=400)
    page.insert_text((200, 200), "Flipped", fontsize=12, rotate=180)
    doc.save(pdf)
    doc.close()
    output = tmp_path / "flipped.docx"

    convert(str(pdf), str(output))

    text = "\n".join(p.text for p in Document(str(output)).paragraphs)
    assert "Flipped" in text
