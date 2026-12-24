"""Text spans, split where their style, links, or marks change."""

from __future__ import annotations

import math
from collections.abc import Iterator
from dataclasses import replace
from itertools import groupby

import pymupdf

from pdf2doc.layout.config import LayoutConfig
from pdf2doc.layout.extract.letters import Letter, read_letters
from pdf2doc.layout.extract.marks import TextMarks
from pdf2doc.layout.fonts import FLAG_SUPERSCRIPT, FontInfo, clean_text, resolve_font
from pdf2doc.layout.model import RotatedLine, Span

LINK_MARKER = "(link)"

_TEXT_FLAGS = pymupdf.TEXTFLAGS_DICT & ~pymupdf.TEXT_PRESERVE_LIGATURES

Link = tuple[pymupdf.Rect, str]


def uri_links(page: pymupdf.Page) -> list[Link]:
    """The page's web links, as (area, url), where they are on the displayed page."""
    return [
        (pymupdf.Rect(link["from"]), link["uri"])
        for link in page.get_links()
        if link.get("kind") == pymupdf.LINK_URI and link.get("uri")
    ]


def text_blocks(page: pymupdf.Page) -> list[dict]:
    """The page's text and image blocks as PyMuPDF extracts them, with the box
    of every character. An image block's "source" is the image as MuPDF draws it."""
    textpage = page.get_textpage(flags=_TEXT_FLAGS)
    blocks = page.get_text("rawdict", flags=_TEXT_FLAGS, textpage=textpage)["blocks"]
    sources = list(textpage.this)
    for block in blocks:
        if block["type"] == 1:
            block["source"] = sources[block["number"]].i_image()
    return blocks


def upright_spans(blocks: list[dict]) -> list[dict]:
    """The extracted spans of horizontal text among blocks."""
    return [
        raw
        for block in blocks
        if block["type"] == 0
        for line in block["lines"]
        if _rotation(line["dir"]) == 0
        for raw in line["spans"]
    ]


def read_text(
    blocks: list[dict],
    links: list[Link],
    marks: TextMarks,
    char_spacings: set[float],
    config: LayoutConfig,
) -> tuple[list[Span], list[Span], list[dict], list[RotatedLine]]:
    """Return the upright text spans, the icon-font spans, the image blocks, and
    the lines of rotated text among blocks. char_spacings are the values the page
    sets (see letters.read_char_spacings)."""
    spans: list[Span] = []
    icons: list[Span] = []
    images: list[dict] = []
    rotated: list[RotatedLine] = []
    for block in blocks:
        if block["type"] == 1:
            images.append(block)
            continue
        for line in block["lines"]:
            rotation = _rotation(line["dir"])
            if rotation == 0:
                letters = read_letters(line, char_spacings, config)
                for span in _spans(letters, links, marks, config):
                    (icons if span.font.is_icon else spans).append(span)
            else:
                rotated_line = _rotated_line(line, rotation)
                if rotated_line is not None:
                    rotated.append(rotated_line)
    return spans, icons, images, rotated


def _rotation(direction: tuple[float, float]) -> int:
    """The line's text angle snapped to 0, 90, 180, or 270 degrees
    counterclockwise. Text at an odd angle snaps to the nearest of these so it
    is kept rather than dropped."""
    angle = math.degrees(math.atan2(direction[1], direction[0]))
    return (-round(angle / 90) * 90) % 360


def _rotated_line(line: dict, rotation: int) -> RotatedLine | None:
    """One line of rotated text, with the spans that carry its glyphs."""
    spans = [s for raw in line["spans"] if (s := _rotated_span(raw, rotation)) is not None]
    if not spans:
        return None
    x0, y0, x1, y1 = line["bbox"]
    return RotatedLine(spans=spans, rotation=rotation, x0=x0, y0=y0, x1=x1, y1=y1)


def _rotated_span(raw: dict, rotation: int) -> Span | None:
    font = resolve_font(raw["font"], raw["flags"])
    text = "".join(char["c"] for char in raw["chars"])
    if not font.is_icon:
        text = clean_text(text)
    if not text.strip():
        return None
    color = raw["color"]
    return Span(
        text=text,
        x0=raw["bbox"][0],
        y0=raw["bbox"][1],
        x1=raw["bbox"][2],
        y1=raw["bbox"][3],
        baseline=raw["origin"][1],
        size=raw["size"],
        font=font,
        color=f"{color:06X}" if color else None,
        superscript=bool(raw["flags"] & FLAG_SUPERSCRIPT),
        rotation=rotation,
    )


def link_markers(
    spans: list[Span], icons: list[Span], links: list[Link], config: LayoutConfig
) -> list[Span]:
    """Links whose only content is an icon would vanish with the icon, so they
    get a short text marker in the surrounding font instead."""
    linked = {span.link for span in spans if span.link}
    markers = []
    for rect, uri in links:
        if uri in linked:
            continue
        icon = next(
            (i for i in icons if rect.contains(pymupdf.Point(i.center_x, i.center_y))), None
        )
        if icon is not None:
            host = _nearest_text_font(spans, icon, config)
            markers.append(replace(icon, text=f" {LINK_MARKER}", font=host, link=uri))
            linked.add(uri)
    return markers


def _spans(
    letters: list[Letter], links: list[Link], marks: TextMarks, config: LayoutConfig
) -> Iterator[Span]:
    """Build spans from one line's letters, split wherever the style, a link, or
    a mark on the text starts or ends."""
    for _, same_source in groupby(letters, key=lambda letter: id(letter.source)):
        group = list(same_source)
        raw = group[0].source
        on_span = marks.on(raw, config)

        def style(letter: Letter, raw=raw, on_span=on_span) -> tuple:
            return (
                _link_at(letter.center, (raw["bbox"][1] + raw["bbox"][3]) / 2, links),
                on_span.strikes_at(letter.center),
                on_span.highlight_at(letter.center),
                letter.spacing,
            )

        for (link, strike, highlight, spacing), piece in groupby(group, key=style):
            span = _span(raw, list(piece))
            span.link, span.strike, span.highlight = link, strike, highlight
            span.spacing = spacing
            yield from _keep(span)


def _span(raw: dict, letters: list[Letter]) -> Span:
    """A span of some of the letters of the extracted span raw."""
    color = raw["color"]
    return Span(
        text="".join(letter.text for letter in letters),
        x0=letters[0].x0,
        y0=raw["bbox"][1],
        x1=letters[-1].x1,
        y1=raw["bbox"][3],
        baseline=raw["origin"][1],
        size=raw["size"],
        font=resolve_font(raw["font"], raw["flags"]),
        color=f"{color:06X}" if color else None,
        superscript=bool(raw["flags"] & FLAG_SUPERSCRIPT),
    )


def _keep(span: Span) -> list[Span]:
    if not span.font.is_icon:
        span.text = clean_text(span.text)
    return [span] if span.text.strip() else []


def _link_at(x: float, y: float, links: list[Link]) -> str | None:
    return next((uri for rect, uri in links if rect.contains(pymupdf.Point(x, y))), None)


def _nearest_text_font(spans: list[Span], target: Span, config: LayoutConfig) -> FontInfo:
    same_row = [
        s
        for s in spans
        if abs(s.baseline - target.baseline) <= config.row_baseline_tolerance * s.size
    ]
    pool = same_row or spans
    if not pool:
        return replace(target.font, family="Arial", is_icon=False)
    nearest = min(pool, key=lambda s: abs(s.center_x - target.center_x))
    return replace(nearest.font, bold=False, italic=False)
