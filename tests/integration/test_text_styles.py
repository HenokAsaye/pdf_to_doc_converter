"""Each text style becomes the matching property of Word's runs."""

from __future__ import annotations

import pytest
from docx import Document
from docx.enum.text import WD_COLOR_INDEX

from pdf2doc.api import convert
from tests.samples import text_styles


@pytest.fixture
def all_runs(tmp_path):
    """The runs of the converted sample, in order."""
    output = tmp_path / "styles.docx"
    convert(text_styles(tmp_path), str(output))
    paragraphs = Document(str(output)).paragraphs
    return [run for paragraph in paragraphs for run in paragraph.runs]


@pytest.fixture
def runs(all_runs):
    """The runs by their text."""
    return {run.text.strip(): run for run in all_runs}


def _value(run, name: str, attribute: str = "val") -> str:
    (value,) = run._r.xpath(f"w:rPr/w:{name}/@w:{attribute}")
    return value


def test_strike_through(runs):
    assert runs["drop this"].font.strike
    assert not runs["Keep this,"].font.strike


def test_highlight_and_shading(runs):
    assert runs["in yellow"].font.highlight_color == WD_COLOR_INDEX.YELLOW
    assert _value(runs["blue"], "shd", "fill") == "CCE5FF"
    assert runs["Marked"].font.highlight_color is None


def test_subscript_and_superscript(all_runs):
    subscript, superscript = (run.font for run in all_runs if run.text == "2")
    assert subscript.subscript and not subscript.superscript
    assert superscript.superscript and not superscript.subscript
    # Word draws both at two thirds of their size, which makes the PDF's 7 points.
    assert subscript.size.pt == superscript.size.pt == 10.5


def test_character_spacing(runs):
    assert _value(runs["SPACED OUT TITLE"], "spacing") == "60"
    assert _value(runs["Slightly condensed text"], "spacing") == "-8"


def test_style_properties_are_in_schema_order(all_runs):
    order = ["strike", "color", "spacing", "sz", "highlight", "shd", "vertAlign"]
    for run in all_runs:
        names = [child.tag.rsplit("}", 1)[1] for child in run._r.xpath("w:rPr/*")]
        known = [name for name in names if name in order]
        assert known == sorted(known, key=order.index)
