"""Word headers and footers."""

from __future__ import annotations

from docx.enum.text import WD_LINE_SPACING
from docx.shared import Pt

from pdf2doc.layout.config import LayoutConfig
from pdf2doc.layout.model import BodyFont, HeaderFooter, Paragraph, Section
from pdf2doc.layout.render.graphics import render_fixed, render_rule
from pdf2doc.layout.render.oxml import restart_page_numbers
from pdf2doc.layout.render.text import render_paragraph


class HeaderWriter:
    """Writes the headers and footers of a document, section by section. One
    that is the same as in the section before stays linked to it, as Word
    calls it, so that editing one changes both."""

    def __init__(self, document, sections: list[Section], body: BodyFont, config: LayoutConfig):
        self._body = body
        self._config = config
        self._has_even = any(section.even_frame is not None for section in sections)
        document.settings.odd_and_even_pages_header_footer = self._has_even
        self._current: dict[str, HeaderFooter] = {}

    def write(self, word_section, section: Section) -> None:
        restart_page_numbers(word_section, section.first_number)
        word_section.different_first_page_header_footer = section.first_frame is not None
        frames = {"": section.frame}
        if section.first_frame is not None:
            frames["first_page_"] = section.first_frame
        if self._has_even:
            frames["even_page_"] = section.even_frame or section.frame
        for prefix, frame in frames.items():
            self._write_part(word_section, f"{prefix}header", frame.header)
            self._write_part(word_section, f"{prefix}footer", frame.footer)

    def _write_part(self, word_section, name: str, content: HeaderFooter) -> None:
        if content == self._current.get(name, HeaderFooter()):
            return
        self._current[name] = content
        part = getattr(word_section, name)
        part.is_linked_to_previous = False
        empty = part.paragraphs[0]
        for block in content.blocks:
            if isinstance(block, Paragraph):
                render_paragraph(part, block, self._body, self._config)
            else:
                render_rule(part, block)
        if content.blocks:
            empty._p.getparent().remove(empty._p)
        else:
            empty.paragraph_format.line_spacing = Pt(1)
            empty.paragraph_format.line_spacing_rule = WD_LINE_SPACING.EXACTLY
        for picture in content.pictures:
            render_fixed(part.paragraphs[0], picture)
