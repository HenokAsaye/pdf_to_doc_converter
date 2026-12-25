"""The public API: open and check the PDF, then run an engine to convert it, or
read its tables."""

from __future__ import annotations

import os
from collections.abc import Callable, Iterable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, replace
from typing import BinaryIO, TypeAlias

import pymupdf

from pdf2doc.engines import DEFAULT_ENGINE, ConversionJob, get_engine
from pdf2doc.errors import ConversionError, page_number
from pdf2doc.layout import (
    DEFAULT_CONFIG,
    LayoutConfig,
    OcrMode,
    TableRows,
    check_language,
    read_tables,
)
from pdf2doc.validation import default_output_path

__all__ = [
    "ConversionError",
    "ConversionResult",
    "DocxTarget",
    "PdfSource",
    "PdfTarget",
    "convert",
    "extract_tables",
]

PdfSource: TypeAlias = str | os.PathLike[str] | bytes | bytearray | memoryview | BinaryIO
"""A PDF given as a file path, its raw bytes, or a readable binary stream."""

DocxTarget: TypeAlias = str | os.PathLike[str] | BinaryIO
"""Where to write the .docx: a file path or a writable binary stream."""

PdfTarget: TypeAlias = str | os.PathLike[str] | BinaryIO
"""Where to write a debug PDF: a file path or a writable binary stream."""


@dataclass(frozen=True)
class ConversionResult:
    """Result of a successful conversion."""

    output_path: str | None
    """The .docx path, or None when the output was written to a stream."""
    pages_converted: int
    """How many pages were converted, not counting failed_pages."""
    ocr_pages: int = 0
    """How many of the converted pages were read by OCR; the rest kept what the
    PDF itself holds."""
    failed_pages: tuple[int, ...] = ()
    """0-based indexes of the pages that could not be converted, in order. The
    layout engine keeps each as an image of the page."""

    @property
    def native_pages(self) -> int:
        """How many of the converted pages did not need OCR."""
        return self.pages_converted - self.ocr_pages


@dataclass(frozen=True)
class _Pdf:
    path: str | None
    data: bytes | None

    @property
    def label(self) -> str:
        return f"'{self.path}'" if self.path is not None else "The PDF"


def convert(
    source: PdfSource,
    target: DocxTarget | None = None,
    *,
    start: int | None = None,
    end: int | None = None,
    pages: Iterable[int] | None = None,
    password: str | None = None,
    engine: str = DEFAULT_ENGINE,
    ocr: str = "auto",
    lang: str | None = None,
    workers: int = 1,
    config: LayoutConfig = DEFAULT_CONFIG,
    on_progress: Callable[[int, int], None] | None = None,
    strict: bool = False,
    debug_pdf: PdfTarget | None = None,
    layout_file: str | os.PathLike[str] | None = None,
    join_hyphenated: bool = False,
) -> ConversionResult:
    """Convert a PDF to a Word (.docx) document.

    source is a PDF path, its bytes, or a readable binary stream. target is
    the .docx path or a writable binary stream; it defaults to the source
    path with a .docx extension, and is required when source is not a path.

    Choose pages either with start/end, a 0-based half-open range (end is
    exclusive), or with pages, a collection of 0-based page indexes. Omit all
    three to convert every page. password opens an encrypted PDF. engine
    names a registered engine (see pdf2doc.engines), and config tunes the
    layout engine.

    ocr controls optical character recognition for scanned or image-only
    pages, as one of "auto" (default; recognize text only on scanned pages, and
    keep the PDF's own text on the others), "force" (recognize every page), or
    "off". The result's ocr_pages counts the pages it read. It needs the `ocr`
    extra and the Tesseract engine installed, and only the layout engine
    uses it. lang names the languages OCR reads, as Tesseract codes joined by
    "+" (such as "amh" or "eng+fra"); it defaults to config.ocr_language,
    "eng", and each language needs its Tesseract language pack.

    workers is how many worker processes to convert pages in, used by the
    layout engine only. The default of 1 keeps everything in this process; a
    larger value speeds up long documents and gives identical output. In a
    script, call convert with workers above 1 from inside an
    `if __name__ == "__main__":` block, as Python's multiprocessing requires.

    on_progress, if given, is called as pages are extracted, with how many of
    the selected pages are done and the total; only the layout engine calls it.

    A page that cannot be converted does not stop the others. It is kept as an
    image of the page, or left blank if it cannot even be drawn; a warning with
    its 0-based index is logged to the "pdf2doc" logger, and the result lists it
    in failed_pages. The pdf2docx engine leaves such a page out instead. With
    strict, the first such page raises ConversionError and nothing is written.

    debug_pdf, a path or a writable binary stream, gets a copy of the converted
    pages with the layout found on them drawn over it, to show why a page
    converts as it does. layout_file, a path, gets the same layout as JSON, whose
    contents may change between versions. Only the layout engine can write them.

    join_hyphenated takes out the hyphen of a word split at the end of a line, so
    that "conver-" and "sion" become "conversion", but keeps one that belongs to
    the word, as in "well-known". The rest of the document and a word list (see
    LayoutConfig.word_list) tell them apart. The pdf2docx engine takes out every
    hyphen that a small letter follows.

    Raises ConversionError if the PDF cannot be opened or converted, the
    password is missing or wrong, the pages are out of range, the engine is
    unknown or unavailable, or OCR is needed but Tesseract or one of the
    requested language packs is not installed. Raises TypeError or ValueError
    for invalid arguments.
    """
    selected = get_engine(engine)
    ocr_mode, config = _reading_options(ocr, lang, workers, join_hyphenated, config)
    _check_page_arguments(start, end, pages)
    pdf = _load(source)
    output = _output(target, pdf)
    debug_output = None if debug_pdf is None else _writable(debug_pdf, "debug_pdf")
    if isinstance(debug_output, str) and _is_same_file(debug_output, pdf.path):
        raise ConversionError(f"The debug PDF would replace the PDF itself: '{debug_output}'.")
    destination = f"'{output}'" if isinstance(output, str) else "the output stream"

    with _opened(pdf, password, f"convert {pdf.label} to {destination}") as document:
        indexes = _select_pages(document.page_count, start, end, pages)
        job = ConversionJob(
            document=document,
            pages=indexes,
            output=output,
            source=pdf.path if pdf.path is not None else pdf.data,
            password=password,
            config=config,
            ocr=ocr_mode,
            workers=workers,
            on_progress=on_progress,
            strict=strict,
            debug_pdf=debug_output,
            layout_file=None if layout_file is None else os.fspath(layout_file),
        )
        counts = selected.convert(job)

    output_path = output if isinstance(output, str) else None
    return ConversionResult(output_path, counts.converted, counts.ocr, counts.failed)


def extract_tables(
    source: PdfSource,
    start: int | None = None,
    end: int | None = None,
    pages: Iterable[int] | None = None,
    *,
    password: str | None = None,
    ocr: str = "auto",
    lang: str | None = None,
    workers: int = 1,
    config: LayoutConfig = DEFAULT_CONFIG,
    on_progress: Callable[[int, int], None] | None = None,
    strict: bool = False,
    borderless: bool = False,
    join_hyphenated: bool = False,
) -> list[TableRows]:
    """Return the text of each table in a PDF, without writing a .docx.

    Each table is a list of rows, and each row a list with the text of every
    cell, "" for an empty one. A merged cell's text is in its top-left slot and
    the other slots it covers are None. Paragraphs in a cell are separated by
    newlines. A table inside a cell is part of that cell's text, with its cells
    separated by tabs.

    The tables are those convert's layout engine writes, in page order, and the
    arguments they share mean the same. Tables without borders are found from
    how their text lines up, which is less certain, so they are left out unless
    borderless is set.

    A page that cannot be read does not stop the others: its tables are left
    out, and a warning with its 0-based index is logged to the "pdf2doc" logger.
    With strict, it raises ConversionError instead. Other errors are raised as
    in convert.
    """
    ocr_mode, config = _reading_options(ocr, lang, workers, join_hyphenated, config)
    _check_page_arguments(start, end, pages)
    pdf = _load(source)

    with _opened(pdf, password, f"extract tables from {pdf.label}") as document:
        return read_tables(
            document,
            _select_pages(document.page_count, start, end, pages),
            config,
            ocr_mode,
            workers=workers,
            source=pdf.path if pdf.path is not None else pdf.data,
            password=password,
            on_progress=on_progress,
            strict=strict,
            borderless=borderless,
        )


def _reading_options(
    ocr: str, lang: str | None, workers: int, join_hyphenated: bool, config: LayoutConfig
) -> tuple[OcrMode, LayoutConfig]:
    """Check the options for reading pages. Return the OCR mode, and config with
    lang and join_hyphenated applied."""
    mode = _ocr_mode(ocr)
    if lang is not None:
        config = replace(config, ocr_language=check_language(lang))
    if workers < 1:
        raise ValueError(f"workers must be 1 or greater, not {workers}.")
    if join_hyphenated:
        config = replace(config, join_hyphenated=True)
    if config.word_list is not None and not os.path.isfile(config.word_list):
        raise ConversionError(f"Word list not found: '{config.word_list}'.")
    return mode, config


def _check_page_arguments(start: int | None, end: int | None, pages: Iterable[int] | None) -> None:
    if pages is not None and (start is not None or end is not None):
        raise ValueError("Pass either pages or start/end, not both.")


def _ocr_mode(ocr: str) -> OcrMode:
    try:
        return OcrMode(ocr)
    except ValueError:
        choices = ", ".join(f'"{mode.value}"' for mode in OcrMode)
        raise ValueError(f"ocr must be one of {choices}, not {ocr!r}.") from None


def _load(source: PdfSource) -> _Pdf:
    if isinstance(source, (str, os.PathLike)):
        return _Pdf(path=os.fspath(source), data=None)
    if isinstance(source, (bytes, bytearray, memoryview)):
        return _Pdf(path=None, data=bytes(source))
    if hasattr(source, "read"):
        data = source.read()
        if isinstance(data, bytes):
            return _Pdf(path=None, data=data)
    raise TypeError(
        f"source must be a path, bytes, or a binary stream, not {type(source).__name__}"
    )


def _output(target: DocxTarget | None, pdf: _Pdf) -> str | BinaryIO:
    if target is None:
        if pdf.path is None:
            raise ValueError("target is required when the PDF is given as bytes or a stream.")
        return default_output_path(pdf.path)
    return _writable(target, "target")


def _writable(target: DocxTarget | PdfTarget, name: str) -> str | BinaryIO:
    """target as a path or a stream. name is the argument it was given as."""
    if isinstance(target, (str, os.PathLike)):
        return os.fspath(target)
    if hasattr(target, "write"):
        return target
    raise TypeError(f"{name} must be a path or a binary stream, not {type(target).__name__}")


def _is_same_file(path: str, other: str | None) -> bool:
    try:
        return other is not None and os.path.samefile(path, other)
    except OSError:
        return False  # One of them does not exist.


@contextmanager
def _opened(pdf: _Pdf, password: str | None, task: str) -> Iterator[pymupdf.Document]:
    """Open and unlock pdf, and close it afterwards. An unexpected error in
    between is raised as a ConversionError saying that task failed."""
    document = _open(pdf)
    try:
        _unlock(document, pdf, password)
        yield document
    except ConversionError:
        raise
    except Exception as exc:
        raise ConversionError(f"Failed to {task}: {exc}") from exc
    finally:
        document.close()


def _open(pdf: _Pdf) -> pymupdf.Document:
    try:
        if pdf.path is not None:
            document = pymupdf.open(pdf.path)
        else:
            document = pymupdf.open(stream=pdf.data, filetype="pdf")
    except Exception as exc:
        where = f"'{pdf.path}'" if pdf.path is not None else "the given data"
        raise ConversionError(f"Could not open {where} as a PDF: {exc}") from exc
    if not document.is_pdf:
        document.close()
        raise ConversionError(f"{pdf.label} is not a PDF document.")
    return document


def _unlock(document: pymupdf.Document, pdf: _Pdf, password: str | None) -> None:
    if not document.needs_pass:
        return
    if password is None:
        raise ConversionError(
            f"{pdf.label} is password-protected. Pass its password "
            "(password=... in Python, --password on the command line)."
        )
    if not document.authenticate(password):
        raise ConversionError(f"Wrong password for {pdf.label}.")


def _select_pages(
    total_pages: int, start: int | None, end: int | None, pages: Iterable[int] | None
) -> list[int]:
    if pages is None:
        _validate_page_range(start, end, total_pages)
        return list(range(start or 0, total_pages if end is None else end))

    selected = set()
    for page in pages:
        if not 0 <= page < total_pages:
            raise ConversionError(_out_of_range("page", page, total_pages))
        selected.add(page)
    if not selected:
        raise ConversionError("pages is empty; give at least one page index.")
    return sorted(selected)


def _validate_page_range(start: int | None, end: int | None, total_pages: int) -> None:
    first = start if start is not None else 0
    if not 0 <= first < total_pages:
        raise ConversionError(_out_of_range("start page", first, total_pages))
    if end is None:
        return
    if end > total_pages:
        raise ConversionError(_out_of_range("end page", end, total_pages))
    if end <= first:
        raise ConversionError(
            f"start page {page_number(first)} must be before end page {page_number(end)}, "
            "which is not included."
        )


def _out_of_range(name: str, page: int, total_pages: int) -> str:
    count = "1 page" if total_pages == 1 else f"{total_pages} pages"
    return f"{name} {page_number(page)} is out of range: the document has {count}."
