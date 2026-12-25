"""Draw the sample PDFs in this folder: a page with real text, and a scan of the
same page with no lines around its table.

The PDFs are in the repository, so this is only needed to change them:

    python examples/make_samples.py

It needs Pillow, which the ocr extra installs.
"""

from __future__ import annotations

import io
import random
from pathlib import Path

import pymupdf
from PIL import Image, ImageChops, ImageFilter

FOLDER = Path(__file__).parent
PAGE = pymupdf.paper_rect("letter")
LEFT, RIGHT = 72, PAGE.width - 72
REGULAR, BOLD = "tiro", "tibo"
SIZE = 11
LINE_HEIGHT = 1.3
BULLET = "\u00b7"
"""A round bullet in the Symbol font."""

SUMMARY = (
    "The garden opened its gates on the first Saturday of March, two weeks earlier than "
    "last year. Mild weather and a full team of volunteers meant that every bed was planted "
    "by the end of April, and the first lettuce was picked on 9 May. This report sums up "
    "what we grew, what it cost, and what we would like to do next."
)
PLANS = (
    "Repair the greenhouse door before the autumn storms.",
    "Add two raised beds that can be reached from a wheelchair.",
    "Share the seed catalogue with the school on Mill Lane, so that its pupils can choose "
    "what to sow next spring.",
)
THANKS = (
    "Thank you to everyone who dug, watered, and carried. The next meeting is on Tuesday "
    "14 July at 18:30 in the tool shed, and new members are always welcome."
)
HARVEST = (
    ("Crop", "Beds", "Harvest (kg)", "Cost"),
    ("Lettuce", "4", "38.5", "$42.00"),
    ("Potatoes", "6", "127.0", "$65.50"),
    ("Runner beans", "3", "24.8", "$18.75"),
    ("Total", "13", "190.3", "$126.25"),
)
COLUMNS = (LEFT, 230, 310, 420, RIGHT)
ROW_HEIGHT = 20

DPI = 200
"""Resolution of the scan. Offices often use 200 to 300."""


def draw_report(page: pymupdf.Page, table_lines: bool = True) -> None:
    """A title, headings, justified text, a table, and a list."""
    page.insert_text((LEFT, 90), "Spring Garden Report", fontname=BOLD, fontsize=20)
    page.insert_text((LEFT, 110), "Riverside Community Garden", fontname=REGULAR, fontsize=SIZE)
    date = "30 June 2026"
    width = pymupdf.get_text_length(date, fontname=REGULAR, fontsize=SIZE)
    page.insert_text((RIGHT - width, 110), date, fontname=REGULAR, fontsize=SIZE)

    y = _heading(page, 146, "Summary")
    y = _paragraph(page, y, SUMMARY)
    y = _heading(page, y + 24, "Harvest")
    y = _table(page, y + 4, table_lines)
    y = _heading(page, y + 30, "Plans for next year")
    for plan in PLANS:
        page.insert_text((LEFT + 8, y + SIZE), BULLET, fontname="symb", fontsize=SIZE)
        y = _paragraph(page, y, plan, left=LEFT + 22, align=pymupdf.TEXT_ALIGN_LEFT) + 3
    _paragraph(page, y + 10, THANKS)


def _heading(page: pymupdf.Page, baseline: float, text: str) -> float:
    """Draw a heading over a rule. Return where the content below it starts."""
    page.insert_text((LEFT, baseline), text, fontname=BOLD, fontsize=13)
    page.draw_line((LEFT, baseline + 5), (RIGHT, baseline + 5), width=0.7)
    return baseline + 12


def _paragraph(
    page: pymupdf.Page,
    top: float,
    text: str,
    left: float = LEFT,
    align: int = pymupdf.TEXT_ALIGN_JUSTIFY,
) -> float:
    """Draw text wrapped to the right margin. Return where it ends."""
    box = pymupdf.Rect(left, top, RIGHT, PAGE.height)
    unused = page.insert_textbox(
        box, text, fontname=REGULAR, fontsize=SIZE, lineheight=LINE_HEIGHT, align=align
    )
    return box.y1 - unused


def _table(page: pymupdf.Page, top: float, lines: bool) -> float:
    """Draw the harvest table. Return where it ends."""
    bottom = top + ROW_HEIGHT * len(HARVEST)
    if lines:
        header = (LEFT, top, RIGHT, top + ROW_HEIGHT)
        page.draw_rect(header, color=None, fill=(0.88, 0.93, 0.86))
        for x in COLUMNS:
            page.draw_line((x, top), (x, bottom), width=0.7)
        for index in range(len(HARVEST) + 1):
            y = top + index * ROW_HEIGHT
            page.draw_line((LEFT, y), (RIGHT, y), width=0.7)
    for index, row in enumerate(HARVEST):
        font = BOLD if index in (0, len(HARVEST) - 1) else REGULAR
        for x, text in zip(COLUMNS, row, strict=False):
            baseline = top + index * ROW_HEIGHT + 14
            page.insert_text((x + 6, baseline), text, fontname=font, fontsize=SIZE)
    return bottom


def scan(page: pymupdf.Page) -> bytes:
    """page as an office scanner would see it, as a JPEG: gray, slightly crooked,
    a little out of focus, and grainy."""
    pixels = page.get_pixmap(dpi=DPI, colorspace=pymupdf.csGRAY)
    image = Image.frombytes("L", (pixels.width, pixels.height), pixels.samples)
    image = image.rotate(0.4, resample=Image.Resampling.BICUBIC, fillcolor=255)
    image = image.filter(ImageFilter.GaussianBlur(0.7)).point(lambda value: 25 + value * 0.85)
    # Seeded, so that drawing the samples again gives the same files.
    noise = random.Random(0).randbytes(image.width * image.height)
    specks = Image.frombytes("L", image.size, noise).point(lambda value: value * 0.1)
    image = ImageChops.subtract(image, specks)
    data = io.BytesIO()
    image.save(data, "JPEG", quality=45, dpi=(DPI, DPI))
    return data.getvalue()


def main() -> None:
    with pymupdf.open() as report:
        page = _new_page(report)
        draw_report(page)
        report.set_metadata({"title": "Spring Garden Report"})
        report.save(FOLDER / "report.pdf", garbage=3, deflate=True, no_new_id=True)

    with pymupdf.open() as paper, pymupdf.open() as scanned:
        page = _new_page(paper)
        # OCR loses the text of a table with lines; see the README's limitations.
        draw_report(page, table_lines=False)
        sheet = _new_page(scanned)
        sheet.insert_image(sheet.rect, stream=scan(page))
        scanned.save(FOLDER / "scan.pdf", garbage=3, no_new_id=True)


def _new_page(document: pymupdf.Document) -> pymupdf.Page:
    return document.new_page(width=PAGE.width, height=PAGE.height)


if __name__ == "__main__":
    main()
