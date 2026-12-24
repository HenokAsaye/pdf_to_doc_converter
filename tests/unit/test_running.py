from __future__ import annotations

import pytest

from pdf2doc.layout.analyze.pagination import Extent
from pdf2doc.layout.analyze.running import (
    Repeated,
    Running,
    find_running,
    header_footer,
    page_edges,
    widen_to_running,
    without_running,
)
from pdf2doc.layout.analyze.sections import plan_sections
from pdf2doc.layout.config import DEFAULT_CONFIG
from pdf2doc.layout.model import PageContent, Picture, Rule, TableBox
from tests.factories import span

WIDTH, HEIGHT = 612.0, 792.0
BODY = [span("Text of the body.", 72, 200), span("More of the body.", 72, 600)]


def _page(*spans, rules=(), pictures=(), tables=(), body=BODY) -> PageContent:
    return PageContent(WIDTH, HEIGHT, [*spans, *body], list(rules), list(pictures), list(tables))


def _image_page() -> PageContent:
    return PageContent(WIDTH, HEIGHT, [], [], [], [], image=Picture(0, 0, WIDTH, HEIGHT, b""))


def _find(contents: list[PageContent]) -> list[Running | None]:
    pages = [page_edges(content, DEFAULT_CONFIG) for content in contents]
    return find_running(pages, 10.0, DEFAULT_CONFIG)


def _show(running: Running | None) -> tuple[list[str], list[str]]:
    """The text of the header and footer, with # for the page number."""

    def text(repeated: Repeated) -> str:
        spans = [s for segment in repeated.item.segments for s in segment.spans]
        return "".join("#" if s.is_page_number else s.text for s in spans)

    return [text(r) for r in running.header], [text(r) for r in running.footer]


def test_repeated_title_and_page_number_are_found():
    pages = [_page(span("Title", 72, 40), span(f"Page {n} of 9", 280, 760)) for n in (4, 5, 6)]

    found = _find(pages)

    assert [_show(running) for running in found] == [(["Title"], ["Page # of 9"])] * 3
    assert found[0].number_offset == 4
    assert found[0] == found[1] == found[2]


def test_page_number_keeps_its_place_when_it_gets_wider():
    right = [_page(span(str(n), 530 - 5 * len(str(n)), 760)) for n in (9, 10, 11)]
    centered = [_page(span(str(n), 306 - 2.5 * len(str(n)), 760)) for n in (99, 100, 101)]

    assert all(_show(running) == ([], ["#"]) for running in _find(right) + _find(centered))


def test_page_number_between_dashes_is_not_a_bullet():
    found = _find([_page(span(f"- {n} -", 300, 760)) for n in (1, 2, 3)])

    assert _show(found[0]) == ([], ["-# -"])


@pytest.mark.parametrize(
    "numbers",
    [
        pytest.param([1, 3, 5], id="does not follow the pages"),
        pytest.param([7, 6, 5], id="counts down"),
        pytest.param(["001", "002", "003"], id="zeros Word would not write"),
    ],
)
def test_other_changing_numbers_stay_in_the_body(numbers):
    found = _find([_page(span(f"No. {n}", 72, 760)) for n in numbers])

    assert all(_show(running) == ([], []) for running in found)


def test_number_that_never_changes_is_plain_text():
    found = _find([_page(span("Report 2024", 72, 40)) for _ in range(3)])

    assert _show(found[0]) == (["Report 2024"], [])
    assert found[0].number_offset is None


def test_only_one_of_two_counting_numbers_becomes_the_page_number():
    found = _find(
        [_page(span(f"Sheet {n + 7}", 72, 40), span(str(n), 300, 760)) for n in (1, 2, 3)]
    )

    assert _show(found[0]) == ([], ["#"])


def test_text_must_repeat_at_the_same_place_on_enough_pages():
    moving = [_page(span("Title", 72, y)) for y in (40, 50, 60)]
    twice = [_page(span("Title", 72, 40)), _page(span("Title", 72, 40)), _page(), _page()]
    far = [_page(span("Title", 72, 40)) if i % 5 == 0 else _page() for i in range(16)]

    for contents in (moving, twice, far):
        assert all(_show(running) == ([], []) for running in _find(contents))


def test_both_pages_of_a_two_page_document_are_enough():
    found = _find([_page(span("Title", 72, 40)), _page(span("Title", 72, 40))])

    assert _show(found[0]) == (["Title"], [])


def test_text_right_above_the_body_stays_in_it():
    pages = [
        _page(span("Item", 72, 75), span("Price", 300, 75), span(name, 72, 90))
        for name in ("Bolt", "Nut", "Screw")
    ]

    assert all(_show(running) == ([], []) for running in _find(pages))


def test_pages_with_nothing_else_keep_their_text():
    found = _find([_page(span(f"Page {n} content", 72, 72), body=[]) for n in (1, 2, 3)])

    assert all(_show(running) == ([], []) for running in found)


def test_large_text_that_counts_up_is_a_heading():
    found = _find([_page(span(f"Chapter {n}", 72, 60, size=20)) for n in (1, 2, 3)])

    assert all(_show(running) == ([], []) for running in found)


def test_nothing_past_the_first_unrepeated_item_is_found():
    table = TableBox(72, 20, 540, 34, [72, 540], [20, 34], [])

    changing = [_page(span(name, 72, 30), span("Title", 72, 50)) for name in ("Ann", "Bo", "Cy")]
    tables = [_page(span("Title", 72, 50), tables=[table]) for _ in range(3)]

    for contents in (changing, tables):
        assert all(_show(running) == ([], []) for running in _find(contents))


def test_header_beside_something_that_changes_stays_in_the_body():
    contents = [
        _page(span("Title", 72, 40), pictures=[Picture(400, 35, 500, 60, bytes([n]))])
        for n in range(3)
    ]

    assert all(_show(running) == ([], []) for running in _find(contents))


def test_header_stays_in_the_body_of_the_one_page_where_something_is_beside_it():
    titled = [_page(span("Title", 72, 40)) for _ in range(3)]
    beside = _page(span("Title", 72, 40), pictures=[Picture(400, 35, 500, 60, b"photo")])

    found = _find([*titled, beside])

    assert [_show(running)[0] for running in found] == [["Title"]] * 3 + [[]]


def test_lone_number_in_an_unusual_place_counts_if_it_fits_the_numbering():
    numbered = [_page(span(f"Title {n}", 72, 40)) for n in (2, 3, 4)]

    fits = _find([_page(span("1", 300, 760)), *numbered])
    does_not_fit = _find([_page(span("8", 300, 760)), *numbered])

    assert _show(fits[0]) == ([], ["#"])
    assert _show(does_not_fit[0]) == ([], [])


def test_rules_and_pictures_repeat_with_the_text():
    rule, logo = Rule(72, 540, 50, 0.5, None), Picture(72, 20, 100, 44, b"logo")
    contents = [_page(span("Title", 300, 40), rules=[rule], pictures=[logo]) for _ in range(3)]

    found = _find(contents)
    body = without_running(contents[0], found[0])

    assert {type(r.item).__name__ for r in found[0].header} == {"Row", "Rule", "Picture"}
    assert (body.spans, body.rules, body.pictures) == (BODY, [], [])
    assert (len(contents[0].spans), contents[0].rules) == (3, [rule])


def test_page_kept_as_an_image_has_no_header_of_its_own():
    titled = [_page(span("Title", 72, 40)) for _ in range(3)]

    found = _find([titled[0], _image_page(), *titled[1:]])

    assert found[1] is None
    assert without_running(_image_page(), None).image is not None
    assert _show(found[2]) == (["Title"], [])


def test_lines_wider_than_the_body_reach_past_its_margins():
    row = _find([_page(span("Left", 40, 40), span(str(n), 570, 40)) for n in (1, 2, 3)])[0].header

    [paragraph] = header_footer(row, 72.0, 540.0, DEFAULT_CONFIG).blocks

    assert paragraph.left_indent == 40 - 72
    assert paragraph.right_indent == 540 - 575
    [tab] = paragraph.tab_stops
    assert (tab.position, tab.align) == (575 - 72, "right")


def test_margins_move_out_only_to_headers_just_beyond_the_body():
    near = _find([_page(span("Title", 71, 40), rules=[Rule(71, 541, 50, 0.5, None)])] * 3)
    far = _find([_page(span("Title", 40, 40), rules=[Rule(40, 580, 50, 0.5, None)])] * 3)

    assert widen_to_running(72, 73, WIDTH, near, DEFAULT_CONFIG) == (71, 71)
    assert widen_to_running(72, 73, WIDTH, far, DEFAULT_CONFIG) == (72, 73)


# Sections


def _running(name: str, offset: int | None = None) -> Running:
    if name not in _KNOWN:
        _KNOWN[name] = Running((Repeated(None, set(), offset),), header_end=60)
    return _KNOWN[name]


_KNOWN: dict[str, Running] = {"-": Running()}
BELOW_HEADER = Extent(72, 72, 72, top_gap=80)


def _plan(names: str, bodies: list[Extent] | None = None) -> list[tuple[int, int, bool, int]]:
    """Plan pages given as one letter each ("-" for none, "?" for an image), as
    (start, stop, whether the first differs, how many take turns)."""
    pages = [None if name == "?" else _running(name) for name in names]
    plans = plan_sections(pages, bodies or [BELOW_HEADER] * len(pages), DEFAULT_CONFIG)
    return [(p.start, p.stop, p.first is not None, len(p.running)) for p in plans]


@pytest.mark.parametrize(
    "names, expected",
    [
        ("---", [(0, 3, False, 1)]),
        ("AAA", [(0, 3, False, 1)]),
        ("-AAA", [(0, 4, True, 1)]),
        ("--AAA", [(0, 2, False, 1), (2, 5, False, 1)]),
        ("AAABBB", [(0, 3, False, 1), (3, 6, False, 1)]),
        ("AAA-AAA", [(0, 3, False, 1), (3, 7, True, 1)]),
        ("AA?AA", [(0, 5, False, 1)]),
        ("?AA", [(0, 3, False, 1)]),
        ("ABAB", [(0, 4, False, 2)]),
        ("-ABABA", [(0, 6, True, 2)]),
        ("AB?BAB", [(0, 6, False, 2)]),
        ("-ABAB-BABA", [(0, 5, True, 2), (5, 10, True, 2)]),
    ],
)
def test_sections_are_as_long_as_word_allows(names, expected):
    assert _plan(names) == expected


def test_first_page_reaching_into_the_others_header_gets_its_own_section():
    cover = Extent(0, 0, 0, top_gap=0)

    assert _plan("-AAA", [cover] + [BELOW_HEADER] * 3) == [(0, 1, False, 1), (1, 4, False, 1)]


def test_first_page_is_not_numbered_zero():
    pages = [Running(), *[_running("numbered from the second page", 0)] * 3]

    plans = plan_sections(pages, [BELOW_HEADER] * 4, DEFAULT_CONFIG)

    assert [(p.start, p.stop, p.number_offset) for p in plans] == [(0, 1, None), (1, 4, 0)]
