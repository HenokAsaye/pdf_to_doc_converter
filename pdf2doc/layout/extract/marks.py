"""Strike-through and highlighting, which a PDF draws as lines and filled
rectangles over the text rather than as styles of it."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, field

import pymupdf

from pdf2doc.layout.config import LayoutConfig
from pdf2doc.layout.extract.drawings import Edge, Fill, hex_color
from pdf2doc.layout.extract.graphics import is_boxy
from pdf2doc.layout.model import Rule, TableBox


@dataclass(frozen=True)
class TextMarks:
    """Lines drawn through text, and fills drawn behind it."""

    strikes: list[Edge] = field(default_factory=list)
    highlights: list[Fill] = field(default_factory=list)
    """In the order they are painted."""

    def on(self, raw: dict, config: LayoutConfig) -> TextMarks:
        """The marks at the height of the extracted span raw."""
        return TextMarks(
            [strike for strike in self.strikes if _is_through(strike, raw, config)],
            [fill for fill in self.highlights if _is_behind(fill, raw, config)],
        )

    def strikes_at(self, x: float) -> bool:
        return any(strike.start <= x <= strike.end for strike in self.strikes)

    def highlight_at(self, x: float) -> str | None:
        colors = [fill.color for fill in self.highlights if fill.x0 <= x <= fill.x1]
        return colors[-1] if colors else None

    def without_highlights(self, paths: list[dict]) -> list[dict]:
        """The paths that draw anything but highlights."""
        marked = {(fill.x0, fill.y0, fill.x1, fill.y1) for fill in self.highlights}
        return [
            path
            for path in paths
            if not (boxes := _boxes(path)) or any(tuple(box) not in marked for box in boxes)
        ]

    def is_strike(self, rule: Rule) -> bool:
        return any(
            abs(strike.position - rule.y) < 0.5 and abs(strike.start - rule.x0) < 0.5
            for strike in self.strikes
        )


def find_marks(
    raw_spans: list[dict], horizontal: list[Edge], paths: list[dict], config: LayoutConfig
) -> TextMarks:
    """The horizontal edges and filled paths that mark the upright text in
    raw_spans. A mark ends where its text does, which tells it apart from a rule
    across the page, a table cell's shading, or a box around text."""
    lines = [
        edge
        for edge in horizontal
        if edge.border is not None and edge.border.width <= config.max_rule_thickness
    ]
    strikes = [
        line
        for line in lines
        if _hugs_text(
            line.start, line.end, [s for s in raw_spans if _is_through(line, s, config)], config
        )
    ]
    highlights = [
        fill
        for fill in _box_fills(paths)
        if _hugs_text(
            fill.x0, fill.x1, [s for s in raw_spans if _is_behind(fill, s, config)], config
        )
    ]
    return TextMarks(strikes, highlights)


def clear_shaded(tables: list[TableBox]) -> None:
    """Take the highlight off text in cells shaded the same color, which is the
    cell's shading fitting tightly around the text."""
    for table in tables:
        for cell in table.all_cells():
            for span in cell.spans:
                if span.highlight == cell.shading:
                    span.highlight = None


def _is_through(line: Edge, raw: dict, config: LayoutConfig) -> bool:
    """Whether line is at the height of the middle of the span's letters."""
    height = (raw["origin"][1] - line.position) / raw["size"]
    return config.min_strike_height <= height <= config.max_strike_height


def _is_behind(fill: Fill, raw: dict, config: LayoutConfig) -> bool:
    """Whether fill is behind the span's one line of text."""
    middle = (raw["bbox"][1] + raw["bbox"][3]) / 2
    height = (fill.y1 - fill.y0) / raw["size"]
    return (
        fill.y0 <= middle <= fill.y1
        and config.min_highlight_height <= height <= config.max_highlight_height
    )


def _hugs_text(start: float, end: float, raw_spans: list[dict], config: LayoutConfig) -> bool:
    """Whether a mark from start to end is as long as the text of raw_spans
    that it covers."""
    covered = [
        char["bbox"]
        for raw in raw_spans
        for char in raw["chars"]
        if start <= (char["bbox"][0] + char["bbox"][2]) / 2 <= end
    ]
    if not covered:
        return False
    slack = config.mark_slack * max(raw["size"] for raw in raw_spans)
    return (
        start >= min(box[0] for box in covered) - slack
        and end <= max(box[2] for box in covered) + slack
    )


def _box_fills(paths: list[dict]) -> Iterator[Fill]:
    """The filled boxes among paths that show on a white page."""
    for path in paths:
        color = _seen_color(path)
        if color is not None:
            yield from (Fill(*box, color) for box in _boxes(path))


def _boxes(path: dict) -> list[pymupdf.Rect]:
    """The boxes path draws. One with rounded ends is how PDF viewers draw a
    highlight annotation."""
    boxes = [item[1] for item in path["items"] if item[0] == "re"]
    return boxes or ([path["rect"]] if is_boxy(path) else [])


def _seen_color(path: dict) -> str | None:
    """The path's fill as it looks on a white page, or None if it is white."""
    fill = path.get("fill")
    if not fill or len(fill) < 3:
        return None
    opacity = path.get("fill_opacity")
    opacity = 1.0 if opacity is None else opacity
    color = hex_color(tuple(1.0 - opacity * (1.0 - part) for part in fill))
    return None if color == "FFFFFF" else color
