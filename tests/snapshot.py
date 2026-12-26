"""Describe a .docx as plain text, so changes to converted output show up as a
readable diff in review."""

from __future__ import annotations

from docx import Document
from docx.oxml.ns import qn
from docx.shared import Emu
from docx.table import Table
from docx.text.hyperlink import Hyperlink
from docx.text.paragraph import Paragraph
from docx.text.run import Run


def describe_docx(path: str) -> str:
    document = Document(path)
    lines = [_properties(document)]
    for section in document.sections:
        lines.append(
            f"section {_pt(section.page_width)}x{_pt(section.page_height)} "
            f"margins L{_pt(section.left_margin)} R{_pt(section.right_margin)} "
            f"T{_pt(section.top_margin)} B{_pt(section.bottom_margin)}"
        )
        lines.extend(_headers(section))
    normal = document.styles["Normal"].font
    lines.append(f"body font {normal.name} {_pt(normal.size)}")
    lines.append("")
    for item in document.iter_inner_content():
        lines.extend(_describe(item, indent=""))
    return "\n".join(lines) + "\n"


def _headers(section) -> list[str]:
    """The headers and footers the section defines, with their distance from the
    edge of the page, and where its page numbers start if they start anew."""
    lines = [f"  pages from {n}" for n in section._sectPr.xpath("w:pgNumType/@w:start")]
    names = ["header", "footer", "even_page_header", "even_page_footer"]
    if section.different_first_page_header_footer:
        names += ["first_page_header", "first_page_footer"]
    for name in names:
        part = getattr(section, name)
        if not part.is_linked_to_previous:
            distance = section.header_distance if "header" in name else section.footer_distance
            lines.append(f"  {name} at {_pt(distance)}")
            for item in part.iter_inner_content():
                lines.extend(_describe(item, indent="    "))
    return lines


def _describe(item: Paragraph | Table, indent: str) -> list[str]:
    if isinstance(item, Table):
        return _table(item, indent)
    return _paragraph(item, indent)


def _properties(document) -> str:
    props = document.core_properties
    return f"properties title={props.title!r} author={props.author!r}"


def _paragraph(paragraph: Paragraph, indent: str) -> list[str]:
    fmt = paragraph.paragraph_format
    attributes = []
    if paragraph.style.name != "Normal":
        attributes.append(f"style={paragraph.style.name!r}")
    if fmt.alignment is not None:
        attributes.append(f"align={fmt.alignment.name.lower()}")
    if fmt.left_indent is not None:
        attributes.append(f"indent={_pt(fmt.left_indent)}")
    if fmt.right_indent is not None:
        attributes.append(f"right={_pt(fmt.right_indent)}")
    if fmt.first_line_indent is not None:
        attributes.append(f"first={_pt(fmt.first_line_indent)}")
    if fmt.space_before:
        attributes.append(f"before={_pt(fmt.space_before)}")
    if fmt.line_spacing is not None and fmt.line_spacing_rule is not None:
        attributes.append(f"line={_pt(fmt.line_spacing)}")
    if fmt.page_break_before:
        attributes.append("page-break")
    tabs = [f"{tab.alignment.name.lower()}@{_pt(tab.position)}" for tab in fmt.tab_stops]
    if tabs:
        attributes.append(f"tabs={','.join(tabs)}")
    border = _bottom_border(paragraph)
    if border:
        attributes.append(border)

    lines = [f"{indent}P {' '.join(attributes)}".rstrip()]
    for content in paragraph.iter_inner_content():
        if isinstance(content, Hyperlink):
            for run in content.runs:
                lines.append(f"{indent}  {_run(run)} link={content.url}")
        else:
            lines.append(f"{indent}  {_run(content)}")
    return lines


def _run(run: Run) -> str:
    drawing = next(run._r.iter(qn("w:drawing")), None)
    if drawing is not None:
        return _picture(drawing)
    font = run.font
    attributes = [repr(run.text)]
    for instruction in run._r.findall(qn("w:instrText")):
        attributes.append(f"field={instruction.text.strip()}")
    for name in ("bold", "italic", "underline", "strike", "superscript", "subscript"):
        if getattr(font, name):
            attributes.append(name)
    if font.highlight_color:
        attributes.append(f"highlight={font.highlight_color.name.lower()}")
    for shading in run._r.xpath("w:rPr/w:shd"):
        attributes.append(f"shade={shading.get(qn('w:fill'))}")
    for spacing in run._r.xpath("w:rPr/w:spacing"):
        attributes.append(f"spacing={int(spacing.get(qn('w:val'))) / 20:g}")
    if font.name:
        attributes.append(f"font={font.name}")
    if font.size:
        attributes.append(f"size={_pt(font.size)}")
    if font.color is not None and font.color.rgb is not None:
        attributes.append(f"color={font.color.rgb}")
    return " ".join(attributes)


def _picture(drawing) -> str:
    anchor = drawing.find(qn("wp:anchor"))
    if anchor is None:
        extent = drawing.find(f"{qn('wp:inline')}/{qn('wp:extent')}")
        width, height = (_pt(Emu(int(extent.get(side)))) for side in ("cx", "cy"))
        return f"[picture {width}x{height}]"
    x, y = (
        _pt(Emu(int(anchor.find(f"{qn(f'wp:{axis}')}/{qn('wp:posOffset')}").text)))
        for axis in ("positionH", "positionV")
    )
    texts = [text.text for text in anchor.iter(qn("w:t"))]
    if texts:
        (turn,) = (item.get("vert") for item in anchor.iter() if item.tag.endswith("}bodyPr"))
        return f"[text box at {x},{y} {turn} {''.join(texts)!r}]"
    gaps = (_pt(Emu(int(anchor.get(side)))) for side in ("distL", "distR"))
    return f"[floating picture at {x},{y} wrap L{next(gaps)} R{next(gaps)}]"


def _bottom_border(paragraph: Paragraph) -> str | None:
    ppr = paragraph._p.pPr
    bottom = None if ppr is None else ppr.find(f"{qn('w:pBdr')}/{qn('w:bottom')}")
    if bottom is None:
        return None
    size = int(bottom.get(qn("w:sz"))) / 8
    return f"border=bottom:{size:g}pt+{bottom.get(qn('w:space'))}"


def _table(table: Table, indent: str) -> list[str]:
    widths = [_pt(cell.width) for cell in table.rows[0].cells]
    drawn = table._tbl.xpath(".//w:tcBorders")
    borders = "" if drawn else " borderless"
    lines = [f"{indent}TABLE {len(table.rows)}x{len(table.columns)} widths={widths}{borders}"]
    for row_index, row in enumerate(table.rows):
        for col_index, cell in enumerate(row.cells):
            style = f"{_cell_style(cell)}{_cell_direction(cell)}"
            lines.append(f"{indent}  cell {row_index},{col_index}{style}")
            for item in cell.iter_inner_content():
                lines.extend(_describe(item, indent + "    "))
    return lines


def _cell_style(cell) -> str:
    """The cell's lines as side, width, and color if not black (e.g.
    "T2#000099"), and its shading."""
    ppr = cell._tc.tcPr
    if ppr is None:
        return ""
    text = ""
    borders = ppr.find(qn("w:tcBorders"))
    if borders is not None:
        sides = []
        for side in borders:
            name = side.tag.rsplit("}", 1)[1][0].upper()
            color = side.get(qn("w:color"))
            sides.append(f"{name}{int(side.get(qn('w:sz'))) / 8:g}" + _color(color))
        text += " lines=" + ",".join(sides)
    shading = ppr.find(qn("w:shd"))
    if shading is not None:
        text += f" shade={shading.get(qn('w:fill'))}"
    return text


def _color(color: str | None) -> str:
    return "" if color in (None, "auto") else f"#{color}"


def _cell_direction(cell) -> str:
    ppr = cell._tc.tcPr
    direction = None if ppr is None else ppr.find(qn("w:textDirection"))
    return "" if direction is None else f" dir={direction.get(qn('w:val'))}"


def _pt(length) -> str:
    if length is None:
        return "none"
    if isinstance(length, float):
        return f"{length:g}x"
    return f"{round(length.pt, 1):g}"
