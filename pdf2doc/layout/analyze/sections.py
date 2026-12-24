"""Divide pages into Word sections.

Word keeps headers and footers per section: one set for all its pages, plus,
optionally, another for its first page and another for even-numbered pages. A
new section therefore starts wherever the PDF's pages stop fitting that.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass

from pdf2doc.layout.analyze.pagination import Extent
from pdf2doc.layout.analyze.running import Running
from pdf2doc.layout.config import LayoutConfig


@dataclass(frozen=True)
class SectionPlan:
    """The pages from start up to stop, which share their headers and footers."""

    start: int
    stop: int
    running: tuple[Running, ...]
    """What the pages show: one Running for all, or two that take turns."""
    first: Running | None = None
    """What the first page shows, if not the same. running starts after it."""

    @property
    def frames(self) -> tuple[Running, ...]:
        """Everything the pages show."""
        return self.running if self.first is None else (self.first, *self.running)

    @property
    def number_offset(self) -> int | None:
        """The number on a page minus the page's index, if pages are numbered."""
        offsets = (frame.number_offset for frame in self.frames)
        return next((offset for offset in offsets if offset is not None), None)


def plan_sections(
    pages: list[Running | None], bodies: list[Extent | None], config: LayoutConfig
) -> list[SectionPlan]:
    """Divide the pages into as long sections as their headers and footers
    allow. pages holds None for a page that fits any (it is kept as an image),
    and bodies where the body of each page is."""
    plans = []
    start = 0
    while start < len(pages):
        # max returns the first of the longest, so the simplest comes first.
        plan = max(_candidates(pages, bodies, start, config), key=lambda plan: plan.stop)
        plans.append(plan)
        start = plan.stop
    return plans


def _candidates(
    pages: list[Running | None], bodies: list[Extent | None], start: int, config: LayoutConfig
) -> Iterator[SectionPlan]:
    same = _taking_turns(pages, start, 1)
    yield same
    first = pages[start]
    others = _taking_turns(pages, start + 1, 1) if start + 1 < len(pages) else None
    if first is not None and others is not None:
        with_first = SectionPlan(start, others.stop, others.running, first)
        if _is_possible(with_first, bodies[start]):
            yield with_first

    alternating = _taking_turns(pages, start, 2)
    if alternating.stop - start >= config.alternating_min_pages and _is_possible(alternating, None):
        yield alternating
    if first is None or others is None:
        return
    alternating = _taking_turns(pages, start + 1, 2)
    if alternating.stop - start - 1 >= config.alternating_min_pages:
        with_first = SectionPlan(start, alternating.stop, alternating.running, first)
        if _is_possible(with_first, bodies[start]):
            yield with_first


def _taking_turns(pages: list[Running | None], start: int, count: int) -> SectionPlan:
    """The longest section from start on whose pages show count headers and
    footers in turn."""
    running: list[Running | None] = [None] * count
    stop = start
    while stop < len(pages):
        page = pages[stop]
        turn = (stop - start) % count
        if page is not None:
            if running[turn] not in (None, page):
                break
            running[turn] = running[turn] or page
        stop += 1
    return SectionPlan(start, stop, tuple(frame or Running() for frame in running))


def _is_possible(plan: SectionPlan, first_body: Extent | None) -> bool:
    """Whether one Word section can show plan: its pages count as one series
    from 1 or more, and the body of a first page that differs stays clear of
    the other pages' header and footer, since they share their margins."""
    offsets = {frame.number_offset for frame in plan.frames} - {None}
    if len(offsets) > 1 or any(plan.start + offset < 1 for offset in offsets):
        return False
    return first_body is None or all(
        first_body.top_gap >= frame.header_end and first_body.bottom_gap >= frame.footer_end
        for frame in plan.running
    )
