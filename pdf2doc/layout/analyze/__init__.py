"""Step 2: rebuild paragraphs, tables, rules, and pictures from extracted page
content, find headers and footers, and decide how pages flow into each other."""

from __future__ import annotations

from itertools import pairwise

from pdf2doc.layout.analyze.borderless import find_borderless_tables
from pdf2doc.layout.analyze.columns import ColumnContent, split_columns
from pdf2doc.layout.analyze.floats import float_pictures, picture_lines
from pdf2doc.layout.analyze.hyphens import join_hyphenated
from pdf2doc.layout.analyze.pagination import (
    Extent,
    bottom_margin,
    page_extent,
    paginate,
    shared_top,
)
from pdf2doc.layout.analyze.paragraphs import build_paragraphs
from pdf2doc.layout.analyze.rows import build_rows
from pdf2doc.layout.analyze.rules import attach_rules
from pdf2doc.layout.analyze.running import (
    Running,
    find_running,
    header_footer,
    page_edges,
    widen_to_running,
    without_running,
)
from pdf2doc.layout.analyze.sections import SectionPlan, plan_sections
from pdf2doc.layout.analyze.side_labels import side_labels
from pdf2doc.layout.analyze.spacing import assign_spacing
from pdf2doc.layout.analyze.tables import table_block
from pdf2doc.layout.config import LayoutConfig
from pdf2doc.layout.model import (
    Block,
    Column,
    ColumnsBlock,
    PageContent,
    PageLayout,
    Picture,
    RotatedTextBlock,
    Row,
    Rule,
)

__all__ = [
    "Extent",
    "Running",
    "SectionPlan",
    "assign_spacing",
    "bottom_margin",
    "find_running",
    "header_footer",
    "join_hyphenated",
    "layout_page",
    "page_edges",
    "page_extent",
    "shared_top",
    "paginate",
    "plan_sections",
    "widen_to_running",
    "without_running",
]


def layout_page(
    content: PageContent, left: float, right: float, config: LayoutConfig
) -> PageLayout:
    """Turn one page's content into blocks in reading order, for the text area
    between left and right.

    Spacing is assigned separately (assign_spacing) once the document's top
    margin is known.
    """
    labels, rotated = side_labels(content)
    obstacles = [(t.y0, t.y1) for t in content.tables]
    obstacles += [(line.y0, line.y1) for line in rotated]
    split = split_columns(
        build_rows(content.spans, config),
        content.pictures,
        content.rules,
        obstacles,
        left,
        right,
        config,
    )
    inline = float_pictures(split.pictures, split.rows, config)
    blocks = [
        *_flow(split.rows, inline, split.rules, left, right, config),
        *(table_block(table, config) for table in content.tables),
        *(RotatedTextBlock(line, left_indent=max(0.0, line.x0 - left)) for line in rotated),
        *(_columns_block(region, config) for region in split.regions),
    ]
    blocks.sort(key=lambda b: b.top)
    return PageLayout(
        width=content.width,
        height=content.height,
        blocks=blocks,
        labels=labels,
        image=content.image,
    )


def _flow(
    rows: list[Row],
    pictures: list[Picture],
    rules: list[Rule],
    left: float,
    right: float,
    config: LayoutConfig,
) -> list[Block]:
    """Paragraphs, tables without borders, rules, and in-line pictures of text
    running between left and right."""
    borderless = find_borderless_tables(rows, config)
    paragraphs = build_paragraphs(borderless.rows, left, right, config)
    rule_blocks = attach_rules(paragraphs, rules, left, right, config)
    picture_blocks = picture_lines(pictures, left, config)
    return [*paragraphs, *borderless.tables, *rule_blocks, *picture_blocks]


def _columns_block(region: list[ColumnContent], config: LayoutConfig) -> ColumnsBlock:
    """Lay each column out on its own. Every column after the first starts at
    the middle of the gutter to its left, and each one's text is spaced from
    the top of the region, so the columns stay level with each other."""
    edges = [region[0].x0, *((a.x1 + b.x0) / 2 for a, b in pairwise(region)), region[-1].x1]
    columns = []
    for content, (x0, x1) in zip(region, pairwise(edges), strict=True):
        blocks = _flow(content.rows, content.pictures, content.rules, x0, content.x1, config)
        blocks.sort(key=lambda b: b.top)
        columns.append(Column(x0, x1, blocks))
    top = min(column.blocks[0].top for column in columns)
    bottom = max(assign_spacing(column.blocks, top) for column in columns)
    return ColumnsBlock(columns, top, bottom)
