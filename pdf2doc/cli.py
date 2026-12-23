"""Command-line entry point for pdf2doc."""

from __future__ import annotations

import argparse
import logging
import os
import sys
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import TextIO

import pymupdf
from tqdm import tqdm

from pdf2doc import __version__
from pdf2doc.api import ConversionError, convert
from pdf2doc.batch import BatchItem, plan_batch
from pdf2doc.engines import DEFAULT_ENGINE, engine_names, get_engine
from pdf2doc.layout import OcrMode, check_language
from pdf2doc.validation import ValidationError, check_overwrite

_RESET = "\x1b[0m"
_GREEN = "\x1b[32m"
_RED = "\x1b[31m"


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


def build_parser() -> argparse.ArgumentParser:
    """Build the command-line argument parser."""
    parser = argparse.ArgumentParser(
        prog="pdf2doc",
        description="Convert PDF files to Word (.docx) documents.",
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
    parser.add_argument(
        "--start",
        type=int,
        help="First page to convert (0-based). Default: the first page.",
    )
    parser.add_argument(
        "--end",
        type=int,
        help="Page to stop before (0-based, exclusive). Default: the last page.",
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


def main(argv: list[str] | None = None) -> int:
    """Run the command-line interface.

    Returns a process exit code: 0 when every PDF was converted, 1 when any
    failed.
    """
    # MuPDF writes some of its own diagnostics straight to the real stderr file
    # descriptor, bypassing Python; left on, they garble the progress bar.
    pymupdf.TOOLS.mupdf_display_errors(False)
    pymupdf.TOOLS.mupdf_display_warnings(False)

    parser = build_parser()
    args = parser.parse_intermixed_args(argv)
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
            with _warnings(f"pdf2doc: {name}", bars):
                summary = _convert(item, args, progress)
        except (ValidationError, ConversionError, OSError) as exc:
            failed += 1
            _report(f"pdf2doc: {name}{exc}", sys.stderr, _RED, err_color, bars)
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
    check_overwrite(output, args.force)
    if args.out_dir is not None:
        os.makedirs(os.path.dirname(output) or os.curdir, exist_ok=True)

    result = convert(
        item.source,
        output,
        start=args.start,
        end=args.end,
        password=args.password,
        engine=args.engine,
        ocr=args.ocr,
        lang=args.lang,
        workers=args.workers,
        on_progress=progress,
        strict=args.strict,
    )
    failed = f", {len(result.failed_pages)} failed" if result.failed_pages else ""
    return (
        f"Converted {result.pages_converted} page(s) to '{result.output_path}': "
        f"{result.native_pages} native, {result.ocr_pages} via OCR{failed}."
    )


class _WarningHandler(logging.Handler):
    """Passes each logged message to write."""

    def __init__(self, write: Callable[[str], None]) -> None:
        super().__init__(logging.WARNING)
        self._write = write

    def emit(self, record: logging.LogRecord) -> None:
        self._write(record.getMessage())


@contextmanager
def _warnings(prefix: str, bars: bool) -> Iterator[None]:
    """Print the warnings pdf2doc logs, such as a page that failed, to standard
    error, clear of the progress bar."""
    logger = logging.getLogger("pdf2doc")
    handler = _WarningHandler(lambda text: _report(f"{prefix}{text}", sys.stderr, bars=bars))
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
