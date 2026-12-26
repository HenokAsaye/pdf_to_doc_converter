"""Score what a library made of a document against what is in it.

Every score is a share from 0 to 1. docs/BENCHMARK.md describes them for readers.
"""

from __future__ import annotations

import re
import unicodedata
from bisect import bisect_left
from collections import Counter
from collections.abc import Iterable, Sequence
from difflib import SequenceMatcher

import numpy as np
from PIL import Image, ImageFilter

from benchmarks.docx_reader import Block, Cell, Output
from benchmarks.writer import Truth

SAME_PARAGRAPH = 0.9
"""How alike two paragraphs must be to count as the same one. It allows for a
misread letter, but not for a paragraph that was split or joined to another."""
SAME_TABLE = 0.5
"""How much of a table's structure must be right for the table to count as found."""
SAME_SIZE = 0.25
"""How far the width and height of a picture may be off."""
BLUR, WINDOW = 1.5, 16
"""Pixels by which pages are blurred, and the size of the squares compared, at 72
dots per inch. With these, text one pixel off scores above 0.9, and a blank page or
another page of text about 0.1."""

_LIST_LABEL = re.compile(r"^(?:[\u2022\u00b7\u25aa\u25cf\u25e6\uf0b7]|(?:\d+|[a-z])[.)])\s+")
"""Left out on both sides, since Word numbers its own lists outside the text."""


def text_scores(truth: Truth, output: Output) -> tuple[float, float]:
    """The character error rate, and the share of the text in the right order."""
    expected = _words(truth.flow)
    written = _words(block.text for block in output.blocks)
    in_headers = _words(output.running)
    errors = _character_errors(truth, expected, written, in_headers)
    return errors, _order(expected, written)


def _character_errors(
    truth: Truth, expected: list[str], written: list[str], in_headers: list[str]
) -> float:
    """Edits needed to turn the text written into the text expected, per character.

    Labels and running titles have no place of their own in the reading order, so
    they may be anywhere, and a running title may be there once or on every page.
    """
    labels, running = Counter(_words(truth.labels)), Counter(_words(truth.running))
    anywhere = labels + running
    kept: list[str] = []
    matcher = SequenceMatcher(None, expected, written, autojunk=False)
    for kind, _, _, start, end in matcher.get_opcodes():
        for word in written[start:end]:
            if kind != "equal" and anywhere[word]:
                anywhere[word] -= 1
            else:
                kept.append(word)
    found = labels + running - anywhere + Counter(in_headers)
    # Word fills in page numbers itself, so only words must be found.
    titles = Counter({word: 1 for word in running if not word.isdigit()})
    missing = (labels | titles) - found
    text, lost = " ".join(expected), sum(len(word) * n for word, n in missing.items())
    total = len(text) + sum(len(word) * n for word, n in (labels | titles).items())
    return min(1.0, (edit_distance(text, " ".join(kept)) + lost) / total)


def _order(expected: list[str], written: list[str]) -> float:
    """Of the pairs of words that are once in each text, the largest share that is
    in the same order in both."""
    positions = _single_pairs(written)
    found = [positions[pair] for pair in _single_pairs(expected) if pair in positions]
    if not found:
        return 0.0
    ends: list[int] = []  # The lowest end of an increasing run of each length.
    for position in found:
        place = bisect_left(ends, position)
        ends[place : place + 1] = [position]
    return len(ends) / len(found)


def _single_pairs(words: list[str]) -> dict[tuple[str, str], int]:
    """Where each pair of neighbouring words is, for pairs that are there once."""
    pairs = list(zip(words, words[1:], strict=False))
    counts = Counter(pairs)
    return {pair: index for index, pair in enumerate(pairs) if counts[pair] == 1}


def structure_scores(truth: Truth, output: Output) -> dict[str, float]:
    """Scores for paragraphs, tables, cells, and pictures."""
    pairs = _pair_tables(truth.tables, output.tables)
    found = {written for _, written, score in pairs if score >= SAME_TABLE}
    shared = sum(
        _shared(neighbours(_grid(truth.tables[i])), neighbours(output.tables[j]))
        for i, j, _ in pairs
    )
    expected = sum(neighbours(_grid(table)).total() for table in truth.tables)
    written = sum(neighbours(table).total() for table in output.tables)
    # A table of one cell has no neighbours, but is still a table too many.
    written += sum(not neighbours(table) for table in output.tables)
    return {
        "paragraphs": _paragraphs(truth, output.blocks, found),
        "tables": f1(len(found), len(truth.tables), len(output.tables)),
        "cells": f1(shared, expected, written),
        "images": _images(truth.pictures, output.pictures),
    }


def _paragraphs(truth: Truth, blocks: list[Block], real_tables: set[int]) -> float:
    """How well the paragraphs match, not counting those in the cells of real tables.
    Text of charts left on the page is neither right nor wrong here."""
    labels = set(_words(truth.labels))
    wanted = [text for item in truth.paragraphs if (text := normalize(item))]
    written, right = 0, 0
    for block in blocks:
        text = normalize(block.text)
        if block.table in real_tables or not text:
            continue
        match = next((item for item in wanted if similar(item, text)), None)
        if match is not None:
            wanted.remove(match)
            right += 1
        elif set(text.split()) <= labels:
            continue
        written += 1
    return f1(right, right + len(wanted), written)


def _pair_tables(
    truth: Sequence[Sequence[Sequence[str]]], output: Sequence[Sequence[Cell]]
) -> list[tuple[int, int, float]]:
    """Pair each expected table with the one most like it, best pairs first."""
    scores = []
    for i, table in enumerate(truth):
        expected = neighbours(_grid(table))
        for j, cells in enumerate(output):
            written = neighbours(cells)
            shared = _shared(expected, written)
            if shared:
                scores.append((f1(shared, expected.total(), written.total()), i, j))
    pairs: list[tuple[int, int, float]] = []
    for score, i, j in sorted(scores, key=lambda item: (-item[0], item[1:])):
        if all(i != a and j != b for a, b, _ in pairs):
            pairs.append((i, j, score))
    return pairs


def _grid(rows: Sequence[Sequence[str]]) -> list[Cell]:
    return [Cell(r, c, 1, 1, text) for r, row in enumerate(rows) for c, text in enumerate(row)]


def neighbours(cells: Iterable[Cell]) -> Counter:
    """The pairs of cells with text that are next to each other, across or down.
    Comparing these, not row numbers, keeps one extra row from spoiling the rest."""
    grid = {}
    for cell in cells:
        if text := normalize(cell.text):
            for row in range(cell.row, cell.row + cell.rows):
                for column in range(cell.column, cell.column + cell.columns):
                    grid[row, column] = (cell.row, cell.column, text)
    pairs = set()
    for (row, column), cell in grid.items():
        for side, other in (
            ("right", grid.get((row, column + 1))),
            ("below", grid.get((row + 1, column))),
        ):
            if other is not None and other != cell:
                pairs.add((side, cell, other))
    return Counter((side, cell[-1], other[-1]) for side, cell, other in pairs)


def _shared(one: Counter, other: Counter) -> int:
    return (one & other).total()


def _images(truth: Sequence[tuple[float, float]], output: Sequence[tuple[float, float]]) -> float:
    left, right = list(output), 0
    for size in truth:
        match = next((other for other in left if _same_size(size, other)), None)
        if match is not None:
            left.remove(match)
            right += 1
    return f1(right, len(truth), len(output))


def _same_size(one: tuple[float, float], other: tuple[float, float]) -> bool:
    return all(abs(a - b) <= SAME_SIZE * a for a, b in zip(one, other, strict=True))


def page_count_score(expected: int, written: int) -> float:
    return min(expected, written) / max(expected, written)


def visual_score(expected: Sequence[np.ndarray], written: Sequence[np.ndarray]) -> float:
    """How alike the pages look, given as gray images of 0 to 255. A page that is
    missing or too many scores 0."""
    scores = [page_similarity(a, b) for a, b in zip(expected, written, strict=False)]
    return sum(scores) / max(len(expected), len(written))


def page_similarity(one: np.ndarray, other: np.ndarray) -> float:
    """The structural similarity (SSIM) of two pages, over the parts where either has
    something on it. Blank paper would otherwise make any two pages look alike."""
    shape = np.maximum(one.shape, other.shape)
    one, other = _prepare(one, shape), _prepare(other, shape)
    mean_a, mean_b = _window_means(one), _window_means(other)
    var_a = _window_means(one * one) - mean_a**2
    var_b = _window_means(other * other) - mean_b**2
    covariance = _window_means(one * other) - mean_a * mean_b
    c1, c2 = (0.01 * 255) ** 2, (0.03 * 255) ** 2
    similarity = ((2 * mean_a * mean_b + c1) * (2 * covariance + c2)) / (
        (mean_a**2 + mean_b**2 + c1) * (var_a + var_b + c2)
    )
    used = np.minimum(mean_a, mean_b) < 250
    return float(similarity[used].clip(0).mean()) if used.any() else 1.0


def _prepare(page: np.ndarray, shape: np.ndarray) -> np.ndarray:
    """page on paper of the given shape, slightly blurred."""
    paper = np.full(shape, 255, dtype=np.uint8)
    paper[: page.shape[0], : page.shape[1]] = page
    blurred = Image.fromarray(paper).filter(ImageFilter.GaussianBlur(BLUR))
    return np.asarray(blurred, dtype=float)


def _window_means(page: np.ndarray, size: int = WINDOW) -> np.ndarray:
    """The mean of every square of size x size pixels."""
    sums = np.pad(page.cumsum(0).cumsum(1), ((1, 0), (1, 0)))
    total = sums[size:, size:] - sums[:-size, size:] - sums[size:, :-size] + sums[:-size, :-size]
    return total / size**2


def f1(right: int, expected: int, written: int) -> float:
    """1 if everything expected was written and nothing else. Both what is missing
    and what is too much lower it."""
    return 2 * right / (expected + written) if expected + written else 1.0


def similar(one: str, other: str) -> bool:
    longest = max(len(one), len(other))
    if abs(len(one) - len(other)) > (1 - SAME_PARAGRAPH) * longest:
        return False
    return edit_distance(one, other) <= (1 - SAME_PARAGRAPH) * longest


def edit_distance(one: str, other: str) -> int:
    """How many letters to add, remove, or change to turn one into other."""
    if one == other:
        return 0
    letters = np.array([ord(char) for char in other], dtype=np.int64)
    steps = np.arange(len(other) + 1)
    row = steps.copy()
    for char in one:
        best = row + 1
        best[1:] = np.minimum(best[1:], row[:-1] + (letters != ord(char)))
        # Adding letters: each entry may also come from any one to its left.
        row = np.minimum.accumulate(best - steps) + steps
    return int(row[-1])


def normalize(text: str) -> str:
    """text with plain spaces, no ligatures, and no bullet or number in front."""
    text = " ".join(unicodedata.normalize("NFKC", text).split())
    return _LIST_LABEL.sub("", text + " ").strip()


def _words(texts: Iterable[str]) -> list[str]:
    return [word for text in texts for word in normalize(text).split()]
