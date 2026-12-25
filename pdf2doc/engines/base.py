"""The interface every conversion engine implements."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import BinaryIO, Protocol

import pymupdf

from pdf2doc.layout import DEFAULT_CONFIG, LayoutConfig, OcrMode, PageCounts


@dataclass(frozen=True)
class ConversionJob:
    """Everything an engine needs for one conversion."""

    document: pymupdf.Document
    """The PDF, already opened and, if encrypted, authenticated."""
    pages: Sequence[int]
    """0-based indexes of the pages to convert, in ascending order."""
    output: str | BinaryIO
    """Where to write the .docx: a file path or a writable binary stream."""
    source: str | bytes
    """The PDF's path or raw bytes, for engines that need to reopen it."""
    password: str | None = None
    config: LayoutConfig = DEFAULT_CONFIG
    """Options and thresholds for the layout engine. Other engines may ignore them,
    except join_hyphenated."""
    ocr: OcrMode = OcrMode.AUTO
    """OCR mode for scanned or image-only pages; engines without OCR ignore it."""
    workers: int = 1
    """How many worker processes to convert pages in; 1 keeps it single-process.
    Only the layout engine uses it; the pdf2docx engine ignores it."""
    on_progress: Callable[[int, int], None] | None = None
    """Called as pages are extracted, with how many of job.pages are done and
    the total. Only the layout engine calls it; the pdf2docx engine ignores it."""
    strict: bool = False
    """Whether a page that cannot be converted stops the conversion, instead of
    being reported in PageCounts.failed."""
    debug_pdf: str | BinaryIO | None = None
    """Where to write a PDF with the detected layout drawn over its pages."""
    layout_file: str | None = None
    """Where to write the detected layout as JSON. An engine that cannot write
    these two raises ConversionError when either is given."""


class Engine(Protocol):
    name: str
    """Identifier used to select the engine, e.g. on the command line."""
    description: str
    """One-line summary shown in the CLI help."""

    def convert(self, job: ConversionJob) -> PageCounts:
        """Write job.pages of job.document to job.output as .docx and return
        how many pages were converted, how many of them were read by OCR, and
        which pages could not be converted.

        Raise pdf2doc.errors.ConversionError for problems the user can act on.
        """
        ...
