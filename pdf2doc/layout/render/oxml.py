"""WordprocessingML elements that python-docx has no API for."""

from __future__ import annotations

from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Pt
from docx.text.paragraph import Paragraph

from pdf2doc.layout.geometry import Box
from pdf2doc.layout.model import Border, Rule

_COMPATIBILITY = "http://schemas.openxmlformats.org/markup-compatibility/2006"
_SHAPES = "http://schemas.microsoft.com/office/word/2010/wordprocessingShape"

# Word rejects documents whose pPr/tblPr/tcPr/sectPr children are out of schema order, so
# hand-built elements are inserted before whichever of these already exist.
_PPR_AFTER_BORDER = (
    "w:shd", "w:tabs", "w:suppressAutoHyphens", "w:kinsoku", "w:wordWrap",
    "w:overflowPunct", "w:topLinePunct", "w:autoSpaceDE", "w:autoSpaceDN", "w:bidi",
    "w:adjustRightInd", "w:snapToGrid", "w:spacing", "w:ind", "w:contextualSpacing",
    "w:mirrorIndents", "w:suppressOverlap", "w:jc", "w:textDirection", "w:textAlignment",
    "w:textboxTightWrap", "w:outlineLvl", "w:divId", "w:cnfStyle", "w:rPr", "w:sectPr",
    "w:pPrChange",
)  # fmt: skip
_SECTPR_AFTER_NUMBERING = (
    "w:cols", "w:formProt", "w:vAlign", "w:noEndnote", "w:titlePg", "w:textDirection",
    "w:bidi", "w:rtlGutter", "w:docGrid", "w:printerSettings", "w:sectPrChange",
)  # fmt: skip
_PPR_AFTER_CONTEXTUAL = _PPR_AFTER_BORDER[_PPR_AFTER_BORDER.index("w:mirrorIndents") :]
_RPR_AFTER_SPACING = (
    "w:w", "w:kern", "w:position", "w:sz", "w:szCs", "w:highlight", "w:u", "w:effect",
    "w:bdr", "w:shd", "w:fitText", "w:vertAlign", "w:rtl", "w:cs", "w:em", "w:lang",
    "w:eastAsianLayout", "w:specVanish", "w:oMath",
)  # fmt: skip
_RPR_AFTER_SHADING = _RPR_AFTER_SPACING[_RPR_AFTER_SPACING.index("w:fitText") :]
_TBLPR_AFTER_INDENT = (
    "w:tblBorders", "w:shd", "w:tblLayout", "w:tblCellMar", "w:tblLook", "w:tblCaption",
    "w:tblDescription", "w:tblPrChange",
)  # fmt: skip
_TBLPR_AFTER_CELL_MARGINS = _TBLPR_AFTER_INDENT[_TBLPR_AFTER_INDENT.index("w:tblLook") :]
_TCPR_AFTER_BORDERS = (
    "w:shd", "w:noWrap", "w:tcMar", "w:textDirection", "w:tcFitText", "w:vAlign",
    "w:hideMark", "w:headers", "w:cellIns", "w:cellDel", "w:cellMerge", "w:tcPrChange",
)  # fmt: skip
_TCPR_AFTER_SHADING = _TCPR_AFTER_BORDERS[_TCPR_AFTER_BORDERS.index("w:noWrap") :]
_TCPR_AFTER_DIRECTION = _TCPR_AFTER_BORDERS[_TCPR_AFTER_BORDERS.index("w:tcFitText") :]


def page_number_field(run) -> None:
    """Make Word replace the run's text, and keep replacing it, with the number
    of the page it is on."""
    text = run._r[-1]
    instruction = OxmlElement("w:instrText")
    instruction.set(qn("xml:space"), "preserve")
    instruction.text = " PAGE "
    for element in (_field_mark("begin"), instruction, _field_mark("separate")):
        text.addprevious(element)
    text.addnext(_field_mark("end"))


def _field_mark(kind: str):
    element = OxmlElement("w:fldChar")
    element.set(qn("w:fldCharType"), kind)
    return element


def restart_page_numbers(section, number: int | None) -> None:
    """Number the section's pages from number, or go on from the section before
    if it is None."""
    properties = section._sectPr
    for element in properties.findall(qn("w:pgNumType")):
        properties.remove(element)
    if number is not None:
        element = OxmlElement("w:pgNumType")
        element.set(qn("w:start"), str(number))
        properties.insert_element_before(element, *_SECTPR_AFTER_NUMBERING)


def bottom_border(paragraph, rule: Rule, space: float) -> None:
    """Draw rule as the paragraph's bottom border, space points below its text."""
    border = OxmlElement("w:bottom")
    border.set(qn("w:val"), "single")
    border.set(qn("w:sz"), _eighths(rule.thickness))
    border.set(qn("w:space"), str(round(space)))
    border.set(qn("w:color"), rule.color or "auto")
    borders = OxmlElement("w:pBdr")
    borders.append(border)
    paragraph._p.get_or_add_pPr().insert_element_before(borders, *_PPR_AFTER_BORDER)


def disable_contextual_spacing(paragraph) -> None:
    """Keep the paragraph's own spacing even next to paragraphs of the same style."""
    element = OxmlElement("w:contextualSpacing")
    element.set(qn("w:val"), "0")
    paragraph._p.get_or_add_pPr().insert_element_before(element, *_PPR_AFTER_CONTEXTUAL)


def character_spacing(run, points: float) -> None:
    """Add points of space after each character of the run; negative condenses."""
    element = OxmlElement("w:spacing")
    element.set(qn("w:val"), str(round(points * 20)))
    run._r.get_or_add_rPr().insert_element_before(element, *_RPR_AFTER_SPACING)


def text_shading(run, color: str) -> None:
    """Fill the background of the run with color (hex RGB)."""
    run._r.get_or_add_rPr().insert_element_before(_shading(color), *_RPR_AFTER_SHADING)


def cell_text_direction(cell, value: str) -> None:
    """Turn the cell's text to read vertically, e.g. "btLr" (bottom-to-top) or
    "tbRl" (top-to-bottom)."""
    element = OxmlElement("w:textDirection")
    element.set(qn("w:val"), value)
    cell._tc.get_or_add_tcPr().insert_element_before(element, *_TCPR_AFTER_DIRECTION)


def cell_borders(tc, sides: dict[str, Border | None]) -> None:
    """Draw a line along each side of the cell element tc ("top", "left",
    "bottom" or "right") that has a Border."""
    borders = OxmlElement("w:tcBorders")
    for side in ("top", "left", "bottom", "right"):
        border = sides.get(side)
        if border is None:
            continue
        element = OxmlElement(f"w:{side}")
        element.set(qn("w:val"), "single")
        element.set(qn("w:sz"), _eighths(border.width))
        element.set(qn("w:space"), "0")
        element.set(qn("w:color"), border.color or "auto")
        borders.append(element)
    if len(borders):
        tc.get_or_add_tcPr().insert_element_before(borders, *_TCPR_AFTER_BORDERS)


def cell_shading(tc, color: str) -> None:
    """Fill the background of the cell element tc with color (hex RGB)."""
    tc.get_or_add_tcPr().insert_element_before(_shading(color), *_TCPR_AFTER_SHADING)


def set_table_indent(table, indent: float) -> None:
    element = OxmlElement("w:tblInd")
    element.set(qn("w:w"), str(round(indent * 20)))
    element.set(qn("w:type"), "dxa")
    table._tbl.tblPr.insert_element_before(element, *_TBLPR_AFTER_INDENT)


def remove_cell_margins(table) -> None:
    """Let cell text run from edge to edge, so it sits where the cell is."""
    margins = OxmlElement("w:tblCellMar")
    for side in ("w:left", "w:right"):
        element = OxmlElement(side)
        element.set(qn("w:w"), "0")
        element.set(qn("w:type"), "dxa")
        margins.append(element)
    table._tbl.tblPr.insert_element_before(margins, *_TBLPR_AFTER_CELL_MARGINS)


def anchored(
    inline,
    x: float,
    y: float,
    gap_left: float = 0.0,
    gap_right: float = 0.0,
    wrap: bool = True,
):
    """Turn inline (a picture's wp:inline) into a wp:anchor placed x, y points
    from the page's top-left corner, with text wrapping square around it and
    kept gap_left and gap_right points away from its sides. Without wrap the
    picture lies over the page and moves no text."""
    wrapping = '<wp:wrapSquare wrapText="bothSides"/>' if wrap else "<wp:wrapNone/>"
    shape_id = inline.docPr.get("id")
    anchor = parse_xml(
        f'<wp:anchor {nsdecls("wp")} distT="0" distB="0" distL="{Pt(gap_left)}"'
        f' distR="{Pt(gap_right)}" simplePos="0" relativeHeight="{shape_id}" behindDoc="0"'
        ' locked="0" layoutInCell="1" allowOverlap="1">'
        '<wp:simplePos x="0" y="0"/>'
        f'<wp:positionH relativeFrom="page"><wp:posOffset>{Pt(x)}</wp:posOffset></wp:positionH>'
        f'<wp:positionV relativeFrom="page"><wp:posOffset>{Pt(y)}</wp:posOffset></wp:positionV>'
        '<wp:effectExtent l="0" t="0" r="0" b="0"/>'
        f"{wrapping}"
        "</wp:anchor>"
    )
    # wp:extent comes after the positions; docPr, the frame properties and the
    # graphic after the wrapping, as the schema orders them.
    anchor.insert(3, inline.extent)
    anchor.extend(list(inline))
    return anchor


def add_text_box(paragraph, box: Box, direction: str) -> Paragraph:
    """Add a text box over box, in points from the page's top-left corner, that moves
    no text, and return the empty paragraph in it. direction is how its text reads:
    "vert270" upwards or "vert" downwards."""
    x0, y0, x1, y1 = box
    width, height = Pt(max(1.0, x1 - x0)), Pt(max(1.0, y1 - y0))
    shape_id = paragraph.part.next_id
    choice = parse_xml(
        f'<mc:AlternateContent xmlns:mc="{_COMPATIBILITY}" xmlns:wps="{_SHAPES}"'
        f' {nsdecls("w", "wp", "a")}><mc:Choice Requires="wps"><w:drawing>'
        '<wp:anchor distT="0" distB="0" distL="0" distR="0" simplePos="0"'
        f' relativeHeight="{shape_id}" behindDoc="0" locked="0" layoutInCell="1"'
        ' allowOverlap="1"><wp:simplePos x="0" y="0"/>'
        f'<wp:positionH relativeFrom="page"><wp:posOffset>{Pt(x0)}</wp:posOffset></wp:positionH>'
        f'<wp:positionV relativeFrom="page"><wp:posOffset>{Pt(y0)}</wp:posOffset></wp:positionV>'
        f'<wp:extent cx="{width}" cy="{height}"/><wp:effectExtent l="0" t="0" r="0" b="0"/>'
        f'<wp:wrapNone/><wp:docPr id="{shape_id}" name="Text Box {shape_id}"/>'
        f'<wp:cNvGraphicFramePr/><a:graphic><a:graphicData uri="{_SHAPES}"><wps:wsp>'
        '<wps:cNvSpPr txBox="1"/><wps:spPr>'
        f'<a:xfrm><a:off x="0" y="0"/><a:ext cx="{width}" cy="{height}"/></a:xfrm>'
        '<a:prstGeom prst="rect"><a:avLst/></a:prstGeom><a:noFill/><a:ln><a:noFill/></a:ln>'
        "</wps:spPr><wps:txbx><w:txbxContent><w:p/></w:txbxContent></wps:txbx>"
        f'<wps:bodyPr vert="{direction}" lIns="0" tIns="0" rIns="0" bIns="0"/>'
        "</wps:wsp></a:graphicData></a:graphic></wp:anchor></w:drawing></mc:Choice>"
        "</mc:AlternateContent>"
    )
    paragraph.add_run()._r.append(choice)
    (inside,) = choice.iter(qn("w:p"))
    return Paragraph(inside, paragraph)


def _shading(color: str):
    element = OxmlElement("w:shd")
    element.set(qn("w:val"), "clear")
    element.set(qn("w:color"), "auto")
    element.set(qn("w:fill"), color)
    return element


def _eighths(points: float) -> str:
    """A line width in the eighths of a point Word stores, within its limits."""
    return str(min(96, max(2, round(points * 8))))


def half_point(size: float) -> float:
    """Round a font size to the half points Word stores."""
    return round(size * 2) / 2
