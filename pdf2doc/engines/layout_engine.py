"""The default engine: pdf2doc's own layout reconstruction."""

from __future__ import annotations

from pdf2doc.engines.base import ConversionJob
from pdf2doc.layout import PageCounts, build_docx


class LayoutEngine:
    name = "layout"
    description = "rebuilds the page layout as editable Word paragraphs (default)"

    def convert(self, job: ConversionJob) -> PageCounts:
        return build_docx(
            job.document,
            job.pages,
            job.output,
            job.config,
            job.ocr,
            workers=job.workers,
            source=job.source,
            password=job.password,
            on_progress=job.on_progress,
            strict=job.strict,
            debug_pdf=job.debug_pdf,
            layout_file=job.layout_file,
        )
