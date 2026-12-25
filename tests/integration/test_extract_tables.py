"""Reading tables without writing a .docx."""

from __future__ import annotations

import io
from pathlib import Path

import pymupdf
import pytest
from docx import Document

import pdf2doc
from pdf2doc import ConversionError
from pdf2doc.layout import pipeline
from tests.pdfs import LEFT, build_pdf, build_pdf_with_missing_page
from tests.samples import SAMPLES

TABLE = [["Metric", "Before", "After"], ["Pages", "12", "12"], ["Tables", "5", "3"]]


def _draw_grid(page: pymupdf.Page, text: str) -> None:
    """A table of one row and two columns: text, and "x"."""
    for x in (LEFT, 200, 300):
        page.draw_line((x, 100), (x, 130))
    for y in (100, 130):
        page.draw_line((LEFT, y), (300, y))
    page.insert_text((LEFT + 6, 118), text)
    page.insert_text((206, 118), "x")


@pytest.fixture
def three_tables(tmp_path) -> str:
    """Three pages, each with a table that names the page's index."""
    return build_pdf(tmp_path, lambda page, index: _draw_grid(page, f"page {index}"), pages=3)


def _first_cells(tables) -> list[str]:
    return [table[0][0] for table in tables]


def test_table_is_a_list_of_rows_of_cell_text(tmp_path):
    assert pdf2doc.extract_tables(SAMPLES["table"](tmp_path)) == [TABLE]


def test_pdf_can_be_bytes_or_a_stream(tmp_path):
    data = Path(SAMPLES["table"](tmp_path)).read_bytes()

    assert pdf2doc.extract_tables(data) == [TABLE]
    assert pdf2doc.extract_tables(io.BytesIO(data)) == [TABLE]


def test_pdf_without_tables_gives_an_empty_list(valid_pdf):
    assert pdf2doc.extract_tables(valid_pdf) == []


@pytest.mark.parametrize("sample", ["table", "borderless"])
def test_tables_hold_the_text_that_convert_writes(sample, tmp_path):
    pdf = SAMPLES[sample](tmp_path)
    pdf2doc.convert(pdf, tmp_path / "out.docx")
    written = [
        [[cell.text for cell in row.cells] for row in table.rows]
        for table in Document(tmp_path / "out.docx").tables
    ]

    assert written
    assert pdf2doc.extract_tables(pdf, borderless=True) == written


def test_tables_without_borders_are_left_out_by_default(tmp_path):
    pdf = SAMPLES["borderless"](tmp_path)

    assert pdf2doc.extract_tables(pdf) == []
    [table] = pdf2doc.extract_tables(pdf, borderless=True)
    assert table[1] == ["A-1", "Steel bolt, zinc plated", "40", "0.35"]


def test_vertical_text_and_inner_table_are_in_their_cell(tmp_path):
    [table] = pdf2doc.extract_tables(SAMPLES["styled_table"](tmp_path))

    assert table[0] == ["", "Name", "Role", "Notes"]
    assert table[2] == ["Group A", "Bob", "Dev", "k1\tv1\nk2\tv2"]


def test_merged_cell_has_its_text_once_and_none_in_the_slots_it_covers(tmp_path):
    def draw(page: pymupdf.Page, _: int) -> None:
        for y in (100, 130, 160):
            page.draw_line((LEFT, y), (300, y))
        for x in (LEFT, 300):
            page.draw_line((x, 100), (x, 160))
        page.draw_line((180, 130), (180, 160))
        page.insert_text((LEFT + 6, 118), "Total")
        page.insert_text((LEFT + 6, 148), "1")
        page.insert_text((186, 148), "2")

    assert pdf2doc.extract_tables(build_pdf(tmp_path, draw)) == [[["Total", None], ["1", "2"]]]


def test_lines_in_a_cell_are_kept_apart(tmp_path):
    def draw(page: pymupdf.Page, _: int) -> None:
        for x in (LEFT, 130, 300):
            page.draw_line((x, 100), (x, 200))
        for y in (100, 200):
            page.draw_line((LEFT, y), (300, y))
        page.insert_text((90, 190), "Group A", fontsize=10, rotate=90)
        page.insert_text((102, 190), "North", fontsize=10, rotate=90)
        page.insert_text((136, 120), "First", fontsize=10)
        page.insert_text((136, 134), "Second", fontsize=10)

    [table] = pdf2doc.extract_tables(build_pdf(tmp_path, draw))

    assert table == [["Group A North", "First\nSecond"]]


def test_pages_are_chosen_by_range_or_index(three_tables):
    assert _first_cells(pdf2doc.extract_tables(three_tables)) == ["page 0", "page 1", "page 2"]
    assert _first_cells(pdf2doc.extract_tables(three_tables, 1, 2)) == ["page 1"]
    assert _first_cells(pdf2doc.extract_tables(three_tables, pages=[2, 0])) == ["page 0", "page 2"]


def test_workers_give_the_same_tables(three_tables):
    assert pdf2doc.extract_tables(three_tables, workers=2) == pdf2doc.extract_tables(three_tables)


def test_page_that_cannot_be_opened_is_skipped_with_a_warning(tmp_path, caplog):
    pdf = build_pdf_with_missing_page(tmp_path, pages=1)

    assert pdf2doc.extract_tables(pdf) == []
    assert "Page 1 (counting from 0)" in caplog.text
    assert "its tables were left out" in caplog.text
    with pytest.raises(ConversionError, match=r"Page 1 \(counting from 0\)"):
        pdf2doc.extract_tables(pdf, strict=True)


def test_page_that_cannot_be_laid_out_costs_only_its_own_tables(three_tables, monkeypatch, caplog):
    layout_page = pipeline.layout_page

    def fail_on_page_1(content, *args):
        if content.tables[0].cells[0].spans[0].text == "page 1":
            raise RuntimeError("bad page")
        return layout_page(content, *args)

    monkeypatch.setattr(pipeline, "layout_page", fail_on_page_1)

    assert _first_cells(pdf2doc.extract_tables(three_tables)) == ["page 0", "page 2"]
    assert "Page 1 (counting from 0)" in caplog.text
    with pytest.raises(ConversionError, match="RuntimeError: bad page"):
        pdf2doc.extract_tables(three_tables, strict=True)


def test_problems_are_reported_as_in_convert(encrypted_pdf, corrupt_pdf, valid_pdf):
    with pytest.raises(ConversionError, match="password-protected"):
        pdf2doc.extract_tables(encrypted_pdf)
    with pytest.raises(ConversionError, match="Could not open"):
        pdf2doc.extract_tables(corrupt_pdf)
    with pytest.raises(ConversionError, match="out of range"):
        pdf2doc.extract_tables(valid_pdf, start=5)
    with pytest.raises(ValueError, match="not both"):
        pdf2doc.extract_tables(valid_pdf, start=0, pages=[0])

    assert pdf2doc.extract_tables(encrypted_pdf, password="secret123") == []
