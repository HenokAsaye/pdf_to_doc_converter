"""Data passed between the layout steps.

extract produces PageContent; analyze turns it into a PageLayout of blocks;
render writes PageLayouts to a .docx. All coordinates are PDF points with the
origin at the top-left of the page.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import datetime
from typing import TypeAlias

from pdf2doc.layout.fonts import FontInfo

DESCENT = 0.21
"""Fraction of the font size that text reaches below the baseline."""
LINE_DESCENT = 0.2
"""Fraction of a line's exact height that is below the baseline, whatever the font
and its size."""
SCRIPT_SCALE = 2 / 3
"""Size Word draws superscript and subscript text at, as a fraction of its font size."""
DEFAULT_PITCH = 1.2
"""Line pitch (x font size) of a single line whose spacing the PDF cannot show."""
CELL_PADDING = 5.4
"""Word's default left and right table cell padding."""
MAX_BORDER_SPACE = 31.0
"""Largest gap Word allows between a paragraph and its border."""
RULE_LINE = 1.0
"""Line height of the empty paragraph that carries a standalone rule."""
DEFAULT_EDGE_DISTANCE = 18.0
"""Distance from the page's edge to a header or footer the PDF does not have."""
HYPHENS = "-\u2010"
"""Characters that can split a word at the end of a line."""


# Extraction


@dataclass
class Span:
    """A run of text with uniform formatting at a known position."""

    text: str
    x0: float
    y0: float
    x1: float
    y1: float
    baseline: float
    size: float
    font: FontInfo
    color: str | None
    superscript: bool = False
    subscript: bool = False
    link: str | None = None
    underline: bool = False
    strike: bool = False
    highlight: str | None = None
    """Hex RGB of the color behind the text, or None for none."""
    spacing: float = 0.0
    """Points added after each character: the PDF's own character spacing, or
    what makes recognized text as wide as in the scan."""
    rotation: int = 0
    """Text angle in degrees, counterclockwise: 0 is upright, 90 reads
    bottom-to-top, 270 reads top-to-bottom, 180 is upside down."""
    is_page_number: bool = False
    """Whether text is the page's number in a header or footer, which Word
    fills in itself."""

    @property
    def center_x(self) -> float:
        return (self.x0 + self.x1) / 2

    @property
    def center_y(self) -> float:
        return (self.y0 + self.y1) / 2

    def is_apart_from(self, previous: Span, word_gap: float) -> bool:
        """Whether the gap after previous, on the same line, is a space. word_gap
        is the narrowest one (x font size)."""
        return self.x0 - previous.x1 > word_gap * min(previous.size, self.size)


@dataclass
class Rule:
    """A thin horizontal line drawn on the page."""

    x0: float
    x1: float
    y: float
    thickness: float
    color: str | None

    @property
    def y0(self) -> float:
        return self.y

    @property
    def y1(self) -> float:
        return self.y


@dataclass
class Picture:
    """A raster image placed on the page."""

    x0: float
    y0: float
    x1: float
    y1: float
    data: bytes


@dataclass
class FloatingPicture:
    """A picture with text beside it, placed at its PDF position so the text
    wraps around it instead of moving below it."""

    picture: Picture
    gap_left: float = 0.0
    """Space kept free between the picture and text on its left."""
    gap_right: float = 0.0
    """Space kept free between the picture and text on its right."""


@dataclass(frozen=True)
class Border:
    """A line drawn along one side of a table cell."""

    width: float
    color: str | None
    """Hex RGB, or None for black."""


@dataclass
class TableCell:
    """One (possibly merged) cell of a table."""

    row: int
    col: int
    row_span: int
    col_span: int
    x0: float
    y0: float
    x1: float
    y1: float
    spans: list[Span] = field(default_factory=list)
    rotation: int = 0
    """Set when the cell's text is vertical, so it is drawn reading in that
    direction (see Span.rotation); 0 is the usual horizontal cell."""
    top: Border | None = None
    left: Border | None = None
    bottom: Border | None = None
    right: Border | None = None
    """The lines drawn along the cell's sides; None where the PDF draws none."""
    shading: str | None = None
    """Hex RGB of the cell's background, or None for none."""
    tables: list[TableBox] = field(default_factory=list)
    """Tables drawn inside the cell. Their text is not among spans."""


@dataclass
class TableBox:
    """A table: grid edges and its cells."""

    x0: float
    y0: float
    x1: float
    y1: float
    col_edges: list[float]
    row_edges: list[float]
    cells: list[TableCell]

    def line_above(self, row: int) -> float:
        """The width of the line along the top of row, which takes that much height in
        Word. The edges of rows are at the middle of their lines."""
        return max((c.top.width for c in self.cells if c.row == row and c.top), default=0.0)

    @property
    def line_below(self) -> float:
        """The width of the line along the bottom of the table."""
        rows = len(self.row_edges) - 1
        ends = (c.bottom for c in self.cells if c.row + c.row_span == rows)
        return max((line.width for line in ends if line), default=0.0)

    def all_cells(self) -> Iterator[TableCell]:
        """Every cell, including those of the tables inside cells."""
        for cell in self.cells:
            yield cell
            for table in cell.tables:
                yield from table.all_cells()


@dataclass
class RotatedLine:
    """One line of text rotated off horizontal, with its bounding box. The
    spans share a rotation (90, 180, or 270 degrees counterclockwise)."""

    spans: list[Span]
    rotation: int
    x0: float
    y0: float
    x1: float
    y1: float


@dataclass
class PageContent:
    """Everything extracted from one page."""

    width: float
    height: float
    spans: list[Span]
    rules: list[Rule]
    pictures: list[Picture]
    tables: list[TableBox]
    rotated: list[RotatedLine] = field(default_factory=list)
    from_ocr: bool = False
    """Whether the text was read from the page's image by OCR."""
    turn: int = 0
    """Degrees the page was turned clockwise to make the text OCR read upright.
    Everything here is placed on the turned page."""
    image: Picture | None = None
    """The whole page as one picture, set instead of the rest when the page could
    not be converted."""

    def all_spans(self) -> Iterator[Span]:
        """Every span of upright text, and those inside table cells."""
        yield from self.spans
        for table in self.tables:
            for cell in table.all_cells():
                yield from cell.spans


TableRows: TypeAlias = list[list[str | None]]
"""A table's rows of cell text. Slots covered by a merged cell, other than its
top-left one, are None."""


@dataclass(frozen=True)
class PageFailure:
    """Stands in for the content of a page that could not be extracted."""

    reason: str


@dataclass(frozen=True)
class PageCounts:
    """How many pages were converted, where their text came from, and which
    pages could not be converted."""

    converted: int
    """Pages converted, not counting the failed ones."""
    ocr: int = 0
    """How many of the converted pages were read by OCR."""
    failed: tuple[int, ...] = ()
    """0-based indexes of the pages that could not be converted, in order."""


# Analysis


@dataclass
class Segment:
    """Spans on one row that read as a single run of text."""

    spans: list[Span]

    @property
    def x0(self) -> float:
        return self.spans[0].x0

    @property
    def x1(self) -> float:
        return self.spans[-1].x1

    @property
    def text(self) -> str:
        return "".join(s.text for s in self.spans)


@dataclass
class Row:
    """One visual line of text, split into horizontally separated segments."""

    segments: list[Segment]
    baseline: float
    size: float
    bullet: Span | None = None
    floats: list[FloatingPicture] = field(default_factory=list)
    """Pictures anchored where this row starts: the row is the first line of
    text beside them."""
    joins_next: bool = False
    """Whether the row ends with a hyphen that only splits a word, which is left
    out so that the word is whole again with the next row."""

    @property
    def x0(self) -> float:
        return self.segments[0].x0

    @property
    def x1(self) -> float:
        return self.segments[-1].x1

    @property
    def text(self) -> str:
        return " ".join(seg.text for seg in self.segments)


@dataclass
class TabStop:
    position: float
    align: str


@dataclass
class Paragraph:
    rows: list[Row]
    is_bullet: bool
    alignment: str = "left"
    left_indent: float = 0.0
    right_indent: float = 0.0
    first_line_indent: float = 0.0
    tab_stops: list[TabStop] = field(default_factory=list)
    line_pitch: float = 0.0
    space_before: float = 0.0
    border: Rule | None = None
    border_space: float = 0.0
    page_break_before: bool = False

    @property
    def size(self) -> float:
        return self.rows[0].size

    @property
    def first_baseline(self) -> float:
        return self.rows[0].baseline

    @property
    def last_baseline(self) -> float:
        return self.rows[-1].baseline

    @property
    def top(self) -> float:
        return self.first_baseline - (1 - LINE_DESCENT) * self.line_pitch

    @property
    def height(self) -> float:
        extra = self.border_space + self.border.thickness if self.border else 0.0
        return len(self.rows) * self.line_pitch + extra


@dataclass
class TableBlock:
    table: TableBox
    cells: dict[tuple[int, int], list[Paragraph | TableBlock]]
    """Each cell's paragraphs and the tables inside it, from top to bottom."""
    space_before: float = 0.0
    page_break_before: bool = False
    bordered: bool = True
    """False for a table the PDF set out by aligning its text, without
    drawing a grid."""

    @property
    def top(self) -> float:
        return self.table.y0 - self.table.line_above(0) / 2

    @property
    def height(self) -> float:
        return self.table.y1 + self.table.line_below / 2 - self.top


@dataclass
class PictureBlock:
    picture: Picture
    left_indent: float
    beside: list[Picture] = field(default_factory=list)
    """Pictures to the right of picture on the same line, from left to right."""
    space_before: float = 0.0
    page_break_before: bool = False

    @property
    def pictures(self) -> list[Picture]:
        return [self.picture, *self.beside]

    @property
    def top(self) -> float:
        return min(picture.y0 for picture in self.pictures)

    @property
    def height(self) -> float:
        return max(picture.y1 for picture in self.pictures) - self.top


@dataclass
class RuleBlock:
    rule: Rule
    left_indent: float
    right_indent: float
    space_before: float = 0.0
    page_break_before: bool = False

    @property
    def top(self) -> float:
        return self.rule.y - RULE_LINE

    @property
    def height(self) -> float:
        return RULE_LINE + self.rule.thickness


@dataclass
class RotatedTextBlock:
    """A line of rotated text, placed at its position with the glyphs turned to
    read in the PDF's direction."""

    line: RotatedLine
    left_indent: float
    space_before: float = 0.0
    page_break_before: bool = False

    @property
    def top(self) -> float:
        return self.line.y0

    @property
    def height(self) -> float:
        return self.line.y1 - self.line.y0


@dataclass
class Column:
    """One column of a ColumnsBlock, between x0 and x1 on the page."""

    x0: float
    x1: float
    blocks: list[Block]


@dataclass
class ColumnsBlock:
    """Text set in side-by-side columns, from y0 down to y1. Each column is
    read to its end before the next one, and keeps its place beside the
    others."""

    columns: list[Column]
    y0: float
    y1: float
    space_before: float = 0.0
    page_break_before: bool = False

    @property
    def top(self) -> float:
        return self.y0

    @property
    def height(self) -> float:
        return self.y1 - self.y0


Block = Paragraph | TableBlock | PictureBlock | RuleBlock | RotatedTextBlock | ColumnsBlock


@dataclass
class PageLayout:
    width: float
    height: float
    blocks: list[Block]
    labels: list[RotatedLine] = field(default_factory=list)
    """Vertical text beside everything else on the page. It is placed on the page
    by itself, so it takes no room among blocks."""
    break_before: bool = True
    image: Picture | None = None
    """The whole page as one picture, when it could not be converted; blocks is
    then empty."""
    header_end: float = 0.0
    """How far the page's header reaches down from its top; 0 without one."""
    footer_end: float = 0.0
    """How far the page's footer reaches up from its bottom; 0 without one."""
    continued: Paragraph | None = None
    """The end of a paragraph that starts on the page before. That paragraph
    holds these rows too, and blocks leaves them out."""


# Document


@dataclass(frozen=True)
class Margins:
    left: float
    right: float
    top: float
    bottom: float
    header: float = DEFAULT_EDGE_DISTANCE
    """Distance from the top of the page to the header."""
    footer: float = DEFAULT_EDGE_DISTANCE
    """Distance from the bottom of the page to the footer."""


@dataclass
class HeaderFooter:
    """What a Word header or footer holds."""

    blocks: list[Paragraph | RuleBlock] = field(default_factory=list)
    pictures: list[Picture] = field(default_factory=list)
    """Placed at their position on the page, without moving the text."""

    def __bool__(self) -> bool:
        return bool(self.blocks or self.pictures)


@dataclass
class PageFrame:
    """The header and footer around the body of a page."""

    header: HeaderFooter = field(default_factory=HeaderFooter)
    footer: HeaderFooter = field(default_factory=HeaderFooter)


@dataclass
class Section:
    """Consecutive pages of one size with the same header and footer, which
    become one Word section with its own page size and margins."""

    pages: list[PageLayout]
    margins: Margins
    frame: PageFrame = field(default_factory=PageFrame)
    first_frame: PageFrame | None = None
    """Header and footer of the first page, if it differs from the others."""
    even_frame: PageFrame | None = None
    """Header and footer of even-numbered pages, if they differ from odd ones;
    frame then holds those of odd-numbered pages."""
    first_number: int | None = None
    """Number of the first page, if it does not follow the section before."""


@dataclass(frozen=True)
class BodyFont:
    family: str
    size: float


@dataclass(frozen=True)
class DocumentInfo:
    """Document properties carried over from the PDF's metadata."""

    title: str = ""
    author: str = ""
    subject: str = ""
    keywords: str = ""
    created: datetime | None = None
    modified: datetime | None = None


@dataclass(frozen=True)
class DocumentSetup:
    """Document-wide settings the renderer applies to every page.

    font_classes maps each font family to Word's family class ("swiss",
    "roman", "modern"), so Word picks a similar fallback when it is missing.
    """

    body: BodyFont
    font_classes: dict[str, str]
    info: DocumentInfo = DocumentInfo()
