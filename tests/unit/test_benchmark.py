"""The scores of the benchmark: a perfect result gets full marks, and each kind of
mistake lowers the score it should."""

from __future__ import annotations

import pytest
from docx import Document
from docx.shared import Pt

np = pytest.importorskip("numpy")
pytest.importorskip("psutil")
pytest.importorskip("PIL")

import pymupdf  # noqa: E402

from benchmarks import metrics, report  # noqa: E402
from benchmarks.corpus import CORPUS  # noqa: E402
from benchmarks.docx_reader import Block, Cell, Output, read_docx  # noqa: E402
from benchmarks.runner import LIBRARIES, Conversion  # noqa: E402
from benchmarks.writer import Truth  # noqa: E402

ROWS = [["Name", "Age"], ["Ann", "31"], ["Bob", "45"]]
FIRST = "The ferry leaves the old harbour at seven."
SECOND = "Bread rises more slowly in winter."


def cells(rows):
    return [Cell(r, c, 1, 1, text) for r, row in enumerate(rows) for c, text in enumerate(row)]


def truth(**changes) -> Truth:
    values = {"flow": [FIRST, SECOND], "paragraphs": [FIRST, SECOND]}
    return Truth(**(values | changes))


def written(*texts: str, **changes) -> Output:
    return Output(blocks=[Block(text) for text in texts], **changes)


DOCUMENTS = [(kind, name) for kind, documents in CORPUS.items() for name in documents]


@pytest.mark.parametrize(("kind", "name"), DOCUMENTS, ids=[name for _, name in DOCUMENTS])
def test_what_is_recorded_of_a_document_is_what_its_pdf_holds(kind, name, tmp_path):
    expected = CORPUS[kind][name](tmp_path / "document.pdf")

    with pymupdf.open(tmp_path / "document.pdf") as document:
        assert document.page_count == expected.pages
        found = sorted(" ".join(page.get_text() for page in document).split())
    if kind == "Scans":
        assert found == []
        return
    recorded = sorted(" ".join(expected.flow + expected.labels + expected.running).split())
    # List labels are drawn but not recorded: every list numbers its items anew.
    labels = {"\u2022", "\u00b7", "a)", "b)", "c)", *(f"{number}." for number in range(12))}
    assert [word for word in found if word not in labels] == [
        word for word in recorded if word not in labels
    ]


def test_a_perfect_result_gets_full_marks():
    expected = truth(tables=[ROWS], pictures=[(100, 50)])
    expected.flow += [text for row in ROWS for text in row]
    output = written(FIRST, SECOND, tables=[cells(ROWS)], pictures=[(100, 50)])
    output.blocks += [Block(text, table=0) for row in ROWS for text in row]

    assert metrics.text_scores(expected, output) == (0, 1)
    assert set(metrics.structure_scores(expected, output).values()) == {1}


def test_nothing_written_gets_no_marks_for_text():
    assert metrics.text_scores(truth(), written()) == (1, 0)
    assert metrics.structure_scores(truth(), written())["paragraphs"] == 0


def test_character_errors_count_edits_per_character():
    errors, order = metrics.text_scores(truth(), written(FIRST.replace("old", "o1d"), SECOND))

    assert errors == pytest.approx(1 / len(f"{FIRST} {SECOND}"))
    assert order == 1


def test_text_in_the_wrong_order_lowers_the_reading_order():
    _, order = metrics.text_scores(truth(), written(SECOND, FIRST))

    assert 0.4 < order < 0.7


def test_chart_labels_may_be_anywhere_but_not_missing():
    expected = truth(labels=["Oslo", "Turin"])

    assert metrics.text_scores(expected, written(FIRST, "Turin Oslo", SECOND))[0] == 0
    assert metrics.text_scores(expected, written(FIRST, SECOND))[0] > 0


@pytest.mark.parametrize(
    "output",
    [
        written(FIRST, SECOND, running=["Annual report"]),
        written("Annual report", "1", FIRST, "Annual report", "2", SECOND),
    ],
    ids=["in a Word header", "on every page"],
)
def test_a_running_title_may_be_a_header_or_text(output):
    expected = truth(running=["Annual report", "1", "Annual report", "2"])

    assert metrics.text_scores(expected, output)[0] == 0


def test_split_and_joined_paragraphs_do_not_count():
    split = written("The ferry leaves the", "old harbour at seven.", SECOND)
    joined = written(f"{FIRST} {SECOND}")

    assert metrics.structure_scores(truth(), split)["paragraphs"] == pytest.approx(2 / 5)
    assert metrics.structure_scores(truth(), joined)["paragraphs"] == 0


def test_a_table_that_is_not_in_the_pdf_counts_against_the_result():
    scores = metrics.structure_scores(
        truth(), written(FIRST, SECOND, tables=[[Cell(0, 0, 1, 1, "")]])
    )

    assert scores["tables"] == scores["cells"] == 0
    assert scores["paragraphs"] == 1


def test_an_extra_row_does_not_spoil_the_rest_of_the_table():
    expected = truth(tables=[ROWS])
    output = written(FIRST, SECOND, tables=[cells([["Staff", ""], *ROWS])])

    scores = metrics.structure_scores(expected, output)

    assert scores["tables"] == 1
    assert 0.9 < scores["cells"] < 1


def test_pictures_are_matched_by_size():
    expected = truth(pictures=[(100, 50)])

    def score(*sizes):
        output = written(FIRST, SECOND, pictures=list(sizes))
        return metrics.structure_scores(expected, output)["images"]

    assert score((110, 45)) == 1
    assert score((300, 50)) == 0
    assert score((100, 50), (100, 50)) == pytest.approx(2 / 3)


def test_visual_score_falls_with_distance_and_ignores_blank_paper():
    page = np.full((792, 612), 255, dtype=np.uint8)
    for top in range(80, 400, 14):
        page[top : top + 7, 72:540:9] = 0
        page[top : top + 7, 73:540:9] = 0
    blank = np.full_like(page, 255)

    same = metrics.visual_score([page], [page])
    near = metrics.visual_score([page], [np.roll(page, 1, axis=0)])
    far = metrics.visual_score([page], [np.roll(page, 5, axis=0)])

    assert same == pytest.approx(1)
    assert same > near > 0.8 > far
    assert metrics.visual_score([page], [blank]) < 0.2
    assert metrics.visual_score([page], [page, blank]) == pytest.approx(0.5)


def test_reading_a_docx(tmp_path):
    document = Document()
    document.add_paragraph("Before")
    table = document.add_table(rows=2, cols=3)
    table.cell(0, 0).merge(table.cell(0, 1)).text = "Wide"
    table.cell(0, 2).merge(table.cell(1, 2)).text = "Tall"
    table.cell(1, 0).text = "Low"
    paragraph = document.add_paragraph()
    paragraph.add_run("After\ta tab")
    paragraph.add_run().add_picture(_picture(), width=Pt(100), height=Pt(50))
    document.sections[0].header.paragraphs[0].text = "Title"
    document.save(tmp_path / "document.docx")

    output = read_docx(tmp_path / "document.docx")

    assert [block.text for block in output.blocks] == [
        "Before",
        "Wide",
        "Tall",
        "Low",
        "After a tab",
    ]
    assert [block.table for block in output.blocks] == [None, 0, 0, 0, None]
    assert output.tables == [
        [Cell(0, 0, 1, 2, "Wide"), Cell(0, 2, 2, 1, "Tall"), Cell(1, 0, 1, 1, "Low")]
        + [Cell(1, 1, 1, 1, "")]
    ]
    assert output.pictures == [(100, 50)]
    assert output.running == ["Title"]


def _picture():
    import io

    return io.BytesIO(pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 8, 4)).tobytes("png"))


def _conversions() -> list[Conversion]:
    scores = {metric.key: 0.5 for metric in report.METRICS}
    good = scores | {"visual": 0.9, "seconds": 2.0}
    one, other = LIBRARIES
    return [
        Conversion(one, "Lists", "bullets", good),
        Conversion(other, "Lists", "bullets", scores),
        Conversion(one, "Scans", "letter", scores),
        Conversion(other, "Scans", "letter", {"visual": 0.0}, problem="exit code 1"),
    ]


def test_report_shows_both_libraries_for_every_metric_and_type():
    text = report.results(_conversions())

    assert "| Visual match (%)             |    70.0 |     25.0 |  pdf2doc |" in text
    assert "| Time per page (s) ↓          |    1.25 |     0.50 | pdf2docx |" in text
    assert "### The 1 documents that are not scans" in text
    assert "| Visual match (%)             |    90.0 |     50.0 |  pdf2doc |" in text
    for kind in ("Lists", "Scans"):
        rows = [line for line in text.splitlines() if line.startswith(f"| {kind}")]
        assert sum(line.count(" / ") for line in rows) == len(report.METRICS)
    assert "0.50 / failed" in text
    assert "- pdf2docx, `letter`: exit code 1" in text


def test_updating_the_page_replaces_only_the_results(tmp_path):
    page = tmp_path / "page.md"
    page.write_text(f"Before\n\n{report.START}\nold\n{report.END}\n\nAfter\n", encoding="utf-8")

    report.update_page(page, "new")

    text = page.read_text(encoding="utf-8")
    assert text == f"Before\n\n{report.START}\n\nnew\n\n{report.END}\n\nAfter\n"
