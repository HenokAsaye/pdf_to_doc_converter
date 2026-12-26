"""Tables keep their look: lines along each cell's sides, shading, tables
inside cells, and vertical text."""

from __future__ import annotations

from docx import Document
from docx.oxml.ns import qn
from docx.shared import Pt

from pdf2doc.api import convert
from tests.pdfs import build_pdf
from tests.samples import STYLED_XS, styled_table


def _convert(tmp_path, draw) -> Document:
    output = tmp_path / "out.docx"
    convert(build_pdf(tmp_path, lambda page, _: draw(page)), str(output))
    return Document(str(output))


def _styled(tmp_path) -> Document:
    output = tmp_path / "styled.docx"
    convert(styled_table(tmp_path), str(output))
    return Document(str(output))


def _tc(table, row, col):
    """The cell element of row that covers grid column col, even inside a
    vertically merged cell."""
    start = 0
    for tc in table.rows[row]._tr.tc_lst:
        if start <= col < start + tc.grid_span:
            return tc
        start += tc.grid_span
    raise IndexError(col)


def _lines(tc) -> dict[str, tuple[float, str]]:
    borders = tc.tcPr.find(qn("w:tcBorders"))
    sides = [] if borders is None else list(borders)
    return {
        side.tag.rsplit("}", 1)[1]: (int(side.get(qn("w:sz"))) / 8, side.get(qn("w:color")))
        for side in sides
    }


def _shading(tc) -> str | None:
    shading = tc.tcPr.find(qn("w:shd"))
    return None if shading is None else shading.get(qn("w:fill"))


def test_table_keeps_shading_lines_inner_table_and_vertical_header(tmp_path):
    document = _styled(tmp_path)

    (table,) = document.tables
    assert [[cell.text for cell in row.cells][1:] for row in table.rows] == [
        ["Name", "Role", "Notes"],
        ["Ann", "Lead", "Plans"],
        ["Bob", "Dev", "\n"],
        ["Cy", "QA", "Tests"],
    ]
    assert [_shading(_tc(table, 0, c)) for c in range(4)] == ["D9D9D9"] * 4
    assert _shading(_tc(table, 3, 3)) == "FFFF99"
    assert _shading(_tc(table, 1, 1)) is None

    assert _lines(_tc(table, 0, 1)) == {
        "top": (2.0, "000099"),
        "left": (0.5, "auto"),
        "bottom": (0.5, "auto"),
        "right": (0.5, "auto"),
    }
    assert _lines(_tc(table, 3, 2))["bottom"] == (2.0, "000099")
    assert all("left" not in _lines(_tc(table, r, 0)) for r in range(4))
    assert all("right" not in _lines(_tc(table, r, 3)) for r in range(4))

    vertical = _tc(table, 2, 0).tcPr.find(qn("w:textDirection"))
    assert vertical is not None and vertical.get(qn("w:val")) == "btLr"
    assert table.cell(2, 0).text == "Group A"

    (inner,) = table.cell(2, 3).tables
    assert [[cell.text for cell in row.cells] for row in inner.rows] == [["k1", "v1"], ["k2", "v2"]]
    assert all(p.text.strip() == "" for p in table.cell(2, 3).paragraphs)
    assert [child.tag for child in _tc(table, 2, 3)][-2:] == [qn("w:tbl"), qn("w:p")]
    assert table.cell(2, 3).paragraphs[-1].paragraph_format.line_spacing == Pt(1)


def test_cell_properties_are_in_the_order_word_requires(tmp_path):
    document = _styled(tmp_path)

    order = ["w:tcW", "w:gridSpan", "w:vMerge", "w:tcBorders", "w:shd", "w:textDirection"]
    for tc in document.tables[0]._tbl.iter(qn("w:tc")):
        tags = [child.tag for child in tc.tcPr]
        assert tags == sorted(tags, key=lambda tag: [qn(t) for t in order].index(tag))


def test_merged_cell_has_its_top_line_on_its_first_row_and_bottom_on_its_last(tmp_path):
    def draw(page):
        xs, ys = (72, 172, 272), (100, 124, 148, 172)
        for y in ys:
            page.draw_line((xs[1] if y == ys[2] else xs[0], y), (xs[-1], y), width=0.5)
        for x in xs[1:]:
            page.draw_line((x, ys[0]), (x, ys[-1]), width=0.5)
        page.draw_line((xs[0], ys[0]), (xs[0], ys[-1]), width=1.5, color=(0.8, 0, 0))
        for r in range(3):
            page.insert_text((xs[1] + 5, ys[r] + 16), f"r{r}", fontsize=10)
        page.insert_text((xs[0] + 5, ys[2] + 4), "Both", fontsize=10)  # across the hidden line

    (table,) = _convert(tmp_path, draw).tables

    first, second = _tc(table, 1, 0), _tc(table, 2, 0)
    assert first is not second and table.cell(1, 0).text == "Both"
    assert set(_lines(first)) == {"top", "left", "right"}
    assert set(_lines(second)) == {"left", "bottom", "right"}
    assert _lines(first)["left"] == _lines(second)["left"] == (1.5, "CC0000")


def test_text_above_and_below_a_table_in_a_cell_keeps_its_order(tmp_path):
    def draw(page):
        xs, ys = (72, 300, 420), (100, 220)
        for x in xs:
            page.draw_line((x, ys[0]), (x, ys[-1]), width=0.5)
        for y in ys:
            page.draw_line((xs[0], y), (xs[-1], y), width=0.5)
        page.insert_text((xs[0] + 6, 118), "Above", fontsize=10)
        inner_xs, inner_ys = (90, 180, 270), (130, 150, 170)
        for x in inner_xs:
            page.draw_line((x, inner_ys[0]), (x, inner_ys[-1]), width=0.5)
        for y in inner_ys:
            page.draw_line((inner_xs[0], y), (inner_xs[-1], y), width=0.5)
        for i, text in enumerate(("a", "b", "c", "d")):
            page.insert_text((inner_xs[i % 2] + 4, inner_ys[i // 2] + 14), text, fontsize=9)
        page.insert_text((xs[0] + 6, 200), "Below", fontsize=10)
        page.insert_text((320, 118), "Beside", fontsize=10)

    document = _convert(tmp_path, draw)

    outer = next(t for t in document.tables if t.cell(0, 0).tables)
    cell = outer.cell(0, 0)
    content = [getattr(item, "text", "TABLE") for item in cell.iter_inner_content()]
    assert [item for item in content if item] == ["Above", "TABLE", "Below"]


def test_bordered_table_sets_the_width_of_each_column(tmp_path):
    (table,) = _styled(tmp_path).tables

    widths = [round(column.width.pt) for column in table.columns]
    assert widths == [round(b - a) for a, b in zip(STYLED_XS, STYLED_XS[1:], strict=False)]
    assert table.columns[0].width == Pt(STYLED_XS[1] - STYLED_XS[0])


def test_table_starts_and_ends_where_it_does_in_the_pdf(tmp_path):
    """Word measures a table's indent to its text, not to its side, and makes a row
    taller than its least height by the line above it."""
    xs, ys, width = (100, 200, 300), (100, 130, 160), 2

    def draw(page):
        page.insert_text((72, 80), "Text at the left margin", fontsize=11)
        for x in xs:
            page.draw_line((x, ys[0]), (x, ys[-1]), width=width)
        for y in ys:
            page.draw_line((xs[0], y), (xs[-1], y), width=width)
        for index in range(4):
            place = (xs[index % 2] + 8, ys[index // 2] + 20)
            page.insert_text(place, f"Cell {index}", fontsize=11)

    document = _convert(tmp_path, draw)
    (table,) = document.tables

    indent = table._tbl.tblPr.find(qn("w:tblInd"))
    padding = 5.4
    assert abs(int(indent.get(qn("w:w"))) / 20 - (xs[0] - 72 + padding)) <= 1
    assert [round(row.height.pt) for row in table.rows] == [30 - width, 30 - width]

    # A fifth of a line's height, 1.2 times the font size, is below its baseline. The
    # table's top line reaches half its width above and below the edge.
    line = 1.2 * 11
    above = document.paragraphs[1].paragraph_format.line_spacing.pt
    assert abs(above - (ys[0] - width / 2 - (80 + 0.2 * line))) <= 0.1
    in_cell = table.cell(0, 0).paragraphs[0].paragraph_format.space_before.pt
    assert abs(in_cell - (ys[0] + 20 - 0.8 * line - (ys[0] + width / 2))) <= 0.1
