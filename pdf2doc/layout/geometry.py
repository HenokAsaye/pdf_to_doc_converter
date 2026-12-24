"""Small geometry helpers shared by the layout steps."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Protocol

Box = tuple[float, float, float, float]
"""The left, top, right, and bottom edges of an area."""


class Placed(Protocol):
    """Anything with a place on the page."""

    @property
    def x0(self) -> float: ...
    @property
    def y0(self) -> float: ...
    @property
    def x1(self) -> float: ...
    @property
    def y1(self) -> float: ...


def box_of(item: Placed) -> Box:
    return item.x0, item.y0, item.x1, item.y1


def overlap(a0: float, a1: float, b0: float, b1: float) -> float:
    """Length of the overlap of the intervals [a0, a1] and [b0, b1]."""
    return max(0.0, min(a1, b1) - max(a0, b0))


def area(box: Box) -> float:
    return (box[2] - box[0]) * (box[3] - box[1])


def union(boxes: Iterable[Box]) -> Box:
    """The smallest box around boxes."""
    x0, y0, x1, y1 = zip(*boxes, strict=True)
    return min(x0), min(y0), max(x1), max(y1)


def intersection(a: Box, b: Box) -> Box | None:
    """The area a and b share, which may be a line, or None if they are apart."""
    x0, y0, x1, y1 = max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3])
    return (x0, y0, x1, y1) if x0 <= x1 and y0 <= y1 else None


def expand(box: Box, margin: float) -> Box:
    return box[0] - margin, box[1] - margin, box[2] + margin, box[3] + margin


def contains(outer: Box, inner: Box) -> bool:
    return union((outer, inner)) == outer


def contains_center(outer: Box, inner: Box) -> bool:
    """Whether the middle of inner lies in outer."""
    x, y = (inner[0] + inner[2]) / 2, (inner[1] + inner[3]) / 2
    return outer[0] <= x <= outer[2] and outer[1] <= y <= outer[3]
