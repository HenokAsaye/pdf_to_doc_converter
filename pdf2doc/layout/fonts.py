"""Map PDF font names to Word font families and styles."""

from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache

_SUBSET_PREFIX = re.compile(r"^[A-Z]{6}\+")
_ICON_FONT = re.compile(
    r"fontawesome|font awesome|materialicons|material icons|materialsymbols|octicons|"
    r"academicons|fontello|icomoon|glyphicons|ionicons|bootstrap-?icons|remixicon|"
    r"tabler-?icons|feather",
    re.IGNORECASE,
)
_SYMBOL_FONT = re.compile(
    r"^(cmsy|cmmi|cmex|lmsy|lmmi|lmex|msam|msbm|stmary|wasy|symbol|zapfdingbats|"
    r"dingbats|wingdings|webdings)",
    re.IGNORECASE,
)
_BOLD = re.compile(
    r"bold|black|heavy|semibold|demibold|extrabold|ultrabold|medi(?!um)|^bd", re.IGNORECASE
)
_ITALIC = re.compile(r"ital|oblique|slanted|kursiv|^(bd|cn|bdcn)?it$", re.IGNORECASE)
_TEX_BOLD = re.compile(r"^(cmbx|cmb\d|sfbx)", re.IGNORECASE)
_TEX_ITALIC = re.compile(r"^(cmti|cmsl|cmbxti|sfti|sfsl)", re.IGNORECASE)
_STYLE_SUFFIX = re.compile(r"(PSMT|PS|MT)$")
_CAMEL_BOUNDARY = re.compile(r"(?<=[a-z])(?=[A-Z])")

_KNOWN_FAMILIES = {
    "times": "Times New Roman",
    "timesnewroman": "Times New Roman",
    "timesroman": "Times New Roman",
    "helvetica": "Arial",
    "arial": "Arial",
    "courier": "Courier New",
    "couriernew": "Courier New",
    "calibri": "Calibri",
    "cambria": "Cambria",
    "georgia": "Georgia",
    "verdana": "Verdana",
    "tahoma": "Tahoma",
    "garamond": "Garamond",
    "palatino": "Palatino Linotype",
    "bookantiqua": "Book Antiqua",
    "centurygothic": "Century Gothic",
}

_LOOKALIKES = (
    (r"nimbusrom|texgyretermes|liberationserif|tinos|freeserif|times(newroman|ten)?", "times"),
    (r"nimbussan|texgyreheros|liberationsans|arimo|freesans|helveticaneue|helvetica", "arial"),
    (r"nimbusmon|texgyrecursor|liberationmono|cousine|freemono|courier", "courier"),
    (r"urwpalladio|texgyrepagella", "palatino"),
    (r"carlito", "calibri"),
    (r"caladea", "cambria"),
)
"""Fonts made to be as wide as a well-known one, or nearly so, and the family Word has.
Under their own names Word would not find them, and a font of another width makes lines
wrap and pages overflow. The names may go on, as in "NimbusRomNo9L" and "HelveticaLTStd"."""
_LOOKALIKE_SUFFIX = r"(no9)?(l|lt|lts|ltstd|std|pro|neue)?"
_LOOKALIKE_PATTERNS = tuple(
    (re.compile(f"({names}){_LOOKALIKE_SUFFIX}"), family) for names, family in _LOOKALIKES
)

_TEX_FAMILIES = (
    (re.compile(r"^(cmss|lmsans|sfss)", re.IGNORECASE), "Latin Modern Sans"),
    (re.compile(r"^(cmtt|lmmono|sftt)", re.IGNORECASE), "Latin Modern Mono"),
    (re.compile(r"^(cm[a-z]*\d|lmroman|sfrm|sfbx|sfti|sfsl)", re.IGNORECASE), "Latin Modern Roman"),
)

_PRIVATE_USE = re.compile("[-\U000f0000-\U0010ffff]")
_CONTROL = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f]")

_SANS_NAMES = re.compile(
    r"sans|arial|helvetica|lato|roboto|inter\b|montserrat|calibri|carlito|verdana|tahoma|"
    r"segoe|raleway|poppins|nunito|ubuntu|gothic|futura|trebuchet|avenir|myriad|frutiger|"
    r"univers|franklin|candara|corbel|lucida grande|fira|source sans|open sans",
    re.IGNORECASE,
)
_MONO_NAMES = re.compile(
    r"mono|courier|consol|code|menlo|monaco|inconsolata|typewriter", re.IGNORECASE
)

FLAG_SUPERSCRIPT = 1
FLAG_ITALIC = 2
FLAG_SERIF = 4
FLAG_MONO = 8
FLAG_BOLD = 16


@dataclass(frozen=True)
class FontInfo:
    """A PDF font resolved to something Word can use."""

    family: str
    bold: bool
    italic: bool
    is_icon: bool
    is_symbol: bool
    serif: bool = False
    mono: bool = False

    @property
    def font_class(self) -> str:
        """Word's font family class, used to pick a fallback when the font
        is not installed: "swiss" (sans), "roman" (serif), or "modern" (mono)."""
        if self.mono or _MONO_NAMES.search(self.family):
            return "modern"
        if _SANS_NAMES.search(self.family):
            return "swiss"
        return "roman" if self.serif else "swiss"


@lru_cache(maxsize=512)
def resolve_font(pdf_font_name: str, flags: int) -> FontInfo:
    """Resolve a PDF font name and PyMuPDF span flags to a FontInfo."""
    name = _SUBSET_PREFIX.sub("", pdf_font_name).strip()
    base, _, style = name.replace(",", "-").partition("-")

    bold = bool(flags & FLAG_BOLD or _BOLD.search(style) or _TEX_BOLD.match(base))
    italic = bool(flags & FLAG_ITALIC or _ITALIC.search(style) or _TEX_ITALIC.match(base))

    return FontInfo(
        family=_family_name(base),
        bold=bold,
        italic=italic,
        is_icon=bool(_ICON_FONT.search(name)),
        is_symbol=bool(_SYMBOL_FONT.match(name)),
        serif=bool(flags & FLAG_SERIF),
        mono=bool(flags & FLAG_MONO),
    )


def clean_text(text: str) -> str:
    """Remove private-use glyphs and control characters that Word cannot show."""
    return _CONTROL.sub("", _PRIVATE_USE.sub("", text))


def _family_name(base: str) -> str:
    for pattern, family in _TEX_FAMILIES:
        if pattern.match(base):
            return family

    key = _STYLE_SUFFIX.sub("", base).replace(" ", "").lower()
    if key in _KNOWN_FAMILIES:
        return _KNOWN_FAMILIES[key]
    for pattern, known in _LOOKALIKE_PATTERNS:
        if pattern.fullmatch(key):
            return _KNOWN_FAMILIES[known]

    return _CAMEL_BOUNDARY.sub(" ", _STYLE_SUFFIX.sub("", base)).strip() or base
