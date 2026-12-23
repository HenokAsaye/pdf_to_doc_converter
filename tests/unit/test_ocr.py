"""OCR extraction: Tesseract's lines become spans that share a baseline and a
size, picture regions and picture-like pages keep their image, and a missing
Tesseract is reported, not crashed on. Tesseract is mocked with hOCR built in
tests/hocr.py; a real end-to-end run lives in tests/integration/test_ocr.py."""

from __future__ import annotations

import sys

import pymupdf
import pytest

from pdf2doc.errors import ConversionError
from pdf2doc.layout.config import DEFAULT_CONFIG, LayoutConfig
from pdf2doc.layout.extract.ocr import (
    check_language,
    ensure_available,
    recognize_page,
)
from pdf2doc.layout.extract.scan import Scan
from pdf2doc.layout.model import Picture
from tests import hocr

SCALE = 612 / 2550
"""PDF points per pixel of a Letter page rendered at 300 dpi."""


def px(points: float) -> int:
    return round(points / SCALE)


def ink_box(text: str, fontname: str, x: float, baseline: float, size: float) -> hocr.Box:
    """The box Tesseract reports for a word: around its ink, not its advance."""
    font = pymupdf.Font(fontname)
    first, last = ord(text[0]), ord(text[-1])
    lead = font.glyph_bbox(first).x0 * size
    end = (font.text_length(text, 1) - font.glyph_advance(last) + font.glyph_bbox(last).x1) * size
    return (px(x + lead), px(baseline - 0.75 * size), px(x + end), px(baseline))


def sans_word(text: str, x: float, baseline: float, size: float, confidence: int = 95) -> str:
    return hocr.word(text, ink_box(text, "helv", x, baseline, size), confidence)


def mono_word(text: str, x: float, baseline: float, size: float) -> str:
    return hocr.word(text, ink_box(text, "cour", x, baseline, size))


def text_line(*words: str, baseline: float, size: float, height_factor: float = 1.08) -> str:
    box = (px(50), px(baseline - size), px(550), px(baseline))
    return hocr.line(box, *words, height=px(size / height_factor), offset=0)


def letter_page() -> pymupdf.Page:
    return pymupdf.open().new_page(width=612, height=792)


@pytest.fixture
def tesseract(monkeypatch):
    """Make Tesseract return the given hOCR, and find the page turned by turn
    degrees; returns the images it was given to read."""
    pytesseract = pytest.importorskip("pytesseract")
    images = []

    def answer(data: bytes, turn: int = 0, confidence: float = 30.0) -> list:
        def read(image, **kwargs):
            images.append(image)
            return data

        orientation = {"rotate": turn, "orientation_conf": confidence}
        monkeypatch.setattr(pytesseract, "image_to_pdf_or_hocr", read)
        monkeypatch.setattr(pytesseract, "image_to_osd", lambda *a, **k: orientation)
        return images

    return answer


def test_words_of_a_line_share_its_baseline_and_size(tesseract):
    tesseract(
        hocr.page(
            text_line(
                sans_word("Short", 72, 100, 10),
                sans_word("gypsy", 110, 104, 10),
                baseline=100,
                size=10,
            )
        )
    )

    spans = recognize_page(letter_page(), [], DEFAULT_CONFIG).spans

    assert [s.text for s in spans] == ["Short ", "gypsy"]
    assert spans[0].baseline == spans[1].baseline == pytest.approx(100, abs=0.3)
    assert spans[0].size == spans[1].size


def test_size_matches_the_scan_rounded_down_to_a_half_point(tesseract):
    words = [
        sans_word(w, 72 + 60 * i, 100, 10.3) for i, w in enumerate("The quick brown fox".split())
    ]
    tesseract(hocr.page(text_line(*words, baseline=100, size=10.3)))

    spans = recognize_page(letter_page(), [], DEFAULT_CONFIG).spans

    assert spans[0].size == 10.0


def test_size_comes_from_widths_when_the_scan_reports_unusual_line_heights(tesseract):
    sentence = "Alle uien kerrie en zout bij de linzen voegen"
    words = [sans_word(w, 72 + 50 * i, 100, 10.3) for i, w in enumerate(sentence.split())]
    tesseract(hocr.page(text_line(*words, baseline=100, size=10.3, height_factor=1.6)))

    spans = recognize_page(letter_page(), [], DEFAULT_CONFIG).spans

    assert spans[0].size == 10.0


def test_body_lines_share_one_size_and_a_heading_keeps_its_own(tesseract):
    tesseract(
        hocr.page(
            text_line(sans_word("Heading", 72, 80, 20), baseline=80, size=20),
            text_line(sans_word("first", 72, 120, 10), baseline=120, size=10),
            text_line(sans_word("second", 72, 134, 10.6), baseline=134, size=10.6),
        )
    )

    spans = recognize_page(letter_page(), [], DEFAULT_CONFIG).spans
    sizes = {s.text: s.size for s in spans}

    assert sizes["first"] == sizes["second"]
    assert sizes["Heading"] > 1.5 * sizes["first"]


def test_a_line_of_only_unreliable_words_is_dropped_as_noise(tesseract):
    words = [sans_word(w, 72 + 60 * i, 100, 10) for i, w in enumerate("one two three".split())]
    tesseract(
        hocr.page(
            text_line(*words, baseline=100, size=10),
            text_line(sans_word("~.", 72, 130, 10, confidence=10), baseline=130, size=10),
        )
    )

    spans = recognize_page(letter_page(), [], DEFAULT_CONFIG).spans

    assert [s.text.strip() for s in spans] == ["one", "two", "three"]


def test_an_uncertain_word_beside_reliable_ones_is_kept(tesseract):
    words = [sans_word(w, 72 + 60 * i, 100, 10) for i, w in enumerate("de soep is".split())]
    words.append(sans_word("klaar.", 252, 100, 10, confidence=33))
    tesseract(hocr.page(text_line(*words, baseline=100, size=10)))

    spans = recognize_page(letter_page(), [], DEFAULT_CONFIG).spans

    assert spans[-1].text == "klaar."


def test_a_page_of_mostly_unreliable_words_stays_a_picture(tesseract):
    words = [sans_word(f"w{i}", 72 + 40 * i, 100, 10, confidence=20) for i in range(6)]
    words.append(sans_word("label", 400, 100, 10))
    tesseract(hocr.page(text_line(*words, baseline=100, size=10)))

    assert recognize_page(letter_page(), [], DEFAULT_CONFIG) is None


def test_a_page_without_words_stays_a_picture(tesseract):
    tesseract(hocr.page())

    assert recognize_page(letter_page(), [], DEFAULT_CONFIG) is None


def test_photo_regions_become_pictures_and_their_words_are_dropped(tesseract):
    tesseract(
        hocr.page(
            hocr.photo((px(72), px(200), px(400), px(500))),
            text_line(sans_word("caption", 72, 520, 10), baseline=520, size=10),
            text_line(sans_word("inside", 100, 300, 10), baseline=300, size=10),
        )
    )

    page = recognize_page(letter_page(), [], DEFAULT_CONFIG)
    spans, pictures = page.spans, page.pictures

    assert [s.text for s in spans] == ["caption"]
    assert len(pictures) == 1
    assert (pictures[0].x0, pictures[0].y1) == pytest.approx((72, 500), abs=0.3)
    assert pictures[0].data.startswith(b"\x89PNG")


def test_the_scan_is_dropped_and_smaller_images_are_kept(tesseract):
    tesseract(hocr.page(text_line(sans_word("text", 72, 100, 10), baseline=100, size=10)))
    scan = Picture(0, 0, 612, 792, b"scan")
    logo = Picture(400, 40, 500, 90, b"logo")

    pictures = recognize_page(letter_page(), [scan, logo], DEFAULT_CONFIG).pictures

    assert pictures == [logo]


def test_a_sideways_page_is_read_upright_and_gets_upright_dimensions(tesseract):
    images = tesseract(
        hocr.page(text_line(sans_word("text", 72, 100, 10), baseline=100, size=10)), turn=90
    )
    logo = Picture(400, 40, 500, 90, b"logo")

    page = recognize_page(letter_page(), [logo], DEFAULT_CONFIG)

    assert images[0].size == (3300, 2550)
    assert (page.width, page.height) == pytest.approx((792, 612), abs=0.5)
    picture = page.pictures[0]
    box = (picture.x0, picture.y0, picture.x1, picture.y1)
    assert box == pytest.approx((702, 400, 752, 500), abs=0.5)
    assert picture.data.startswith(b"\x89PNG")


def test_a_page_is_not_turned_when_its_orientation_is_uncertain(tesseract):
    images = tesseract(
        hocr.page(text_line(sans_word("text", 72, 100, 10), baseline=100, size=10)),
        turn=90,
        confidence=5.0,
    )

    page = recognize_page(letter_page(), [], DEFAULT_CONFIG)

    assert images[0].size == (2550, 3300)
    assert (page.width, page.height) == pytest.approx((612, 792))


def test_typewritten_pages_get_a_monospaced_font(tesseract):
    words = [
        mono_word(w, 72 + 50 * i, 100, 10.3)
        for i, w in enumerate("Alle uien kerrie zout bij linzen".split())
    ]
    tesseract(hocr.page(text_line(*words, baseline=100, size=10.3, height_factor=1.24)))

    spans = recognize_page(letter_page(), [], DEFAULT_CONFIG).spans

    assert spans[0].font.family == "Courier New"
    assert spans[0].size == 10.0


def test_proportional_pages_get_a_sans_font(tesseract):
    sentence = "The quick brown jumps over lazy dogs"
    words = [sans_word(w, 72 + 55 * i, 100, 10) for i, w in enumerate(sentence.split())]
    tesseract(hocr.page(text_line(*words, baseline=100, size=10)))

    spans = recognize_page(letter_page(), [], DEFAULT_CONFIG).spans

    assert spans[0].font.family == "Arial"


def test_very_large_pages_are_read_at_a_lower_resolution(tesseract):
    images = tesseract(hocr.page())

    recognize_page(letter_page(), [], LayoutConfig(ocr_max_pixels=1_000_000))

    width, height = images[0].size
    assert width * height <= 1_000_000


def test_ensure_available_without_pytesseract_explains_install(monkeypatch):
    monkeypatch.setitem(sys.modules, "pytesseract", None)

    with pytest.raises(ConversionError, match=r"pip install 'pdf2doc-layout\[ocr\]'"):
        ensure_available()


def test_ensure_available_without_tesseract_binary_explains_install(monkeypatch):
    pytesseract = pytest.importorskip("pytesseract")

    def missing():
        raise pytesseract.TesseractNotFoundError()

    monkeypatch.setattr(pytesseract, "get_tesseract_version", missing)

    with pytest.raises(ConversionError, match="Tesseract"):
        ensure_available()


@pytest.fixture
def installed_languages(monkeypatch):
    """Make Tesseract available with the given language packs installed."""
    pytesseract = pytest.importorskip("pytesseract")
    monkeypatch.setattr(pytesseract, "get_tesseract_version", lambda: "5.0.0")

    def install(*languages):
        monkeypatch.setattr(pytesseract, "get_languages", lambda *a, **k: list(languages))

    return install


def test_ensure_available_accepts_installed_languages(installed_languages):
    installed_languages("eng", "fra", "osd")

    ensure_available("eng+fra")


def test_ensure_available_lists_missing_languages_and_how_to_install_them(installed_languages):
    installed_languages("eng", "osd")

    with pytest.raises(ConversionError) as caught:
        ensure_available("eng+amh+chi_sim")

    message = str(caught.value)
    assert "no language data for amh, chi_sim" in message
    assert "installed: eng, osd" in message
    assert "apt install tesseract-ocr-amh tesseract-ocr-chi-sim" in message
    assert "brew install tesseract-lang" in message


def test_ensure_available_leaves_codes_it_cannot_list_to_tesseract(installed_languages):
    installed_languages("eng", "osd")

    ensure_available("eng+script/Latin")


def test_ensure_available_skips_the_check_when_tesseract_cannot_list_languages(monkeypatch):
    pytesseract = pytest.importorskip("pytesseract")
    monkeypatch.setattr(pytesseract, "get_tesseract_version", lambda: "5.0.0")

    def unlisted(*args, **kwargs):
        raise pytesseract.TesseractNotFoundError()

    monkeypatch.setattr(pytesseract, "get_languages", unlisted)

    ensure_available("amh")


@pytest.mark.parametrize("language", ["eng", "eng+fra", "chi_sim", "eng+chi_tra", "script/Latin"])
def test_check_language_accepts_tesseract_codes(language):
    assert check_language(language) == language


@pytest.mark.parametrize(
    ("language", "expected"),
    [
        ("ENG", "eng"),
        ("Eng+FRA", "eng+fra"),
        ("CHI_SIM", "chi_sim"),
        ("AMH+script/Latin", "amh+script/Latin"),
    ],
)
def test_check_language_lowercases_language_codes_but_not_script_codes(language, expected):
    assert check_language(language) == expected


@pytest.mark.parametrize("language", ["", "eng+", "+eng", "eng fra", "eng,fra", "../eng", "eng;rm"])
def test_check_language_rejects_other_text(language):
    with pytest.raises(ValueError, match="Tesseract language codes joined by"):
        check_language(language)


def test_text_under_a_stamp_is_left_to_the_stamp(tesseract):
    line = text_line(
        sans_word("Body", 80, 100, 12), sans_word("Stamp", 200, 100, 12), baseline=100, size=12
    )
    tesseract(hocr.page(line))
    scan = Scan(frozenset(), stamps=((195, 85, 260, 105),))

    result = recognize_page(letter_page(), [], DEFAULT_CONFIG, scan)

    assert [span.text for span in result.spans] == ["Body"]
    assert not result.has_stamps


def test_stamps_are_read_with_the_page_when_it_is_turned(tesseract):
    line = text_line(
        sans_word("Body", 80, 100, 12), sans_word("Stamp", 200, 100, 12), baseline=100, size=12
    )
    tesseract(hocr.page(line), turn=90)
    scan = Scan(frozenset(), stamps=((195, 85, 260, 105),))

    result = recognize_page(letter_page(), [], DEFAULT_CONFIG, scan)

    assert "Stamp" in "".join(span.text for span in result.spans)
    assert result.has_stamps


@pytest.mark.parametrize(
    ("message", "stops"),
    [
        ("Error in pixRead: image is damaged", False),
        ("Failed loading language 'xyz' Could not initialize tesseract.", True),
    ],
)
def test_only_missing_language_data_stops_the_whole_conversion(
    tesseract, monkeypatch, message, stops
):
    pytesseract = pytest.importorskip("pytesseract")
    tesseract(b"")

    def fail(image, **kwargs):
        raise pytesseract.TesseractError(1, message)

    monkeypatch.setattr(pytesseract, "image_to_pdf_or_hocr", fail)

    with pytest.raises((ConversionError, RuntimeError), match="could not read the page") as caught:
        recognize_page(letter_page(), [], DEFAULT_CONFIG)

    assert isinstance(caught.value, ConversionError) is stops
