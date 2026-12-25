"""Drop-in replacements for pdf2docx's Converter and parse.

They take the same arguments in the same order, so code written for pdf2docx
switches to pdf2doc by changing only the import:

    from pdf2doc import Converter, parse
"""

from __future__ import annotations

import os
from collections.abc import Iterable
from types import TracebackType

from pdf2doc.api import (
    ConversionResult,
    DocxTarget,
    PdfSource,
    PdfTarget,
    convert,
    extract_tables,
)
from pdf2doc.engines import DEFAULT_ENGINE
from pdf2doc.layout import DEFAULT_CONFIG, LayoutConfig, TableRows
from pdf2doc.validation import default_debug_path

__all__ = ["Converter", "parse"]


class Converter:
    """Convert one PDF, given as pdf_file (a path) or stream (bytes or a
    binary stream), possibly several times with different pages."""

    def __init__(
        self,
        pdf_file: PdfSource | None = None,
        password: str | None = None,
        stream: bytes | None = None,
        *,
        engine: str = DEFAULT_ENGINE,
        config: LayoutConfig = DEFAULT_CONFIG,
    ) -> None:
        if (pdf_file is None) == (stream is None):
            raise ValueError("Pass exactly one of pdf_file or stream.")
        source = pdf_file if pdf_file is not None else stream
        if hasattr(source, "read"):
            source = source.read()
        self._source = source
        self._password = password
        self._engine = engine
        self._config = config

    def convert(
        self,
        docx_filename: DocxTarget | None = None,
        start: int = 0,
        end: int | None = None,
        pages: Iterable[int] | None = None,
        *,
        multi_processing: bool = False,
        cpu_count: int = 0,
        ignore_page_error: bool = True,
        delete_end_line_hyphen: bool = False,
    ) -> ConversionResult:
        """Write the PDF as .docx to docx_filename (a path or a binary
        stream). Choose pages with start/end (0-based, end exclusive) or with
        a list of page indexes in pages, which takes precedence.

        multi_processing and cpu_count mirror pdf2docx: with multi_processing
        the pages are converted in cpu_count worker processes, or every
        available core when cpu_count is 0. ignore_page_error mirrors it too:
        set it to False to raise ConversionError when a page cannot be converted,
        instead of keeping that page as an image. delete_end_line_hyphen rejoins
        words split at the end of a line; unlike pdf2docx, it keeps hyphens that
        belong to the word."""
        if pages is not None:
            start, end = None, None
        return convert(
            self._source,
            docx_filename,
            start=start,
            end=end,
            pages=pages,
            password=self._password,
            engine=self._engine,
            workers=_workers(multi_processing, cpu_count),
            config=self._config,
            strict=not ignore_page_error,
            join_hyphenated=delete_end_line_hyphen,
        )

    def extract_tables(
        self,
        start: int = 0,
        end: int | None = None,
        pages: Iterable[int] | None = None,
        *,
        multi_processing: bool = False,
        cpu_count: int = 0,
        ignore_page_error: bool = True,
        extract_stream_table: bool = False,
        delete_end_line_hyphen: bool = False,
    ) -> list[TableRows]:
        """Return the text of each table as a list of rows, without writing a
        .docx. Choose pages as in convert.

        As in pdf2docx, tables without borders are left out unless
        extract_stream_table is set, and slots covered by a merged cell are
        None. The other options work as in
        convert, except that a page that cannot be read has its tables left out.
        The layout engine reads the tables, whichever engine convert uses."""
        if pages is not None:
            start, end = None, None
        return extract_tables(
            self._source,
            start,
            end,
            pages,
            password=self._password,
            workers=_workers(multi_processing, cpu_count),
            config=self._config,
            strict=not ignore_page_error,
            borderless=extract_stream_table,
            join_hyphenated=delete_end_line_hyphen,
        )

    def debug_page(
        self,
        i: int,
        docx_filename: DocxTarget | None = None,
        debug_pdf: PdfTarget | None = None,
        layout_file: str | os.PathLike[str] | None = None,
    ) -> ConversionResult:
        """Convert page i (0-based) to docx_filename, and write a copy of the page
        with the layout found on it drawn over it to debug_pdf.

        As in pdf2docx, debug_pdf defaults to the PDF's path with debug_ before
        the file name. Unlike there, the layout is written as JSON only if
        layout_file is given, and not in pdf2docx's format. The layout engine does
        this, whichever engine convert uses."""
        if debug_pdf is None:
            if not isinstance(self._source, (str, os.PathLike)):
                raise ValueError(
                    "debug_pdf is required when the PDF is given as bytes or a stream."
                )
            debug_pdf = default_debug_path(os.fspath(self._source))
        return convert(
            self._source,
            docx_filename,
            pages=[i],
            password=self._password,
            config=self._config,
            debug_pdf=debug_pdf,
            layout_file=layout_file,
        )

    def close(self) -> None:
        """Kept for pdf2docx compatibility; there is nothing to release."""

    def __enter__(self) -> Converter:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        self.close()


def _workers(multi_processing: bool, cpu_count: int) -> int:
    """Translate pdf2docx's multi_processing and cpu_count into a worker count,
    capped at the number of available cores as pdf2docx does."""
    if not multi_processing:
        return 1
    available = os.cpu_count() or 1
    return min(cpu_count, available) if cpu_count > 0 else available


def parse(
    pdf_file: PdfSource,
    docx_file: DocxTarget | None = None,
    password: str | None = None,
    start: int = 0,
    end: int | None = None,
    pages: Iterable[int] | None = None,
) -> ConversionResult:
    """Convert pdf_file to docx_file in one call, like pdf2docx.parse."""
    return Converter(pdf_file, password).convert(docx_file, start, end, pages)
