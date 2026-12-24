"""Find the headers and footers that a PDF repeats on its pages.

Each page is read inward from its top and bottom edges. Lines, rules, and
pictures found at the same place on other pages belong to the header or footer;
the first thing that is not repeated starts the body. A line may hold one number
that changes, if it counts up with the pages: that is the page number.
"""

from __future__ import annotations

import re
from collections import defaultdict
from collections.abc import Hashable, Iterator
from dataclasses import dataclass, field, replace
from itertools import pairwise
from statistics import median

from pdf2doc.layout.analyze.paragraphs import build_paragraphs
from pdf2doc.layout.analyze.rows import build_rows
from pdf2doc.layout.analyze.rules import attach_rules
from pdf2doc.layout.config import LayoutConfig
from pdf2doc.layout.model import (
    HeaderFooter,
    PageContent,
    Paragraph,
    Picture,
    Row,
    Rule,
    RuleBlock,
    Segment,
    Span,
)

_NUMBER = re.compile(r"(?<![0-9])(?:0|[1-9][0-9]{0,4})(?![0-9])")
_PLACEHOLDER = "\0"
"""Stands for the page number in the text that lines are compared by."""

Item = Row | Rule | Picture


@dataclass(frozen=True)
class EdgeItem:
    """Something on a page, by how far its near and far sides are from the edge
    of the page it is seen from. item is None if it can only be in the body."""

    near: float
    far: float
    item: Item | None


@dataclass(frozen=True)
class PageEdges:
    """What a page holds, nearest first, as seen from its top and its bottom."""

    from_top: list[EdgeItem]
    from_bottom: list[EdgeItem]


@dataclass(eq=False)
class Repeated:
    """A line, rule, or picture drawn at the same place on several pages."""

    item: Item
    pages: set[int]
    number_offset: int | None = None
    """For a line with the page number: that number minus the page's index."""


@dataclass(frozen=True)
class Running:
    """The header and footer of a page. Two pages' are equal if they show the
    same, apart from the page number."""

    header: tuple[Repeated, ...] = ()
    footer: tuple[Repeated, ...] = ()
    header_end: float = field(default=0.0, compare=False)
    """How far the header reaches down from the top of the page."""
    footer_end: float = field(default=0.0, compare=False)
    """How far the footer reaches up from the bottom of the page."""

    @property
    def number_offset(self) -> int | None:
        return _number_offset((*self.header, *self.footer))


def page_edges(content: PageContent, config: LayoutConfig) -> PageEdges | None:
    """The page as seen from its edges, or None for a page kept as an image,
    which shows its own header and footer."""
    if content.image is not None:
        return None
    return PageEdges(
        from_top=_seen_from_edge(content, from_top=True, config=config),
        from_bottom=_seen_from_edge(content, from_top=False, config=config),
    )


def find_running(
    pages: list[PageEdges | None], body_size: float, config: LayoutConfig
) -> list[Running | None]:
    """The header and footer of each page, or None for a page kept as an image.
    body_size is the font size of the document's body text."""
    shown = {index: page for index, page in enumerate(pages) if page is not None}
    top_matches, bottom_matches = _find_repeated(shown, body_size, config)
    # Word can fill in only one number per page. The footer is read first because
    # that is where the page number usually is.
    tops = {index: page.from_top for index, page in shown.items()}
    bottoms = {index: page.from_bottom for index, page in shown.items()}
    footers = _find_at_edge(bottoms, bottom_matches, {}, body_size, config)
    offsets = {index: _number_offset(footer) for index, footer in footers.items()}
    headers = _find_at_edge(tops, top_matches, offsets, body_size, config)
    return [
        Running(
            header=headers[index],
            footer=footers[index],
            header_end=_reach(tops[index], len(headers[index])),
            footer_end=_reach(bottoms[index], len(footers[index])),
        )
        if index in shown
        else None
        for index in range(len(pages))
    ]


def without_running(content: PageContent, running: Running | None) -> PageContent:
    """The page without its header and footer. content itself is not changed."""
    if running is None or not (running.header or running.footer):
        return content
    top = running.header_end if running.header else float("-inf")
    bottom = content.height - running.footer_end if running.footer else float("inf")

    def in_body(item: Span | Rule | Picture) -> bool:
        return top < (item.y0 + item.y1) / 2 < bottom

    return replace(
        content,
        spans=[span for span in content.spans if in_body(span)],
        rules=[rule for rule in content.rules if in_body(rule)],
        pictures=[picture for picture in content.pictures if in_body(picture)],
    )


def widen_to_running(
    left: float,
    right_gap: float,
    width: float,
    pages: list[Running | None],
    config: LayoutConfig,
) -> tuple[float, float]:
    """Move the body's margins out to headers and footers that end just beyond
    them. Those show where the margin is, while the body's longest line may stop
    a little short of it."""
    found = {r for page in pages if page is not None for r in (*page.header, *page.footer)}
    lines = [r.item for r in found if not isinstance(r.item, Picture)]
    lefts = [line.x0 for line in lines if 0 <= left - line.x0 <= config.edge_tolerance]
    gaps = [width - line.x1 for line in lines]
    right_gaps = [gap for gap in gaps if 0 <= right_gap - gap <= config.edge_tolerance]
    return min([left, *lefts]), min([right_gap, *right_gaps])


def header_footer(
    found: tuple[Repeated, ...], left: float, right: float, config: LayoutConfig
) -> HeaderFooter:
    """Lay out a header or footer for pages whose body runs from left to right.
    Its lines may reach further out than the body's."""
    items = [repeated.item for repeated in dict.fromkeys(found)]  # a rule may be drawn twice
    rows = sorted((i for i in items if isinstance(i, Row)), key=lambda row: row.baseline)
    rules = [item for item in items if isinstance(item, Rule)]
    outer_left = min([left, *(item.x0 for item in (*rows, *rules))])
    outer_right = max([right, *(item.x1 for item in (*rows, *rules))])

    paragraphs = build_paragraphs(rows, outer_left, outer_right, config)
    rule_blocks = attach_rules(paragraphs, rules, outer_left, outer_right, config)
    blocks: list[Paragraph | RuleBlock] = [*paragraphs, *rule_blocks]
    for block in blocks:
        block.left_indent += outer_left - left
        block.right_indent += right - outer_right
    for paragraph in paragraphs:
        for tab in paragraph.tab_stops:
            tab.position += outer_left - left
    blocks.sort(key=lambda block: block.top)
    return HeaderFooter(blocks, [item for item in items if isinstance(item, Picture)])


def _seen_from_edge(content: PageContent, from_top: bool, config: LayoutConfig) -> list[EdgeItem]:
    zone = config.running_zone * content.height

    def edge_item(y0: float, y1: float, item: Item | None = None) -> EdgeItem:
        near, far = (y0, y1) if from_top else (content.height - y1, content.height - y0)
        return EdgeItem(near, far, item if far <= zone else None)

    items = [edge_item(box.y0, box.y1, box) for box in (*content.rules, *content.pictures)]
    items += [edge_item(box.y0, box.y1) for box in (*content.tables, *content.rotated)]
    in_zone = []
    for span in content.spans:
        item = edge_item(span.y0, span.y1)
        if item.far <= zone:
            in_zone.append(span)
        elif span.text.strip():
            items.append(item)
    for row in map(_without_bullet, build_rows(in_zone, config)):
        spans = [span for segment in row.segments for span in segment.spans]
        if any(span.text.strip() for span in spans):
            y0, y1 = min(span.y0 for span in spans), max(span.y1 for span in spans)
            items.append(edge_item(y0, y1, row))
    return sorted(items, key=lambda item: (item.near, item.far))


def _without_bullet(row: Row) -> Row:
    """Put a leading dash back into the line: in "- 3 -" it is not a bullet."""
    if row.bullet is None:
        return row
    first, *others = row.segments
    return replace(row, segments=[Segment([row.bullet, *first.spans]), *others], bullet=None)


def _find_at_edge(
    pages: dict[int, list[EdgeItem]],
    matches: dict[int, list[list[Repeated]]],
    offsets: dict[int, int | None],
    body_size: float,
    config: LayoutConfig,
) -> dict[int, tuple[Repeated, ...]]:
    """The items at the start of each page's list that are its header or footer.
    matches is what each item is repeated as, and offsets the number_offset
    already found at a page's other edge."""
    same_found: dict[tuple[Repeated, ...], list[int]] = defaultdict(list)
    for index, items in pages.items():
        same_found[_repeated_from_edge(items, matches[index], offsets.get(index))].append(index)

    result = {}
    for found, indexes in same_found.items():
        count = len(found)
        while count and not _is_apart([pages[i] for i in indexes], count, body_size, config):
            count -= 1
        result.update(dict.fromkeys(indexes, found[:count]))
    return result


def _find_repeated(
    pages: dict[int, PageEdges], body_size: float, config: LayoutConfig
) -> tuple[dict[int, list[list[Repeated]]], dict[int, list[list[Repeated]]]]:
    """For each item at the top and at the bottom of each page, everything
    repeated on enough pages that it can be read as."""
    known: dict[Hashable, list[Repeated]] = defaultdict(list)

    def match(items: list[EdgeItem], index: int) -> list[list[Repeated]]:
        matches = []
        for edge_item in items:
            found = []
            for key, item, number in _readings(edge_item.item, body_size, config):
                offset = None if number is None else number - index
                found.append(_match(known[key, offset], item, offset, index, config))
            matches.append(found)
        return matches

    tops = {index: match(page.from_top, index) for index, page in pages.items()}
    bottoms = {index: match(page.from_bottom, index) for index, page in pages.items()}
    _keep_repeated([r for group in known.values() for r in group], len(pages), config)
    for matches in (tops, bottoms):
        for index, page in matches.items():
            matches[index] = [[r for r in found if index in r.pages] for found in page]
    return tops, bottoms


def _keep_repeated(found: list[Repeated], page_count: int, config: LayoutConfig) -> None:
    """Take from each of found the pages that do not repeat it enough. A number
    on its own may be in an unusual place, as on the first page of a chapter,
    if it fits the page numbers of the other pages."""
    fewest = max(2, min(config.running_min_pages, page_count))
    close = {repeated: _close_pages(repeated.pages, fewest, config) for repeated in found}
    offsets = {r.number_offset for r in found if close[r]} - {None}
    for repeated in found:
        if repeated.number_offset not in offsets or not _is_number_alone(repeated.item):
            repeated.pages = close[repeated]


def _is_number_alone(item: Item) -> bool:
    return isinstance(item, Row) and not any(
        character.isalnum() for text in _comparable(item) for character in text
    )


def _readings(
    item: Item | None, body_size: float, config: LayoutConfig
) -> Iterator[tuple[Hashable, Item, int | None]]:
    """Yield (what it is compared by, item, page number) for each way to read
    item. A line reads as it is, or with any one of its numbers as the page
    number."""
    if isinstance(item, Rule):
        yield "rule", item, None
    elif isinstance(item, Picture):
        yield item.data, item, None
    elif isinstance(item, Row):
        yield _comparable(item), item, None
        if item.size > config.max_page_number_size * body_size:
            return
        for segment_index, segment in enumerate(item.segments):
            for span_index, span in enumerate(segment.spans):
                for number in _NUMBER.finditer(span.text):
                    row = _with_page_number(item, segment_index, span_index, number)
                    yield _comparable(row), row, int(number[0])


def _comparable(row: Row) -> tuple[str, ...]:
    """The text of each segment, with a placeholder for the page number."""
    return tuple(
        " ".join(
            "".join(_PLACEHOLDER if s.is_page_number else s.text for s in segment.spans).split()
        )
        for segment in row.segments
    )


def _with_page_number(row: Row, segment_index: int, span_index: int, number: re.Match[str]) -> Row:
    """A copy of row with number, found in one of its spans, as a span of its
    own that is marked as the page number."""
    spans = row.segments[segment_index].spans
    span = spans[span_index]
    start, end = number.span()
    width = (span.x1 - span.x0) / len(span.text)
    parts = [
        replace(
            span,
            text=span.text[first:last],
            x0=span.x0 + first * width,
            x1=span.x0 + last * width,
            is_page_number=first == start,
        )
        for first, last in ((0, start), (start, end), (end, len(span.text)))
        if first < last
    ]
    segments = list(row.segments)
    segments[segment_index] = Segment([*spans[:span_index], *parts, *spans[span_index + 1 :]])
    return replace(row, segments=segments)


def _match(
    known: list[Repeated], item: Item, offset: int | None, index: int, config: LayoutConfig
) -> Repeated:
    """Add page index to the one in known that is at the same place as item, or
    to a new one."""
    for repeated in known:
        if _same_place(repeated.item, item, config.running_tolerance):
            repeated.pages.add(index)
            return repeated
    known.append(Repeated(item, {index}, offset))
    return known[-1]


def _same_place(first: Item, second: Item, tolerance: float) -> bool:
    if isinstance(first, Row):
        return abs(first.baseline - second.baseline) <= tolerance and all(
            _aligned(a, b, tolerance) for a, b in zip(first.segments, second.segments, strict=True)
        )
    return all(
        abs(getattr(first, side) - getattr(second, side)) <= tolerance
        for side in ("x0", "y0", "x1", "y1")
    )


def _aligned(first: Segment, second: Segment, tolerance: float) -> bool:
    """Whether the segments share a left edge, a right edge, or a center. A page
    number changes width, but keeps one of these."""
    left, right = first.x0 - second.x0, first.x1 - second.x1
    return min(abs(left), abs(right), abs(left + right) / 2) <= tolerance


def _close_pages(pages: set[int], fewest: int, config: LayoutConfig) -> set[int]:
    """Those of pages that are in a series of at least fewest, each close to
    the one before."""
    ordered = sorted(pages)
    series = [ordered[:1]]
    for previous, page in pairwise(ordered):
        if page - previous > config.running_max_step:
            series.append([])
        series[-1].append(page)
    return {page for run in series if len(run) >= fewest for page in run}


def _repeated_from_edge(
    items: list[EdgeItem], matches: list[list[Repeated]], offset: int | None
) -> tuple[Repeated, ...]:
    """What is repeated from the edge up to the first item that is not, or that
    counts differently from offset."""
    found: list[Repeated] = []
    for candidates in matches:
        usable = [r for r in candidates if offset is None or r.number_offset in (None, offset)]
        if not usable:
            break
        found.append(max(usable, key=lambda repeated: len(repeated.pages)))
        offset = found[-1].number_offset if offset is None else offset
    while found and _space_after(items, len(found)) < 0:
        found.pop()
    return tuple(found)


def _is_apart(
    pages: list[list[EdgeItem]], count: int, body_size: float, config: LayoutConfig
) -> bool:
    """Whether the first count items stand clear of what follows them, as a
    header does and a line of the body does not. With nothing after them on any
    page, they are the body."""
    spaces = [_space_after(items, count) for items in pages if len(items) > count]
    return bool(spaces) and median(spaces) >= config.running_gap * body_size


def _space_after(items: list[EdgeItem], count: int) -> float:
    """The space between the first count items and the next one."""
    if count == len(items):
        return float("inf")
    return items[count].near - _reach(items, count)


def _reach(items: list[EdgeItem], count: int) -> float:
    """How far the first count items reach from the edge of the page."""
    return max((item.far for item in items[:count]), default=0.0)


def _number_offset(found: tuple[Repeated, ...]) -> int | None:
    offsets = (r.number_offset for r in found if r.number_offset is not None)
    return next(offsets, None)
