# Python

`pdf2doc.convert` writes a Word document, and `pdf2doc.extract_tables` returns only
the tables. Page numbers count from 0.

```python
import pdf2doc

pdf2doc.convert("report.pdf")  # writes report.docx
pdf2doc.convert("report.pdf", "out/report.docx")  # choose the output
pdf2doc.convert("report.pdf", "part.docx", start=0, end=5)  # pages 0-4
pdf2doc.convert("report.pdf", "some.docx", pages=[0, 2, 7])  # chosen pages
pdf2doc.convert("secret.pdf", "secret.docx", password="...")
pdf2doc.convert("scan.pdf", "scan.docx", ocr="force")  # OCR (needs Tesseract)
pdf2doc.convert("scan.pdf", "scan.docx", lang="eng+fra")  # OCR languages
pdf2doc.convert("long.pdf", "long.docx", workers=4)  # convert pages in parallel
pdf2doc.convert("big.pdf", on_progress=lambda done, total: print(done, "/", total))
pdf2doc.convert("report.pdf", join_hyphenated=True)  # "conver-" + "sion" -> "conversion"
pdf2doc.convert("report.pdf", strict=True)  # raise if any page cannot be converted
```

`on_progress`, if given, is called as pages are extracted, with how many of the
selected pages are done and the total so far; the CLI uses it to drive its
progress bar. Only the layout engine calls it.

`workers` sets how many worker processes convert pages at once. The default of 1
is single-process; a larger value speeds up long documents and produces the same
output. Each worker is a separate process that reopens the PDF, so it needs its
own memory; a short document is slower with several workers than with one, because
starting the processes costs more than it saves (a 12-page file takes about 1.4 s
with one worker and 2.0 s with four). Because the workers are separate processes,
call `convert` with `workers` above 1 from inside an `if __name__ == "__main__":`
block in a script, as Python's multiprocessing requires.

The input can be a path, the PDF's bytes, or a binary stream, and the output can
be a path or a binary stream, for example in a web service:

```python
import io
import pdf2doc

output = io.BytesIO()
result = pdf2doc.convert(pdf_bytes, output)
docx_bytes = output.getvalue()
print(result.pages_converted, result.ocr_pages)  # pages in all, pages read by OCR
```

Errors the user can act on (unreadable PDF, wrong password, pages out of range)
raise `pdf2doc.ConversionError`.

## Pages that cannot be converted

If a page fails, for example because an image in it is damaged, the other pages
are still converted. The failed page is kept in its place as an image, so you can
read it but not edit its text. A page too damaged to draw is left blank. The
result lists the failed pages as 0-based indexes, and `pages_converted` does not
count them:

```python
result = pdf2doc.convert("report.pdf", "report.docx")
if result.failed_pages:
    print("Check these pages:", result.failed_pages)  # such as (1, 7)
```

Each failure is also logged as a warning, with the page and the reason, to the
`pdf2doc` logger of Python's `logging` module. With `strict=True` the first page
that fails raises `ConversionError`, and no `.docx` is written.

The pdf2docx engine leaves a failed page out of the `.docx` instead of keeping an
image of it, and still lists it in `failed_pages`. With `strict=True`, the page
number in its error message counts from 1.

A problem that affects every page, such as Tesseract not being installed for a
scanned PDF, still stops the conversion.

## Extracting tables

`extract_tables` returns the text of a PDF's tables without writing a `.docx`.
Each table is a list of rows, and each row a list of cell texts:

```python
import pdf2doc

for table in pdf2doc.extract_tables("report.pdf", start=0, end=5):
    for row in table:
        print(row)  # such as ['Pages', '12', '12']
```

These are the tables that `convert` writes to Word with the layout engine. An
empty cell is `""`. A merged cell's text is in its top-left slot, and the other
slots it covers are `None`. Paragraphs in a cell are separated by newlines, and a
table inside a cell is part of that cell's text, with tabs between its cells.

Tables without borders are found from how their text lines up, which is less
certain, so they are left out unless you pass `borderless=True`. The page,
`password`, `ocr`, `lang`, `workers`, `config`, `on_progress`, `strict`, and
`join_hyphenated` arguments work as in `convert`; a page that cannot be read has
its tables left out, with a logged warning. On the command line, use [`pdf2doc
table`](COMMAND_LINE.md#tables-as-text-or-csv).

## Words split at line ends

A PDF may split a word over two lines with a hyphen. That hyphen is kept by
default, so the text stays as it is in the PDF, but once the text is edited it
ends up in the middle of a line: "conver-sion". With `join_hyphenated=True`, or
`--join-hyphenated` on the command line, the word becomes "conversion" again,
while "well-known" keeps its hyphen even if a line ends there. Lines may then
break at other places than in the PDF.

The two are told apart by how the rest of the document writes the word, and then
by a word list. On Linux and macOS that is `/usr/share/dict/words`, if it is
installed (`sudo apt install wamerican` on Debian and Ubuntu). For another list,
such as one for another language, give a UTF-8 text file with one word per line:

```python
from pdf2doc import LayoutConfig, convert

config = LayoutConfig(word_list="/usr/share/dict/french")
convert("rapport.pdf", join_hyphenated=True, config=config)
```

Without a word list, some words that have a hyphen of their own lose it, such as
"decision-making", if the document does not use them, or their parts, elsewhere.
Words split between two paragraphs, columns, or table cells are not joined.

## Seeing the detected layout

If a page converts badly, `debug_pdf` shows what pdf2doc found on it:

```python
pdf2doc.convert("report.pdf", debug_pdf="debug_report.pdf")
```

See [Why a page converts badly](COMMAND_LINE.md#why-a-page-converts-badly) for what it shows.
`layout_file="layout.json"` writes the same layout as JSON, with every position
and size. Its contents follow pdf2doc's internal model and may change between
versions. Only the layout engine can write these two.

## Tuning the layout

To tune how the layout is interpreted, pass a `LayoutConfig`. Every threshold is
documented in `pdf2doc/layout/config.py`:

```python
from pdf2doc import LayoutConfig, convert

convert("report.pdf", config=LayoutConfig(segment_gap=2.0))
```

## Migrating from pdf2docx

`pdf2doc.Converter` and `pdf2doc.parse` take the same arguments in the same order
as pdf2docx's, so only the import changes:

```python
# from pdf2docx import Converter, parse
from pdf2doc import Converter, parse

parse("report.pdf", "report.docx", start=0, end=3)

cv = Converter("report.pdf")
cv.convert("report.docx", pages=[0, 2])
cv.close()
```

`Converter.convert` accepts pdf2docx's `multi_processing` and `cpu_count`
keywords, converting the pages in `cpu_count` worker processes (every core when
`cpu_count` is 0). It also accepts `ignore_page_error`, which is `True` by default
as in pdf2docx; `False` is the same as `strict=True`, and
`delete_end_line_hyphen`, which is the same as `join_hyphenated`. `convert`
returns a `ConversionResult` with `output_path`, `pages_converted`,
`native_pages`, `ocr_pages`, and `failed_pages`.

`Converter.extract_tables` returns the same lists as pdf2docx's, except that the
text of a table inside a cell is not written as Python lists:

```python
cv = Converter("report.pdf")
tables = cv.extract_tables(start=0, end=1)
cv.close()
```

As in pdf2docx, it includes tables without borders only with
`extract_stream_table=True`. It also accepts the keywords above.

`Converter.debug_page(i, docx_filename, debug_pdf, layout_file)` converts page `i`
and draws the layout found on it over the page, by default in `debug_report.pdf`
beside `report.pdf`. Unlike pdf2docx, it writes a layout file only if you name
one, in pdf2doc's own format.
