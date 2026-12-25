from __future__ import annotations

import csv
from pathlib import Path

import pytest

from pdf2doc.table_output import format_table, write_csv
from pdf2doc.validation import ValidationError

ROWS = [["Name", "Notes", None], ["Ann", "two\nlines", ""]]


def _read(path: str) -> list[list[str]]:
    with open(path, encoding="utf-8", newline="") as file:
        return list(csv.reader(file))


def test_format_table_lines_up_columns_and_keeps_a_row_on_one_line():
    assert format_table([["A", "Long name"], ["Row two", "b\nc"], [None, ""]]) == (
        "A       | Long name\nRow two | b c\n        |"
    )


def test_write_csv_numbers_the_files_and_keeps_line_breaks(tmp_path):
    folder = tmp_path / "new" / "tables"

    paths = write_csv([ROWS, [["ሰላም", "a,b"]]], str(folder), "report", force=False)

    assert [Path(path).name for path in paths] == ["report-table-1.csv", "report-table-2.csv"]
    assert _read(paths[0]) == [["Name", "Notes", ""], ["Ann", "two\nlines", ""]]
    assert _read(paths[1]) == [["ሰላም", "a,b"]]


def test_write_csv_writes_nothing_if_any_file_exists(tmp_path):
    existing = tmp_path / "report-table-2.csv"
    existing.write_text("already here")

    with pytest.raises(ValidationError, match="report-table-2.csv"):
        write_csv([ROWS, ROWS], str(tmp_path), "report", force=False)

    assert [path.name for path in tmp_path.iterdir()] == ["report-table-2.csv"]
    assert existing.read_text() == "already here"


def test_write_csv_overwrites_with_force(tmp_path):
    (tmp_path / "report-table-1.csv").write_text("already here")

    [path] = write_csv([[["new"]]], str(tmp_path), "report", force=True)

    assert _read(path) == [["new"]]
