"""Vector graphics are kept as images at their PDF size and position."""

from __future__ import annotations

from io import BytesIO

import pymupdf
import pytest
from docx import Document

from pdf2doc.api import convert
from pdf2doc.layout.config import DEFAULT_CONFIG
from pdf2doc.layout.extract import extract_page
from tests.pdfs import LEFT, LOREM, RIGHT, build_pdf, wrap
from tests.samples import CHART, chart


def _extract(path: str):
    with pymupdf.open(path) as document:
        return extract_page(document[0], DEFAULT_CONFIG)


def _text(content) -> str:
    return " ".join(span.text for span in content.spans)


def _draw_gridded_line_chart(page: pymupdf.Page) -> None:
    for x in range(100, 301, 50):
        page.draw_line((x, 100), (x, 200), color=(0.7,) * 3)
    for y in range(100, 201, 25):
        page.draw_line((100, y), (300, y), color=(0.7,) * 3)
    page.draw_polyline([(100, 190), (170, 120), (240, 160), (300, 105)], color=(0, 0, 1))
    page.insert_text((180, 140), "peak", fontsize=8)


def test_chart_keeps_its_size_and_place(tmp_path):
    output = tmp_path / "chart.docx"
    convert(chart(tmp_path), str(output))
    document = Document(str(output))

    (picture,) = _extract(str(tmp_path / "chart.pdf")).pictures
    (shape,) = document.inline_shapes
    assert shape.width.pt == pytest.approx(picture.x1 - picture.x0, abs=0.1)
    assert shape.height.pt == pytest.approx(picture.y1 - picture.y0, abs=0.1)
    # The plot area, plus the labels along its left and bottom sides.
    assert (picture.x1, picture.y0) == pytest.approx((CHART.x1, CHART.y0), abs=1)
    assert CHART.x0 - 12 < picture.x0 < CHART.x0 - 5
    assert CHART.y1 + 10 < picture.y1 < CHART.y1 + 20

    (paragraph,) = (p for p in document.paragraphs if p._p.xpath(".//w:drawing"))
    left = document.sections[0].left_margin.pt + paragraph.paragraph_format.left_indent.pt
    assert left == pytest.approx(picture.x0, abs=0.1)


def test_labels_are_in_the_image_and_other_text_stays_text(tmp_path):
    content = _extract(chart(tmp_path))
    assert "Q1" not in _text(content)
    assert "Figure 1: Revenue per quarter, in millions" in _text(content)
    assert content.rules == []


def test_image_shows_the_drawing(tmp_path):
    (picture,) = _extract(chart(tmp_path)).pictures
    image = pymupdf.Pixmap(BytesIO(picture.data))
    scale = image.width / (picture.x1 - picture.x0)
    # The middle of the first bar, which spans 150-190 across and 240-300 down.
    x, y = int((170 - picture.x0) * scale), int((270 - picture.y0) * scale)
    assert image.pixel(x, y) == pytest.approx((51, 102, 204), abs=2)


def test_chart_with_gridlines_is_not_a_table(tmp_path):
    content = _extract(build_pdf(tmp_path, lambda page, _: _draw_gridded_line_chart(page)))
    assert content.tables == []
    assert content.spans == []
    (picture,) = content.pictures
    box = (picture.x0, picture.y0, picture.x1, picture.y1)
    assert box == pytest.approx((100, 100, 300, 200), abs=1)


def test_text_in_a_box_stays_text(tmp_path):
    def draw(page, _):
        page.draw_rect(page.rect, color=None, fill=(0.95, 0.95, 1))
        page.draw_rect((LEFT - 10, 70, RIGHT + 10, 130), radius=0.1, fill=(0.9, 0.9, 0.9))
        for i, line in enumerate(wrap(LOREM, RIGHT - LEFT)):
            page.insert_text((LEFT, 90 + i * 14), line, fontsize=11)

    content = _extract(build_pdf(tmp_path, draw))
    assert content.pictures == []
    assert _text(content) == LOREM


def test_chart_on_a_rotated_page_is_kept_as_displayed(tmp_path):
    def draw(page, _):
        _draw_gridded_line_chart(page)
        page.set_rotation(90)

    content = _extract(build_pdf(tmp_path, draw))
    assert content.tables == []
    (picture,) = content.pictures
    # A quarter turn clockwise puts the chart's bottom edge on the left.
    box = (picture.x0, picture.y0, picture.x1, picture.y1)
    assert box == pytest.approx((592, 100, 692, 300), abs=1)
