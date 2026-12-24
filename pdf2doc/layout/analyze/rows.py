"""Group spans into visual lines (rows) and split each line into segments."""

from __future__ import annotations

from dataclasses import replace

from pdf2doc.layout.config import LayoutConfig
from pdf2doc.layout.model import Row, Segment, Span

BULLETS = frozenset("•◦▪▫‣●○■□►▸▹–—-*·∙⁃✓✔➢➤")


def build_rows(spans: list[Span], config: LayoutConfig) -> list[Row]:
    """Group spans that share a baseline into rows, top to bottom."""
    groups: list[list[Span]] = []
    for span in sorted(spans, key=lambda s: (s.baseline, s.x0)):
        if groups and _same_row(groups[-1], span, config):
            groups[-1].append(span)
        else:
            groups.append([span])
    rows = (_make_row(group, config) for group in groups)
    return [row for row in rows if row is not None]


def _same_row(group: list[Span], span: Span, config: LayoutConfig) -> bool:
    anchor = max(group, key=lambda s: s.size)
    tolerance = config.row_baseline_tolerance * max(anchor.size, span.size)
    return abs(span.baseline - anchor.baseline) <= tolerance


def _make_row(spans: list[Span], config: LayoutConfig) -> Row | None:
    ordered = _dedupe(sorted(spans, key=lambda s: s.x0))
    bullet, ordered = _split_bullet(ordered)
    if not ordered:
        return None

    segments = [Segment([ordered[0]])]
    for span in ordered[1:]:
        last = segments[-1].spans[-1]
        if span.x0 - last.x1 > config.segment_gap * max(last.size, span.size):
            segments.append(Segment([span]))
        else:
            segments[-1].spans.append(span)

    anchor = max(ordered, key=lambda s: s.size)
    _mark_subscripts(ordered, anchor, config)
    return Row(segments, anchor.baseline, _dominant_size(ordered), bullet)


def _mark_subscripts(spans: list[Span], anchor: Span, config: LayoutConfig) -> None:
    """Mark the spans set smaller and lower than anchor, right beside other
    text of the line."""
    gap = config.subscript_gap * anchor.size
    for index, span in enumerate(spans):
        is_low = span.baseline - anchor.baseline >= config.min_subscript_drop * anchor.size
        is_small = span.size <= config.max_subscript_size * anchor.size
        follows = index > 0 and span.x0 - spans[index - 1].x1 <= gap
        leads = index + 1 < len(spans) and spans[index + 1].x0 - span.x1 <= gap
        if is_low and is_small and (follows or leads):
            span.subscript = True


def _dedupe(spans: list[Span]) -> list[Span]:
    """Drop text drawn twice at the same place (a common fake-bold trick)."""
    kept: list[Span] = []
    for span in spans:
        if kept and span.text == kept[-1].text and abs(span.x0 - kept[-1].x0) < 1.0:
            continue
        kept.append(span)
    return kept


def _split_bullet(spans: list[Span]) -> tuple[Span | None, list[Span]]:
    first = spans[0]
    stripped = first.text.lstrip()
    if not stripped or stripped[0] not in BULLETS:
        return None, spans
    rest_text = stripped[1:]
    if rest_text and not rest_text[0].isspace():
        return None, spans
    if not rest_text.strip():
        return (first, spans[1:]) if len(spans) > 1 else (None, spans)

    width_per_char = (first.x1 - first.x0) / max(len(first.text), 1)
    offset = len(first.text) - len(rest_text.lstrip())
    text_x0 = first.x0 + offset * width_per_char
    bullet = replace(first, text=stripped[0], x1=first.x0 + width_per_char)
    remainder = replace(first, text=rest_text.lstrip(), x0=text_x0)
    return bullet, [remainder, *spans[1:]]


def _dominant_size(spans: list[Span]) -> float:
    weight: dict[float, int] = {}
    for span in spans:
        key = round(span.size, 1)
        weight[key] = weight.get(key, 0) + len(span.text)
    return max(weight, key=weight.__getitem__)
