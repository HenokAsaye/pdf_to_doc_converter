"""Vertical text along the sides of a page, such as the stamp arXiv puts on papers.

In the flow of the text, a label as tall as half the page would push everything
below it down by that much.
"""

from __future__ import annotations

from pdf2doc.layout.geometry import box_of, intersection, union
from pdf2doc.layout.model import PageContent, RotatedLine


def side_labels(content: PageContent) -> tuple[list[RotatedLine], list[RotatedLine]]:
    """The vertical lines of text that stand clear of everything else on the page,
    and the other rotated lines, which stay among the text."""
    others = [*content.spans, *content.rules, *content.pictures, *content.tables]
    body = union(box_of(item) for item in others) if others else None
    labels, rest = [], []
    for line in content.rotated:
        is_clear = body is None or intersection(box_of(line), body) is None
        (labels if is_clear and line.rotation in (90, 270) else rest).append(line)
    return labels, rest
