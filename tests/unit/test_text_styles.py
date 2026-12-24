"""Finding strike-through, highlighting, and character spacing in extracted
text, and subscripts among a line's spans."""

from __future__ import annotations

import pymupdf
import pytest

from pdf2doc.layout.analyze.rows import build_rows
from pdf2doc.layout.config import DEFAULT_CONFIG
from pdf2doc.layout.extract import extract_page
from tests.factories import span
from tests.pdfs import spaced_text, text_width

X, Y = 72, 100
YELLOW = (1, 1, 0)


def _extract(draw):
    """What extract_page finds on a saved page drawn by draw."""
    document = pymupdf.open()
    draw(document.new_page(width=612, height=792))
    with pymupdf.open("pdf", document.tobytes()) as saved:
        return extract_page(saved[0], DEFAULT_CONFIG)


def _marked(draw, text="Some old words here"):
    """What extract_page finds on a page with text and what draw adds, given
    the x-range of "old"."""

    def write(page):
        start = X + text_width("Some ")
        draw(page, start, start + text_width("old"))
        page.insert_text((X, Y), text, fontsize=11)

    return _extract(write)


# Strike-through and highlighting


def test_line_through_a_word_strikes_only_that_word():
    content = _marked(lambda page, x0, x1: page.draw_line((x0, Y - 3), (x1, Y - 3)))
    assert [(s.text, s.strike) for s in content.spans] == [
        ("Some ", False),
        ("old", True),
        (" words here", False),
    ]
    assert content.rules == []


def test_line_under_text_is_not_a_strike():
    content = _marked(lambda page, x0, x1: page.draw_line((X, Y + 2), (x1, Y + 2)))
    assert not any(s.strike for s in content.spans)


def test_rule_that_runs_past_the_text_is_not_a_strike():
    content = _marked(lambda page, x0, x1: page.draw_line((X, Y - 3), (540, Y - 3)))
    assert not any(s.strike for s in content.spans)
    assert len(content.rules) == 1


def test_box_behind_a_word_highlights_only_that_word():
    content = _marked(
        lambda page, x0, x1: page.draw_rect((x0, Y - 10, x1, Y + 3), color=None, fill=YELLOW)
    )
    assert [(s.text, s.highlight) for s in content.spans] == [
        ("Some ", None),
        ("old", "FFFF00"),
        (" words here", None),
    ]


@pytest.mark.parametrize(
    ("box", "fill"),
    [
        ((X, Y - 10, 540, Y + 3), YELLOW),
        ((X, Y - 40, X + 100, Y + 40), YELLOW),
        ((X, Y - 10, X + 100, Y + 3), (1, 1, 1)),
    ],
    ids=["wide band", "tall box", "white"],
)
def test_other_boxes_behind_text_are_not_highlights(box, fill):
    content = _marked(lambda page, x0, x1: page.draw_rect(box, color=None, fill=fill))
    assert not any(s.highlight for s in content.spans)


def test_transparent_highlight_takes_the_color_it_shows():
    content = _marked(
        lambda page, x0, x1: page.draw_rect(
            (x0, Y - 10, x1, Y + 3), color=None, fill=(0, 0, 1), fill_opacity=0.2
        )
    )
    assert content.spans[1].highlight == "CCCCFF"


def test_annotations_mark_text():
    def draw(page):
        page.insert_text((X, Y), "Some old and long words", fontsize=11)
        page.add_strikeout_annot(page.search_for("old"))
        page.add_highlight_annot(page.search_for("long words"))

    spans = _extract(draw).spans
    assert [s.text for s in spans if s.strike] == ["old"]
    assert [s.text.strip() for s in spans if s.highlight == "FFFF00"] == ["long words"]


def test_highlight_over_two_lines_is_not_a_table():
    def draw(page):
        for y, text in ((Y, "A highlight that starts here"), (Y + 14, "and ends here")):
            box = (X, y - 11, X + text_width(text), y + 3)
            page.draw_rect(box, color=None, fill=YELLOW)
            page.insert_text((X, y), text, fontsize=11)

    content = _extract(draw)
    assert content.tables == []
    assert [s.highlight for s in content.spans] == ["FFFF00", "FFFF00"]


def _table_with_fill(box):
    """A 2x2 table with "mark" in its first cell, on a yellow box."""

    def draw(page):
        page.draw_rect(box, color=None, fill=YELLOW)
        for x in (100, 200, 300):
            page.draw_line((x, 100), (x, 140))
        for y in (100, 120, 140):
            page.draw_line((100, y), (300, y))
        for x in (105, 205):
            for y in (114, 134):
                page.insert_text((x, y), "mark", fontsize=11)

    (table,) = _extract(draw).tables
    return table


def test_highlight_in_a_cell_adds_no_column():
    table = _table_with_fill((105, 104, 105 + text_width("mark"), 117))
    assert len(table.cells) == 4
    assert table.cells[0].spans[0].highlight == "FFFF00"
    assert table.cells[0].shading is None


def test_shaded_cell_is_not_highlighted_text():
    table = _table_with_fill((100, 100, 200, 120))
    assert table.cells[0].shading == "FFFF00"
    assert table.cells[0].spans[0].highlight is None


# Character spacing


@pytest.mark.parametrize("spacing", [-0.5, 1.0, 3.0, 6.0])
def test_character_spacing_is_kept_without_extra_spaces(spacing):
    content = _extract(lambda page: spaced_text(page, X, Y, "SPACED OUT", spacing))
    (found,) = content.spans
    assert found.text == "SPACED OUT"
    assert found.spacing == pytest.approx(spacing, abs=0.01)


def test_mark_inside_a_spaced_word_leaves_no_gap():
    def draw(page):
        end = X + text_width("SPA") + 3 * 3
        page.draw_rect((X, Y - 10, end, Y + 3), color=None, fill=YELLOW)
        spaced_text(page, X, Y, "SPACED OUT", 3)

    marked, rest = _extract(draw).spans
    assert (marked.text, rest.text) == ("SPA", "CED OUT")
    assert marked.x1 == pytest.approx(rest.x0, abs=0.01)


def test_widely_spaced_word_needs_the_operator():
    content = _extract(lambda page: spaced_text(page, X, Y, "WIDE", 6))
    assert [s.text for s in content.spans] == ["WIDE"]


def _positioned(page, letters, step, spacing=0):
    """Write letters each placed on its own, step points after the one before,
    on a page that also sets character spacing."""
    spaced_text(page, X, Y + 50, "Other text", spacing)
    x = X
    for letter in letters:
        page.insert_text((x, Y), letter, fontsize=11)
        x += text_width(letter) + step


def test_letters_set_apart_as_words_are_not_joined():
    content = _extract(lambda page: _positioned(page, "ABCDE", 3.7, spacing=1))
    assert [s.text for s in content.spans if s.baseline < Y + 1] == list("ABCDE")


def test_kerned_text_has_no_character_spacing():
    def draw(page):
        for i, x in enumerate((0, 6.5, 13, 19, 25)):
            page.insert_text((X + x, Y), "AVATA"[i], fontsize=11)
        page.insert_text((X + 40, Y), "plain words", fontsize=11)

    assert {s.spacing for s in _extract(draw).spans} == {0.0}


# Subscripts


def test_small_lowered_text_beside_text_is_a_subscript():
    spans = [span("H", 72, 100, x1=80), span("2", 80, 102.5, size=7, x1=84), span("O", 84, 100)]
    build_rows(spans, DEFAULT_CONFIG)
    assert [s.subscript for s in spans] == [False, True, False]


@pytest.mark.parametrize(
    "small",
    [
        span("2", 80, 100, size=7),
        span("2", 80, 102.5, size=9.5),
        span("2", 120, 102.5, size=7),
        span("2", 80, 97, size=7),
    ],
    ids=["same baseline", "same size", "apart", "raised"],
)
def test_other_small_text_is_not_a_subscript(small):
    build_rows([span("H", 72, 100, x1=80), small], DEFAULT_CONFIG)
    assert not small.subscript


# Links


def test_page_with_a_link_and_rotated_text_is_read():
    def draw(page):
        page.insert_text((X, Y), "Site", fontsize=11)
        page.insert_text((X, 300), "Side label", fontsize=11, rotate=90)
        area = pymupdf.Rect(X, Y - 10, X + 30, Y + 3)
        page.insert_link({"kind": pymupdf.LINK_URI, "from": area, "uri": "https://example.com"})

    content = _extract(draw)
    assert content.spans[0].link == "https://example.com"
    assert content.rotated[0].spans[0].text == "Side label"
