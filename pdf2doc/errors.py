"""Exceptions shared across pdf2doc."""

from __future__ import annotations

import re

_COUNTED_FROM_0 = re.compile(r"([0-9]+) \(counting from 0\)")


class ConversionError(Exception):
    """Raised when a PDF cannot be converted to a Word document."""


class PageErrors(Exception):
    """Raised between the layout steps when some pages could not be laid out or
    written, with each one's exception by its position among the pages being
    converted. The pipeline handles it; callers of pdf2doc never see it."""

    def __init__(self, errors: dict[int, Exception]) -> None:
        super().__init__(f"{len(errors)} page(s) failed")
        self.errors = errors


def describe(error: Exception) -> str:
    """error as one line, with its type, since a message such as "'ext'" says
    little without it."""
    message = " ".join(str(error).split())
    name = type(error).__name__
    return f"{name}: {message}" if message else name


def page_number(index: int) -> str:
    """Name a page in a message by its index, as the Python API takes it, so that
    it can be passed back to convert the page alone."""
    return f"{index} (counting from 0)"


def count_from_one(message: str) -> str:
    """message with every page_number in it counted from 1 instead, for users who
    give page numbers that way. It works on the finished text, since messages also
    come from the log and from worker processes."""
    return _COUNTED_FROM_0.sub(lambda match: str(int(match[1]) + 1), message)


def page_failed(index: int, reason: str) -> str:
    """Say that a page could not be converted."""
    return f"Page {page_number(index)} could not be converted ({reason})"
