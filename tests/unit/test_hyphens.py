from __future__ import annotations

from dataclasses import replace

import pytest

from pdf2doc.layout.analyze import hyphens
from pdf2doc.layout.analyze.hyphens import join_hyphenated
from pdf2doc.layout.config import LayoutConfig
from pdf2doc.layout.model import (
    Column,
    ColumnsBlock,
    Margins,
    PageLayout,
    Paragraph,
    Row,
    Section,
    Segment,
    TableBlock,
    TableBox,
)
from pdf2doc.layout.render.text import plain_text
from tests.factories import span

WORDS = "conversion decision making recover re cover well known present".split()


@pytest.fixture
def no_list(tmp_path) -> LayoutConfig:
    """No word list, whatever the system has."""
    path = tmp_path / "empty.txt"
    path.write_text("")
    return LayoutConfig(word_list=str(path))


@pytest.fixture
def with_list(tmp_path) -> LayoutConfig:
    path = tmp_path / "words.txt"
    path.write_text("\n".join(WORDS))
    return LayoutConfig(word_list=str(path))


def _paragraph(*lines: str) -> Paragraph:
    rows = [
        Row([Segment([span(line, 72, 100 + 14 * i)])], 100 + 14 * i, 10)
        for i, line in enumerate(lines)
    ]
    return Paragraph(rows, is_bullet=False)


def _joined(config: LayoutConfig, *blocks) -> None:
    page = PageLayout(612, 792, list(blocks))
    join_hyphenated([Section([page], Margins(72, 72, 72, 72))], config)


def _text(config: LayoutConfig, *lines: str, elsewhere: str = "") -> str:
    """The text of a paragraph of lines, in a document that also has elsewhere."""
    paragraph = _paragraph(*lines)
    _joined(config, paragraph, _paragraph(elsewhere or "Nothing."))
    return plain_text(paragraph.rows, config)


@pytest.mark.parametrize("words", ["no_list", "with_list"])
def test_split_word_is_joined_and_a_real_hyphen_kept(words, request):
    config = request.getfixturevalue(words)

    assert _text(config, "The conver-", "sion works") == "The conversion works"
    assert _text(config, "A well-", "known fact") == "A well-known fact"


@pytest.mark.parametrize(
    ("lines", "expected"),
    [
        (("an e-", "mail"), "an e-mail"),
        (("Jean-", "Paul"), "Jean-Paul"),
        (("a PDF-", "based form"), "a PDF-based form"),
        (("over TCP-", "IP"), "over TCP-IP"),
        (("a 3D-", "printed part"), "a 3D-printed part"),
        (("the mid-", "1990s"), "the mid-1990s"),
        (("state-", "of-the-art"), "state-of-the-art"),
        (("state-of-", "the-art"), "state-of-the-art"),
        (("a pause --", "then"), "a pause --then"),
        (("a pause -", "then"), "a pause -then"),
    ],
)
def test_hyphen_that_does_not_split_a_word_is_kept(no_list, lines, expected):
    assert _text(no_list, *lines) == expected


def test_word_list_decides_when_both_pieces_are_words(no_list, with_list):
    assert _text(with_list, "decision-", "making") == "decision-making"
    assert _text(with_list, "to re-", "cover it") == "to recover it"
    assert _text(with_list, "CONVER-", "SION") == "CONVERSION"
    assert _text(no_list, "decision-", "making") == "decisionmaking"


def test_the_rest_of_the_document_decides_before_the_word_list(no_list, with_list):
    assert _text(with_list, "to re-", "cover it", elsewhere="We re-cover it.") == "to re-cover it"
    assert _text(no_list, "self-", "ish", elsewhere="So selfish!") == "selfish"
    pieces = "A decision is in the making."
    assert _text(no_list, "decision-", "making", elsewhere=pieces) == "decision-making"


def test_split_words_are_not_evidence_for_their_pieces(no_list):
    assert _text(no_list, "conver-", "sion", elsewhere="to conver-") == "conversion"


def test_words_in_other_scripts_and_with_ligatures_are_joined(no_list):
    assert _text(no_list, "die Straßen-", "bahn") == "die Straßenbahn"
    assert _text(no_list, "ሰላ-", "ምታ") == "ሰላምታ"
    assert _text(no_list, "of-", "ﬁce", elsewhere="the office") == "ofﬁce"


def test_unicode_hyphen_is_handled_like_the_plain_one(no_list):
    assert _text(no_list, "conver\u2010", "sion") == "conversion"
    assert _text(no_list, "well\u2010", "known") == "well\u2010known"


def test_hyphen_in_a_span_of_its_own_and_words_apart_by_a_gap(no_list):
    first = [span("the", 72, 100, x1=87), span("conver", 92, 100, x1=120)]
    first += [span("-", 120, 100, x1=123), span(" ", 123, 100, x1=126)]
    rows = [Row([Segment(first)], 100, 10), Row([Segment([span("sion", 72, 114)])], 114, 10)]

    _joined(no_list, Paragraph(rows, is_bullet=False))

    assert plain_text(rows, no_list) == "the conversion"


def test_paragraphs_in_columns_and_table_cells_are_joined(no_list):
    column, cell = _paragraph("conver-", "sion"), _paragraph("impor-", "tant")
    box = TableBox(0, 0, 1, 1, [0, 1], [0, 1], [])

    _joined(
        no_list,
        ColumnsBlock([Column(0, 1, [column])], 0, 1),
        TableBlock(box, {(0, 0): [TableBlock(box, {(0, 0): [cell]})]}),
    )

    assert plain_text(column.rows, no_list) == "conversion"
    assert plain_text(cell.rows, no_list) == "important"


def test_system_without_a_word_list_is_no_error(monkeypatch, no_list):
    monkeypatch.setattr(hyphens, "_SYSTEM_WORD_LIST", "/does/not/exist")
    hyphens._read_words.cache_clear()
    try:
        assert _text(replace(no_list, word_list=None), "conver-", "sion") == "conversion"
    finally:
        hyphens._read_words.cache_clear()
