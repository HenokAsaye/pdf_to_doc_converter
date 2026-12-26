"""Convert the same PDFs with pdf2doc and pdf2docx, and compare the results.

    uv run --extra benchmark python scripts/benchmark.py

It needs LibreOffice and Tesseract. docs/BENCHMARK.md explains the scores.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).parents[1]
sys.path.insert(0, str(ROOT))

try:
    import pdf2docx  # noqa: F401
    import pytesseract

    from benchmarks import report
    from benchmarks.corpus import CORPUS
    from benchmarks.runner import BenchmarkError, find_soffice, run
except ImportError as error:
    sys.exit(f"{error}. Install what the benchmark needs with: uv sync --extra benchmark")


def main(arguments: list[str] | None = None) -> int:
    options = build_parser().parse_args(arguments)
    try:
        soffice = find_soffice()
        environment = report.environment(_soffice_version(soffice), _tesseract_version())
        conversions = run(
            options.output, options.types or list(CORPUS), options.repeat, soffice, say
        )
    except BenchmarkError as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1

    text = report.results(conversions)
    print(text)
    data = {"environment": environment, "conversions": [asdict(item) for item in conversions]}
    (options.output / "results.json").write_text(json.dumps(data, indent=2), encoding="utf-8")
    say(f"\nThe files and results.json are in {options.output}")
    if options.update:
        today = datetime.now(timezone.utc)
        date = f"{today.day} {today:%B %Y}"
        report.update_page(options.update, f"Measured on {date} with {environment}\n\n{text}")
        say(f"Updated {options.update}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Compare pdf2doc with pdf2docx.")
    parser.add_argument(
        "--types",
        nargs="+",
        choices=list(CORPUS),
        metavar="TYPE",
        help=f"only these document types: {', '.join(CORPUS)}",
    )
    parser.add_argument(
        "--repeat",
        type=_positive,
        default=3,
        metavar="N",
        help="convert each document N times and keep the best time and memory (default: 3)",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=ROOT / "build" / "benchmark",
        metavar="FOLDER",
        help="where to put the PDFs and .docx files (default: build/benchmark)",
    )
    parser.add_argument(
        "--update", type=Path, metavar="FILE", help="also write the results into this Markdown page"
    )
    return parser


def _positive(text: str) -> int:
    number = int(text)
    if number < 1:
        raise argparse.ArgumentTypeError("must be 1 or more")
    return number


def _soffice_version(soffice: str) -> str:
    printed = subprocess.run([soffice, "--version"], capture_output=True, text=True).stdout
    return " ".join(printed.split()[:2]) or "LibreOffice"


def _tesseract_version() -> str:
    try:
        return str(pytesseract.get_tesseract_version())
    except pytesseract.TesseractNotFoundError:
        raise BenchmarkError(
            "Tesseract was not found. pdf2doc needs it to read the scans; "
            "install it with: sudo apt install tesseract-ocr"
        ) from None


def say(message: str) -> None:
    """Print progress apart from the results, so that those can be sent to a file."""
    print(message, file=sys.stderr, flush=True)


if __name__ == "__main__":
    sys.exit(main())
