"""Rejoin words that the PDF split with a hyphen at the end of a line.

The hyphen in "conver-" + "sion" is only there because of the line break; the one
in "well-" + "known" belongs to the word. Both look the same, so what the word is
elsewhere in the document decides, then a word list, then whether the pieces are
words of their own.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from functools import lru_cache
from itertools import pairwise

from pdf2doc.layout.config import LayoutConfig
from pdf2doc.layout.model import (
    HYPHENS,
    Block,
    ColumnsBlock,
    Paragraph,
    Row,
    Section,
    TableBlock,
)

_SYSTEM_WORD_LIST = "/usr/share/dict/words"
"""Where Linux and macOS keep a word list, if one is installed."""

_COMPOUND_STARTS = frozenset(
    """
    all best better cross double ex far fast first four free full good half hard
    high ill large left light long low lower mid middle multi near new non off old
    one open part post pre quasi real right second self semi short single six small
    so state third three top two upper vice well wide would
    """.split()
)
"""Words and prefixes that often start a word with a hyphen of its own."""

_LETTERS = r"[^\W\d_]+"
_ESCAPED = re.escape(HYPHENS)
_HYPHEN = f"[{_ESCAPED}]"
_BEFORE = re.compile(rf"(?:^|[^\w{_ESCAPED}])({_LETTERS}){_HYPHEN}$")
"""The start of a split word, at the end of a line. After a digit or another
hyphen, as in "3D-" or "state-of-", the hyphen is the word's own."""
_AFTER = re.compile(rf"({_LETTERS})(?!\w)({_HYPHEN}\w)?")
"""The rest of a split word, and whether another part follows it."""
_WORD = re.compile(rf"{_LETTERS}(?:{_HYPHEN}{_LETTERS})*")
_CUT_START, _CUT_END = re.compile(r"^\S+"), re.compile(rf"\S*{_HYPHEN}$")


@dataclass
class _Vocabulary:
    """The words a document uses, apart from those split over two lines."""

    words: set[str] = field(default_factory=set)
    compounds: set[str] = field(default_factory=set)
    """Words with a hyphen, written with "-"."""

    def add(self, text: str) -> None:
        for word in _WORD.findall(text):
            parts = re.split(_HYPHEN, _normal(word))
            self.words.update(parts)
            if len(parts) > 1:
                self.compounds.add("-".join(parts))


def join_hyphenated(sections: list[Section], config: LayoutConfig) -> None:
    """Set joins_next on each row whose last word goes on in the paragraph's next
    row and has no hyphen of its own."""
    paragraphs = [
        paragraph
        for section in sections
        for page in section.pages
        for paragraph in _paragraphs(page.blocks)
    ]
    texts = [[_text(row, config) for row in paragraph.rows] for paragraph in paragraphs]
    vocabulary = _vocabulary(texts)
    listed = _read_words(config.word_list)
    for paragraph, lines in zip(paragraphs, texts, strict=True):
        for row, (line, following) in zip(paragraph.rows, pairwise(lines), strict=False):
            row.joins_next = _is_split_word(line, following, vocabulary, listed)


def _is_split_word(
    line: str, following: str, vocabulary: _Vocabulary, listed: frozenset[str]
) -> bool:
    """Whether the hyphen that ends line only splits a word that goes on in
    following."""
    start, rest = _BEFORE.search(line), _AFTER.match(following)
    if start is None or rest is None:
        return False
    before, after = start[1], rest[1]
    capitals = before.isupper() and after.isupper()
    if len(before) == 1 or (not capitals and (before.isupper() or after[0].isupper())):
        return False  # As in "e-mail", "PDF-based", and "Jean-Paul".

    first, second = _normal(before), _normal(after)
    if first + second in vocabulary.words:
        return True
    if f"{first}-{second}" in vocabulary.compounds:
        return False
    if first + second in listed:
        return True
    if capitals or rest[2]:
        return False  # "TCP-IP" and "state-of-the-art" look like split words too.
    if first in _COMPOUND_STARTS:
        return False
    return not all(part in vocabulary.words or part in listed for part in (first, second))


def _vocabulary(paragraphs: Iterable[list[str]]) -> _Vocabulary:
    vocabulary = _Vocabulary()
    for lines in paragraphs:
        is_cut = False
        for line in lines:
            whole = _CUT_END.sub("", _CUT_START.sub("", line) if is_cut else line)
            vocabulary.add(whole)
            is_cut = line.endswith(tuple(HYPHENS))
    return vocabulary


@lru_cache(maxsize=4)
def _read_words(path: str | None) -> frozenset[str]:
    """The words in the file at path, or in the system's word list if None. No
    words if the system has none."""
    try:
        with open(path or _SYSTEM_WORD_LIST, encoding="utf-8", errors="replace") as file:
            return frozenset(_normal(line.strip()) for line in file)
    except OSError:
        if path is not None:
            raise
        return frozenset()


def _normal(word: str) -> str:
    """word in the form words are compared in, without case or ligatures."""
    return unicodedata.normalize("NFKC", word).casefold()


def _text(row: Row, config: LayoutConfig) -> str:
    """The row's text, with a space for each gap between words."""
    text = ""
    for segment in row.segments:
        text += " "
        for previous, span in zip([None, *segment.spans], segment.spans, strict=False):
            if previous is not None and span.is_apart_from(previous, config.word_gap):
                text += " "
            text += span.text
    return text.strip()


def _paragraphs(blocks: Iterable[Block]) -> Iterator[Paragraph]:
    """The paragraphs among blocks, including those in columns and table cells."""
    for block in blocks:
        if isinstance(block, Paragraph):
            yield block
        elif isinstance(block, ColumnsBlock):
            for column in block.columns:
                yield from _paragraphs(column.blocks)
        elif isinstance(block, TableBlock):
            for items in block.cells.values():
                yield from _paragraphs(items)
