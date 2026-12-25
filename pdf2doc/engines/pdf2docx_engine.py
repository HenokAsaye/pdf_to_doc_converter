"""Engine backed by the pdf2docx library, an optional install."""

from __future__ import annotations

import logging
from collections.abc import Iterator
from contextlib import contextmanager

from pdf2doc.engines.base import ConversionJob
from pdf2doc.errors import ConversionError, page_failed
from pdf2doc.layout import PageCounts

INSTALL_HINT = "pip install 'pdf2doc-layout[pdf2docx]'"

_logger = logging.getLogger(__name__)


class Pdf2DocxEngine:
    name = "pdf2docx"
    description = f"uses the pdf2docx library (install with: {INSTALL_HINT})"

    def convert(self, job: ConversionJob) -> PageCounts:
        if job.debug_pdf is not None or job.layout_file is not None:
            raise ConversionError(
                "Debug output shows what the layout engine finds; "
                "the 'pdf2docx' engine cannot write it."
            )
        try:
            from pdf2docx import Converter
        except ImportError as exc:
            raise ConversionError(
                f"The 'pdf2docx' engine needs the optional pdf2docx package. "
                f"Install it with: {INSTALL_HINT}"
            ) from exc

        if isinstance(job.source, str):
            converter = Converter(job.source, password=job.password)
        else:
            converter = Converter(stream=job.source, password=job.password)
        try:
            with _quiet_logging() as reasons:
                # pdf2docx's own multi_processing only works for a continuous
                # start/end range, not the page list we always pass, so this
                # engine ignores job.workers and converts in one process.
                converter.convert(
                    job.output,
                    pages=list(job.pages),
                    ignore_page_error=not job.strict,
                    delete_end_line_hyphen=job.config.join_hyphenated,
                )
            for index in job.pages:
                if not converter.pages[index].finalized:
                    reasons.setdefault(index, "pdf2docx could not read it")
            for index, reason in sorted(reasons.items()):
                _logger.warning("%s; pdf2docx left it out.", page_failed(index, reason))
            return PageCounts(len(job.pages) - len(reasons), failed=tuple(sorted(reasons)))
        finally:
            converter.close()


@contextmanager
def _quiet_logging() -> Iterator[dict[int, str]]:
    """Suppress pdf2docx's logging about pages, which goes to the root logger,
    and yield the pages it logs as ignored, with why. pdf2docx reports a page it
    fails to write nowhere else."""
    reasons: dict[int, str] = {}

    def collect_ignored(record: logging.LogRecord) -> bool:
        if not str(record.msg).startswith("Ignore page %d"):
            return True
        number, error = record.args
        reasons[number - 1] = str(error)  # pdf2docx counts pages from 1.
        return False

    root = logging.getLogger()
    previous = root.level
    root.setLevel(logging.WARNING)
    root.addFilter(collect_ignored)
    try:
        yield reasons
    finally:
        root.removeFilter(collect_ignored)
        root.setLevel(previous)
