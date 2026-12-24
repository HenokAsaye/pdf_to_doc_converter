"""The letters of a line of text, and the extra space set between them.

A PDF spaces letters out (or closes them up) with its Tc operator or by placing
each one. Either way the gaps between the letters of a word are the same, apart
from kerned pairs, which is how the spacing is found. PyMuPDF takes wide gaps
for missing spaces and puts one after each letter ("S P A C E D"); those are
taken out again.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from itertools import groupby, pairwise
from statistics import median

import pymupdf

from pdf2doc.layout.config import LayoutConfig

_CHAR_SPACING = re.compile(rb"([+-]?[\d.]+)\s+Tc\b")
"""The PDF operator that sets character spacing."""


@dataclass
class Letter:
    """One character of a line."""

    text: str
    x0: float
    x1: float
    source: dict
    """The extracted span it belongs to, which holds its style."""
    inserted: bool = False
    """Whether it is a space PyMuPDF put in a gap, not one in the PDF."""
    spacing: float = 0.0
    """Points added after it."""

    @property
    def center(self) -> float:
        return (self.x0 + self.x1) / 2


def read_letters(line: dict, char_spacings: set[float], config: LayoutConfig) -> list[Letter]:
    """The letters of an extracted line, with their spacing. char_spacings are
    the values the page's content sets (see read_char_spacings)."""
    letters = [
        Letter(
            text=char["c"],
            x0=char["bbox"][0],
            x1=char["bbox"][2],
            source=raw,
            inserted=char.get("synthetic", False),
        )
        for raw in line["spans"]
        for char in raw["chars"]
    ]
    drawn = [letter for letter in letters if not letter.inserted]
    has_spaces = any(letter.text.isspace() for letter in drawn)
    for _, same_style in groupby(drawn, key=_style):
        for run in _even_runs(list(same_style), config):
            spacing = run.spacing(config)
            size = run.letters[0].source["size"]
            # Words set apart by gaps alone look the same as widely spaced
            # letters, unless the line has real spaces or the PDF sets this gap.
            if (
                abs(spacing) <= config.word_gap * size
                or has_spaces
                or _is_set(spacing, size, char_spacings, config)
            ):
                _space_out(run.letters, spacing)
    return _without_filled_gaps(letters, config)


def read_char_spacings(page: pymupdf.Page) -> set[float]:
    """The character spacings other than zero that the page's content sets."""
    forms = (page.parent.xref_stream(form[0]) for form in page.get_xobjects())
    values = {
        float(value)
        for stream in (page.read_contents(), *forms)
        for value in _CHAR_SPACING.findall(stream or b"")
    }
    return values - {0.0}


@dataclass
class _Run:
    """Letters in a row that are spaced alike, and the gaps inside its words."""

    letters: list[Letter]
    gaps: list[float]

    def spacing(self, config: LayoutConfig) -> float:
        """The space added after each letter, or 0 if it is too small or on
        too few letters to be meant."""
        size = self.letters[0].source["size"]
        if len(self.gaps) < config.min_spaced_letters:
            return 0.0
        spacing = median(self.gaps)
        meant = config.min_char_spacing * size <= abs(spacing) <= config.max_char_spacing * size
        return spacing if meant else 0.0


def _even_runs(letters: list[Letter], config: LayoutConfig) -> list[_Run]:
    """Split letters of one style into runs, between words, where the spacing
    changes. A word goes on a run if any of its gaps matches, since kerning
    changes the others. Runs leave out the spaces between them."""
    tolerance = config.char_spacing_tolerance * letters[0].source["size"]
    runs: list[_Run] = []
    spaces: list[Letter] = []
    for is_space, group in groupby(letters, key=lambda letter: letter.text.isspace()):
        word = list(group)
        if is_space:
            spaces = word
            continue
        gaps = [following.x0 - letter.x1 for letter, following in pairwise(word)]
        if runs and (
            not gaps
            or not runs[-1].gaps
            or any(abs(gap - median(runs[-1].gaps)) <= tolerance for gap in gaps)
        ):
            runs[-1].letters += [*spaces, *word]
            runs[-1].gaps += gaps
        else:
            runs.append(_Run(word, gaps))
    return runs


def _is_set(spacing: float, size: float, char_spacings: set[float], config: LayoutConfig) -> bool:
    """Whether spacing is one of char_spacings, which are in points or, where
    the PDF scales its text up from a size of 1, multiples of the size."""
    tolerance = config.char_spacing_tolerance * size
    return any(
        abs(spacing - value * scale) <= tolerance for value in char_spacings for scale in (1, size)
    )


def _space_out(letters: list[Letter], spacing: float) -> None:
    """Give letters spacing, and one source, as PyMuPDF splits widely spaced
    text into a span for each letter. The spacing after a letter counts as part
    of it, so that it is not read as a gap, except after the last."""
    if spacing:
        for letter in letters:
            letter.spacing = spacing
            letter.source = letters[0].source
        for letter in letters[:-1]:
            letter.x1 += spacing


def _without_filled_gaps(letters: list[Letter], config: LayoutConfig) -> list[Letter]:
    """Drop the spaces inserted in gaps that only the spacing makes. A wider
    gap separates words."""
    kept: list[Letter] = []
    for index, letter in enumerate(letters):
        if letter.inserted and kept and index + 1 < len(letters):
            previous, following = kept[-1], letters[index + 1]
            tolerance = config.char_spacing_tolerance * previous.source["size"]
            gap = following.x0 - previous.x1
            if previous.spacing and gap <= tolerance:
                continue
        kept.append(letter)
    return kept


def _style(letter: Letter) -> tuple:
    raw = letter.source
    return raw["font"], raw["size"], raw["flags"], raw["color"], raw["origin"][1]
