"""Running titles and page numbers become Word headers and footers."""

from __future__ import annotations

import pymupdf
import pytest
from docx import Document
from docx.oxml.ns import qn
from docx.shared import Pt

from pdf2doc.api import convert
from tests.pdfs import LEFT, LOREM, PITCH, RIGHT, SIZE, build_pdf, text_width, wrap
from tests.samples import report

LINES = wrap(" ".join([LOREM] * 200), RIGHT - LEFT)


def _body(page: pymupdf.Page, index: int, count: int = 46) -> None:
    for i, line in enumerate(LINES[index * count : (index + 1) * count]):
        page.insert_text((LEFT, 90 + i * PITCH), line, fontsize=SIZE)


def _right(page: pymupdf.Page, y: float, text: str) -> None:
    page.insert_text((RIGHT - text_width(text, size=9), y), text, fontsize=9)


def _convert(tmp_path, draw, pages: int):
    output = tmp_path / "out.docx"
    result = convert(build_pdf(tmp_path, draw, pages=pages), output)
    return Document(output), result


def _text(part) -> str:
    return "\n".join(paragraph.text for paragraph in part.paragraphs)


def _fields(part) -> list[str]:
    return [e.text.strip() for e in part._element.iter(qn("w:instrText"))]


def test_report_gets_a_header_and_a_numbered_footer(tmp_path):
    output = tmp_path / "out.docx"

    convert(report(tmp_path), output)

    document = Document(output)
    cover, body = document.sections
    assert cover.header.is_linked_to_previous and cover.footer.is_linked_to_previous
    assert _text(body.header) == "Annual Report\tAcme Corp"
    assert _text(body.footer) == "Page 1 of 3"
    assert _fields(body.footer) == ["PAGE"]
    assert body._sectPr.xpath("w:pgNumType/@w:start") == ["1"]
    title, *text = document.paragraphs
    assert title.text == "Annual Report"
    assert " ".join(paragraph.text for paragraph in text).startswith(LOREM)
    assert not any("Acme" in p.text or "Page" in p.text for p in text)
    assert not any(p.paragraph_format.page_break_before for p in text)


def test_page_number_field_is_a_complete_word_field(tmp_path):
    output = tmp_path / "out.docx"

    convert(report(tmp_path), output)

    footer = Document(output).sections[1].footer
    [run] = [r for r in footer.paragraphs[0].runs if r._r.find(qn("w:instrText")) is not None]
    marks = [e.get(qn("w:fldCharType")) for e in run._r.iter(qn("w:fldChar"))]
    assert marks == ["begin", "separate", "end"]
    assert [e.tag for e in run._r][-2:] == [qn("w:t"), qn("w:fldChar")]


def test_two_sided_book_gets_odd_even_and_first_page_headers(tmp_path):
    def draw(page: pymupdf.Page, index: int) -> None:
        number = str(index + 1)
        if index % 8 == 0:
            page.insert_text((306, 756), number, fontsize=9)
        elif index % 2:
            page.insert_text((LEFT, 48), number, fontsize=9)
            _right(page, 48, "The Book")
        else:
            page.insert_text((LEFT, 48), f"Part {'AB'[index // 8]}", fontsize=9)
            _right(page, 48, number)
        _body(page, index)

    document, _ = _convert(tmp_path, draw, 16)

    assert document.settings.odd_and_even_pages_header_footer
    first, second = document.sections
    assert _text(first.header) == "Part A\t3"
    assert _text(first.even_page_header) == "2\tThe Book"
    assert first.different_first_page_header_footer
    assert _text(first.first_page_header) == ""
    assert _text(first.first_page_footer) == "1"
    assert _text(second.header) == "Part B\t11"
    assert second.even_page_header.is_linked_to_previous
    assert second.first_page_footer.is_linked_to_previous
    assert not second._sectPr.xpath("w:pgNumType")


def test_section_without_a_header_does_not_inherit_one(tmp_path):
    def draw(page: pymupdf.Page, index: int) -> None:
        if index == 3:
            page.set_mediabox(pymupdf.Rect(0, 0, 792, 612))
            page.insert_text((LEFT, 200), "A wide page", fontsize=SIZE)
            return
        page.insert_text((LEFT, 48), "Title", fontsize=9)
        _right(page, 756, str(index + 1))
        _body(page, index)

    document, _ = _convert(tmp_path, draw, 7)

    assert [_text(section.header) for section in document.sections] == ["Title", "", "Title"]
    [empty] = document.sections[1].header.paragraphs
    assert empty.paragraph_format.line_spacing == Pt(1)  # too low to move the body
    assert not any(s._sectPr.xpath("w:pgNumType") for s in document.sections)


def test_section_does_not_repeat_the_settings_of_the_one_before(tmp_path):
    def draw(page: pymupdf.Page, index: int) -> None:
        if index == 0:
            page.insert_text((LEFT, 300), "Cover", fontsize=28)
            return
        if index != 1:
            page.insert_text((LEFT, 48), f"Part {'AB'[index // 5]}", fontsize=9)
        _right(page, 756, str(index))
        _body(page, index)

    document, _ = _convert(tmp_path, draw, 9)

    _, first, second = document.sections
    assert (_text(first.header), _text(second.header)) == ("Part A", "Part B")
    assert first._sectPr.xpath("w:pgNumType/@w:start") == ["1"]
    assert first.different_first_page_header_footer
    assert not second._sectPr.xpath("w:pgNumType")
    assert not second.different_first_page_header_footer


def test_even_pages_of_a_section_that_does_not_alternate_show_its_header(tmp_path):
    def draw(page: pymupdf.Page, index: int) -> None:
        title = ("Left", "Right")[index % 2] if index < 6 else "Appendix"
        page.insert_text((LEFT, 48), title, fontsize=9)
        _body(page, index)

    document, _ = _convert(tmp_path, draw, 9)

    _, appendix = document.sections
    assert _text(appendix.header) == _text(appendix.even_page_header) == "Appendix"


def test_section_ends_in_its_last_paragraph(tmp_path):
    """An empty paragraph after a full page would become a page of its own."""

    def draw(page: pymupdf.Page, index: int) -> None:
        page.insert_text((LEFT, 48), f"Part {'AB'[index // 3]}", fontsize=9)
        _body(page, index)

    document, _ = _convert(tmp_path, draw, 6)

    assert len(document.sections) == 2
    assert all(paragraph.text for paragraph in document.paragraphs)


def test_repeated_logo_goes_to_its_place_in_the_header(tmp_path):
    logo = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 60, 30))
    logo.clear_with(90)

    def draw(page: pymupdf.Page, index: int) -> None:
        page.insert_image((LEFT, 24, LEFT + 60, 54), pixmap=logo)
        _right(page, 44, "Title")
        _body(page, index)

    document, _ = _convert(tmp_path, draw, 3)

    header = document.sections[0].header
    assert _text(header) == "Title"
    assert len(list(header._element.iter(qn("wp:anchor")))) == 1
    assert not list(document.element.body.iter(qn("w:drawing")))


def test_blank_page_between_numbered_ones_stays(tmp_path):
    def draw(page: pymupdf.Page, index: int) -> None:
        if index != 3:
            page.insert_text((LEFT, 48), "Title", fontsize=9)
            page.insert_text((LEFT, 200), f"Page of {'abcdefg'[index]}", fontsize=SIZE)

    document, _ = _convert(tmp_path, draw, 7)

    before, after = document.sections
    assert after.different_first_page_header_footer
    assert _text(after.first_page_header) == ""
    texts = [paragraph.text for paragraph in document.paragraphs]
    assert texts[3:5] == ["", "Page of e"]
    assert document.paragraphs[4].paragraph_format.page_break_before


def test_header_that_word_cannot_show_costs_only_its_pages(tmp_path, monkeypatch):
    from pdf2doc.layout.render import headers

    def fail(*args):
        raise KeyError("picture")

    monkeypatch.setattr(headers, "render_paragraph", fail)

    def draw(page: pymupdf.Page, index: int) -> None:
        if index < 3:
            page.insert_text((LEFT, 48), "Title", fontsize=9)
        page.insert_text((LEFT, 200), f"Text {'abcdef'[index]}", fontsize=SIZE)

    document, result = _convert(tmp_path, draw, 6)

    assert result.failed_pages == (0, 1, 2)
    assert "Text f" in _text(document)


@pytest.mark.parametrize("workers", [1, 2])
def test_headers_are_the_same_with_any_number_of_workers(tmp_path, workers):
    output = tmp_path / "out.docx"

    convert(report(tmp_path), output, workers=workers)

    assert _text(Document(output).sections[1].footer) == "Page 1 of 3"
