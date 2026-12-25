"""Step 3: write analyzed pages to a .docx file with python-docx, or read the
text of their tables."""

from pdf2doc.layout.render.cell_text import table_rows
from pdf2doc.layout.render.document import render

__all__ = ["render", "table_rows"]
