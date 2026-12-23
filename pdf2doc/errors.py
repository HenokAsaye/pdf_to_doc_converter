"""Exceptions shared across pdf2doc."""

from __future__ import annotations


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


def page_failed(index: int, reason: str) -> str:
    """Say that a page could not be converted. index counts from 0, as it does
    in every pdf2doc option, so it can be passed back to convert the page alone."""
    return f"Page {index} (counting from 0) could not be converted ({reason})"
