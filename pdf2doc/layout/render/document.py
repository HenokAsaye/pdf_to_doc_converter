"""The document as a whole: defaults, fonts, page geometry, and block order."""

from __future__ import annotations

from io import BytesIO
from typing import BinaryIO
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from docx import Document
from docx.enum.section import WD_ORIENT, WD_SECTION
from docx.opc.constants import RELATIONSHIP_TYPE
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import qn
from docx.shared import Pt
from docx.text.paragraph import Paragraph as WordParagraph
from lxml import etree

from pdf2doc.errors import PageErrors
from pdf2doc.layout.config import LayoutConfig
from pdf2doc.layout.model import (
    Block,
    BodyFont,
    ColumnsBlock,
    DocumentInfo,
    DocumentSetup,
    Margins,
    PageLayout,
    Paragraph,
    PictureBlock,
    RotatedTextBlock,
    RuleBlock,
    Section,
    TableBlock,
)
from pdf2doc.layout.render.graphics import render_page_image, render_picture, render_rule
from pdf2doc.layout.render.headers import HeaderWriter
from pdf2doc.layout.render.oxml import half_point
from pdf2doc.layout.render.rotated import render_label, render_rotated
from pdf2doc.layout.render.spacer import space_above
from pdf2doc.layout.render.table import render_columns, render_table
from pdf2doc.layout.render.text import render_paragraph

# Fixed zip entry metadata, so output does not depend on the clock or the OS.
_ZIP_TIMESTAMP = (1980, 1, 1, 0, 0, 0)
_ZIP_SYSTEM_UNIX = 3
_ZIP_FILE_MODE = 0o600 << 16


def render(
    sections: list[Section], setup: DocumentSetup, output: str | BinaryIO, config: LayoutConfig
) -> None:
    """Build the .docx for the analyzed sections and save it to output, a path
    or a writable binary stream. If any page cannot be written, raise PageErrors
    naming every such page, and save nothing."""
    document = Document()
    _set_defaults(document, setup.body)
    _set_properties(document, setup.info)
    _add_font_hints(document, setup.font_classes)

    errors: dict[int, Exception] = {}
    position = 0
    headers = HeaderWriter(document, sections, setup.body, config)
    for index, section in enumerate(sections):
        word_section = document.sections[0] if index == 0 else _add_section(document)
        try:
            headers.write(word_section, section)
        except Exception as exc:
            # Whatever Word cannot show is on all these pages.
            errors.update(
                {position + n: exc for n, page in enumerate(section.pages) if page.blocks}
            )
        for number, page in enumerate(section.pages):
            if number == 0:
                _set_geometry(word_section, (page.width, page.height), section.margins)
            try:
                breaks = number > 0 and page.break_before
                _render_page(document, page, breaks, setup.body, section.margins, config)
            except Exception as exc:
                errors[position] = exc
            position += 1
    if errors:
        raise PageErrors(errors)

    body_element = document.element.body
    if len(body_element) < 2 or body_element[-2].tag == qn("w:tbl"):
        document.add_paragraph()
    _save(document, output)


def _add_section(document):
    """Start a new section on the next page. python-docx ends the section before
    with an empty paragraph, which would spill onto a page of its own after a
    full one, so the last paragraph of its text ends it instead if it can."""
    section = document.add_section(WD_SECTION.NEW_PAGE)
    end = document.element.body[-2]
    last = end.getprevious()
    if last is not None and last.tag == qn("w:p") and not last.xpath("w:pPr/w:sectPr"):
        last.set_sectPr(end.pPr.find(qn("w:sectPr")))
        end.getparent().remove(end)
    return section


def _render_page(
    document,
    page: PageLayout,
    break_before: bool,
    body: BodyFont,
    margins: Margins,
    config: LayoutConfig,
) -> None:
    if page.image is not None:
        render_page_image(document, page.image, break_before)
        return
    start = len(document.element.body) - 1  # The last element is the section.
    if break_before and page.blocks:
        page.blocks[0].page_break_before = True
    elif not page.blocks and page.break_before:  # a blank page
        document.add_paragraph().paragraph_format.page_break_before = break_before or None
    for block in page.blocks:
        _render_block(document, block, body, margins, config)
    if page.labels:
        _render_labels(document, page, start, body)


def _render_labels(document, page: PageLayout, start: int, body: BodyFont) -> None:
    """Add the page's labels to a paragraph on it: the first of those written after
    the first start elements of the document, or a tiny one of their own."""
    written = list(document.element.body)[start:]
    anchor = next((item for item in written if item.tag == qn("w:p")), None)
    if anchor is None:
        space_above(document, 1.0, False)
        paragraph = document.paragraphs[-1]
    else:
        paragraph = WordParagraph(anchor, document)
    for line in page.labels:
        render_label(paragraph, line, body)


def _render_block(
    document, block: Block, body: BodyFont, margins: Margins, config: LayoutConfig
) -> None:
    if isinstance(block, Paragraph):
        render_paragraph(document, block, body, config)
    elif isinstance(block, TableBlock):
        render_table(document, block, body, margins, config)
    elif isinstance(block, PictureBlock):
        render_picture(document, block)
    elif isinstance(block, RuleBlock):
        render_rule(document, block)
    elif isinstance(block, RotatedTextBlock):
        render_rotated(document, block, body, config)
    elif isinstance(block, ColumnsBlock):
        render_columns(document, block, body, margins, config)


def _set_defaults(document, body: BodyFont) -> None:
    styles = document.styles.element
    for rfonts in styles.xpath("w:docDefaults/w:rPrDefault/w:rPr/w:rFonts"):
        for attribute in ("w:asciiTheme", "w:hAnsiTheme", "w:eastAsiaTheme", "w:cstheme"):
            rfonts.attrib.pop(qn(attribute), None)
        for attribute in ("w:ascii", "w:hAnsi", "w:eastAsia", "w:cs"):
            rfonts.set(qn(attribute), body.family)
    for spacing in styles.xpath("w:docDefaults/w:pPrDefault/w:pPr/w:spacing"):
        spacing.set(qn("w:after"), "0")
        spacing.set(qn("w:line"), "240")
        spacing.set(qn("w:lineRule"), "auto")

    normal = document.styles["Normal"]
    normal.font.name = body.family
    normal.font.size = Pt(half_point(body.size))


def _set_properties(document, info: DocumentInfo) -> None:
    """Replace python-docx's template properties with the PDF's own."""
    properties = document.core_properties
    properties.title = info.title
    properties.author = info.author
    properties.subject = info.subject
    properties.keywords = info.keywords
    properties.comments = ""
    properties.last_modified_by = ""
    element = properties._element
    if info.created is not None:
        properties.created = info.created
    else:
        element._remove_created()
    if info.modified is not None:
        properties.modified = info.modified
    else:
        element._remove_modified()


def _add_font_hints(document, font_classes: dict[str, str]) -> None:
    """Declare each font's family class in fontTable.xml. python-docx exposes
    this part only as raw bytes, so it is parsed, extended, and re-serialized."""
    part = document.part.part_related_by(RELATIONSHIP_TYPE.FONT_TABLE)
    fonts = parse_xml(part.blob)
    declared = {font.get(qn("w:name")) for font in fonts.iterchildren(qn("w:font"))}
    for family, font_class in sorted(font_classes.items()):
        if family in declared:
            continue
        font = OxmlElement("w:font")
        font.set(qn("w:name"), family)
        family_class = OxmlElement("w:family")
        family_class.set(qn("w:val"), font_class)
        pitch = OxmlElement("w:pitch")
        pitch.set(qn("w:val"), "fixed" if font_class == "modern" else "variable")
        font.append(family_class)
        font.append(pitch)
        fonts.append(font)
    part._blob = etree.tostring(fonts, xml_declaration=True, encoding="UTF-8", standalone=True)


def _set_geometry(section, size: tuple[float, float], margins: Margins) -> None:
    width, height = size
    section.orientation = WD_ORIENT.LANDSCAPE if width > height else WD_ORIENT.PORTRAIT
    section.page_width = Pt(width)
    section.page_height = Pt(height)
    section.left_margin = Pt(margins.left)
    section.right_margin = Pt(margins.right)
    section.top_margin = Pt(margins.top)
    section.bottom_margin = Pt(margins.bottom)
    section.header_distance = Pt(min(margins.top, margins.header))
    section.footer_distance = Pt(min(margins.bottom, margins.footer))


def _save(document, output: str | BinaryIO) -> None:
    """Save with a fixed timestamp on every zip entry, so the same input
    always produces byte-identical output."""
    buffer = BytesIO()
    document.save(buffer)
    with ZipFile(buffer) as source, ZipFile(output, "w") as target:
        for item in source.infolist():
            entry = ZipInfo(item.filename, date_time=_ZIP_TIMESTAMP)
            entry.compress_type = ZIP_DEFLATED
            entry.create_system = _ZIP_SYSTEM_UNIX
            entry.external_attr = _ZIP_FILE_MODE
            target.writestr(entry, source.read(item.filename))
