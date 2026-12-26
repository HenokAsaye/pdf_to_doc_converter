"""Grouping a page's vector drawings into graphics."""

from __future__ import annotations

import pymupdf
import pytest

from pdf2doc.layout.config import DEFAULT_CONFIG
from pdf2doc.layout.extract.graphics import (
    Artwork,
    find_graphics,
    is_chart_grid,
    read_artwork,
)
from pdf2doc.layout.model import Picture, TableBox, TableCell
from tests.factories import span

PAGE = (0.0, 0.0, 612.0, 792.0)
SHAPE = (100.0, 100.0, 200.0, 200.0)
BLACK = (0, 0, 0)


def _read(draw, contents=()) -> Artwork:
    page = pymupdf.open().new_page(width=612, height=792)
    draw(page)
    paths = page.get_drawings(extended=True)
    return read_artwork(paths, PAGE, list(contents), DEFAULT_CONFIG)


def _find(artwork, texts=(), pictures=(), tables=()):
    return find_graphics(artwork, list(texts), list(pictures), list(tables), PAGE, DEFAULT_CONFIG)


def _table(filled: int) -> TableBox:
    """A 2x2 table of 50-point cells at (100, 100), with text in the first
    filled cells."""
    edges = [100.0, 150.0, 200.0]
    cells = [
        TableCell(r, c, 1, 1, edges[c], edges[r], edges[c + 1], edges[r + 1])
        for r in range(2)
        for c in range(2)
    ]
    for cell in cells[:filled]:
        cell.spans.append(span("x", cell.x0 + 5, cell.y0 + 20))
    return TableBox(100, 100, 200, 200, edges, edges, cells)


# Reading the drawings


def test_drawings_are_sorted_by_kind():
    text = (110.0, 310.0, 160.0, 322.0)

    def draw(page):
        page.draw_circle((50, 50), 20, fill=BLACK, color=None)
        page.draw_rect((100, 100, 140, 180), fill=BLACK, color=None)
        page.draw_line((100, 200), (300, 200), width=2)
        page.draw_rect((100, 300, 300, 330))

    artwork = _read(draw, [text])

    assert artwork.shapes == [pytest.approx((30, 30, 70, 70), abs=0.1)]
    assert artwork.blocks == [pytest.approx((100, 100, 140, 180))]
    assert artwork.lines == [pytest.approx((99, 199, 301, 201))]
    assert artwork.text_boxes == [pytest.approx((99.5, 299.5, 300.5, 330.5))]


def test_rounded_box_and_highlighted_words_are_text_boxes():
    line = (100.0, 100.0, 400.0, 114.0)

    def draw(page):
        page.draw_rect((90, 90, 410, 130), radius=0.2)
        page.draw_rect((120, 101, 160, 113), fill=(1, 1, 0), color=None)

    artwork = _read(draw, [line])

    assert len(artwork.text_boxes) == 2
    assert not artwork.shapes and not artwork.blocks


@pytest.mark.parametrize(
    "style",
    [
        {"color": None, "fill": (1, 1, 1)},
        {"color": None, "fill": BLACK, "fill_opacity": 0},
    ],
    ids=["white", "transparent"],
)
def test_invisible_drawing_is_ignored(style):
    assert _read(lambda page: page.draw_circle((100, 100), 40, **style)) == Artwork()


def test_page_background_is_ignored():
    assert _read(lambda page: page.draw_rect(page.rect, fill=(0.9, 0.9, 1))) == Artwork()


def test_drawing_is_cut_to_its_clip():
    document = pymupdf.open()
    page = document.new_page(width=612, height=792)
    page.draw_circle((0, 0), 1)
    content = b"q 100 592 100 100 re W n 50 500 m 300 780 l S Q 400 100 m 450 150 l S"
    document.update_stream(page.get_contents()[0], content)

    artwork = read_artwork(page.get_drawings(extended=True), PAGE, [], DEFAULT_CONFIG)

    assert artwork.shapes == [
        pytest.approx((100, 100, 200, 200)),
        pytest.approx((399.5, 641.5, 450.5, 692.5)),
    ]


# Grouping them into graphics


def test_shapes_close_together_are_one_graphic():
    near, far = (210.0, 100.0, 250.0, 200.0), (300.0, 100.0, 350.0, 200.0)
    assert _find(Artwork(shapes=[SHAPE, far, near])) == [far, (100, 100, 250, 200)]


def test_lines_join_only_a_graphic_they_touch():
    axis, tick = (80.0, 200.0, 300.0, 200.0), (300.0, 200.0, 300.0, 206.0)
    rule = (72.0, 90.0, 540.0, 90.0)
    assert _find(Artwork(blocks=[SHAPE], lines=[tick, axis, rule])) == [(80, 100, 300, 206)]


def test_lines_and_text_boxes_alone_are_no_graphic():
    assert _find(Artwork(lines=[(72.0, 90.0, 540.0, 90.0)], text_boxes=[SHAPE])) == []


def test_arrow_joins_the_boxes_it_connects():
    left, right = (100.0, 100.0, 180.0, 140.0), (230.0, 100.0, 310.0, 140.0)
    arrow, line = (222.0, 116.0, 230.0, 124.0), (180.0, 120.0, 222.0, 120.0)
    artwork = Artwork(shapes=[arrow], lines=[line], text_boxes=[left, right])
    assert _find(artwork) == [(100, 100, 310, 140)]


def test_panel_behind_a_graphic_is_not_part_of_it():
    assert _find(Artwork(shapes=[SHAPE], text_boxes=[(50.0, 50.0, 500.0, 700.0)])) == [SHAPE]


def test_tiny_graphic_is_ignored():
    bullets = [(72.0, y, 76.0, y + 4) for y in (100.0, 114.0, 128.0)]
    assert _find(Artwork(shapes=bullets)) == []


def test_shapes_behind_running_text_are_ignored():
    lines = [(90.0, y, 400.0, y + 13) for y in range(105, 190, 14)]
    assert _find(Artwork(shapes=[SHAPE]), texts=lines) == []


def test_graphic_covers_its_labels_but_not_text_nearby():
    tick = (84.0, 95.0, 97.0, 107.0)
    title = (130.0, 203.0, 170.0, 215.0)
    caption = (100.0, 222.0, 190.0, 234.0)
    paragraph = (203.0, 120.0, 400.0, 132.0)
    found = _find(Artwork(shapes=[SHAPE]), texts=[tick, title, caption, paragraph])
    assert found == [(84, 95, 200, 215)]


def test_form_full_of_boxes_and_text_is_no_graphic():
    boxes = [(x, y, x + 8, y + 8) for y in range(100, 700, 15) for x in range(80, 500, 60)]
    labels = [(x + 12, y, x + 30, y + 8) for x, y, *_ in boxes]
    form = Artwork(blocks=boxes, lines=[(80, y, 500, y + 1) for y in range(110, 700, 15)])

    assert len(labels) > DEFAULT_CONFIG.graphic_max_texts
    assert _find(form, texts=labels) == []
    assert len(_find(form, texts=labels[:20])) == 1


def test_graphic_takes_in_the_picture_it_is_drawn_on():
    photo = Picture(50.0, 50.0, 300.0, 300.0, b"")
    assert _find(Artwork(shapes=[SHAPE]), pictures=[photo]) == [(50, 50, 300, 300)]


def test_shapes_inside_a_table_are_ignored():
    assert _find(Artwork(shapes=[(110.0, 110.0, 130.0, 130.0)]), tables=[_table(4)]) == []


# Telling a chart's gridlines from a table


def test_shape_across_the_lines_marks_a_chart():
    line = Artwork(shapes=[(100.0, 120.0, 200.0, 180.0)])
    bar = Artwork(blocks=[(110.0, 120.0, 130.0, 200.0)])
    assert is_chart_grid(_table(0), line, DEFAULT_CONFIG)
    assert is_chart_grid(_table(0), bar, DEFAULT_CONFIG)


def test_shading_and_marks_in_cells_leave_a_table():
    shaded_row = Artwork(blocks=[(100.0, 100.0, 200.0, 150.0)])
    check_mark = Artwork(shapes=[(110.0, 110.0, 130.0, 130.0)])
    assert not is_chart_grid(_table(0), shaded_row, DEFAULT_CONFIG)
    assert not is_chart_grid(_table(0), check_mark, DEFAULT_CONFIG)


def test_table_full_of_text_is_never_a_chart():
    line = Artwork(shapes=[(100.0, 120.0, 200.0, 180.0)])
    assert not is_chart_grid(_table(3), line, DEFAULT_CONFIG)
