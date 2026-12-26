from __future__ import annotations

from dataclasses import replace

import pytest

from pdf2doc.layout.analyze.floats import float_pictures, picture_lines
from pdf2doc.layout.analyze.rows import build_rows
from pdf2doc.layout.config import DEFAULT_CONFIG
from pdf2doc.layout.model import Picture
from tests.factories import span

PICTURE = Picture(72, 100, 240, 260, data=b"")


def _rows(*spans):
    return build_rows(list(spans), DEFAULT_CONFIG)


def test_picture_with_text_on_its_right_floats_from_the_first_line_beside_it():
    rows = _rows(
        span("Above the picture", 72, 90),
        *(span("beside the picture", 252, y) for y in (120, 134, 148)),
    )

    inline = float_pictures([PICTURE], rows, DEFAULT_CONFIG)

    assert inline == []
    assert [len(row.floats) for row in rows] == [0, 1, 0, 0]
    (floating,) = rows[1].floats
    assert floating.picture is PICTURE
    assert (floating.gap_left, floating.gap_right) == (0.0, 12.0)


def test_picture_with_text_on_its_left_keeps_the_gap_on_that_side():
    picture = replace(PICTURE, x0=400, x1=540)
    rows = _rows(*(span("left of it", 72, y, x1=390) for y in (120, 134)))

    float_pictures([picture], rows, DEFAULT_CONFIG)

    (floating,) = rows[0].floats
    assert (floating.gap_left, floating.gap_right) == (10.0, 0.0)


def test_picture_with_text_across_it_stays_in_line():
    rows = _rows(span("beside", 252, 120), span("a caption printed over it", 100, 200, x1=230))

    inline = float_pictures([PICTURE], rows, DEFAULT_CONFIG)

    assert inline == [PICTURE]
    assert all(not row.floats for row in rows)


def test_picture_with_text_only_above_and_below_stays_in_line():
    rows = _rows(span("above", 72, 90), span("below", 72, 280))

    assert float_pictures([PICTURE], rows, DEFAULT_CONFIG) == [PICTURE]


def test_line_counts_as_beside_only_when_its_middle_is_level_with_the_picture():
    # The line's box reaches into the picture's top, but its middle is above it.
    rows = _rows(span("just above", 252, 102))

    assert float_pictures([PICTURE], rows, DEFAULT_CONFIG) == [PICTURE]


@pytest.mark.parametrize(("beside", "floats"), [(2, False), (3, True)])
def test_float_min_rows_sets_how_much_text_beside_a_picture_floats_it(beside, floats):
    config = replace(DEFAULT_CONFIG, float_min_rows=3)
    rows = _rows(*(span("beside", 252, 120 + 14 * i) for i in range(beside)))

    inline = float_pictures([PICTURE], rows, config)

    assert (inline == []) is floats


def test_level_pictures_share_a_line_from_left_to_right():
    right = replace(PICTURE, x0=300, x1=500, y0=120)
    below = replace(PICTURE, y0=300, y1=400)

    first, second = picture_lines([below, right, PICTURE], 60, DEFAULT_CONFIG)

    assert (first.picture, first.beside, first.left_indent) == (PICTURE, [right], 12)
    assert (first.top, first.height) == (100, 160)
    assert (second.picture, second.beside) == (below, [])


def test_pictures_that_are_barely_level_or_overlap_stay_apart():
    lower = replace(PICTURE, x0=300, x1=500, y0=230, y1=400)
    across = replace(PICTURE, x0=200, x1=400)

    assert len(picture_lines([PICTURE, lower], 72, DEFAULT_CONFIG)) == 2
    assert len(picture_lines([PICTURE, across], 72, DEFAULT_CONFIG)) == 2
