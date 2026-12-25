"""Decide where Word needs a hard page break, and rejoin paragraphs the PDF
split across pages.

The document's bottom margin matches the PDF's, so a page the PDF filled
breaks in Word at the same place on its own, and wider fallback fonts just push
text onward instead of leaving a near-empty page behind. A hard break is only
needed where the PDF ended a page early on purpose, i.e. where the next page's
first line would still have fit.
"""

from __future__ import annotations

from dataclasses import dataclass

from pdf2doc.layout.analyze.paragraphs import continues
from pdf2doc.layout.analyze.spacing import first_line_height
from pdf2doc.layout.config import LayoutConfig
from pdf2doc.layout.model import PageContent, PageLayout, Paragraph

DEFAULT_MARGIN = 72.0


@dataclass(frozen=True)
class Extent:
    """Where a page's content sits: its left edge and its gaps to the right,
    bottom, and top edges of the page."""

    left: float
    right_gap: float
    bottom_gap: float
    top_gap: float = 0.0


def page_extent(content: PageContent) -> Extent | None:
    """The extent of everything on the page, or None for an empty page. A page
    kept as an image has none, so it does not change the margins of the others."""
    boxes = [(s.x0, s.y0, s.x1, s.y1) for s in content.spans]
    boxes += [(r.x0, r.y, r.x1, r.y) for r in content.rules]
    boxes += [(p.x0, p.y0, p.x1, p.y1) for p in content.pictures]
    boxes += [(t.x0, t.y0, t.x1, t.y1) for t in content.tables]
    if not boxes:
        return None
    return Extent(
        left=min(box[0] for box in boxes),
        right_gap=content.width - max(box[2] for box in boxes),
        bottom_gap=content.height - max(box[3] for box in boxes),
        top_gap=min(box[1] for box in boxes),
    )


def bottom_margin(
    extents: list[Extent | None], config: LayoutConfig, footer_top: float = 0.0
) -> float:
    """The PDF's bottom margin, judged from pages that continue onto another
    page (the last page is usually only partly filled). footer_top is how far
    the footer reaches up from the bottom of the page, 0 without one."""
    full_pages = [e for e in extents[:-1] if e is not None] or [e for e in extents if e]
    if not full_pages:
        return max(DEFAULT_MARGIN, footer_top)
    gap = min(e.bottom_gap for e in full_pages) - config.bottom_margin_slack
    largest = config.max_bottom_margin
    if footer_top:
        largest = max(largest, footer_top + config.max_footer_gap)
    return max(footer_top, min(gap, largest))


def paginate(
    pages: list[PageLayout],
    extents: list[Extent | None],
    bottom: float,
    right_gap: float,
    config: LayoutConfig,
) -> None:
    """Set break_before on each page, joining split paragraphs where the
    pages flow into each other."""
    for index in range(1, len(pages)):
        previous, page, extent = pages[index - 1], pages[index], extents[index - 1]
        if not page.blocks or extent is None:
            page.break_before = True
            continue
        free_space = extent.bottom_gap - bottom
        page.break_before = free_space >= first_line_height(page.blocks[0])
        if not page.break_before:
            _join_continuation(previous, page, previous.width - right_gap, config)


def _join_continuation(
    previous: PageLayout, following: PageLayout, right: float, config: LayoutConfig
) -> None:
    """If the first paragraph of following continues the last paragraph of
    previous (the PDF split it across the page break), merge them."""
    if not previous.blocks or not following.blocks:
        return
    head, tail = previous.blocks[-1], following.blocks[0]
    if not isinstance(head, Paragraph) or not isinstance(tail, Paragraph):
        return
    if head.border is not None or tail.is_bullet:
        return
    if continues(head, tail.rows[0], right, config, check_pitch=False):
        head.rows.extend(tail.rows)
        following.blocks.pop(0)
        following.continued = tail
