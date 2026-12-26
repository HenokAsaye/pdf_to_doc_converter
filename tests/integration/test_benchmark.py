"""The benchmark command, on a few documents. It needs LibreOffice, so the CI job that
runs the whole benchmark covers it where the other jobs do not."""

from __future__ import annotations

import importlib.util
import json
import shutil
from pathlib import Path

import pytest

for package in ("numpy", "psutil", "pdf2docx", "pytesseract"):
    pytest.importorskip(package)

from benchmarks import runner  # noqa: E402
from benchmarks.report import METRICS  # noqa: E402

ROOT = Path(__file__).parents[2]


@pytest.fixture
def command():
    spec = importlib.util.spec_from_file_location("command", ROOT / "scripts" / "benchmark.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def folder():
    """A folder in the repository, as LibreOffice from a snap cannot read /tmp."""
    path = ROOT / "build" / "benchmark-test"
    shutil.rmtree(path, ignore_errors=True)
    yield path
    shutil.rmtree(path, ignore_errors=True)


@pytest.mark.skipif(
    not any(map(shutil.which, ("soffice", "libreoffice"))), reason="LibreOffice not installed"
)
@pytest.mark.skipif(shutil.which("tesseract") is None, reason="Tesseract not installed")
def test_command_scores_both_libraries_on_every_metric(command, folder, capsys):
    options = ["--types", "Lists", "--repeat", "1", "--output", str(folder)]
    assert command.main(options) == 0

    assert "| Lists " in capsys.readouterr().out
    conversions = json.loads((folder / "results.json").read_text())["conversions"]
    assert {item["library"] for item in conversions} == set(runner.LIBRARIES)
    for item in conversions:
        assert set(item["scores"]) == {metric.key for metric in METRICS}
        assert item["scores"]["converted"] == 1
        assert item["scores"]["visual"] > 0.3


def test_a_file_that_cannot_be_converted_scores_nothing(tmp_path):
    pdf, docx = tmp_path / "input.pdf", tmp_path / "output.docx"
    pdf.write_text("This is not a PDF.")
    conversion = runner.Conversion("pdf2doc", "Lists", "input")

    runner._convert(conversion, pdf, docx, 1, runner.Truth())
    runner._score(conversion, pdf, docx, runner.Truth())

    assert "ConversionError" in conversion.problem
    assert conversion.scores == {**runner.NOTHING_RIGHT, "converted": 0}


def test_without_libreoffice_it_says_what_to_install(command, monkeypatch, capsys):
    monkeypatch.setattr(shutil, "which", lambda name: None)

    assert command.main([]) == 1

    assert "LibreOffice was not found. Install it" in capsys.readouterr().err
