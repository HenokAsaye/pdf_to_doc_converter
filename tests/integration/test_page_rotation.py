"""Pages with a /Rotate setting convert as a PDF reader displays them."""

from __future__ import annotations

import pymupdf
import pytest

from pdf2doc.layout.config import DEFAULT_CONFIG
from pdf2doc.layout.extract import extract_page

ROTATIONS = (90, 180, 270)
WIDTH, HEIGHT = 400, 300
WORD = pymupdf.Rect(100, 87, 135.4, 103.6)
"""Where the test page shows a linked word."""


def _displayed_page(rotation: int, crop: pymupdf.Rect | None = None) -> pymupdf.Page:
    """A page that is displayed upright, WIDTH x HEIGHT points, because rotation
    undoes the turn its content was written with."""
    document = pymupdf.open()
    sideways = rotation in (90, 270)
    size = (HEIGHT, WIDTH) if sideways else (WIDTH, HEIGHT)
    page = document.new_page(width=size[0], height=size[1])
    page.set_rotation(rotation)
    back = page.derotation_matrix
    page.insert_text(pymupdf.Point(100, 100) * back, "Linked", fontsize=12, rotate=rotation)
    page.insert_text(pymupdf.Point(100, 130) * back, "Second line", fontsize=12, rotate=rotation)
    link = {"kind": pymupdf.LINK_URI, "from": WORD * back, "uri": "https://example.com"}
    page.insert_link(link)
    if crop is not None:
        page.set_cropbox(crop * back)
    # Links are only read back from a saved document.
    return pymupdf.open("pdf", document.tobytes())[0]


@pytest.mark.parametrize("rotation", ROTATIONS)
def test_text_is_upright_and_keeps_its_place(rotation):
    content = extract_page(_displayed_page(rotation), DEFAULT_CONFIG)
    assert (content.width, content.height) == (WIDTH, HEIGHT)
    assert content.rotated == []
    first, second = content.spans
    assert (first.text, second.text) == ("Linked", "Second line")
    assert (first.x0, first.baseline) == pytest.approx((100, 100), abs=0.5)
    assert (second.x0, second.baseline) == pytest.approx((100, 130), abs=0.5)


@pytest.mark.parametrize("rotation", ROTATIONS)
def test_link_stays_on_its_text(rotation):
    first, second = extract_page(_displayed_page(rotation), DEFAULT_CONFIG).spans
    assert first.link == "https://example.com"
    assert second.link is None


@pytest.mark.parametrize("rotation", ROTATIONS)
def test_cropped_page_shows_only_what_the_reader_sees(rotation):
    page = _displayed_page(rotation, crop=pymupdf.Rect(80, 70, 380, 280))
    content = extract_page(page, DEFAULT_CONFIG)
    assert (content.width, content.height) == (300, 210)
    first = content.spans[0]
    assert (first.x0, first.baseline) == pytest.approx((20, 30), abs=0.5)


@pytest.mark.parametrize("rotation", ROTATIONS)
def test_highlight_stays_on_its_text(rotation):
    page = _displayed_page(rotation)
    page.add_highlight_annot(WORD.quad * page.derotation_matrix)
    first, second = extract_page(page, DEFAULT_CONFIG).spans
    assert first.highlight
    assert not second.highlight


def test_hidden_layer_stays_hidden():
    document = pymupdf.open()
    document.new_page()
    page = document.new_page()
    layer = document.add_ocg("Draft", on=False)
    page.insert_text((100, 100), "Shown")
    page.insert_text((100, 130), "Hidden", oc=layer)
    page.set_rotation(90)
    content = extract_page(page, DEFAULT_CONFIG)
    assert [line.spans[0].text for line in content.rotated] == ["Shown"]
