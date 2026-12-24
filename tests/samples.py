"""Sample documents for snapshot tests, generated in code.

Each builder writes a PDF into a directory and returns its path. To add a
sample, write a builder, add it to SAMPLES, and run
`pytest --update-snapshots` to record its expected output.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pymupdf

from tests.pdfs import (
    LEFT,
    LOREM,
    PITCH,
    RIGHT,
    SIZE,
    build_pdf,
    spaced_text,
    text_width,
    wrap,
)

_SENTENCES = (
    "Designed and maintained services that process millions of documents every day.",
    "Led a team of four engineers through a migration to a new storage platform "
    "while keeping every customer workflow running without interruption.",
)


def resume(directory: Path) -> str:
    """Name, contact line with a link, ruled section headings, title/date rows
    with right-aligned dates, and wrapped bullets."""

    def heading(page: pymupdf.Page, y: float, text: str) -> None:
        page.insert_text((LEFT, y), text, fontname="hebo", fontsize=13)
        page.draw_line((LEFT, y + 4), (RIGHT, y + 4), width=0.6)

    def entry(page: pymupdf.Page, y: float, title: str, date: str, place: str, where: str) -> float:
        page.insert_text((LEFT, y), title, fontname="hebo", fontsize=11)
        page.insert_text((RIGHT - text_width(date, size=11), y), date, fontsize=11)
        y += 14
        page.insert_text((LEFT, y), place, fontname="heit", fontsize=10)
        page.insert_text(
            (RIGHT - text_width(where, "heit", 10), y), where, fontname="heit", fontsize=10
        )
        for sentence in _SENTENCES:
            y += 14
            page.insert_text((LEFT + 8, y), "•", fontsize=10)
            lines = wrap(sentence, RIGHT - LEFT - 20, size=10)
            for i, line in enumerate(lines):
                page.insert_text((LEFT + 20, y + i * 13), line, fontsize=10)
            y += 13 * (len(lines) - 1)
        return y + 20

    def draw(page: pymupdf.Page, _: int) -> None:
        page.insert_text((LEFT, 80), "Jordan Rivera", fontname="hebo", fontsize=22)
        contact = "Springfield, USA  |  jordan@example.com  |  "
        page.insert_text((LEFT, 100), contact + "example.com/jordan", fontsize=10)
        start = LEFT + text_width(contact, size=10)
        link = pymupdf.Rect(start, 91, start + text_width("example.com/jordan", size=10), 102)
        page.insert_link({"kind": pymupdf.LINK_URI, "from": link, "uri": "https://example.com"})

        heading(page, 135, "Experience")
        y = entry(page, 156, "Senior Engineer", "2021 - Present", "Acme Corp", "Remote")
        y = entry(page, y, "Software Engineer", "2018 - 2021", "Globex", "Springfield, USA")
        heading(page, y + 4, "Education")
        entry(page, y + 25, "B.Sc. Computer Science", "2014 - 2018", "State University", "USA")

    return build_pdf(directory, draw, name="resume.pdf")


def article(directory: Path) -> str:
    """Centered serif title and justified body paragraphs."""

    def draw(page: pymupdf.Page, _: int) -> None:
        title = "On Faithful Conversion"
        width = text_width(title, "tibo", 18)
        page.insert_text(((LEFT + RIGHT - width) / 2, 90), title, fontname="tibo", fontsize=18)
        for top in (110, 230):
            rect = pymupdf.Rect(LEFT, top, RIGHT, top + 110)
            page.insert_textbox(
                rect,
                f"{LOREM} {LOREM}",
                fontname="tiro",
                fontsize=11,
                align=pymupdf.TEXT_ALIGN_JUSTIFY,
            )

    return build_pdf(directory, draw, name="article.pdf")


def borderless(directory: Path) -> str:
    """A heading over a table without borders: a bold header row, a text
    column, and right-aligned number columns, with a line that wraps inside a
    cell; then a paragraph."""
    rows = (
        ("Item", "Description", "Qty", "Price"),
        ("A-1", "Steel bolt, zinc plated", "40", "0.35"),
        ("", "and threaded to M6", "", ""),
        ("B-7", "Washer", "120", "0.05"),
        ("C-2", "Hex nut", "80", "0.12"),
    )

    def draw(page: pymupdf.Page, _: int) -> None:
        page.insert_text((LEFT, 90), "Parts list", fontname="hebo", fontsize=14)
        for i, (item, description, qty, price) in enumerate(rows):
            y, font = 120 + i * 14, "hebo" if i == 0 else "helv"
            page.insert_text((LEFT, y), item, fontname=font, fontsize=10)
            page.insert_text((LEFT + 70, y), description, fontname=font, fontsize=10)
            for x1, number in ((LEFT + 330, qty), (LEFT + 400, price)):
                if number:
                    x = x1 - text_width(number, font, 10)
                    page.insert_text((x, y), number, fontname=font, fontsize=10)
        for i, line in enumerate(wrap(LOREM, RIGHT - LEFT, size=10)):
            page.insert_text((LEFT, 220 + i * 13), line, fontsize=10)

    return build_pdf(directory, draw, name="borderless.pdf")


def columns(directory: Path) -> str:
    """A centred title over two columns of wrapped text whose lines are not
    level with each other, then a paragraph across the page."""
    gutter = 18
    width = (RIGHT - LEFT - gutter) / 2
    lines = wrap(" ".join([LOREM] * 6), width, size=10)

    def draw(page: pymupdf.Page, _: int) -> None:
        title = "Two Columns"
        x = (LEFT + RIGHT - text_width(title, "hebo", 16)) / 2
        page.insert_text((x, 90), title, fontname="hebo", fontsize=16)
        for i, line in enumerate(lines[:14]):
            page.insert_text((LEFT, 120 + i * 13), line, fontsize=10)
        for i, line in enumerate(lines[14:26]):
            page.insert_text((RIGHT - width, 124 + i * 13), line, fontsize=10)
        for i, line in enumerate(wrap(LOREM, RIGHT - LEFT, size=10)):
            page.insert_text((LEFT, 330 + i * 13), line, fontsize=10)

    return build_pdf(directory, draw, name="columns.pdf")


def table(directory: Path) -> str:
    """A heading followed by a bordered table with a bold header row."""
    xs, ys = (LEFT, 220, 380, RIGHT), (120, 145, 170, 195)
    cells = (("Metric", "Before", "After"), ("Pages", "12", "12"), ("Tables", "5", "3"))

    def draw(page: pymupdf.Page, _: int) -> None:
        page.insert_text((LEFT, 100), "Results", fontname="hebo", fontsize=14)
        for x in xs:
            page.draw_line((x, ys[0]), (x, ys[-1]), width=0.8)
        for y in ys:
            page.draw_line((xs[0], y), (xs[-1], y), width=0.8)
        for row, (y, values) in enumerate(zip(ys[:-1], cells, strict=True)):
            for x, value in zip(xs[:-1], values, strict=True):
                font = "hebo" if row == 0 else "helv"
                page.insert_text((x + 6, y + 17), value, fontname=font, fontsize=11)

    return build_pdf(directory, draw, name="table.pdf")


def rotated(directory: Path) -> str:
    """A horizontal heading with vertical labels on each side (one reading
    bottom-to-top, one top-to-bottom), and a bordered table with a vertical
    header column."""

    xs, ys = (LEFT, LEFT + 24, 360), (300, 330, 360)

    def draw(page: pymupdf.Page, _: int) -> None:
        page.insert_text((LEFT + 40, 150), "Quarterly figures", fontname="hebo", fontsize=14)
        page.insert_text((LEFT, 260), "Revenue (bottom-up)", fontsize=11, rotate=90)
        page.insert_text((RIGHT, 110), "Costs (top-down)", fontsize=11, rotate=270)
        for x in xs:
            page.draw_line((x, ys[0]), (x, ys[-1]), width=0.8)
        for y in ys:
            page.draw_line((xs[0], y), (xs[-1], y), width=0.8)
        page.insert_text((LEFT + 18, ys[1] - 4), "Q1", fontsize=10, rotate=90)
        page.insert_text((LEFT + 18, ys[2] - 4), "Q2", fontsize=10, rotate=90)
        page.insert_text((xs[1] + 6, ys[0] + 18), "North region", fontsize=10)
        page.insert_text((xs[1] + 6, ys[1] + 18), "South region", fontsize=10)

    return build_pdf(directory, draw, name="rotated.pdf")


STYLED_XS = (LEFT, LEFT + 60, LEFT + 180, LEFT + 300, LEFT + 420)
STYLED_YS = (100, 124, 148, 220, 244)
"""Grid of the styled_table sample."""


def styled_table(directory: Path) -> str:
    """A table with a grey header row, a yellow cell, thick blue lines along
    its top and bottom, no lines down its outer sides, a vertical header, and
    a table inside a cell."""
    xs, ys = STYLED_XS, STYLED_YS

    def draw(page: pymupdf.Page, _: int) -> None:
        page.draw_rect(pymupdf.Rect(xs[0], ys[0], xs[-1], ys[1]), color=None, fill=(0.85,) * 3)
        page.draw_rect(pymupdf.Rect(xs[3], ys[3], xs[4], ys[4]), color=None, fill=(1, 1, 0.6))
        for y in (ys[0], ys[-1]):
            page.draw_line((xs[0], y), (xs[-1], y), width=2, color=(0, 0, 0.6))
        for y in ys[1:-1]:
            page.draw_line((xs[0], y), (xs[-1], y), width=0.5)
        for x in xs[1:-1]:
            page.draw_line((x, ys[0]), (x, ys[-1]), width=0.5)
        for x, text in zip(xs[1:], ("Name", "Role", "Notes"), strict=False):
            page.insert_text((x + 5, ys[0] + 16), text, fontsize=10, fontname="hebo")
        page.insert_text((xs[0] + 20, ys[3] - 5), "Group A", fontsize=10, rotate=90)
        rows = (("Ann", "Lead", "Plans"), ("Bob", "Dev", ""), ("Cy", "QA", "Tests"))
        for r, row in enumerate(rows):
            for x, text in zip(xs[1:], row, strict=False):
                if text:
                    page.insert_text((x + 5, ys[r + 1] + 16), text, fontsize=10)
        inner_xs = (xs[3] + 8, xs[3] + 60, xs[3] + 112)
        inner_ys = (ys[2] + 10, ys[2] + 30, ys[2] + 50)
        for y in inner_ys:
            page.draw_line((inner_xs[0], y), (inner_xs[-1], y), width=0.5)
        for x in inner_xs:
            page.draw_line((x, inner_ys[0]), (x, inner_ys[-1]), width=0.5)
        for i, text in enumerate(("k1", "v1", "k2", "v2")):
            page.insert_text((inner_xs[i % 2] + 4, inner_ys[i // 2] + 14), text, fontsize=9)

    return build_pdf(directory, draw, name="styled_table.pdf")


def figure(directory: Path) -> str:
    """A title, a picture with wrapped text beside it, and a full-width
    paragraph below the picture."""
    picture = pymupdf.Rect(LEFT, 110, LEFT + 170, 290)
    column = picture.x1 + 12
    beside = wrap(" ".join([LOREM] * 3), RIGHT - column)[:13]

    def draw(page: pymupdf.Page, _: int) -> None:
        page.insert_text((LEFT, 90), "Figures in the flow", fontname="hebo", fontsize=16)
        image = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 170, 180), False)
        image.clear_with(120)
        page.insert_image(picture, pixmap=image)
        for i, line in enumerate(beside):
            page.insert_text((column, 122 + i * 14), line, fontsize=11)
        for i, line in enumerate(wrap(LOREM, RIGHT - LEFT)):
            page.insert_text((LEFT, 320 + i * 14), line, fontsize=11)

    return build_pdf(directory, draw, name="figure.pdf")


CHART = pymupdf.Rect(130, 160, 400, 300)
"""Plot area of the chart sample."""


def _draw_chart(page: pymupdf.Page) -> None:
    """A bar chart with axes, gridlines, and labels along both axes."""
    for i, y in enumerate((CHART.y1, 260, 220, 180)):
        page.draw_line((CHART.x0, y), (CHART.x1, y), width=0.4, color=(0.7,) * 3)
        page.insert_text((CHART.x0 - 9, y + 3), str(i), fontsize=9)
    page.draw_line(CHART.tl, CHART.bl)
    page.draw_line(CHART.bl, CHART.br)
    for i, height in enumerate((60, 110, 90, 130)):
        x = CHART.x0 + 20 + i * 60
        bar = pymupdf.Rect(x, CHART.y1 - height, x + 40, CHART.y1)
        page.draw_rect(bar, color=None, fill=(0.2, 0.4, 0.8))
        page.insert_text((x + 15, CHART.y1 + 12), f"Q{i + 1}", fontsize=9)


def chart(directory: Path) -> str:
    """A paragraph, a bar chart drawn as vector paths with its caption, and
    another paragraph."""

    def draw(page: pymupdf.Page, _: int) -> None:
        for top in (90, 370):
            for i, line in enumerate(wrap(LOREM, RIGHT - LEFT)):
                page.insert_text((LEFT, top + i * 14), line, fontsize=11)
        _draw_chart(page)
        page.insert_text((LEFT, 340), "Figure 1: Revenue per quarter, in millions", fontsize=10)

    return build_pdf(directory, draw, name="chart.pdf")


def multipage(directory: Path) -> str:
    """A paragraph that runs over a full page onto the next, then a page that
    ends early, then a short final page."""
    lines = wrap(" ".join([LOREM] * 30), RIGHT - LEFT)
    per_page = 48

    def draw(page: pymupdf.Page, index: int) -> None:
        if index == 2:
            page.insert_text((LEFT, 90), "Appendix", fontname="hebo", fontsize=14)
            page.insert_text((LEFT, 115), "Short closing page.", fontsize=11)
            return
        for i, line in enumerate(lines[index * per_page : (index + 1) * per_page]):
            page.insert_text((LEFT, 72 + i * 14), line, fontsize=11)

    return build_pdf(directory, draw, pages=3, name="multipage.pdf")


def report(directory: Path) -> str:
    """A title page, then full pages of one long paragraph between a running
    title with a rule below it and a centred page number."""
    lines = wrap(" ".join([LOREM] * 60), RIGHT - LEFT)
    per_page = 46

    def draw(page: pymupdf.Page, index: int) -> None:
        if index == 0:
            page.insert_text((LEFT, 300), "Annual Report", fontname="hebo", fontsize=28)
            return
        page.insert_text((LEFT, 48), "Annual Report", fontsize=9)
        page.insert_text((RIGHT - text_width("Acme Corp", size=9), 48), "Acme Corp", fontsize=9)
        page.draw_line((LEFT, 54), (RIGHT, 54), width=0.5)
        for i, line in enumerate(lines[(index - 1) * per_page : index * per_page]):
            page.insert_text((LEFT, 90 + i * PITCH), line, fontsize=SIZE)
        number = f"Page {index} of 3"
        page.insert_text((306 - text_width(number, size=9) / 2, 756), number, fontsize=9)

    return build_pdf(directory, draw, pages=4, name="report.pdf")


def text_styles(directory: Path) -> str:
    """Struck-through, highlighted, and shaded words, subscripts and
    superscripts, and text with wide and narrow character spacing."""

    def write(page: pymupdf.Page, y: float, *pieces: tuple[str, str]) -> None:
        """Write pieces of (text, style) one after another."""
        x = LEFT
        fills = {"highlight": (1, 1, 0), "shade": (0.8, 0.9, 1)}
        for text, style in pieces:
            size = 7 if style in ("sub", "super") else 11
            end = x + text_width(text, size=size)
            if style in fills:
                page.draw_rect((x, y - 10, end, y + 3), color=None, fill=fills[style])
            rise = {"sub": -2.5, "super": 4}.get(style, 0)
            page.insert_text((x, y - rise), text, fontsize=size)
            if style == "strike":
                page.draw_line((x, y - 3), (end, y - 3), width=0.6)
            x = end

    def draw(page: pymupdf.Page, _: int) -> None:
        write(page, 90, ("Keep this, ", ""), ("drop this", "strike"), (", and go on.", ""))
        write(
            page, 120, ("Marked ", ""), ("in yellow", "highlight"), (" or ", ""), ("blue", "shade")
        )
        write(page, 150, ("H", ""), ("2", "sub"), ("O and x", ""), ("2", "super"), (" + 1", ""))
        spaced_text(page, LEFT, 180, "SPACED OUT TITLE", 3)
        spaced_text(page, LEFT, 210, "Slightly condensed text", -0.4)

    return build_pdf(directory, draw, name="text_styles.pdf")


SAMPLES: dict[str, Callable[[Path], str]] = {
    "article": article,
    "borderless": borderless,
    "chart": chart,
    "columns": columns,
    "figure": figure,
    "multipage": multipage,
    "report": report,
    "resume": resume,
    "rotated": rotated,
    "styled_table": styled_table,
    "table": table,
    "text_styles": text_styles,
}
