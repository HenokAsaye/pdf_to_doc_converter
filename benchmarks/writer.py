"""Draw a PDF and write down what is in it at the same time, so that what a
converter should find is known exactly."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from pathlib import Path

import pymupdf

Rows = Sequence[Sequence[str]]


@dataclass
class Truth:
    """What a perfect conversion of a document holds."""

    pages: int = 1
    flow: list[str] = field(default_factory=list)
    """The text in reading order: paragraphs, and tables cell by cell."""
    labels: list[str] = field(default_factory=list)
    """Text with no place of its own in the reading order: labels in charts and
    along the sides of the page."""
    running: list[str] = field(default_factory=list)
    """Headers and footers, once for every page they are on."""
    paragraphs: list[str] = field(default_factory=list)
    """Paragraphs, headings, list items, captions, and side labels."""
    tables: list[list[list[str]]] = field(default_factory=list)
    pictures: list[tuple[float, float]] = field(default_factory=list)
    """Width and height in points of each picture and chart."""


class Writer:
    """Writes a document from top to bottom, starting new pages as needed."""

    def __init__(
        self,
        paper: str = "letter",
        font: str = "helv",
        bold: str = "hebo",
        size: float = 11,
        margin: float = 72,
        running: Callable[[Writer], None] | None = None,
    ) -> None:
        self.document = pymupdf.open()
        self.truth = Truth()
        self.font, self.bold, self.size, self.margin = font, bold, size, margin
        self._paper = pymupdf.paper_rect(paper)
        self._running = running
        self.left, self.right = margin, self._paper.width - margin
        self.new_page()

    def new_page(self) -> None:
        self.page = self.document.new_page(width=self._paper.width, height=self._paper.height)
        self.truth.pages = self.document.page_count
        self.y = self.margin
        if self._running is not None:
            self._running(self)

    def save(self, path: Path) -> Truth:
        self.document.save(path, garbage=3, deflate=True, no_new_id=True)
        self.document.close()
        return self.truth

    def text(
        self, x: float, y: float, text: str, font: str = "", size: float = 0, rotate: int = 0
    ) -> None:
        """Draw text with its baseline starting at x, y, without recording it."""
        self.page.insert_text(
            (x, y), text, fontname=font or self.font, fontsize=size or self.size, rotate=rotate
        )

    def width(self, text: str, font: str = "", size: float = 0) -> float:
        return pymupdf.get_text_length(text, fontname=font or self.font, fontsize=size or self.size)

    def wrap(self, text: str, width: float, font: str = "", size: float = 0) -> list[str]:
        lines, line = [], ""
        for word in text.split():
            longer = f"{line} {word}".strip()
            if line and self.width(longer, font, size) > width:
                lines.append(line)
                line = word
            else:
                line = longer
        return [*lines, line]

    def heading(self, text: str, size: float = 15, centered: bool = False) -> None:
        self.y += size
        x = self.left
        if centered:
            x = (self.left + self.right - self.width(text, self.bold, size)) / 2
        self.text(x, self.y, text, self.bold, size)
        self.y += size * 0.7
        self._record(text)

    def paragraph(
        self, text: str, left: float = 0, right: float = 0, indent: float = 0, size: float = 0
    ) -> None:
        """Write text line by line, onto the next page if this one is full. left
        and right move the edges inwards."""
        size = size or self.size
        x0, x1 = self.left + left, self.right - right
        first, *_ = self.wrap(text, x1 - x0 - indent, size=size)
        rest = text[len(first) :].strip()
        lines = [first, *(self.wrap(rest, x1 - x0, size=size) if rest else [])]
        for index, line in enumerate(lines):
            if self.y + size * 1.3 > self._paper.height - self.margin:
                self.new_page()
            self.y += size * 1.3
            self.text(x0 + (indent if index == 0 else 0), self.y, line, size=size)
        self.y += size * 0.8
        self._record(text)

    def justified(self, text: str) -> None:
        """Write text with both edges straight. It has to fit on the page."""
        box = pymupdf.Rect(self.left, self.y, self.right, self._paper.height)
        unused = self.page.insert_textbox(
            box,
            text,
            fontname=self.font,
            fontsize=self.size,
            lineheight=1.3,
            align=pymupdf.TEXT_ALIGN_JUSTIFY,
        )
        if unused < self.margin:
            raise ValueError("The paragraph does not fit on the page.")
        self.y = box.y1 - unused + self.size * 0.8
        self._record(text)

    def items(self, items: Sequence[str], labels: Sequence[str] = (), left: float = 10) -> None:
        """Write a list, with bullets unless labels gives a number for each item."""
        for index, item in enumerate(items):
            # Character B7 of the Symbol font is a round bullet.
            label, font = (labels[index], self.font) if labels else ("\u00b7", "symb")
            self.text(self.left + left, self.y + self.size * 1.3, label, font)
            self.paragraph(item, left=left + 18)
            self.y -= self.size * 0.4
        self.y += self.size * 0.4

    def table(
        self,
        rows: Rows,
        widths: Sequence[float],
        lines: str = "all",
        numbers: Sequence[int] = (),
        shaded: bool = False,
    ) -> None:
        """Write a table with a bold first row. lines is "all", "rules" for a line
        above and below the first row and below the last, or "none". Columns in
        numbers are aligned right. Text wraps inside its cell."""
        xs = [self.left]
        for width in widths:
            xs.append(xs[-1] + width)
        pitch, padding = self.size * 1.25, 5 if lines == "all" else 3
        top, edges = self.y, [self.y]
        for index, row in enumerate(rows):
            font = self.bold if index == 0 else self.font
            cells = [
                self.wrap(text, width - 12, font) for text, width in zip(row, widths, strict=True)
            ]
            bottom = self.y + pitch * max(map(len, cells)) + 2 * padding
            if shaded and index == 0:
                self.page.draw_rect((xs[0], self.y, xs[-1], bottom), color=None, fill=(0.85,) * 3)
            for column, cell in enumerate(cells):
                for number, line in enumerate(cell):
                    x = xs[column] + 6
                    if column in numbers:
                        x = xs[column + 1] - 6 - self.width(line, font)
                    self.text(x, self.y + padding + self.size + number * pitch, line, font)
            self.y = bottom
            edges.append(bottom)
        for y in {"all": edges, "rules": [top, edges[1], self.y], "none": []}[lines]:
            self.page.draw_line((xs[0], y), (xs[-1], y), width=0.7)
        if lines == "all":
            for x in xs:
                self.page.draw_line((x, top), (x, self.y), width=0.7)
        self.y += self.size * 1.2
        self.record_table(rows)

    def record_table(self, rows: Rows) -> None:
        self.truth.tables.append([list(row) for row in rows])
        self.truth.flow += [text for row in rows for text in row if text]

    def picture(self, box: pymupdf.Rect, seed: int) -> None:
        self.page.insert_image(box, pixmap=_scene(seed, box.width / box.height))
        self.truth.pictures.append((box.width, box.height))

    def side_label(self, x: float, y: float, text: str, rotate: int) -> None:
        self.text(x, y, text, rotate=rotate)
        self.truth.labels.append(text)
        self.truth.paragraphs.append(text)

    def _record(self, text: str) -> None:
        self.truth.flow.append(text)
        self.truth.paragraphs.append(text)


def _scene(seed: int, ratio: float) -> pymupdf.Pixmap:
    """A landscape with a sun and hills, shaped width / height, in place of a photo."""
    width, height = 300 * ratio, 300
    with pymupdf.open() as document:
        page = document.new_page(width=width, height=height)
        for band in range(30):
            sky = (0.45 + band / 60, 0.65 + band / 100, 0.95)
            page.draw_rect((0, band * 10, width, band * 10 + 10), color=None, fill=sky)
        page.draw_circle(
            (width * (0.2 + 0.15 * seed % 0.6), 70), 32, color=None, fill=(1, 0.85, 0.3)
        )
        for index, green in enumerate((0.55, 0.42, 0.3)):
            base = 170 + 40 * index
            peak = width * ((0.3 * (index + seed)) % 1)
            hill = [(0, height), (0, base), (peak, base - 60), (width, base + 20), (width, height)]
            page.draw_polyline(hill, color=None, fill=(0.2, green, 0.25), closePath=True)
        return page.get_pixmap(dpi=110)
