"""The documents of the benchmark, all drawn in code.

Each function draws one document and returns what is in it. To add a document,
write a function and list it in CORPUS under its type.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from pathlib import Path

import pymupdf

from benchmarks.prose import Prose
from benchmarks.writer import Truth, Writer
from examples.make_samples import scan

Builder = Callable[[Path], Truth]


def letter(path: Path) -> Truth:
    writer, prose = Writer(font="tiro", bold="tibo"), Prose(1)
    writer.heading("Notes from the Island", size=20, centered=True)
    writer.justified(prose.paragraph(5))
    writer.heading("The first winter")
    writer.justified(prose.paragraph(4))
    writer.justified(prose.paragraph(6))
    writer.heading("What came after")
    writer.justified(prose.paragraph(5))
    return writer.save(path)


def essay(path: Path) -> Truth:
    writer, prose = Writer("a4"), Prose(2)
    writer.heading("A Year of Small Repairs", size=18)
    for _ in range(9):
        writer.paragraph(prose.paragraph(5), indent=18)
    return writer.save(path)


def typescript(path: Path) -> Truth:
    writer, prose = Writer(font="cour", bold="cobo", size=10), Prose(3)
    writer.heading("REPORT TO THE COUNCIL", size=12, centered=True)
    writer.paragraph(prose.paragraph(3))
    writer.paragraph(prose.paragraph(2), left=40, right=40)
    writer.paragraph(prose.paragraph(4))
    writer.heading("DECISION", size=12)
    writer.paragraph(prose.paragraph(3))
    return writer.save(path)


def bullets(path: Path) -> Truth:
    writer, prose = Writer(), Prose(4)
    writer.heading("Before you travel")
    writer.paragraph(prose.paragraph(3))
    writer.items([prose.paragraph(count) for count in (1, 2, 1, 2, 1)])
    writer.paragraph(prose.paragraph(3))
    return writer.save(path)


def numbered(path: Path) -> Truth:
    writer, prose = Writer("a4", font="tiro", bold="tibo"), Prose(5)
    writer.heading("House rules")
    items = [prose.paragraph(1 + number % 2) for number in range(11)]
    writer.items(items, [f"{number}." for number in range(1, 12)])
    writer.paragraph(prose.paragraph(4))
    return writer.save(path)


def nested(path: Path) -> Truth:
    writer, prose = Writer(size=10), Prose(6)
    writer.heading("Agenda")
    for part in range(3):
        writer.items([prose.paragraph(1)], [f"{part + 1}."])
        writer.items([prose.paragraph(1) for _ in range(3)], ["a)", "b)", "c)"], left=34)
    return writer.save(path)


STAFF = (
    ("Name", "Department", "Office", "Extension"),
    ("Miriam Okafor", "Archives", "B14", "2207"),
    ("Tomas Lind", "Accounts", "A03", "2291"),
    ("Priya Nair", "Workshop", "C21", "2345"),
    ("Jonas Weber", "Garden", "D02", "2410"),
    ("Aiko Mori", "Reception", "A01", "2200"),
)
REPAIRS = (
    ("Place", "What was wrong", "What was done"),
    (
        "Greenhouse",
        "Four panes cracked in the March storm and the door no longer closed.",
        "Panes replaced with glass from the workshop, and new hinges fitted.",
    ),
    ("Tool shed", "Leaking roof.", "Felt renewed on the north side."),
    (
        "Boathouse",
        "The lower step had rotted through.",
        "Step rebuilt in oak and treated with oil twice, a week apart.",
    ),
)
STOCK = (
    ("Item", "Size", "In stock", "Price"),
    ("Copper pipe", "15 mm", "240", "3.80"),
    ("Brass elbow", "15 mm", "75", "1.25"),
    ("Ball valve", "22 mm", "18", "9.40"),
    ("Pipe clip", "22 mm", "1,300", "0.12"),
    ("Sealing tape", "12 m", "64", "0.95"),
)
RAINFALL = (
    ("Station", "Spring", "Summer", "Autumn", "Winter"),
    ("Harbour", "142", "88", "203", "251"),
    ("Upper mill", "167", "101", "240", "298"),
    ("Pass road", "210", "134", "305", "412"),
    ("Old quarry", "155", "93", "221", "267"),
)
COURSES = (
    ("Course", "Taught by", "Contents"),
    ("Woodwork", "J. Weber", "Joints, sharpening, and finishing a small stool"),
    ("Bookbinding", "M. Okafor", "Folding and sewing sections, then casing in"),
    ("Ceramics", "A. Mori", "Throwing bowls and mixing two simple glazes"),
)


def grid(path: Path) -> Truth:
    writer, prose = Writer(), Prose(7)
    writer.heading("Staff directory")
    writer.paragraph(prose.paragraph(3))
    writer.table(STAFF, (140, 120, 90, 110))
    writer.paragraph(prose.paragraph(3))
    return writer.save(path)


def wrapped_cells(path: Path) -> Truth:
    writer, prose = Writer(font="tiro", bold="tibo"), Prose(8)
    writer.heading("Repairs this spring")
    writer.table(REPAIRS, (90, 185, 185), shaded=True)
    writer.paragraph(prose.paragraph(4))
    return writer.save(path)


def two_grids(path: Path) -> Truth:
    writer, prose = Writer("a4", size=10), Prose(9)
    writer.heading("Stock and rainfall")
    writer.table(STOCK, (150, 90, 100, 100), numbers=(2, 3), shaded=True)
    writer.paragraph(prose.paragraph(3))
    writer.table(RAINFALL, (130, 80, 80, 80, 80), numbers=(1, 2, 3, 4))
    return writer.save(path)


def price_list(path: Path) -> Truth:
    writer, prose = Writer(), Prose(10)
    writer.heading("Price list")
    writer.paragraph(prose.paragraph(2))
    writer.table(STOCK, (160, 90, 90, 90), lines="none", numbers=(2, 3))
    writer.paragraph(prose.paragraph(3))
    return writer.save(path)


def ruled(path: Path) -> Truth:
    writer, prose = Writer(font="tiro", bold="tibo"), Prose(11)
    writer.heading("Rainfall in millimetres")
    writer.paragraph(prose.paragraph(3))
    writer.table(RAINFALL, (130, 80, 80, 80, 80), lines="rules", numbers=(1, 2, 3, 4))
    writer.paragraph(prose.paragraph(3))
    return writer.save(path)


def course_list(path: Path) -> Truth:
    writer, prose = Writer("a4", size=10), Prose(12)
    writer.heading("Evening courses")
    writer.table(COURSES, (100, 100, 170), lines="none")
    writer.paragraph(prose.paragraph(4))
    return writer.save(path)


def _columns(writer: Writer, prose: Prose, count: int, gutter: float, paragraphs: int) -> None:
    """Write columns side by side from here down, then go below the longest."""
    left, right, top = writer.left, writer.right, writer.y
    width = (right - left - gutter * (count - 1)) / count
    bottom = top
    for column in range(count):
        writer.y = top
        writer.left = left + column * (width + gutter)
        writer.right = writer.left + width
        for _ in range(paragraphs):
            writer.paragraph(prose.paragraph(3))
        bottom = max(bottom, writer.y)
    writer.left, writer.right, writer.y = left, right, bottom


def two_columns(path: Path) -> Truth:
    writer, prose = Writer(font="tiro", bold="tibo", size=10), Prose(13)
    writer.heading("The Valley Quarterly", size=20, centered=True)
    _columns(writer, prose, count=2, gutter=20, paragraphs=4)
    return writer.save(path)


def three_columns(path: Path) -> Truth:
    writer, prose = Writer("a4", size=9, margin=54), Prose(14)
    writer.heading("Newsletter", size=22)
    _columns(writer, prose, count=3, gutter=16, paragraphs=3)
    return writer.save(path)


def mixed_columns(path: Path) -> Truth:
    writer, prose = Writer(size=10), Prose(15)
    writer.heading("Two villages compared", size=16)
    writer.paragraph(prose.paragraph(4))
    _columns(writer, prose, count=2, gutter=24, paragraphs=2)
    writer.heading("In short")
    writer.paragraph(prose.paragraph(4))
    return writer.save(path)


def picture_between(path: Path) -> Truth:
    writer, prose = Writer(), Prose(16)
    writer.heading("The view from the pass")
    writer.paragraph(prose.paragraph(4))
    writer.picture(pymupdf.Rect(156, writer.y, 456, writer.y + 190), seed=1)
    writer.y += 196
    writer.paragraph("Figure 1. The valley at noon, seen from the west.", left=84, size=9)
    writer.paragraph(prose.paragraph(4))
    return writer.save(path)


def picture_beside(path: Path) -> Truth:
    writer, prose = Writer(font="tiro", bold="tibo"), Prose(17)
    writer.heading("Walking the ridge")
    top = writer.y
    writer.picture(pymupdf.Rect(writer.right - 180, top + 4, writer.right, top + 144), seed=2)
    writer.paragraph(prose.paragraph(5), right=195)
    writer.y = max(writer.y, top + 156)
    writer.paragraph(prose.paragraph(5))
    return writer.save(path)


def picture_pair(path: Path) -> Truth:
    writer, prose = Writer("a4"), Prose(18)
    writer.heading("Before and after")
    writer.paragraph(prose.paragraph(3))
    for column in range(2):
        x = writer.left + column * 236
        writer.picture(pymupdf.Rect(x, writer.y, x + 215, writer.y + 150), seed=3 + column)
    writer.y += 160
    writer.paragraph(prose.paragraph(5))
    return writer.save(path)


def _chart_document(path: Path, seed: int, title: str, draw: Callable[[Writer], None]) -> Truth:
    writer, prose = Writer(), Prose(seed)
    writer.heading(title)
    writer.paragraph(prose.paragraph(3))
    draw(writer)
    writer.paragraph(prose.paragraph(4))
    return writer.save(path)


def _axes(writer: Writer, plot: pymupdf.Rect, top: int, names: tuple[str, ...]) -> None:
    """Draw axes with gridlines and labels, and record the chart."""
    for step in range(5):
        y = plot.y1 - step * plot.height / 4
        writer.page.draw_line((plot.x0, y), (plot.x1, y), width=0.4, color=(0.75,) * 3)
        value = str(top * step // 4)
        writer.text(plot.x0 - 6 - writer.width(value, size=8), y + 3, value, size=8)
        writer.truth.labels.append(value)
    writer.page.draw_line(plot.tl, plot.bl)
    writer.page.draw_line(plot.bl, plot.br)
    pitch = plot.width / len(names)
    for index, name in enumerate(names):
        x = plot.x0 + (index + 0.5) * pitch - writer.width(name, size=8) / 2
        writer.text(x, plot.y1 + 12, name, size=8)
        writer.truth.labels.append(name)
    writer.truth.pictures.append((plot.width + 20, plot.height + 15))
    writer.y = plot.y1 + 28


def bar_chart(path: Path) -> Truth:
    def draw(writer: Writer) -> None:
        plot = pymupdf.Rect(120, writer.y + 8, 480, writer.y + 188)
        for index, share in enumerate((0.35, 0.8, 0.55, 0.95, 0.6)):
            x = plot.x0 + 18 + index * 72
            bar = (x, plot.y1 - share * plot.height, x + 36, plot.y1)
            writer.page.draw_rect(bar, color=None, fill=(0.2, 0.45, 0.7))
        _axes(writer, plot, 400, ("Oslo", "Turin", "Porto", "Ghent", "Basel"))

    return _chart_document(path, 19, "Visitors by city", draw)


def line_chart(path: Path) -> Truth:
    def draw(writer: Writer) -> None:
        plot = pymupdf.Rect(110, writer.y + 8, 500, writer.y + 178)
        for color, shares in (
            ((0.8, 0.2, 0.2), (0.2, 0.35, 0.3, 0.6, 0.75, 0.9)),
            ((0.1, 0.5, 0.3), (0.7, 0.6, 0.65, 0.4, 0.45, 0.3)),
        ):
            points = [
                (plot.x0 + (index + 0.5) * plot.width / 6, plot.y1 - share * plot.height)
                for index, share in enumerate(shares)
            ]
            writer.page.draw_polyline(points, color=color, width=1.8)
        _axes(writer, plot, 80, ("Jan", "Mar", "May", "Jul", "Sep", "Nov"))

    return _chart_document(path, 20, "Water levels", draw)


def pie_chart(path: Path) -> Truth:
    def draw(writer: Writer) -> None:
        center, radius = pymupdf.Point(306, writer.y + 95), 80
        angle = 0.0
        slices = (("Heating", 170, 0.3), ("Repairs", 110, 0.55), ("Wages", 80, 0.8))
        for name, degrees, shade in slices:
            start = center + pymupdf.Point(
                radius * math.cos(math.radians(angle)), -radius * math.sin(math.radians(angle))
            )
            fill = (shade, 0.5, 1 - shade)
            writer.page.draw_sector(center, start, degrees, color=(1, 1, 1), fill=fill)
            middle = math.radians(angle + degrees / 2)
            x = center.x + 45 * math.cos(middle) - writer.width(name, size=9) / 2
            writer.text(x, center.y - 45 * math.sin(middle) + 3, name, size=9)
            writer.truth.labels.append(name)
            angle += degrees
        writer.truth.pictures.append((2 * radius, 2 * radius))
        writer.y = center.y + radius + 16

    return _chart_document(path, 21, "Where the money goes", draw)


def side_labels(path: Path) -> Truth:
    writer, prose = Writer(), Prose(22)
    writer.heading("Form 27: request for repairs")
    for _ in range(4):
        writer.paragraph(prose.paragraph(4))
    writer.side_label(48, 420, "Keep this copy for your records", rotate=90)
    writer.side_label(566, 180, "Printed on recycled paper", rotate=270)
    return writer.save(path)


def upright_header(path: Path) -> Truth:
    """A table whose header row is turned so that its columns can be narrow."""
    writer, prose = Writer(), Prose(23)
    writer.heading("Who can open which door")
    writer.paragraph(prose.paragraph(3))
    rows = (
        ("Room", "Miriam", "Tomas", "Priya", "Jonas"),
        ("Archive", "yes", "no", "yes", "no"),
        ("Workshop", "no", "yes", "yes", "yes"),
        ("Greenhouse", "yes", "yes", "no", "yes"),
    )
    xs = [writer.left, *(writer.left + 110 + 36 * column for column in range(5))]
    ys = [writer.y, *(writer.y + 56 + 22 * row for row in range(4))]
    for x in xs:
        writer.page.draw_line((x, ys[0]), (x, ys[-1]), width=0.7)
    for y in ys:
        writer.page.draw_line((xs[0], y), (xs[-1], y), width=0.7)
    writer.text(xs[0] + 6, ys[1] - 6, rows[0][0], writer.bold)
    for x, name in zip(xs[1:], rows[0][1:], strict=False):
        writer.text(x + 22, ys[1] - 6, name, writer.bold, rotate=90)
    for y, row in zip(ys[1:], rows[1:], strict=False):
        for x, text in zip(xs, row, strict=False):
            writer.text(x + 6, y + 15, text)
    writer.record_table(rows)
    writer.y = ys[-1] + 14
    writer.paragraph(prose.paragraph(4))
    return writer.save(path)


def sideways_page(path: Path) -> Truth:
    """An upright page, then one with its text turned a quarter to the left."""
    writer, prose = Writer(font="tiro", bold="tibo"), Prose(24)
    writer.heading("Appendix")
    writer.paragraph(prose.paragraph(5))
    writer.new_page()
    x = 100.0
    for _ in range(3):
        text = prose.paragraph(4)
        for line in writer.wrap(text, 640):
            writer.text(x, 720, line, rotate=90)
            x += 15
        x += 12
        writer.truth.flow.append(text)
        writer.truth.paragraphs.append(text)
    return writer.save(path)


def _running(writer: Writer, x: float, y: float, text: str) -> None:
    writer.text(x, y, text, size=9)
    writer.truth.running.append(text)


def report(path: Path) -> Truth:
    """A title page, then pages with a title, a rule, and a page number."""

    def running(writer: Writer) -> None:
        number = writer.document.page_count - 1
        if number:
            _running(writer, 72, 44, "Harbour Trust annual report")
            writer.page.draw_line((72, 50), (540, 50), width=0.5)
            _running(writer, 303, 760, str(number))

    writer, prose = Writer(running=running), Prose(25)
    writer.y = 280
    writer.heading("Harbour Trust", size=28, centered=True)
    writer.new_page()
    for _ in range(17):
        writer.paragraph(prose.paragraph(5))
    return writer.save(path)


def book(path: Path) -> Truth:
    """Left pages with the title of the book, right pages with the chapter's."""

    def running(writer: Writer) -> None:
        number = writer.document.page_count + 11
        if number % 2:
            _running(writer, 440, 44, "The first winter")
            _running(writer, 512, 800, str(number))
        else:
            _running(writer, 72, 44, "Notes from the Island")
            _running(writer, 72, 800, str(number))

    writer, prose = Writer("a4", font="tiro", bold="tibo", running=running), Prose(26)
    for _ in range(26):
        writer.paragraph(prose.paragraph(4), indent=16)
    return writer.save(path)


def minutes(path: Path) -> Truth:
    """Headings between the paragraphs and a footer of two parts."""

    def running(writer: Writer) -> None:
        _running(writer, 72, 756, "Minutes of 14 July")
        _running(writer, 490, 756, f"Page {writer.document.page_count}")

    writer, prose = Writer(size=10, running=running), Prose(27)
    for title in ("Welcome", "Accounts", "Repairs", "Summer fair", "Any other business"):
        writer.heading(title)
        for _ in range(5):
            writer.paragraph(prose.paragraph(4))
    return writer.save(path)


def scanned(builder: Builder) -> Builder:
    """builder's document as pictures of its pages, as from an office scanner."""

    def build(path: Path) -> Truth:
        original = path.with_suffix(".original.pdf")
        truth = builder(original)
        with pymupdf.open(original) as paper, pymupdf.open() as document:
            for sheet in paper:
                page = document.new_page(width=sheet.rect.width, height=sheet.rect.height)
                page.insert_image(page.rect, stream=scan(sheet))
            document.save(path, garbage=3, no_new_id=True)
        original.unlink()
        return truth

    return build


def _three_pages(seed: int) -> tuple[Writer, Prose]:
    writer, prose = Writer(), Prose(seed)
    for number in ("one", "two", "three"):
        if number != "one":
            writer.new_page()
        writer.heading(f"Part {number}")
        writer.paragraph(prose.paragraph(5))
        writer.paragraph(prose.paragraph(4))
    return writer, prose


def cut_off(path: Path) -> Truth:
    """A file whose last bytes, which say where everything is, are lost."""
    truth = _three_pages(28)[0].save(path)
    data = path.read_bytes()
    path.write_bytes(data[: data.rindex(b"xref")])
    return truth


def broken_picture(path: Path) -> Truth:
    """A picture whose data ends too early, on the second of three pages."""
    writer, _ = _three_pages(29)
    page = writer.document[1]
    box = pymupdf.Rect(156, 400, 456, 590)
    with pymupdf.open() as other:
        sheet = other.new_page(width=300, height=190)
        sheet.draw_rect(sheet.rect, color=None, fill=(0.4, 0.6, 0.8))
        jpeg = sheet.get_pixmap().tobytes("jpeg")
    page.insert_image(box, stream=jpeg)
    xref = page.get_images()[0][0]
    writer.document.update_stream(xref, jpeg[: len(jpeg) // 3], compress=False)
    writer.document.xref_set_key(xref, "Filter", "/DCTDecode")
    writer.truth.pictures.append((box.width, box.height))
    return writer.save(path)


def broken_drawing(path: Path) -> Truth:
    """A page whose drawing commands end in nonsense, and an empty page."""
    writer, _ = _three_pages(30)
    page = writer.document[1]
    xref = page.get_contents()[-1]
    content = writer.document.xref_stream(xref)
    writer.document.update_stream(xref, content + b"\nq 1 0 0 cm ] >> /Nope Do 7 w (")
    writer.new_page()
    return writer.save(path)


CORPUS: dict[str, dict[str, Builder]] = {
    "Paragraphs": {"letter": letter, "essay": essay, "typescript": typescript},
    "Lists": {"bullets": bullets, "numbered": numbered, "nested": nested},
    "Bordered tables": {"grid": grid, "wrapped_cells": wrapped_cells, "two_grids": two_grids},
    "Borderless tables": {"price_list": price_list, "ruled": ruled, "course_list": course_list},
    "Columns": {
        "two_columns": two_columns,
        "three_columns": three_columns,
        "mixed_columns": mixed_columns,
    },
    "Images": {
        "picture_between": picture_between,
        "picture_beside": picture_beside,
        "picture_pair": picture_pair,
    },
    "Charts": {"bar_chart": bar_chart, "line_chart": line_chart, "pie_chart": pie_chart},
    "Rotated text": {
        "side_labels": side_labels,
        "upright_header": upright_header,
        "sideways_page": sideways_page,
    },
    "Headers and footers": {"report": report, "book": book, "minutes": minutes},
    "Scans": {
        "scanned_letter": scanned(letter),
        "scanned_price_list": scanned(price_list),
        "scanned_grid": scanned(grid),
    },
    "Damaged files": {
        "cut_off": cut_off,
        "broken_picture": broken_picture,
        "broken_drawing": broken_drawing,
    },
}
"""Document types, each with its documents by name."""
