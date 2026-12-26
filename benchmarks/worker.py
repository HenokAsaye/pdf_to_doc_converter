"""Convert one PDF with one library, in a process of its own.

    python -m benchmarks.worker pdf2docx input.pdf output.docx

It calls each library the way its own documentation does, with no options, and
prints how that went as a line of JSON.
"""

from __future__ import annotations

import json
import logging
import sys
import time
from collections.abc import Callable

import psutil


def load_pdf2doc() -> Callable[[str, str], list[int]]:
    import pdf2doc

    def convert(pdf: str, docx: str) -> list[int]:
        return list(pdf2doc.convert(pdf, docx).failed_pages)

    return convert


def load_pdf2docx() -> Callable[[str, str], list[int]]:
    from pdf2docx import Converter

    def convert(pdf: str, docx: str) -> list[int]:
        skipped: set[int] = set()

        def note_skipped(record: logging.LogRecord) -> bool:
            # The only place where pdf2docx says that it left a page out.
            if str(record.msg).startswith("Ignore page %d"):
                skipped.add(record.args[0] - 1)
            return True

        logging.getLogger().addFilter(note_skipped)
        converter = Converter(pdf)
        try:
            converter.convert(docx)
            unread = {index for index, page in enumerate(converter.pages) if not page.finalized}
        finally:
            converter.close()
        return sorted(skipped | unread)

    return convert


LOADERS = {"pdf2doc": load_pdf2doc, "pdf2docx": load_pdf2docx}


def main(library: str, pdf: str, docx: str) -> None:
    convert = LOADERS[library]()
    memory = psutil.Process().memory_info().rss
    start = time.perf_counter()
    failed_pages = convert(pdf, docx)
    seconds = time.perf_counter() - start
    print(json.dumps({"seconds": seconds, "memory": memory, "failed_pages": failed_pages}))


if __name__ == "__main__":
    main(*sys.argv[1:])
