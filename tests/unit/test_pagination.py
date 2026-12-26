from __future__ import annotations

import pytest

from pdf2doc.layout.analyze import layout_page
from pdf2doc.layout.analyze.pagination import (
    DEFAULT_MARGIN,
    Extent,
    bottom_margin,
    page_extent,
    paginate,
    shared_top,
)
from pdf2doc.layout.config import DEFAULT_CONFIG, LayoutConfig
from pdf2doc.layout.model import LINE_DESCENT, PageContent
from tests.factories import span

LEFT, RIGHT, WIDTH, HEIGHT = 72.0, 540.0, 612.0, 792.0


def _content(*spans) -> PageContent:
    return PageContent(WIDTH, HEIGHT, list(spans), [], [], [])


def _paginate(contents: list[PageContent], config: LayoutConfig = DEFAULT_CONFIG):
    pages = [layout_page(c, LEFT, RIGHT, config) for c in contents]
    extents = [page_extent(c) for c in contents]
    paginate(pages, extents, bottom_margin(extents, config), WIDTH - RIGHT, config)
    return pages


def test_bottom_margin_ignores_the_last_page_and_leaves_slack():
    extents = [Extent(72, 72, 50), Extent(72, 72, 600)]

    assert bottom_margin(extents, DEFAULT_CONFIG) == 50 - DEFAULT_CONFIG.bottom_margin_slack


def test_bottom_margin_is_capped():
    extents = [Extent(72, 72, 200), Extent(72, 72, 600)]

    assert bottom_margin(extents, DEFAULT_CONFIG) == DEFAULT_CONFIG.max_bottom_margin
    assert bottom_margin(extents, LayoutConfig(max_bottom_margin=150)) == 150


def test_bottom_margin_of_empty_pages_is_the_default():
    assert bottom_margin([None, None], DEFAULT_CONFIG) == DEFAULT_MARGIN


def test_page_ended_early_gets_a_hard_break():
    pages = _paginate([_content(span("Short page.", LEFT, 300)), _content(span("Next", LEFT, 80))])

    assert pages[1].break_before
    assert len(pages[1].blocks) == 1


def test_full_page_flows_on_and_rejoins_a_split_paragraph():
    full = _content(span("text running to the margin", LEFT, 700, x1=538))
    following = _content(span("continued text", LEFT, 80))

    pages = _paginate([full, following], LayoutConfig(max_bottom_margin=100))

    assert not pages[1].break_before
    assert pages[1].blocks == []
    assert len(pages[0].blocks[0].rows) == 2


def test_bottom_margin_follows_a_footer_that_sits_high_on_the_page():
    extents = [Extent(72, 72, 120), Extent(72, 72, 600)]
    slack = DEFAULT_CONFIG.bottom_margin_slack

    assert bottom_margin(extents, DEFAULT_CONFIG, footer_top=100) == 120 - slack
    assert bottom_margin(extents, DEFAULT_CONFIG, footer_top=60) == 60 + 36


def test_bottom_margin_leaves_room_for_the_footer():
    assert bottom_margin([Extent(72, 72, 50)], DEFAULT_CONFIG, footer_top=50) == 50
    assert bottom_margin([None], DEFAULT_CONFIG, footer_top=90) == 90


def _pages_split_in_a_paragraph(title_size: float):
    title = span("Title", LEFT, 80, size=title_size)
    full = _content(title, *(span("a line", LEFT, y, x1=538) for y in (690, 700)))
    following = _content(*(span("goes on", LEFT, y, x1=538) for y in (80, 90)))
    return _paginate([full, following], LayoutConfig(max_bottom_margin=100))


def test_continued_text_starts_where_it_does_in_the_pdf():
    pages = _pages_split_in_a_paragraph(title_size=9)
    (title, _), continued = pages[0].blocks, pages[1].continued
    assert title.top < continued.top

    top = shared_top(pages, title.top, DEFAULT_CONFIG)

    assert top == continued.top == pytest.approx(80 - (1 - LINE_DESCENT) * 10)
    assert title.top == pytest.approx(top)


def test_first_line_is_not_cut_lower_than_its_letters():
    pages = _pages_split_in_a_paragraph(title_size=20)
    title = pages[0].blocks[0]
    before = title.top

    assert shared_top(pages, before, DEFAULT_CONFIG) == before
    assert title.top == before


def test_joined_lines_share_the_line_height_of_the_part_that_shows_it():
    full = _content(span("text running to the margin", LEFT, 700, x1=538))
    following = _content(*(span("goes on", LEFT, y, x1=538) for y in (80, 95)))

    pages = _paginate([full, following], LayoutConfig(max_bottom_margin=100))

    assert pages[0].blocks[0].line_pitch == pages[1].continued.line_pitch == 15
