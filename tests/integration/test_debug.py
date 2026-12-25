"""The debug PDF and the layout file show what the engine found."""

from __future__ import annotations

import io
import json
from pathlib import Path

import pymupdf
import pytest

from pdf2doc import ConversionError, convert
from pdf2doc.layout.extract import page_copies
from pdf2doc.layout.model import PageContent
from tests.pdfs import build_damaged_pdf, build_pdf_with_missing_page
from tests.samples import SAMPLES

LETTER = pymupdf.Rect(0, 0, 612, 792)


def _debug(source, **options) -> pymupdf.Document:
    output = io.BytesIO()
    convert(source, io.BytesIO(), debug_pdf=output, **options)
    return pymupdf.open("pdf", output.getvalue())


def _panel(page: pymupdf.Page) -> list[str]:
    """The descriptions listed right of the page, without their numbers."""
    area = pymupdf.Rect(LETTER.x1, 0, page.rect.x1, LETTER.y1)
    lines = page.get_text(clip=area).splitlines()
    return [line.split(maxsplit=1)[1] for line in lines]


def _boxes(page: pymupdf.Page, layer: str) -> list[pymupdf.Rect]:
    return [d["rect"] for d in page.get_drawings() if d["layer"] == layer]


@pytest.mark.parametrize(
    ("sample", "expected"),
    [
        ("table", ["paragraph, left", "table, 3 x 3"]),
        ("borderless", ["paragraph, left", "table without borders, 5 x 4", "paragraph, justify"]),
        ("chart", ["paragraph, left", "picture", "paragraph, left", "paragraph, left"]),
        ("figure", ["paragraph, left", "paragraph, left", "picture beside the text"]),
        ("styled_table", ["table, 4 x 4", "table, 2 x 2, inside a cell"]),
    ],
)
def test_blocks_are_listed_in_reading_order(sample, expected, tmp_path):
    [page] = _debug(SAMPLES[sample](tmp_path))

    assert _panel(page)[: len(expected)] == expected


def test_columns_are_listed_with_their_blocks(tmp_path):
    [page] = _debug(SAMPLES["columns"](tmp_path))

    assert [text for text in _panel(page) if text.startswith("column")] == [
        "column 1 of 2",
        "column 2 of 2",
    ]


def test_each_kind_is_drawn_on_its_layer_around_what_was_found(tmp_path):
    [page] = _debug(SAMPLES["table"](tmp_path))
    [heading] = page.search_for("Results")

    for layer in ("Text span", "Row", "Paragraph"):
        assert any(
            abs(box.x0 - heading.x0) < 2 and box.intersects(heading) for box in _boxes(page, layer)
        )
    assert any(
        tuple(box) == pytest.approx((72, 120, 540, 195), abs=1) for box in _boxes(page, "Table")
    )
    assert _boxes(page, "Picture") == []


def test_header_footer_and_a_paragraph_over_two_pages_are_shown(tmp_path):
    pages = list(_debug(SAMPLES["report"](tmp_path)))

    assert _boxes(pages[0], "Header or footer") == []
    header, footer = _boxes(pages[1], "Header or footer")
    assert header.contains(pages[1].search_for("Acme Corp")[0].tl)
    assert footer.y1 == pytest.approx(LETTER.y1)
    assert _panel(pages[1]) == ["paragraph, left, continues on the next page"]
    assert _panel(pages[2])[0] == "end of the paragraph on the page before"
    for page in pages[1:]:
        assert all(LETTER.contains(box) for box in _boxes(page, "Row"))


def test_page_keeps_its_text_and_only_chosen_pages_are_written(multi_page_pdf):
    [page] = _debug(multi_page_pdf, pages=[1])

    assert "Page 2 content" in page.get_text()
    assert "Page 1 (counting from 0), text from the PDF" in page.get_text()


def test_failed_page_says_why(tmp_path):
    damaged = _debug(build_damaged_pdf(tmp_path))
    missing = _debug(build_pdf_with_missing_page(tmp_path))

    assert "Page 1 (counting from 0) could not be converted" in damaged[1].get_text()
    assert len(missing) == 4
    assert "Page 3 (counting from 0) could not be converted" in missing[3].get_text()


def test_page_turned_for_ocr_is_drawn_upright():
    document = pymupdf.open()
    document.new_page(width=612, height=792).insert_text((100, 700), "Sideways", rotate=90)
    content = PageContent(792, 612, [], [], [], [], turn=90)

    with page_copies(document, [0], [content]) as copy:
        assert tuple(copy[0].rect) == (0, 0, 792, 612)
        [line] = copy[0].get_text("dict")["blocks"][0]["lines"]
        assert line["dir"] == pytest.approx((1, 0))
        assert line["spans"][0]["origin"] == pytest.approx((92, 100), abs=0.5)


def test_encrypted_pdf_can_be_debugged(encrypted_pdf):
    [page] = _debug(encrypted_pdf, password="secret123")

    assert "secret" in page.get_text()


def test_debug_output_does_not_change_the_docx(tmp_path):
    pdf = SAMPLES["report"](tmp_path)
    plain, debugged = io.BytesIO(), io.BytesIO()

    convert(pdf, plain)
    convert(pdf, debugged, debug_pdf=io.BytesIO(), layout_file=tmp_path / "layout.json")

    assert debugged.getvalue() == plain.getvalue()


def test_layout_file_holds_the_layout_as_json(tmp_path):
    path = tmp_path / "layout.json"

    convert(SAMPLES["table"](tmp_path), layout_file=path)

    layout = json.loads(path.read_text(encoding="utf-8"))
    [section] = layout["sections"]
    heading, table = section["pages"][0]["blocks"]
    assert layout["pages"] == [0]
    assert (heading["type"], table["type"]) == ("Paragraph", "TableBlock")
    assert heading["rows"][0]["segments"][0]["spans"][0]["text"] == "Results"
    assert table["cells"]["1,0"][0]["type"] == "Paragraph"


def test_debug_pdf_cannot_replace_the_pdf_itself(valid_pdf, tmp_path):
    before = Path(valid_pdf).read_bytes()

    with pytest.raises(ConversionError, match="would replace the PDF itself"):
        convert(valid_pdf, tmp_path / "out.docx", debug_pdf=valid_pdf)

    assert Path(valid_pdf).read_bytes() == before


def test_debug_pdf_that_cannot_be_written_is_reported(valid_pdf, tmp_path):
    with pytest.raises(ConversionError, match="but not the debug output"):
        convert(valid_pdf, tmp_path / "out.docx", debug_pdf=tmp_path / "missing" / "debug.pdf")

    assert (tmp_path / "out.docx").exists()


def test_pdf2docx_engine_refuses_debug_output(valid_pdf, tmp_path):
    with pytest.raises(ConversionError, match="'pdf2docx' engine cannot write it"):
        convert(valid_pdf, tmp_path / "a.docx", engine="pdf2docx", debug_pdf=tmp_path / "a.pdf")
