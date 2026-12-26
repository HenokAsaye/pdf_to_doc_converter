"""pdf2doc - convert PDF files to editable Word (.docx) documents that keep
the PDF's layout.

    import pdf2doc

    pdf2doc.convert("report.pdf", "report.docx")
"""

from pdf2doc.api import ConversionError, ConversionResult, convert, extract_tables
from pdf2doc.compat import Converter, parse
from pdf2doc.layout import LayoutConfig

__version__ = "0.2.0"

__all__ = [
    "ConversionError",
    "ConversionResult",
    "Converter",
    "LayoutConfig",
    "__version__",
    "convert",
    "extract_tables",
    "parse",
]
