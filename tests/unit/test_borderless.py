from __future__ import annotations

import pytest

from pdf2doc.layout.analyze import layout_page
from pdf2doc.layout.analyze.borderless import find_borderless_tables
from pdf2doc.layout.analyze.rows import build_rows
from pdf2doc.layout.config import DEFAULT_CONFIG
from pdf2doc.layout.model import LINE_DESCENT, ColumnsBlock, PageContent, TableBlock
from tests.factories import span

HEADER = ("Region", "Q1", "Q2")
DATA = (("North", "1,204", "880"), ("South", "980", "1,045"), ("East", "2,310", "702"))


def _right(text, x1, baseline, **kwargs):
    width = 5.0 * len(text)
    return span(text, x1 - width, baseline, x1=x1, **kwargs)


def _table_rows(lines, first=100.0, pitch=15.0):
    spans = []
    for i, (name, q1, q2) in enumerate(lines):
        y = first + i * pitch
        spans += [span(name, 72, y), _right(q1, 300, y), _right(q2, 380, y)]
    return spans


def _find(*spans):
    return find_borderless_tables(build_rows(list(spans), DEFAULT_CONFIG), DEFAULT_CONFIG)


def _cell_texts(block):
    box = block.table
    rows, cols = len(box.row_edges) - 1, len(box.col_edges) - 1
    return [
        [
            " ".join(row.text for p in block.cells.get((r, c), []) for row in p.rows)
            for c in range(cols)
        ]
        for r in range(rows)
    ]


def test_lines_aligned_in_three_columns_become_a_table_without_borders():
    found = _find(span("Title above", 72, 80), *_table_rows([HEADER, *DATA]))

    (table,) = found.tables
    assert not table.bordered
    assert _cell_texts(table) == [list(HEADER), *map(list, DATA)]
    assert [row.text for row in found.rows] == ["Title above"]


def test_each_row_is_as_tall_as_the_line_spacing():
    (table,) = _find(*_table_rows([HEADER, *DATA], first=100, pitch=15)).tables

    edges = table.table.row_edges
    pitches = [table.cells[(r, 0)][0].line_pitch for r in range(4)]
    assert pitches == pytest.approx([12.0, 15.0, 15.0, 15.0])
    baselines = [
        edge + (1 - LINE_DESCENT) * pitch for edge, pitch in zip(edges, pitches, strict=False)
    ]
    assert baselines == pytest.approx([100, 115, 130, 145])
    assert edges[-1] - edges[-2] == pytest.approx(15.0)
    assert [table.cells[(r, 0)][0].space_before for r in range(4)] == [0.0] * 4


def test_columns_are_aligned_as_a_whole():
    (table,) = _find(*_table_rows([HEADER, *DATA])).tables

    names = [table.cells[(r, 0)][0] for r in range(4)]
    numbers = [table.cells[(r, 1)][0] for r in range(4)]
    assert {(p.alignment, p.left_indent) for p in names} == {("left", 0.0)}
    assert {p.alignment for p in numbers} == {"right"}


def test_column_ends_just_right_of_its_widest_text():
    (table,) = _find(*_table_rows([HEADER, *DATA])).tables

    slack = DEFAULT_CONFIG.table_cell_slack
    assert table.table.col_edges[1:] == pytest.approx([102 + slack, 300 + slack, 380 + slack])


def test_line_with_text_in_one_column_inside_the_table_is_a_row_of_its_own():
    spans = _table_rows([HEADER, DATA[0]]) + [span("continued", 72, 130)]
    spans += _table_rows(DATA[1:], first=145)

    (table,) = _find(*spans).tables

    assert _cell_texts(table)[2] == ["continued", "", ""]


def test_two_columns_of_aligned_text_stay_tab_aligned_lines():
    spans = []
    for i in range(4):
        spans += [
            span(f"Job title {i}", 72, 100 + i * 14),
            _right("2020 - 2024", 540, 100 + i * 14),
        ]

    found = _find(*spans)

    assert found.tables == []
    assert len(found.rows) == 4


@pytest.mark.parametrize("marker", ["•", "1."])
def test_list_items_do_not_become_table_rows(marker):
    spans = []
    for i in range(4):
        y = 100 + i * 14
        spans += [
            span(marker, 72, y, x1=80),
            span(f"Item {i}", 100, y),
            span("London", 250, y),
            _right("2021", 540, y),
        ]

    assert _find(*spans).tables == []


def test_two_lines_in_columns_are_not_a_table():
    assert _find(*_table_rows([HEADER, DATA[0]])).tables == []


def test_lines_far_apart_start_a_new_table():
    spans = _table_rows([HEADER, *DATA]) + _table_rows([HEADER, *DATA], first=300)

    assert len(_find(*spans).tables) == 2


def test_columns_all_wide_enough_for_running_text_are_left_to_column_detection():
    spans = []
    for i in range(5):
        y = 100 + i * 12
        spans += [span(f"text {i}", x, y, x1=x + 140) for x in (72, 236, 400)]

    assert _find(*spans).tables == []


def test_box_edges_read_as_letters_are_too_narrow_to_be_columns():
    spans = []
    for i in range(4):
        y = 100 + i * 14
        spans += [
            span("i", 72, y, x1=75),
            span(f"Contents entry {i}", 100, y),
            span("i", 400, y, x1=403),
        ]

    assert _find(*spans).tables == []


def test_column_without_letters_or_digits_is_not_a_column():
    spans = []
    for i in range(4):
        y = 100 + i * 14
        spans += [span(f"Entry {i}", 72, y), span("- - - -", 250, y), _right(str(i + 3), 540, y)]

    assert _find(*spans).tables == []


def _table_beside(lines):
    """The table at the left, with lines of running text to its right."""
    spans = []
    for i, (name, q1, q2) in enumerate([HEADER, *DATA]):
        y = 100 + i * 14
        spans += [span(name, 72, y), _right(q1, 160, y), _right(q2, 240, y)]
    return spans + [span(f"running text {i}", 315, y, x1=540) for i, y in enumerate(lines)]


def test_text_beside_a_table_whose_lines_stand_alone_is_not_a_column_of_it():
    found = _find(*_table_beside([107, 121]))

    assert all(len(block.table.col_edges) - 1 == 3 for block in found.tables)
    assert [row.text for row in found.rows if row.x0 >= 315] == [
        "running text 0",
        "running text 1",
    ]


def test_table_beside_a_column_of_running_text_is_a_table_inside_its_column():
    content = PageContent(612, 792, _table_beside([100 + i * 12 for i in range(8)]), [], [], [])

    (block,) = layout_page(content, 72, 540, DEFAULT_CONFIG).blocks

    assert isinstance(block, ColumnsBlock)
    left, right = block.columns
    (table,) = [b for b in left.blocks if isinstance(b, TableBlock)]
    assert _cell_texts(table) == [list(HEADER), *map(list, DATA)]
    assert not any(isinstance(b, TableBlock) for b in right.blocks)
