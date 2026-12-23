"""One page that cannot be converted must not cost the others."""

from __future__ import annotations

import logging

import pymupdf
import pytest
from docx import Document
from docx.oxml.ns import qn
from docx.shared import Pt

from pdf2doc import Converter
from pdf2doc.api import ConversionError, convert
from pdf2doc.cli import main
from pdf2doc.layout import parallel, pipeline
from pdf2doc.layout.extract import extract_page
from tests.pdfs import (
    build_damaged_pdf,
    build_pdf_with_missing_page,
    build_pdf_with_unwritable_text,
)


@pytest.fixture
def damaged_pdf(tmp_path) -> str:
    return build_damaged_pdf(tmp_path)


@pytest.fixture
def missing_page_pdf(tmp_path) -> str:
    return build_pdf_with_missing_page(tmp_path)


def _text(docx) -> str:
    return "\n".join(p.text for p in Document(docx).paragraphs)


def _margins(docx) -> list[tuple]:
    return [
        (s.left_margin, s.right_margin, s.top_margin, s.bottom_margin)
        for s in Document(docx).sections
    ]


@pytest.mark.parametrize("workers", [1, 2])
def test_other_pages_convert_and_the_result_names_the_failed_one(
    damaged_pdf, tmp_path, caplog, workers
):
    output = tmp_path / "out.docx"

    result = convert(damaged_pdf, output, workers=workers)

    assert result.failed_pages == (1,)
    assert result.pages_converted == result.native_pages == 2
    assert "Page 1 content" in _text(output)
    assert "Page 3 content" in _text(output)
    [warning] = [r for r in caplog.records if r.name.startswith("pdf2doc")]
    assert warning.levelno == logging.WARNING
    assert "Page 1 (counting from 0)" in warning.getMessage()


def test_failed_page_is_kept_in_place_as_an_image_of_the_page(damaged_pdf, tmp_path):
    output = tmp_path / "out.docx"

    convert(damaged_pdf, output)

    document = Document(output)
    first, image, last = document.paragraphs
    assert first.text == "Page 1 content"
    assert last.text == "Page 3 content"
    assert image.paragraph_format.page_break_before
    assert last.paragraph_format.page_break_before
    [anchor] = image._p.iter(qn("wp:anchor"))
    extent = anchor.find(qn("wp:extent"))
    assert (int(extent.get("cx")), int(extent.get("cy"))) == (Pt(612), Pt(792))

    [blip] = image._p.iter(qn("a:blip"))
    drawn = pymupdf.Pixmap(document.part.related_parts[blip.get(qn("r:embed"))].blob)
    with pymupdf.open(damaged_pdf) as pdf:
        assert drawn.samples == pdf[1].get_pixmap(dpi=150).samples


def test_failed_page_does_not_change_the_margins_of_the_others(damaged_pdf, tmp_path):
    convert(damaged_pdf, tmp_path / "all.docx")
    convert(damaged_pdf, tmp_path / "good.docx", pages=[0, 2])

    assert _margins(tmp_path / "all.docx") == _margins(tmp_path / "good.docx")


@pytest.mark.parametrize("workers", [1, 2])
def test_page_that_cannot_be_opened_is_left_blank(missing_page_pdf, tmp_path, caplog, workers):
    output = tmp_path / "out.docx"

    result = convert(missing_page_pdf, output, workers=workers)

    assert result.failed_pages == (3,)
    assert result.pages_converted == 3
    assert "Page 3 content" in _text(output)
    assert "it was left blank" in caplog.text
    assert len(Document(output).sections) == 1  # the blank page has the others' size


def test_failed_pages_are_indexes_in_the_pdf_not_in_the_selection(damaged_pdf, tmp_path):
    result = convert(damaged_pdf, tmp_path / "out.docx", pages=[1, 2])

    assert result.failed_pages == (1,)


def test_pdf_whose_only_page_fails_is_kept_as_an_image(damaged_pdf, tmp_path):
    output = tmp_path / "out.docx"

    result = convert(damaged_pdf, output, pages=[1])

    assert (result.pages_converted, result.failed_pages) == (0, (1,))
    assert len(list(Document(output).element.body.iter(qn("wp:anchor")))) == 1


def test_extraction_failure_is_kept_as_an_image(multi_page_pdf, tmp_path, monkeypatch, caplog):
    def fail_on_second(page, config, ocr):
        if page.number == 1:
            raise KeyError("ext")
        return extract_page(page, config, ocr)

    monkeypatch.setattr(parallel, "extract_page", fail_on_second)

    result = convert(multi_page_pdf, tmp_path / "out.docx")

    assert result.failed_pages == (1,)
    assert "(KeyError: 'ext'); it was kept as an image" in caplog.text


@pytest.mark.parametrize("step", ["page_extent", "layout_page"])
def test_analysis_failure_is_kept_as_an_image(multi_page_pdf, tmp_path, monkeypatch, step):
    original = getattr(pipeline, step)

    def fail_on_second(content, *args):
        if any("Page 2" in span.text for span in content.spans):
            raise ZeroDivisionError("division by zero")
        return original(content, *args)

    monkeypatch.setattr(pipeline, step, fail_on_second)

    result = convert(multi_page_pdf, tmp_path / "out.docx")

    assert result.failed_pages == (1,)
    assert "Page 3 content" in _text(tmp_path / "out.docx")


def test_every_failed_page_is_reported(multi_page_pdf, tmp_path, monkeypatch):
    def fail(*args):
        raise ValueError("bad page")

    monkeypatch.setattr(pipeline, "layout_page", fail)

    with pytest.raises(ConversionError, match="Page 0"):  # the images fail as well
        convert(multi_page_pdf, tmp_path / "out.docx")

    monkeypatch.undo()
    monkeypatch.setattr(parallel, "extract_page", fail)

    assert convert(multi_page_pdf, tmp_path / "out.docx").failed_pages == (0, 1, 2)


def test_problem_that_is_no_page_s_fault_still_stops_the_conversion(
    multi_page_pdf, tmp_path, monkeypatch
):
    def fail(*args):
        raise ConversionError("OCR needs the Tesseract engine")

    monkeypatch.setattr(parallel, "extract_page", fail)

    with pytest.raises(ConversionError, match="OCR needs"):
        convert(multi_page_pdf, tmp_path / "out.docx")


@pytest.mark.parametrize("workers", [1, 2])
@pytest.mark.parametrize(
    ("build", "page"), [(build_damaged_pdf, 1), (build_pdf_with_missing_page, 3)]
)
def test_strict_raises_and_writes_nothing(tmp_path, build, page, workers):
    output = tmp_path / "out.docx"

    with pytest.raises(ConversionError, match=rf"Page {page} \(counting from 0\)"):
        convert(build(tmp_path), output, strict=True, workers=workers)

    assert not output.exists()


def test_strict_changes_nothing_when_every_page_converts(multi_page_pdf, tmp_path):
    convert(multi_page_pdf, tmp_path / "default.docx")
    result = convert(multi_page_pdf, tmp_path / "strict.docx", strict=True)

    assert result.failed_pages == ()
    assert (tmp_path / "strict.docx").read_bytes() == (tmp_path / "default.docx").read_bytes()


def test_converter_ignore_page_error_false_raises(damaged_pdf, tmp_path):
    converter = Converter(damaged_pdf)

    assert converter.convert(tmp_path / "out.docx").failed_pages == (1,)
    with pytest.raises(ConversionError, match="Page 1"):
        converter.convert(tmp_path / "strict.docx", ignore_page_error=False)


def test_pdf2docx_engine_reports_the_pages_it_leaves_out(tmp_path, caplog):
    pytest.importorskip("pdf2docx")
    pdf, output = build_pdf_with_unwritable_text(tmp_path), tmp_path / "out.docx"

    result = convert(pdf, output, engine="pdf2docx")

    assert (result.pages_converted, result.failed_pages) == (2, (1,))
    assert "Page 3 content" in _text(output)
    [record] = [r for r in caplog.records if r.levelno >= logging.WARNING]
    assert "Page 1 (counting from 0)" in record.getMessage()

    with pytest.raises(ConversionError):
        convert(pdf, tmp_path / "strict.docx", engine="pdf2docx", strict=True)
    assert not (tmp_path / "strict.docx").exists()


@pytest.mark.parametrize("options", [[], ["--quiet"]])
def test_cli_warns_about_the_failed_page_and_succeeds(damaged_pdf, tmp_path, capsys, options):
    output = tmp_path / "out.docx"

    exit_code = main([damaged_pdf, "-o", str(output), *options])

    captured = capsys.readouterr()
    assert exit_code == 0
    assert output.exists()
    assert captured.err.count("\n") == 1
    assert captured.err.startswith("pdf2doc: Page 1 (counting from 0) could not be converted")
    summary = f"Converted 2 page(s) to '{output}': 2 native, 0 via OCR, 1 failed.\n"
    assert captured.out == ("" if options else summary)


def test_cli_strict_fails_only_the_pdf_with_the_bad_page(damaged_pdf, valid_pdf, tmp_path, capsys):
    exit_code = main([damaged_pdf, valid_pdf, "--out-dir", str(tmp_path / "out"), "--strict"])

    captured = capsys.readouterr()
    assert exit_code == 1
    assert f"{damaged_pdf}: Page 1 (counting from 0)" in captured.err
    assert "1 succeeded, 1 failed" in captured.out
    assert [p.name for p in (tmp_path / "out").iterdir()] == ["valid.docx"]
