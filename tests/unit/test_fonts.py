from __future__ import annotations

import pytest

from pdf2doc.layout.fonts import clean_text, resolve_font


@pytest.mark.parametrize(
    ("pdf_name", "family", "bold", "italic"),
    [
        ("ABCDEF+Lato-BoldItalic", "Lato", True, True),
        ("TimesNewRomanPS-BoldMT", "Times New Roman", True, False),
        ("ArialMT", "Arial", False, False),
        ("Helvetica-Oblique", "Arial", False, True),
        ("OpenSans-Regular", "Open Sans", False, False),
        ("CMR10", "Latin Modern Roman", False, False),
        ("CMBX12", "Latin Modern Roman", True, False),
        ("ABCDEF+NimbusRomNo9L-ReguItal", "Times New Roman", False, True),
        ("NimbusRomNo9L-Medi", "Times New Roman", True, False),
        ("NimbusSanL-Bold", "Arial", True, False),
        ("NimbusMonL-Regu", "Courier New", False, False),
        ("TeXGyreTermes-Regular", "Times New Roman", False, False),
        ("LiberationSans", "Arial", False, False),
        ("HelveticaNeueLTStd-Roman", "Arial", False, False),
        ("HelveticaNeueLTStd-Bd", "Arial", True, False),
        ("HelveticaNeueLTStd-BdIt", "Arial", True, True),
        ("TimesLTStd-Roman", "Times New Roman", False, False),
        ("Carlito", "Calibri", False, False),
        ("Roboto-Medium", "Roboto", False, False),
        ("TimesSquare", "Times Square", False, False),
    ],
)
def test_resolve_font_maps_pdf_names_to_word_families(pdf_name, family, bold, italic):
    font = resolve_font(pdf_name, 0)

    assert (font.family, font.bold, font.italic) == (family, bold, italic)


def test_resolve_font_flags_icon_and_symbol_fonts():
    assert resolve_font("XBPWFD+FontAwesome5Free-Solid", 0).is_icon
    assert resolve_font("CMSY10", 0).is_symbol
    assert not resolve_font("Lato-Regular", 0).is_icon


def test_font_class_guides_fallback_choice():
    assert resolve_font("Lato-Regular", 4).font_class == "swiss"
    assert resolve_font("CourierNewPSMT", 0).font_class == "modern"
    assert resolve_font("Garamond", 4).font_class == "roman"


def test_clean_text_drops_private_use_and_control_characters():
    assert clean_text("ab\x83c\x00d") == "abcd"
