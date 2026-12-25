from __future__ import annotations

import inspect
import io
import os
from pathlib import Path

import pymupdf
import pytest
from docx import Document

from pdf2doc import Converter, parse
from tests.samples import SAMPLES


def _text(docx) -> str:
    return "\n".join(p.text for p in Document(docx).paragraphs)


def test_converter_writes_next_to_the_pdf_by_default(valid_pdf):
    with Converter(valid_pdf) as converter:
        result = converter.convert()

    assert result.output_path == os.path.splitext(valid_pdf)[0] + ".docx"
    assert "Hello pdf2doc test document." in _text(result.output_path)


def test_converter_from_stream_can_convert_more_than_once(multi_page_pdf, tmp_path):
    with open(multi_page_pdf, "rb") as stream:
        converter = Converter(stream=stream)
    first, second = tmp_path / "first.docx", io.BytesIO()

    converter.convert(first, start=0, end=1)
    converter.convert(second, pages=[2])
    converter.close()

    assert "Page 1 content" in _text(first)
    assert "Page 3 content" in _text(io.BytesIO(second.getvalue()))


def test_converter_pages_take_precedence_over_start(multi_page_pdf, tmp_path):
    result = Converter(multi_page_pdf).convert(tmp_path / "out.docx", 0, None, [1])

    assert result.pages_converted == 1
    assert "Page 2 content" in _text(tmp_path / "out.docx")


@pytest.mark.parametrize("arguments", [{}, {"pdf_file": "a.pdf", "stream": b"%PDF"}])
def test_converter_needs_exactly_one_source(arguments):
    with pytest.raises(ValueError, match="exactly one"):
        Converter(**arguments)


def test_parse_takes_pdf2docx_positional_arguments(encrypted_pdf, tmp_path):
    output = tmp_path / "out.docx"

    result = parse(encrypted_pdf, str(output), "secret123", 0, None)

    assert result.pages_converted == 1
    assert "secret" in _text(output)


def test_signatures_match_pdf2docx():
    pdf2docx = pytest.importorskip("pdf2docx")

    def names(function, skip_self=False):
        parameters = list(inspect.signature(function).parameters.values())
        return [
            p.name for p in parameters[1 if skip_self else 0 :] if p.kind is p.POSITIONAL_OR_KEYWORD
        ]

    assert names(parse) == names(pdf2docx.parse)
    assert names(Converter.convert, True) == names(pdf2docx.Converter.convert, True)
    assert names(Converter.extract_tables, True) == names(pdf2docx.Converter.extract_tables, True)
    assert names(Converter.debug_page, True) == names(pdf2docx.Converter.debug_page, True)
    assert names(Converter.__init__, True) == names(pdf2docx.Converter.__init__, True)


def test_parse_accepts_path_objects(valid_pdf, tmp_path):
    result = parse(Path(valid_pdf), tmp_path / "out.docx")

    assert result.pages_converted == 1


def test_pdf2docx_table_example_runs_unchanged(tmp_path, capsys):
    pdf_file = SAMPLES["table"](tmp_path)

    # The example from pdf2docx's documentation.
    cv = Converter(pdf_file)
    tables = cv.extract_tables(start=0, end=1)
    cv.close()

    for table in tables:
        print(table)

    assert capsys.readouterr().out == (
        "[['Metric', 'Before', 'After'], ['Pages', '12', '12'], ['Tables', '5', '3']]\n"
    )


@pytest.mark.parametrize("sample", ["table", "rotated", "borderless", "chart"])
def test_extract_tables_returns_what_pdf2docx_does(sample, tmp_path):
    pdf2docx = pytest.importorskip("pdf2docx")
    pdf = SAMPLES[sample](tmp_path)
    original = pdf2docx.Converter(pdf)
    expected = original.extract_tables()
    original.close()

    assert Converter(pdf).extract_tables() == expected


def test_extract_tables_takes_pdf2docx_options(tmp_path):
    converter = Converter(SAMPLES["borderless"](tmp_path))

    assert converter.extract_tables(0, None, [0]) == []
    assert len(converter.extract_tables(extract_stream_table=True, ignore_page_error=False)) == 1


def test_debug_page_converts_one_page_and_names_the_debug_pdf_as_pdf2docx_does(
    multi_page_pdf, tmp_path
):
    result = Converter(multi_page_pdf).debug_page(1)

    assert result.output_path == str(tmp_path / "multi.docx")
    assert result.pages_converted == 1
    with pymupdf.open(tmp_path / "debug_multi.pdf") as debug:
        assert len(debug) == 1
        assert "Page 2 content" in debug[0].get_text()


def test_debug_page_takes_pdf2docx_positional_arguments(valid_pdf, tmp_path):
    names = ("out.docx", "debug.pdf", "layout.json")

    Converter(valid_pdf).debug_page(0, *(str(tmp_path / name) for name in names))

    assert all((tmp_path / name).exists() for name in names)


def test_debug_page_of_a_stream_needs_a_path_for_the_debug_pdf(valid_pdf, tmp_path):
    converter = Converter(stream=Path(valid_pdf).read_bytes())

    with pytest.raises(ValueError, match="debug_pdf is required"):
        converter.debug_page(0, tmp_path / "out.docx")
