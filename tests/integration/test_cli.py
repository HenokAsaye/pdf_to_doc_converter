from __future__ import annotations

import io
import os
import re
import shutil

import pytest
from docx import Document

from pdf2doc.cli import main
from tests.pdfs import build_damaged_pdf, build_pdf
from tests.samples import SAMPLES


def test_main_success_exits_zero_and_reports_output(valid_pdf, tmp_path, capsys):
    output_path = str(tmp_path / "out.docx")

    exit_code = main([valid_pdf, "-o", output_path])

    captured = capsys.readouterr()
    assert exit_code == 0
    assert output_path in captured.out
    assert os.path.exists(output_path)


def test_main_missing_file_exits_nonzero_with_message(tmp_path, capsys):
    missing = str(tmp_path / "does_not_exist.pdf")

    exit_code = main([missing])

    captured = capsys.readouterr()
    assert exit_code != 0
    assert "not found" in captured.err


def test_main_non_pdf_extension_exits_nonzero_with_message(not_a_pdf, capsys):
    exit_code = main([not_a_pdf])

    captured = capsys.readouterr()
    assert exit_code != 0
    assert "not a PDF" in captured.err


def test_main_existing_output_without_force_exits_nonzero(valid_pdf, tmp_path, capsys):
    output_path = tmp_path / "out.docx"
    output_path.write_text("already here")

    exit_code = main([valid_pdf, "-o", str(output_path)])

    captured = capsys.readouterr()
    assert exit_code != 0
    assert "already exists" in captured.err


def test_main_existing_output_with_force_succeeds(valid_pdf, tmp_path, capsys):
    output_path = tmp_path / "out.docx"
    output_path.write_text("already here")

    exit_code = main([valid_pdf, "-o", str(output_path), "--force"])

    assert exit_code == 0


def test_main_corrupt_pdf_exits_nonzero(corrupt_pdf, capsys):
    exit_code = main([corrupt_pdf])

    captured = capsys.readouterr()
    assert exit_code != 0
    assert "pdf2doc:" in captured.err


def test_main_page_range_flags_are_passed_through(multi_page_pdf, tmp_path):
    output_path = str(tmp_path / "range.docx")

    exit_code = main([multi_page_pdf, "-o", output_path, "--start", "0", "--end", "2"])

    assert exit_code == 0


def test_main_engine_flag_selects_pdf2docx(valid_pdf, tmp_path):
    pytest.importorskip("pdf2docx")
    output_path = str(tmp_path / "out.docx")

    exit_code = main([valid_pdf, "-o", output_path, "--engine", "pdf2docx"])

    assert exit_code == 0
    assert os.path.exists(output_path)


def test_main_password_opens_encrypted_pdf(encrypted_pdf, tmp_path):
    output_path = str(tmp_path / "out.docx")

    exit_code = main([encrypted_pdf, "-o", output_path, "--password", "secret123"])

    assert exit_code == 0
    assert os.path.exists(output_path)


def test_main_encrypted_pdf_without_password_explains_the_option(encrypted_pdf, capsys):
    exit_code = main([encrypted_pdf])

    assert exit_code != 0
    assert "--password" in capsys.readouterr().err


@pytest.fixture
def pdf_folder(valid_pdf, multi_page_pdf, tmp_path):
    """A folder with a PDF, a corrupt PDF between good ones, and a subfolder."""
    folder = tmp_path / "docs"
    (folder / "sub").mkdir(parents=True)
    shutil.copy(valid_pdf, folder / "a.pdf")
    (folder / "b.pdf").write_bytes(b"this is not a real pdf file")
    shutil.copy(multi_page_pdf, folder / "c.pdf")
    shutil.copy(valid_pdf, folder / "sub" / "a.pdf")
    return folder


def _outputs(folder):
    return sorted(path.relative_to(folder).as_posix() for path in folder.rglob("*.docx"))


def test_main_folder_converts_every_pdf_despite_a_bad_one(pdf_folder, tmp_path, capsys):
    out = tmp_path / "new" / "converted"

    exit_code = main([str(pdf_folder), "--out-dir", str(out)])

    captured = capsys.readouterr()
    assert exit_code == 1
    assert _outputs(out) == ["a.docx", "c.docx"]
    assert _outputs(pdf_folder) == []
    assert captured.out.splitlines()[-1] == "Done: 2 succeeded, 1 failed."
    assert f"pdf2doc: {pdf_folder / 'b.pdf'}: " in captured.err


def test_main_recursive_recreates_subfolders(pdf_folder, tmp_path, capsys):
    (pdf_folder / "b.pdf").unlink()
    out = tmp_path / "converted"

    exit_code = main([str(pdf_folder), "--recursive", "--out-dir", str(out)])

    assert exit_code == 0
    assert _outputs(out) == ["a.docx", "c.docx", "sub/a.docx"]
    assert capsys.readouterr().out.splitlines()[-1] == "Done: 3 succeeded, 0 failed."


def test_main_accepts_several_files_around_options(valid_pdf, multi_page_pdf, tmp_path, capsys):
    (tmp_path / "valid.docx").write_text("already here")

    exit_code = main([valid_pdf, "--force", multi_page_pdf])

    assert exit_code == 0
    assert _outputs(tmp_path) == ["multi.docx", "valid.docx"]
    assert (tmp_path / "valid.docx").read_bytes().startswith(b"PK")


def test_main_batch_leaves_existing_outputs_without_force(valid_pdf, multi_page_pdf, capsys):
    existing = os.path.splitext(valid_pdf)[0] + ".docx"
    with open(existing, "w") as file:
        file.write("already here")

    exit_code = main([valid_pdf, multi_page_pdf])

    captured = capsys.readouterr()
    assert exit_code == 1
    assert "already exists" in captured.err
    assert "Done: 1 succeeded, 1 failed." in captured.out
    with open(existing) as file:
        assert file.read() == "already here"


def test_main_single_file_prints_no_batch_summary(valid_pdf, tmp_path, capsys):
    exit_code = main([valid_pdf, "--out-dir", str(tmp_path / "converted")])

    assert exit_code == 0
    assert _outputs(tmp_path) == ["converted/valid.docx"]
    assert "Done" not in capsys.readouterr().out


def test_main_output_option_is_refused_for_a_batch(pdf_folder, tmp_path, capsys):
    with pytest.raises(SystemExit) as exit_info:
        main([str(pdf_folder), "-o", str(tmp_path / "out.docx")])

    assert exit_info.value.code == 2
    assert "--out-dir" in capsys.readouterr().err


def test_main_out_dir_must_not_be_a_file(valid_pdf, not_a_pdf, capsys):
    with pytest.raises(SystemExit) as exit_info:
        main([valid_pdf, "--out-dir", not_a_pdf])

    assert exit_info.value.code == 2
    assert "not a folder" in capsys.readouterr().err


def test_main_file_name_the_terminal_cannot_show_is_escaped(valid_pdf, tmp_path, monkeypatch):
    amharic = tmp_path / "ሰላም.pdf"
    shutil.copy(valid_pdf, amharic)
    stdout = io.TextIOWrapper(io.BytesIO(), encoding="ascii")
    monkeypatch.setattr("sys.stdout", stdout)

    exit_code = main([str(amharic), valid_pdf])

    assert exit_code == 0
    assert b"Done: 2 succeeded, 0 failed." in stdout.buffer.getvalue()


def test_main_quiet_suppresses_success_lines_but_not_errors(pdf_folder, tmp_path, capsys):
    out = tmp_path / "converted"

    exit_code = main([str(pdf_folder), "--out-dir", str(out), "--quiet"])

    captured = capsys.readouterr()
    assert exit_code == 1
    assert "Converted" not in captured.out
    assert "Done: 2 succeeded, 1 failed." in captured.out
    assert f"pdf2doc: {pdf_folder / 'b.pdf'}: " in captured.err


def test_main_quiet_on_a_single_file_prints_nothing_but_still_converts(valid_pdf, tmp_path, capsys):
    output = str(tmp_path / "out.docx")

    exit_code = main([valid_pdf, "-o", output, "--quiet"])

    assert exit_code == 0
    assert os.path.exists(output)
    assert capsys.readouterr().out == ""


def test_main_verbose_announces_each_file_and_shows_elapsed_time(
    valid_pdf, multi_page_pdf, tmp_path, capsys
):
    exit_code = main([valid_pdf, multi_page_pdf, "--out-dir", str(tmp_path), "--verbose"])

    captured = capsys.readouterr()
    assert exit_code == 0
    assert f"Converting '{valid_pdf}' (1 page(s))..." in captured.err
    assert f"Converting '{multi_page_pdf}' (3 page(s))..." in captured.err
    assert re.search(r"via OCR\. \(\d+\.\d+s\)", captured.out)


def test_main_quiet_and_verbose_are_mutually_exclusive(valid_pdf, capsys):
    with pytest.raises(SystemExit) as exit_info:
        main([valid_pdf, "--quiet", "--verbose"])

    assert exit_info.value.code == 2
    assert "not allowed" in capsys.readouterr().err


def test_main_default_output_has_no_color_codes_when_not_a_tty(valid_pdf, tmp_path, capsys):
    exit_code = main([valid_pdf, "-o", str(tmp_path / "out.docx")])

    captured = capsys.readouterr()
    assert exit_code == 0
    assert "\x1b[" not in captured.out
    assert "\x1b[" not in captured.err


def test_table_prints_each_table(tmp_path, capsys):
    exit_code = main(["table", SAMPLES["table"](tmp_path)])

    captured = capsys.readouterr()
    assert exit_code == 0
    assert captured.out == (
        "Table 1\nMetric | Before | After\nPages  | 12     | 12\nTables | 5      | 3\n"
    )
    assert captured.err == ""
    assert _outputs(tmp_path) == []


def test_table_writes_csv_files_and_keeps_existing_ones(tmp_path, capsys):
    pdf, folder = SAMPLES["table"](tmp_path), tmp_path / "csv"
    path = folder / "table-table-1.csv"

    assert main(["table", pdf, "--csv", str(folder)]) == 0
    assert f"Wrote '{path}'." in capsys.readouterr().out
    assert path.read_text(encoding="utf-8").splitlines()[1] == "Pages,12,12"

    path.write_text("already here")
    assert main(["table", pdf, "--csv", str(folder)]) == 1
    assert "--force" in capsys.readouterr().err
    assert path.read_text() == "already here"
    assert main(["table", pdf, "--csv", str(folder), "--force"]) == 0
    assert path.read_text(encoding="utf-8").startswith("Metric")


def test_table_finds_tables_without_borders_on_request(tmp_path, capsys):
    pdf = SAMPLES["borderless"](tmp_path)

    assert main(["table", pdf]) == 0
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "No tables found" in captured.err

    assert main(["table", pdf, "--borderless"]) == 0
    assert "Hex nut" in capsys.readouterr().out


def test_table_reports_a_pdf_it_cannot_read(tmp_path, corrupt_pdf, capsys):
    assert main(["table", str(tmp_path / "missing.pdf")]) == 1
    assert "not found" in capsys.readouterr().err

    assert main(["table", corrupt_pdf]) == 1
    assert "pdf2doc: Could not open" in capsys.readouterr().err


def test_folder_named_table_can_still_be_converted(valid_pdf, tmp_path, monkeypatch):
    (tmp_path / "table").mkdir()
    shutil.copy(valid_pdf, tmp_path / "table" / "a.pdf")
    monkeypatch.chdir(tmp_path)

    assert main(["./table"]) == 0
    assert _outputs(tmp_path) == ["table/a.docx"]


def test_debug_writes_an_annotated_pdf_beside_the_docx(valid_pdf, tmp_path, capsys):
    out = tmp_path / "converted"

    exit_code = main([valid_pdf, "--out-dir", str(out), "--debug"])

    assert exit_code == 0
    assert sorted(path.name for path in out.iterdir()) == ["debug_valid.pdf", "valid.docx"]
    assert f"Debug PDF: '{out / 'debug_valid.pdf'}'." in capsys.readouterr().out


def test_debug_keeps_an_existing_debug_pdf_without_force(valid_pdf, tmp_path, capsys):
    existing = tmp_path / "debug_out.pdf"
    existing.write_text("already here")
    arguments = [valid_pdf, "-o", str(tmp_path / "out.docx"), "--debug"]

    assert main(arguments) == 1
    assert "debug_out.pdf" in capsys.readouterr().err
    assert existing.read_text() == "already here"
    assert _outputs(tmp_path) == []

    assert main([*arguments, "--force"]) == 0
    assert existing.read_bytes().startswith(b"%PDF")


@pytest.fixture
def numbered_pdf(tmp_path) -> str:
    """Six pages that say "Sheet 1" to "Sheet 6"."""
    return build_pdf(
        tmp_path,
        lambda page, index: page.insert_text((72, 72 + 40 * index), f"Sheet {index + 1}"),
        pages=6,
        name="numbered.pdf",
    )


@pytest.mark.parametrize(
    ("options", "sheets"),
    [
        (["--pages", "0,2,4"], [1, 3, 5]),
        (["--pages", "1,3,5", "--one-based"], [1, 3, 5]),
        (["--pages=1,3-4", "--one-based"], [1, 3, 4]),
        (["--pages", "4,0-1,1"], [1, 2, 5]),
        (["--start", "1", "--end", "3"], [2, 3]),
        (["--start", "2", "--end", "4", "--one-based"], [2, 3]),
        (["--start", "5", "--one-based"], [5, 6]),
    ],
)
def test_pages_are_chosen_as_the_user_numbers_them(numbered_pdf, tmp_path, options, sheets):
    output = tmp_path / "out.docx"

    assert main([numbered_pdf, "-o", str(output), *options]) == 0

    text = " ".join(p.text for p in Document(output).paragraphs)
    assert [int(number) for number in re.findall(r"Sheet (\d)", text)] == sheets


@pytest.mark.parametrize(
    ("options", "message"),
    [
        (["--pages", "0,6"], "page 6 (counting from 0) is out of range: the document has 6 pages."),
        (["--pages", "1,7", "--one-based"], "page 7 is out of range: the document has 6 pages."),
        (["--pages", "1-99999999999", "--one-based"], "page 7 is out of range"),
        (["--start", "8", "--one-based"], "start page 8 is out of range"),
        (["--end", "9"], "end page 9 (counting from 0) is out of range"),
        (["--start", "3", "--end", "3", "--one-based"], "start page 3 must be before end page 3"),
    ],
)
def test_page_outside_the_document_is_named_as_the_user_gave_it(
    numbered_pdf, tmp_path, capsys, options, message
):
    assert main([numbered_pdf, *options]) == 1

    assert message in capsys.readouterr().err
    assert _outputs(tmp_path) == []


@pytest.mark.parametrize(
    ("options", "message"),
    [
        (["--pages", "1,x"], "invalid page list '1,x'"),
        (["--pages", "5-2"], "it ends before it starts"),
        (["--pages", "1", "--end", "3"], "--pages cannot be combined with --start or --end"),
        (["--pages", "0", "--one-based"], "page numbers start at 1 with --one-based"),
        (["--start", "0", "--one-based"], "page numbers start at 1 with --one-based"),
        (["--start", "-1"], "page numbers start at 0"),
    ],
)
@pytest.mark.parametrize("command", [[], ["table"]])
def test_page_options_that_make_no_sense_are_usage_errors(
    numbered_pdf, capsys, command, options, message
):
    with pytest.raises(SystemExit) as exit_info:
        main([*command, numbered_pdf, *options])

    assert exit_info.value.code == 2
    assert message in capsys.readouterr().err


def test_every_pdf_of_a_batch_gets_the_chosen_pages(numbered_pdf, multi_page_pdf, tmp_path, capsys):
    options = ["--out-dir", str(tmp_path / "out"), "--pages", "1,3", "--one-based"]

    assert main([numbered_pdf, multi_page_pdf, *options]) == 0
    assert capsys.readouterr().out.count("Converted 2 page(s)") == 2


def test_failed_page_is_counted_from_one_on_request(tmp_path, capsys):
    pdf = build_damaged_pdf(tmp_path)

    assert main([pdf, "--one-based"]) == 0
    assert capsys.readouterr().err.startswith("pdf2doc: Page 2 could not be converted")

    assert main([pdf, "--one-based", "--strict", "--force"]) == 1
    assert capsys.readouterr().err.startswith("pdf2doc: Page 2 could not be converted")


def test_table_reads_the_chosen_pages(tmp_path, capsys):
    def draw(page, index):
        for x in (72, 200, 300):
            page.draw_line((x, 100), (x, 130))
        for y in (100, 130):
            page.draw_line((72, y), (300, y))
        page.insert_text((78, 118), f"Sheet {index + 1}")

    pdf = build_pdf(tmp_path, draw, pages=3)

    assert main(["table", pdf, "--pages", "1,3", "--one-based"]) == 0
    assert re.findall(r"Sheet \d", capsys.readouterr().out) == ["Sheet 1", "Sheet 3"]

    assert main(["table", pdf, "--pages", "4", "--one-based"]) == 1
    assert "page 4 is out of range: the document has 3 pages." in capsys.readouterr().err
