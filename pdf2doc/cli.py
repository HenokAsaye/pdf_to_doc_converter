"""Command-line entry point for pdf2doc."""

from __future__ import annotations

import argparse
import logging
import os
import sys
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Any, TextIO

import pymupdf
from tqdm import tqdm

from pdf2doc import __version__
from pdf2doc.api import ConversionError, convert, extract_tables
from pdf2doc.batch import BatchItem, plan_batch
from pdf2doc.engines import DEFAULT_ENGINE, engine_names, get_engine
from pdf2doc.errors import count_from_one
from pdf2doc.layout import OcrMode, TableRows, check_language
from pdf2doc.page_list import parse_page_list
from pdf2doc.table_output import format_table, write_csv
from pdf2doc.validation import (
    ValidationError,
    check_overwrite,
    default_debug_path,
    validate_input_path,
)

_RESET = "\x1b[0m"
_GREEN = "\x1b[32m"
_RED = "\x1b[31m"

_TABLE_COMMAND = "table"


def _worker_count(value: str) -> int:
    try:
        count = int(value)
    except ValueError:
        raise argparse.ArgumentTypeError(f"invalid int value: {value!r}") from None
    if count < 1:
        raise argparse.ArgumentTypeError("must be 1 or greater")
    return count


def _language(value: str) -> str:
    try:
        return check_language(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(str(exc)) from None


def _page_list(value: str) -> list[range]:
    try:
        return parse_page_list(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(str(exc)) from None


def build_parser() -> argparse.ArgumentParser:
    """Build the command-line argument parser."""
    parser = argparse.ArgumentParser(
        prog="pdf2doc",
        description="Convert PDF files to Word (.docx) documents.",
        epilog=f"To print a PDF's tables or save them as CSV instead, use "
        f"'%(prog)s {_TABLE_COMMAND}'; see '%(prog)s {_TABLE_COMMAND} --help'.",
    )
    parser.add_argument(
        "inputs",
        nargs="+",
        metavar="input",
        help="PDF files to convert, or folders whose PDFs to convert.",
    )
    destination = parser.add_mutually_exclusive_group()
    destination.add_argument(
        "-o",
        "--output",
        help="Output .docx path, for a single PDF (default: same name as the PDF).",
    )
    destination.add_argument(
        "--out-dir",
        metavar="DIR",
        help="Folder to write the .docx files to, created if missing (default: beside each PDF).",
    )
    parser.add_argument(
        "-r",
        "--recursive",
        action="store_true",
        help="Also convert PDFs in the subfolders of the given folders. With "
        "--out-dir, the subfolders are recreated there.",
    )
    _add_reading_options(parser)
    parser.add_argument(
        "--force",
        action="store_true",
        help="Overwrite output files that already exist.",
    )
    parser.add_argument(
        "--workers",
        type=_worker_count,
        default=1,
        metavar="N",
        help="Convert pages in N worker processes (default: 1). More workers "
        "speed up long documents; the output is identical. Used by the layout "
        "engine only; the pdf2docx engine ignores it.",
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Fail a PDF if any of its pages cannot be converted, and write no "
        "output for it. By default the page is kept as an image, with a warning.",
    )
    parser.add_argument(
        "--debug",
        action="store_true",
        help="Also write a copy of the PDF with the text, rows, paragraphs, tables, "
        "rules, and pictures that were found drawn over each page, to see why a page "
        "converts badly. It goes beside the .docx, named debug_<name>.pdf.",
    )
    engines = "; ".join(f"'{name}' {get_engine(name).description}" for name in engine_names())
    parser.add_argument(
        "--engine",
        choices=engine_names(),
        default=DEFAULT_ENGINE,
        help=f"Conversion engine: {engines}.",
    )
    verbosity = parser.add_mutually_exclusive_group()
    verbosity.add_argument(
        "-q",
        "--quiet",
        action="store_true",
        help="Print only errors and warnings and, for several PDFs, the final summary. "
        "No progress bar.",
    )
    verbosity.add_argument(
        "-v",
        "--verbose",
        action="store_true",
        help="Also announce each file before converting it, and show how long it took.",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )
    return parser


def build_table_parser() -> argparse.ArgumentParser:
    """Build the argument parser of the table command."""
    parser = argparse.ArgumentParser(
        prog=f"pdf2doc {_TABLE_COMMAND}",
        description="Print the tables in a PDF, or save them as CSV files.",
    )
    parser.add_argument("input", help="PDF file to read tables from.")
    parser.add_argument(
        "--csv",
        metavar="DIR",
        help="Write each table to a CSV file in this folder, created if missing, "
        "instead of printing it. The files are named after the PDF: "
        "report-table-1.csv, report-table-2.csv, and so on.",
    )
    parser.add_argument(
        "--borderless",
        action="store_true",
        help="Also find tables without borders, from how their text lines up.",
    )
    _add_reading_options(parser)
    parser.add_argument(
        "--force",
        action="store_true",
        help="Overwrite CSV files that already exist.",
    )
    parser.add_argument(
        "--workers",
        type=_worker_count,
        default=1,
        metavar="N",
        help="Read pages in N worker processes (default: 1). More workers speed "
        "up long documents; the tables are identical.",
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Fail if any page cannot be read. By default its tables are left out, with a warning.",
    )
    return parser


def _add_reading_options(parser: argparse.ArgumentParser) -> None:
    """Add the options for choosing and reading pages, which every command has."""
    parser.add_argument(
        "--pages",
        type=_page_list,
        metavar="LIST",
        help="Pages to read, as numbers and ranges such as 0,2,5-8. A range includes "
        "both ends. Pages are counted from 0 unless --one-based is given. "
        "Default: every page.",
    )
    parser.add_argument(
        "--start",
        type=int,
        help="First page to read, instead of --pages. Default: the first page.",
    )
    parser.add_argument(
        "--end",
        type=int,
        help="Page to stop before, which is not read. Default: read to the last page.",
    )
    parser.add_argument(
        "--one-based",
        action="store_true",
        help="Count pages from 1 in --pages, --start, and --end, and in messages.",
    )
    parser.add_argument(
        "--password",
        help="Password of an encrypted PDF.",
    )
    parser.add_argument(
        "--ocr",
        choices=[mode.value for mode in OcrMode],
        default=OcrMode.AUTO.value,
        help="Read scanned or image-only pages as text with OCR: 'auto' (default) "
        "only on scanned pages, 'force' on every page, 'off' never. "
        "Needs the 'ocr' extra and Tesseract installed.",
    )
    parser.add_argument(
        "--lang",
        type=_language,
        metavar="LANGS",
        help="Languages OCR reads, as Tesseract codes joined by '+', such as "
        "'amh' or 'eng+fra' (default: eng). Each needs its Tesseract language pack.",
    )
    parser.add_argument(
        "--join-hyphenated",
        action="store_true",
        help="Rejoin words split with a hyphen at the end of a line, such as 'conver-' "
        "and 'sion'. Hyphens that belong to the word, as in 'well-known', are kept.",
    )


def main(argv: list[str] | None = None) -> int:
    """Run the command-line interface.

    Returns a process exit code: 0 when every PDF was converted, or its tables
    were read, and 1 when any failed.
    """
    # MuPDF writes some of its own diagnostics straight to the real stderr file
    # descriptor, bypassing Python; left on, they garble the progress bar.
    pymupdf.TOOLS.mupdf_display_errors(False)
    pymupdf.TOOLS.mupdf_display_warnings(False)

    arguments = sys.argv[1:] if argv is None else argv
    if arguments[:1] == [_TABLE_COMMAND]:
        return _run_table(arguments[1:])
    return _run_convert(arguments)


def _check_page_options(parser: argparse.ArgumentParser, args: argparse.Namespace) -> None:
    """Stop with a usage error if the options for choosing pages make no sense."""
    if args.pages is not None and (args.start is not None or args.end is not None):
        parser.error("--pages cannot be combined with --start or --end")
    given = [args.start, args.end, *(numbers.start for numbers in args.pages or [])]
    lowest = 1 if args.one_based else 0
    if any(number is not None and number < lowest for number in given):
        parser.error(f"page numbers start at {lowest}{' with --one-based' if lowest else ''}")


def _page_arguments(args: argparse.Namespace) -> dict[str, Any]:
    """The chosen pages as arguments of convert and extract_tables, which count
    from 0."""
    first = 1 if args.one_based else 0
    if args.pages is not None:
        # Not a list, which a mistyped range such as 1-1000000000 would make huge.
        return {"pages": (number - first for numbers in args.pages for number in numbers)}
    return {
        "start": None if args.start is None else args.start - first,
        "end": None if args.end is None else args.end - first,
    }


def _run_table(argv: list[str]) -> int:
    """Print the tables of the PDF named by argv or write them as CSV; return the
    exit code."""
    parser = build_table_parser()
    args = parser.parse_args(argv)
    _check_page_options(parser, args)
    bars = sys.stderr.isatty()
    progress = _Progress(f"'{args.input}'", bars, announce=False)
    try:
        validate_input_path(args.input)
        with _warnings("pdf2doc: ", bars, args.one_based):
            tables = extract_tables(
                args.input,
                **_page_arguments(args),
                password=args.password,
                ocr=args.ocr,
                lang=args.lang,
                workers=args.workers,
                on_progress=progress,
                strict=args.strict,
                borderless=args.borderless,
                join_hyphenated=args.join_hyphenated,
            )
        progress.close()
        _output_tables(tables, args)
    except (ValidationError, ConversionError, OSError) as exc:
        message = _message(exc, args.one_based)
        _report(f"pdf2doc: {message}", sys.stderr, _RED, _color_enabled(sys.stderr), bars)
        return 1
    finally:
        progress.close()
    return 0


def _output_tables(tables: list[TableRows], args: argparse.Namespace) -> None:
    if not tables:
        _report(f"No tables found in '{args.input}'.", sys.stderr)
    elif args.csv is not None:
        name = os.path.splitext(os.path.basename(args.input))[0]
        for path in write_csv(tables, args.csv, name, args.force):
            _report(f"Wrote '{path}'.", sys.stdout, _GREEN, _color_enabled(sys.stdout))
    else:
        blocks = [f"Table {n}\n{format_table(rows)}" for n, rows in enumerate(tables, start=1)]
        _report("\n\n".join(blocks), sys.stdout)


def _run_convert(argv: list[str]) -> int:
    """Convert the PDFs named by argv; return the exit code."""
    parser = build_parser()
    args = parser.parse_intermixed_args(argv)
    _check_page_options(parser, args)
    batch = len(args.inputs) > 1 or os.path.isdir(args.inputs[0])
    if batch and args.output is not None:
        parser.error("--output names a single file; use --out-dir for several PDFs or a folder")
    if (
        args.out_dir is not None
        and os.path.exists(args.out_dir)
        and not os.path.isdir(args.out_dir)
    ):
        parser.error(f"--out-dir is not a folder: '{args.out_dir}'")

    items = plan_batch(args.inputs, args.out_dir, args.recursive)
    bars = not args.quiet and sys.stderr.isatty()
    out_color = _color_enabled(sys.stdout)
    err_color = _color_enabled(sys.stderr)

    outer = None
    if batch and bars and len(items) > 1:
        outer = tqdm(total=len(items), desc="Files", unit="file", position=0, file=sys.stderr)

    failed = 0
    for item in items:
        position = 1 if outer is not None else 0
        progress = _Progress(f"'{item.source}'", bars, args.verbose, position=position)
        started = time.perf_counter()
        name = f"{item.source}: " if batch and item.problem is None else ""
        try:
            with _warnings(f"pdf2doc: {name}", bars, args.one_based):
                summary = _convert(item, args, progress)
        except (ValidationError, ConversionError, OSError) as exc:
            failed += 1
            message = _message(exc, args.one_based)
            _report(f"pdf2doc: {name}{message}", sys.stderr, _RED, err_color, bars)
        else:
            if args.verbose:
                summary += f" ({time.perf_counter() - started:.1f}s)"
            if not args.quiet:
                _report(summary, sys.stdout, _GREEN, out_color, bars)
        finally:
            progress.close()
        if outer is not None:
            outer.update(1)
    if outer is not None:
        outer.close()

    if batch:
        line = f"Done: {len(items) - failed} succeeded, {failed} failed."
        _report(line, sys.stdout, _RED if failed else _GREEN, out_color, bars)
    return 1 if failed else 0


def _convert(item: BatchItem, args: argparse.Namespace, progress: _Progress) -> str:
    """Convert one PDF and return a line saying what was done."""
    if item.problem is not None:
        raise ValidationError(item.problem)
    output = item.output if args.output is None else args.output
    debug_pdf = default_debug_path(output) if args.debug else None
    for path in filter(None, (output, debug_pdf)):
        check_overwrite(path, args.force)
    if args.out_dir is not None:
        os.makedirs(os.path.dirname(output) or os.curdir, exist_ok=True)

    result = convert(
        item.source,
        output,
        **_page_arguments(args),
        password=args.password,
        engine=args.engine,
        ocr=args.ocr,
        lang=args.lang,
        workers=args.workers,
        on_progress=progress,
        strict=args.strict,
        debug_pdf=debug_pdf,
        join_hyphenated=args.join_hyphenated,
    )
    debug = f" Debug PDF: '{debug_pdf}'." if debug_pdf is not None else ""
    failed = f", {len(result.failed_pages)} failed" if result.failed_pages else ""
    return (
        f"Converted {result.pages_converted} page(s) to '{result.output_path}': "
        f"{result.native_pages} native, {result.ocr_pages} via OCR{failed}.{debug}"
    )


def _message(text: object, one_based: bool) -> str:
    """text for the user, with page numbers counted the way they gave them."""
    return count_from_one(str(text)) if one_based else str(text)


class _WarningHandler(logging.Handler):
    """Passes each logged message to write."""

    def __init__(self, write: Callable[[str], None]) -> None:
        super().__init__(logging.WARNING)
        self._write = write

    def emit(self, record: logging.LogRecord) -> None:
        self._write(record.getMessage())


@contextmanager
def _warnings(prefix: str, bars: bool, one_based: bool) -> Iterator[None]:
    """Print the warnings pdf2doc logs, such as a page that failed, to standard
    error, clear of the progress bar."""
    logger = logging.getLogger("pdf2doc")

    def write(text: str) -> None:
        _report(f"{prefix}{_message(text, one_based)}", sys.stderr, bars=bars)

    handler = _WarningHandler(write)
    propagate = logger.propagate
    logger.addHandler(handler)
    logger.propagate = False
    try:
        yield
    finally:
        logger.propagate = propagate
        logger.removeHandler(handler)


class _Progress:
    """Tracks one PDF's extraction progress: a page bar when bars is set, and a
    one-line announcement first, when announce is set. Does nothing otherwise;
    passed to convert() as on_progress either way."""

    def __init__(self, label: str, bars: bool, announce: bool, position: int = 0) -> None:
        self._label = label
        self._bars = bars
        self._announce = announce
        self._position = position
        self._started = False
        self._bar: tqdm | None = None

    def __call__(self, done: int, total: int) -> None:
        if not self._started:
            self._started = True
            if self._announce:
                _report(
                    f"Converting {self._label} ({total} page(s))...",
                    sys.stderr,
                    bars=self._bars,
                )
            if self._bars:
                self._bar = tqdm(
                    total=total,
                    desc=self._label,
                    unit="page",
                    leave=False,
                    position=self._position,
                    file=sys.stderr,
                )
        if self._bar is not None:
            self._bar.n = done
            self._bar.refresh()

    def close(self) -> None:
        if self._bar is not None:
            self._bar.close()


def _color_enabled(stream: TextIO) -> bool:
    """Whether stream accepts ANSI color: a terminal, and not NO_COLOR
    (https://no-color.org/)."""
    return stream.isatty() and "NO_COLOR" not in os.environ


def _report(
    message: str,
    stream: TextIO,
    color: str | None = None,
    colorize: bool = False,
    bars: bool = False,
) -> None:
    """Print message at once, in color when colorize, escaping what the
    terminal's encoding cannot show, so that an unusual file name does not stop
    a batch. Written through tqdm when bars, so it does not clash with an
    active progress bar on the same or another stream."""
    if colorize and color:
        message = f"{color}{message}{_RESET}"
    encoding = stream.encoding or "utf-8"
    text = message.encode(encoding, "backslashreplace").decode(encoding)
    if bars:
        tqdm.write(text, file=stream)
    else:
        print(text, file=stream, flush=True)


if __name__ == "__main__":
    raise SystemExit(main())
