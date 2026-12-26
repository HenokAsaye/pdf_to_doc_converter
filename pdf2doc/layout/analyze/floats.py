"""Float pictures that have text beside them, and set pictures that are beside each
other on one line.

A picture placed in line with the text takes its own lines, so text the PDF
set beside it is pushed below it. Such a picture is instead anchored to the
first line beside it and placed at its PDF position, and the text keeps its
place next to it.
"""

from __future__ import annotations

from pdf2doc.layout.config import LayoutConfig
from pdf2doc.layout.geometry import overlap
from pdf2doc.layout.model import FloatingPicture, Picture, PictureBlock, Row


def float_pictures(pictures: list[Picture], rows: list[Row], config: LayoutConfig) -> list[Picture]:
    """Anchor each picture that has text beside it to the first such row, and
    return the pictures that stay in line with the text."""
    inline = []
    for picture in pictures:
        if not _anchor(picture, rows, config):
            inline.append(picture)
    return inline


def picture_lines(pictures: list[Picture], left: float, config: LayoutConfig) -> list[PictureBlock]:
    """A block for each line of pictures, from top to bottom, in a text area that starts
    at left. Pictures beside each other in the PDF would otherwise be stacked."""
    lines: list[list[Picture]] = []
    for picture in sorted(pictures, key=lambda p: p.x0):
        line = next((line for line in lines if _continues(line[-1], picture, config)), None)
        if line is None:
            lines.append([picture])
        else:
            line.append(picture)
    blocks = [
        PictureBlock(first, left_indent=max(0.0, first.x0 - left), beside=others)
        for first, *others in lines
    ]
    return sorted(blocks, key=lambda block: block.top)


def _continues(last: Picture, picture: Picture, config: LayoutConfig) -> bool:
    """Whether picture is right of last, and level with it."""
    height = min(last.y1 - last.y0, picture.y1 - picture.y0)
    level = overlap(last.y0, last.y1, picture.y0, picture.y1)
    return picture.x0 >= last.x1 and level >= config.picture_min_level * height


def _anchor(picture: Picture, rows: list[Row], config: LayoutConfig) -> bool:
    level = [row for row in rows if picture.y0 <= _middle(row) <= picture.y1]
    left = [row for row in level if row.x1 <= picture.x0]
    right = [row for row in level if row.x0 >= picture.x1]
    # Text across the picture (a caption on it, or a scan's own text) cannot
    # wrap around it.
    if len(left) + len(right) < len(level) or len(level) < config.float_min_rows:
        return False
    first = min(level, key=lambda row: row.baseline)
    first.floats.append(
        FloatingPicture(
            picture,
            gap_left=picture.x0 - max((row.x1 for row in left), default=picture.x0),
            gap_right=min((row.x0 for row in right), default=picture.x1) - picture.x1,
        )
    )
    return True


def _middle(row: Row) -> float:
    spans = [span for segment in row.segments for span in segment.spans]
    return (min(span.y0 for span in spans) + max(span.y1 for span in spans)) / 2
