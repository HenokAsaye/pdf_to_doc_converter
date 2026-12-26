"""Read what a .docx holds, straight from its XML, so that both libraries' files
are read by the same rules whichever Word features they use."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path

from docx import Document
from docx.oxml.ns import qn
from lxml import etree

_EMU_PER_POINT = 12700
_VML_IMAGE = "{urn:schemas-microsoft-com:vml}imagedata"
_FALLBACK = "{http://schemas.openxmlformats.org/markup-compatibility/2006}Fallback"
_SPACES = {qn("w:tab"), qn("w:br"), qn("w:cr")}


@dataclass(frozen=True)
class Cell:
    row: int
    column: int
    rows: int
    columns: int
    text: str


@dataclass(frozen=True)
class Block:
    """A paragraph with text."""

    text: str
    table: int | None = None
    """Index in Output.tables of the innermost table the paragraph is in."""


@dataclass
class Output:
    """What a .docx holds."""

    blocks: list[Block] = field(default_factory=list)
    """The paragraphs of the body in reading order, including those in tables."""
    tables: list[list[Cell]] = field(default_factory=list)
    pictures: list[tuple[float, float]] = field(default_factory=list)
    """Width and height in points."""
    running: list[str] = field(default_factory=list)
    """Paragraphs of the Word headers and footers."""


def read_docx(path: Path) -> Output:
    document = Document(path)
    output = Output()
    _read_blocks(document.element.body, None, output)
    for part in _header_parts(document):
        output.running += [text for p in part.iter(qn("w:p")) if (text := _text(p))]
    return output


def _header_parts(document) -> Iterator[etree._Element]:
    for relation in document.part.rels.values():
        if relation.reltype.endswith(("/header", "/footer")):
            yield relation.target_part.element


def _read_blocks(parent: etree._Element, table: int | None, output: Output) -> None:
    for element in parent:
        if element.tag == qn("w:p"):
            if text := _text(element):
                output.blocks.append(Block(text, table))
            output.pictures += _pictures(element)
            for box in _text_boxes(element):
                _read_blocks(box, table, output)
        elif element.tag == qn("w:tbl"):
            _read_table(element, output)
        elif element.tag == qn("w:sdt"):
            _read_blocks(element.find(qn("w:sdtContent")), table, output)


def _read_table(element: etree._Element, output: Output) -> None:
    index = len(output.tables)
    cells: list[Cell] = []
    output.tables.append(cells)
    for row, line in enumerate(element.iterchildren(qn("w:tr"))):
        column = 0
        for item in line.iterchildren(qn("w:tc")):
            columns, merge = _spans(item)
            if merge == "continue":
                _extend_upwards(cells, row, column)
            else:
                own = " ".join(filter(None, map(_text, item.iterchildren(qn("w:p")))))
                cells.append(Cell(row, column, 1, columns, own))
            _read_blocks(item, index, output)
            column += columns


def _spans(cell: etree._Element) -> tuple[int, str | None]:
    """How many columns cell takes, and whether it starts or continues a cell
    merged downwards."""
    properties = cell.find(qn("w:tcPr"))
    if properties is None:
        return 1, None
    span, merge = properties.find(qn("w:gridSpan")), properties.find(qn("w:vMerge"))
    columns = 1 if span is None else int(span.get(qn("w:val")))
    return columns, None if merge is None else merge.get(qn("w:val"), "continue")


def _extend_upwards(cells: list[Cell], row: int, column: int) -> None:
    for index, cell in enumerate(cells):
        if cell.column == column and cell.row + cell.rows == row:
            cells[index] = Cell(cell.row, column, cell.rows + 1, cell.columns, cell.text)


def _walk(element: etree._Element) -> Iterator[etree._Element]:
    """The elements in a paragraph, without its text boxes, or the copy of a shape
    kept for old versions of Word."""
    for child in element:
        if child.tag not in (_FALLBACK, qn("w:txbxContent")):
            yield child
            yield from _walk(child)


def _text(paragraph: etree._Element) -> str:
    pieces = []
    for element in _walk(paragraph):
        if element.tag == qn("w:t"):
            pieces.append(element.text or "")
        elif element.tag == qn("w:noBreakHyphen"):
            pieces.append("-")
        elif element.tag in _SPACES and element.getparent().tag == qn("w:r"):
            pieces.append(" ")
    return " ".join("".join(pieces).split())


def _text_boxes(paragraph: etree._Element) -> Iterator[etree._Element]:
    for box in paragraph.iter(qn("w:txbxContent")):
        if not any(parent.tag == _FALLBACK for parent in box.iterancestors()):
            yield box


def _pictures(paragraph: etree._Element) -> Iterator[tuple[float, float]]:
    for element in _walk(paragraph):
        if element.tag == qn("w:drawing") and element.find(f".//{qn('a:blip')}") is not None:
            extent = element.find(f".//{qn('wp:extent')}")
            yield tuple(int(extent.get(side)) / _EMU_PER_POINT for side in ("cx", "cy"))
        elif element.tag == _VML_IMAGE:
            yield _vml_size(element.getparent().get("style", ""))


def _vml_size(style: str) -> tuple[float, float]:
    entries = dict(entry.split(":", 1) for entry in style.split(";") if ":" in entry)
    width, height = (entries.get(side, "0").strip() for side in ("width", "height"))
    return tuple(float(side[:-2]) if side.endswith("pt") else 0.0 for side in (width, height))
