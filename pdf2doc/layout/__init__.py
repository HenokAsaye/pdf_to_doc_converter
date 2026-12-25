"""Layout reconstruction engine: PDF pages to an editable .docx that keeps
the source layout. See docs/ARCHITECTURE.md for how the steps fit together."""

from pdf2doc.layout.config import DEFAULT_CONFIG, LayoutConfig
from pdf2doc.layout.extract import OcrMode, check_language
from pdf2doc.layout.model import PageCounts, TableRows
from pdf2doc.layout.pipeline import build_docx, read_tables

__all__ = [
    "DEFAULT_CONFIG",
    "LayoutConfig",
    "OcrMode",
    "PageCounts",
    "TableRows",
    "build_docx",
    "check_language",
    "read_tables",
]
