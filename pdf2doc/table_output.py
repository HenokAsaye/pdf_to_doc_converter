"""Show extracted tables as plain text, or write them as CSV files."""

from __future__ import annotations

import csv
import os

from pdf2doc.layout import TableRows
from pdf2doc.validation import check_overwrite


def format_table(rows: TableRows) -> str:
    """The table with its columns lined up, one line per row."""
    lines = [[" ".join((text or "").split()) for text in row] for row in rows]
    widths = [max(map(len, column)) for column in zip(*lines, strict=True)]
    return "\n".join(
        " | ".join(text.ljust(width) for text, width in zip(line, widths, strict=True)).rstrip()
        for line in lines
    )


def write_csv(tables: list[TableRows], folder: str, name: str, force: bool) -> list[str]:
    """Write each table to its own file in folder, created if missing, and
    return their paths: name-table-1.csv, name-table-2.csv, and so on.

    Raises ValidationError, and writes nothing, if one of the files exists and
    force is False.
    """
    paths = [
        os.path.join(folder, f"{name}-table-{number}.csv") for number in range(1, len(tables) + 1)
    ]
    for path in paths:
        check_overwrite(path, force)
    os.makedirs(folder, exist_ok=True)
    for path, rows in zip(paths, tables, strict=True):
        with open(path, "w", encoding="utf-8", newline="") as file:
            csv.writer(file).writerows(rows)
    return paths
