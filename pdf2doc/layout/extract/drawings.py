"""Horizontal rules, underlines, the straight strokes that outline tables, and
the filled rectangles that shade their cells."""

from __future__ import annotations

from dataclasses import dataclass

from pdf2doc.layout.config import LayoutConfig
from pdf2doc.layout.geometry import overlap
from pdf2doc.layout.model import Border, Rule, Span


@dataclass(frozen=True)
class Edge:
    """A straight vertical or horizontal stroke, at position from start to
    end."""

    position: float
    start: float
    end: float
    border: Border | None
    """The line it draws, or None for the side of a filled shape, which draws
    none."""


@dataclass(frozen=True)
class Fill:
    """A filled rectangle."""

    x0: float
    y0: float
    x1: float
    y1: float
    color: str
    """Hex RGB."""


def find_rules(drawings: list[dict], config: LayoutConfig) -> list[Rule]:
    """Thin horizontal lines drawn on the page."""
    rules = []
    for drawing in drawings:
        rect = drawing["rect"]
        if rect.width < config.min_rule_length or rect.height > config.max_rule_thickness:
            continue
        stroke = drawing.get("width") or 0.0
        thickness = max(rect.height, stroke, 0.25)
        rgb = drawing.get("color") or drawing.get("fill")
        rules.append(Rule(rect.x0, rect.x1, (rect.y0 + rect.y1) / 2, thickness, _hex_rgb(rgb)))
    return rules


def find_edges(drawings: list[dict], config: LayoutConfig) -> tuple[list[Edge], list[Edge]]:
    """Every straight vertical and horizontal stroke on the page, which outline
    tables and draw their borders."""
    vertical: list[Edge] = []
    horizontal: list[Edge] = []
    for drawing in drawings:
        stroke = drawing.get("color")
        line = Border(drawing.get("width") or 0.0, _hex_rgb(stroke)) if stroke else None
        for item in drawing["items"]:
            if item[0] == "l":
                p1, p2 = item[1], item[2]
                if abs(p1.x - p2.x) <= 1.0:
                    vertical.append(Edge(p1.x, min(p1.y, p2.y), max(p1.y, p2.y), line))
                elif abs(p1.y - p2.y) <= 1.0:
                    horizontal.append(Edge(p1.y, min(p1.x, p2.x), max(p1.x, p2.x), line))
            elif item[0] == "re":
                rect = item[1]
                thin = Border(
                    max(min(rect.width, rect.height), drawing.get("width") or 0.0),
                    _hex_rgb(stroke or drawing.get("fill")),
                )
                if rect.width <= config.max_edge_thickness:
                    vertical.append(Edge((rect.x0 + rect.x1) / 2, rect.y0, rect.y1, thin))
                elif rect.height <= config.max_edge_thickness:
                    horizontal.append(Edge((rect.y0 + rect.y1) / 2, rect.x0, rect.x1, thin))
                elif line is not None:
                    vertical += [
                        Edge(rect.x0, rect.y0, rect.y1, line),
                        Edge(rect.x1, rect.y0, rect.y1, line),
                    ]
                    horizontal += [
                        Edge(rect.y0, rect.x0, rect.x1, line),
                        Edge(rect.y1, rect.x0, rect.x1, line),
                    ]
    return vertical, horizontal


def find_fills(drawings: list[dict], config: LayoutConfig) -> list[Fill]:
    """Filled rectangles too thick to be lines, in the order they are
    painted."""
    fills = []
    for drawing in drawings:
        color = drawing.get("fill")
        if not color or len(color) < 3:
            continue
        for item in drawing["items"]:
            rect = item[1] if item[0] == "re" else None
            if rect is None or min(rect.width, rect.height) <= config.max_edge_thickness:
                continue
            fills.append(Fill(rect.x0, rect.y0, rect.x1, rect.y1, hex_color(color)))
    return fills


def apply_underlines(spans: list[Span], rules: list[Rule]) -> list[Rule]:
    """Mark spans that have a rule drawn just under them as underlined, and
    return the rules that are not underlines."""
    remaining = []
    for rule in rules:
        hits = [
            s
            for s in spans
            if s.baseline - 1.0 <= rule.y <= s.y1 + 0.3 * s.size
            and overlap(s.x0, s.x1, rule.x0, rule.x1) >= 0.5 * (s.x1 - s.x0)
        ]
        covered = sum(s.x1 - s.x0 for s in hits)
        if hits and rule.x1 - rule.x0 <= covered + 0.5 * max(s.size for s in hits):
            for span in hits:
                span.underline = True
        else:
            remaining.append(rule)
    return remaining


def _hex_rgb(rgb: tuple[float, ...] | None) -> str | None:
    """Hex RGB of a line's color, or None for black (or no color)."""
    if not rgb or len(rgb) < 3:
        return None
    color = hex_color(rgb)
    return None if color == "000000" else color


def hex_color(rgb: tuple[float, ...]) -> str:
    r, g, b = (round(max(0.0, min(1.0, c)) * 255) for c in rgb[:3])
    return f"{r:02X}{g:02X}{b:02X}"
