"""Paragraphs, their runs of formatted text, and hyperlinks."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, replace
from itertools import groupby

from docx.enum.text import WD_COLOR_INDEX, WD_LINE_SPACING, WD_PARAGRAPH_ALIGNMENT, WD_TAB_ALIGNMENT
from docx.opc.constants import RELATIONSHIP_TYPE
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Pt, RGBColor

from pdf2doc.layout.config import LayoutConfig
from pdf2doc.layout.model import (
    HYPHENS,
    SCRIPT_SCALE,
    BodyFont,
    FloatingPicture,
    Paragraph,
    Row,
    Span,
)
from pdf2doc.layout.render.graphics import render_floating
from pdf2doc.layout.render.oxml import (
    bottom_border,
    character_spacing,
    disable_contextual_spacing,
    half_point,
    page_number_field,
    text_shading,
)

_ALIGNMENT = {
    "left": WD_PARAGRAPH_ALIGNMENT.LEFT,
    "center": WD_PARAGRAPH_ALIGNMENT.CENTER,
    "right": WD_PARAGRAPH_ALIGNMENT.RIGHT,
    "justify": WD_PARAGRAPH_ALIGNMENT.JUSTIFY,
}
_TAB_ALIGNMENT = {
    "left": WD_TAB_ALIGNMENT.LEFT,
    "center": WD_TAB_ALIGNMENT.CENTER,
    "right": WD_TAB_ALIGNMENT.RIGHT,
}

_HIGHLIGHTS = {
    "000000": WD_COLOR_INDEX.BLACK,
    "0000FF": WD_COLOR_INDEX.BLUE,
    "00FFFF": WD_COLOR_INDEX.TURQUOISE,
    "00FF00": WD_COLOR_INDEX.BRIGHT_GREEN,
    "FF00FF": WD_COLOR_INDEX.PINK,
    "FF0000": WD_COLOR_INDEX.RED,
    "FFFF00": WD_COLOR_INDEX.YELLOW,
    "000080": WD_COLOR_INDEX.DARK_BLUE,
    "008080": WD_COLOR_INDEX.TEAL,
    "008000": WD_COLOR_INDEX.GREEN,
    "800080": WD_COLOR_INDEX.VIOLET,
    "800000": WD_COLOR_INDEX.DARK_RED,
    "808000": WD_COLOR_INDEX.DARK_YELLOW,
    "808080": WD_COLOR_INDEX.GRAY_50,
    "C0C0C0": WD_COLOR_INDEX.GRAY_25,
}
"""The colors Word's highlighter has. Text on any other color is shaded instead,
which looks the same."""


@dataclass(frozen=True)
class _Style:
    family: str
    size: float
    bold: bool
    italic: bool
    color: str | None
    underline: bool
    strike: bool
    highlight: str | None
    superscript: bool
    subscript: bool
    spacing: float
    is_page_number: bool


@dataclass(frozen=True)
class _Piece:
    """The text of one span, and what separates it from the text before it."""

    separator: str
    text: str
    span: Span
    ends_word: bool = True
    """False if a hyphen after the text, or at its end, goes on into the next row."""


def render_paragraph(container, block: Paragraph, body: BodyFont, config: LayoutConfig) -> None:
    """Add block to container (the document, a table cell, a header, or a footer)."""
    paragraph = container.add_paragraph(style="List Bullet" if block.is_bullet else None)
    fmt = paragraph.paragraph_format
    fmt.space_before = Pt(block.space_before)
    fmt.space_after = Pt(0)
    fmt.line_spacing = Pt(block.line_pitch)
    fmt.line_spacing_rule = WD_LINE_SPACING.EXACTLY
    fmt.widow_control = False
    if block.is_bullet or block.left_indent:
        fmt.left_indent = Pt(block.left_indent)
    if block.right_indent:
        fmt.right_indent = Pt(block.right_indent)
    if block.is_bullet or block.first_line_indent:
        fmt.first_line_indent = Pt(block.first_line_indent)
    if block.alignment != "left":
        fmt.alignment = _ALIGNMENT[block.alignment]
    if block.page_break_before:
        fmt.page_break_before = True
    for tab in block.tab_stops:
        fmt.tab_stops.add_tab_stop(Pt(tab.position), _TAB_ALIGNMENT[tab.align])

    _write_text(paragraph, block.rows, body, config)

    if block.is_bullet:
        disable_contextual_spacing(paragraph)
    if block.border is not None:
        bottom_border(paragraph, block.border, block.border_space)


def render_runs(paragraph, spans: list[Span], body: BodyFont) -> None:
    """Add each span to paragraph as a styled run, for text that is not laid
    out as horizontal rows (a rotated label)."""
    for span in spans:
        if span.text:
            _add_run(paragraph, span.text, _style(span, span.font.family), body, None)


def _write_text(paragraph, rows: list[Row], body: BodyFont, config: LayoutConfig) -> None:
    pieces = _pieces(rows, body, config)
    for floating, items in groupby(pieces, key=lambda piece: isinstance(piece, FloatingPicture)):
        if floating:
            for picture in items:
                render_floating(paragraph, picture)
            continue
        for link, group in groupby(items, key=lambda piece: piece[2]):
            target = _hyperlink(paragraph, link) if link else None
            for style, runs in groupby(group, key=lambda piece: piece[1]):
                _add_run(paragraph, "".join(text for text, _, _ in runs), style, body, target)


def _pieces(rows: list[Row], body: BodyFont, config: LayoutConfig):
    """Yield (text, style, link) for every piece of text and every separator
    between them. A row's floating pictures come just before its first text, so
    each is anchored on the line beside it."""
    previous: _Piece | None = None
    for row in rows:
        families = _row_families(row, body)
        floats = row.floats
        for piece in _row_pieces(row, previous, config):
            span = piece.span
            if previous is not None and piece.separator:
                before = previous.span
                family = families.get(id(before), body.family)
                link = before.link if before.link == span.link else None
                yield piece.separator, _separator_style(before, span, family), link
            yield from floats
            floats = []
            if piece.text:
                yield piece.text, _style(span, families[id(span)]), span.link
            previous = piece
        yield from floats


def plain_text(rows: list[Row], config: LayoutConfig) -> str:
    """The text of a paragraph's rows, as render_paragraph writes it."""
    text = ""
    previous: _Piece | None = None
    for row in rows:
        for piece in _row_pieces(row, previous, config):
            text += piece.separator + piece.text
            previous = piece
    return text


def _row_pieces(row: Row, previous: _Piece | None, config: LayoutConfig) -> Iterator[_Piece]:
    """The row's text, span by span, with the spaces and tabs that the PDF
    expressed only as gaps between spans. previous is the last piece of the
    paragraph's rows above, or None if there is none. The last piece has no text
    if it was only the hyphen of a word that the next row joins."""
    visible = [span for span in row.segments[-1].spans if span.text.strip()]
    for seg_index, segment in enumerate(row.segments):
        for span_index, span in enumerate(segment.spans):
            text = span.text
            if span_index == 0:
                text = text.lstrip()
            if span_index == len(segment.spans) - 1:
                text = text.rstrip()
            if not text:
                continue

            separator = ""
            if previous is not None:
                if span_index == 0 and seg_index > 0:
                    separator = "\t"
                elif span_index == 0:
                    is_open = not previous.ends_word or previous.text.endswith(" ")
                    separator = "" if is_open else " "
                elif _needs_space(previous, span, text, config):
                    separator = " "
            is_split = text.endswith(tuple(HYPHENS))
            if is_split and row.joins_next and span is visible[-1]:
                text = text[:-1]
            previous = _Piece(separator, text, span, ends_word=not is_split)
            yield previous


def _row_families(row: Row, body: BodyFont) -> dict[int, str]:
    """Font family per span; symbol-font glyphs borrow their neighbour's."""
    spans = [span for segment in row.segments for span in segment.spans]
    text_families = [s.font.family for s in spans if not s.font.is_symbol]
    fallback = text_families[0] if text_families else body.family
    families: dict[int, str] = {}
    last = fallback
    for span in spans:
        if not span.font.is_symbol:
            last = span.font.family
        families[id(span)] = last
    return families


def _needs_space(previous: _Piece, span: Span, text: str, config: LayoutConfig) -> bool:
    if previous.text.endswith((" ", "\t")) or text.startswith(" "):
        return False
    return span.is_apart_from(previous.span, config.word_gap)


def _separator_style(previous: Span, span: Span, family: str) -> _Style:
    """The style of the space between two spans: that of previous, but struck
    through or highlighted only if both are."""
    return replace(
        _style(previous, family),
        strike=previous.strike and span.strike,
        highlight=previous.highlight if previous.highlight == span.highlight else None,
        is_page_number=False,
    )


def _style(span: Span, family: str) -> _Style:
    is_script = span.superscript or span.subscript
    return _Style(
        family=family,
        size=half_point(span.size / SCRIPT_SCALE if is_script else span.size),
        bold=span.font.bold,
        italic=span.font.italic,
        color=span.color,
        underline=span.underline,
        strike=span.strike,
        highlight=span.highlight,
        superscript=span.superscript,
        subscript=span.subscript,
        spacing=round(span.spacing * 20) / 20,
        is_page_number=span.is_page_number,
    )


def _add_run(paragraph, text: str, style: _Style, body: BodyFont, hyperlink) -> None:
    run = paragraph.add_run(text)
    font = run.font
    if style.family != body.family:
        font.name = style.family
        rfonts = run._r.get_or_add_rPr().get_or_add_rFonts()
        rfonts.set(qn("w:eastAsia"), style.family)
        rfonts.set(qn("w:cs"), style.family)
    if style.size != half_point(body.size):
        font.size = Pt(style.size)
    if style.bold:
        font.bold = True
    if style.italic:
        font.italic = True
    if style.color:
        font.color.rgb = RGBColor.from_string(style.color)
    if style.underline:
        font.underline = True
    if style.strike:
        font.strike = True
    if style.highlight in _HIGHLIGHTS:
        font.highlight_color = _HIGHLIGHTS[style.highlight]
    elif style.highlight:
        text_shading(run, style.highlight)
    if style.superscript:
        font.superscript = True
    if style.subscript:
        font.subscript = True
    if style.spacing:
        character_spacing(run, style.spacing)
    if style.is_page_number:
        page_number_field(run)
    if hyperlink is not None:
        hyperlink.append(run._r)


def _hyperlink(paragraph, url: str):
    relationship_id = paragraph.part.relate_to(url, RELATIONSHIP_TYPE.HYPERLINK, is_external=True)
    hyperlink = OxmlElement("w:hyperlink")
    hyperlink.set(qn("r:id"), relationship_id)
    paragraph._p.append(hyperlink)
    return hyperlink
