from __future__ import annotations

import pytest

from pdf2doc.layout.analyze.paragraphs import build_paragraphs
from pdf2doc.layout.analyze.rows import build_rows
from pdf2doc.layout.analyze.spacing import assign_spacing, first_line_height
from pdf2doc.layout.config import DEFAULT_CONFIG
from pdf2doc.layout.model import DEFAULT_PITCH, LINE_DESCENT, Column, ColumnsBlock
from tests.factories import span


def _single_lines(*baselines: float):
    spans = [span(f"Line {i}", 72, baseline) for i, baseline in enumerate(baselines)]
    return build_paragraphs(build_rows(spans, DEFAULT_CONFIG), 72, 540, DEFAULT_CONFIG)


def test_space_before_places_each_paragraph_at_its_pdf_position():
    first, second = _single_lines(100, 150)
    pitch = DEFAULT_PITCH * 10

    assign_spacing([first, second], top=first.top)

    assert first.top == pytest.approx(100 - (1 - LINE_DESCENT) * pitch)
    assert first.space_before == 0
    assert second.space_before == pytest.approx(150 - 100 - pitch)


def test_overlapping_blocks_get_no_negative_space():
    first, second = _single_lines(100, 105)

    assign_spacing([first, second], top=first.top)

    assert second.space_before == 0


def test_first_line_height_of_a_paragraph_is_its_line_pitch():
    (paragraph,) = _single_lines(100)

    assert first_line_height(paragraph) == pytest.approx(DEFAULT_PITCH * 10)


def test_assign_spacing_returns_where_the_last_block_ends():
    first, second = _single_lines(100, 150)

    end = assign_spacing([first, second], top=first.top)

    assert end == pytest.approx(second.top + second.height)


def test_first_line_height_of_columns_is_their_lowest_first_line():
    (higher,) = _single_lines(100)
    (lower,) = _single_lines(130)
    lower.line_pitch = 20.0
    assign_spacing([higher], top=higher.top)
    assign_spacing([lower], top=higher.top)
    columns = ColumnsBlock([Column(72, 300, [higher]), Column(300, 540, [lower])], higher.top, 200)

    assert first_line_height(columns) == pytest.approx(lower.top - higher.top + 20.0)
