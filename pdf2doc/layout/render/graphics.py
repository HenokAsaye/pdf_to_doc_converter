"""Pictures and standalone horizontal rules."""

from __future__ import annotations

from io import BytesIO

from docx.enum.text import WD_LINE_SPACING
from docx.image.exceptions import UnrecognizedImageError
from docx.shared import Pt

from pdf2doc.layout.model import RULE_LINE, FloatingPicture, Picture, PictureBlock, RuleBlock
from pdf2doc.layout.render.oxml import anchored, bottom_border


def render_picture(document, block: PictureBlock) -> None:
    paragraph = document.add_paragraph()
    fmt = paragraph.paragraph_format
    fmt.space_before = Pt(block.space_before)
    fmt.space_after = Pt(0)
    if block.left_indent:
        fmt.left_indent = Pt(block.left_indent)
    if block.page_break_before:
        fmt.page_break_before = True
    start = block.picture.x0 - block.left_indent
    for picture in block.pictures:
        if picture is not block.picture:
            fmt.tab_stops.add_tab_stop(Pt(picture.x0 - start))
            paragraph.add_run("\t")
        try:
            shape = paragraph.add_run().add_picture(
                BytesIO(picture.data),
                width=Pt(picture.x1 - picture.x0),
                height=Pt(picture.y1 - picture.y0),
            )
        except UnrecognizedImageError:
            continue
        for side in ("distT", "distB", "distL", "distR"):
            shape._inline.set(side, "0")  # LibreOffice leaves a gap when these are missing.


def render_floating(paragraph, floating: FloatingPicture) -> None:
    """Add floating's picture to paragraph, at its PDF position on the page."""
    picture = floating.picture
    try:
        inline = paragraph.part.new_pic_inline(
            BytesIO(picture.data),
            width=Pt(picture.x1 - picture.x0),
            height=Pt(picture.y1 - picture.y0),
        )
    except UnrecognizedImageError:
        return
    anchor = anchored(inline, picture.x0, picture.y0, floating.gap_left, floating.gap_right)
    paragraph.add_run()._r.add_drawing(anchor)


def render_page_image(document, picture: Picture, page_break_before: bool) -> None:
    """Cover the page with a picture of it. The picture is anchored to the page
    instead of set in line, where a picture as tall as the page leaves no room
    for the line's own descent and spills onto a blank page."""
    paragraph = document.add_paragraph()
    if page_break_before:
        paragraph.paragraph_format.page_break_before = True
    render_fixed(paragraph, picture)


def render_fixed(paragraph, picture: Picture) -> None:
    """Add picture to paragraph at its PDF position, without moving any text."""
    inline = paragraph.part.new_pic_inline(
        BytesIO(picture.data),
        width=Pt(picture.x1 - picture.x0),
        height=Pt(picture.y1 - picture.y0),
    )
    anchor = anchored(inline, picture.x0, picture.y0, wrap=False)
    paragraph.add_run()._r.add_drawing(anchor)


def render_rule(document, block: RuleBlock) -> None:
    paragraph = document.add_paragraph()
    fmt = paragraph.paragraph_format
    fmt.space_before = Pt(block.space_before)
    fmt.space_after = Pt(0)
    fmt.line_spacing = Pt(RULE_LINE)
    fmt.line_spacing_rule = WD_LINE_SPACING.EXACTLY
    if block.left_indent:
        fmt.left_indent = Pt(block.left_indent)
    if block.right_indent:
        fmt.right_indent = Pt(block.right_indent)
    if block.page_break_before:
        fmt.page_break_before = True
    bottom_border(paragraph, block.rule, 0.0)
