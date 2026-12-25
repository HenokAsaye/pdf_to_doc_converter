# pdf2doc

[![CI](https://github.com/HenokAsaye/pdf_to_doc_converter/actions/workflows/ci.yml/badge.svg)](https://github.com/HenokAsaye/pdf_to_doc_converter/actions/workflows/ci.yml)
[![PyPI](https://img.shields.io/pypi/v/pdf2doc-layout)](https://pypi.org/project/pdf2doc-layout/)
[![Python](https://img.shields.io/pypi/pyversions/pdf2doc-layout)](https://pypi.org/project/pdf2doc-layout/)

Convert PDF files to editable Word (`.docx`) documents that keep the PDF's
layout. pdf2doc is a Python library and a command-line tool, and works as a
drop-in replacement for [pdf2docx](https://github.com/ArtifexSoftware/pdf2docx)'s
`Converter` and `parse`. It can also [read just the tables](#extracting-tables),
as Python lists or CSV files.

Instead of placing text in floating frames, pdf2doc rebuilds each page as
normal Word paragraphs. It keeps alignment, indents, tab-aligned columns (such
as dates on the right), real bullets, line spacing, rules under headings,
links, strike-through, highlighting, subscripts, character spacing, tables with
or without borders (with each cell's lines, shading, and any table inside it),
charts and diagrams (as images), and the PDF's page breaks, so the result looks
like the PDF and is easy to edit.

> **Status:** early development (0.x). The API may still change before 1.0.

## Install

Requires Python 3.10 or newer.

```bash
pip install pdf2doc-layout
```

The package is published on PyPI as `pdf2doc-layout`. It installs the
`pdf2doc` Python package (`import pdf2doc`) and the `pdf2doc` command.
To also install the optional pdf2docx engine:

```bash
pip install "pdf2doc-layout[pdf2docx]"
```

To read scanned or image-only PDFs with OCR, install the `ocr` extra and the
Tesseract engine (a separate system package):

```bash
pip install "pdf2doc-layout[ocr]"
# then install Tesseract itself:
sudo apt install tesseract-ocr    # Debian/Ubuntu
brew install tesseract            # macOS
choco install tesseract           # Windows
```

Tesseract reads English out of the box. For other languages, install their
language packs, named by Tesseract's language codes (`amh` for Amharic,
`fra` for French, `chi_sim` for Simplified Chinese, and so on):

```bash
sudo apt install tesseract-ocr-amh tesseract-ocr-fra   # Debian/Ubuntu
brew install tesseract-lang                            # macOS: every language
```

On Windows, choose the languages in the Tesseract installer. Anywhere, you can
also download a language's `.traineddata` file from
[tesseract-ocr/tessdata](https://github.com/tesseract-ocr/tessdata) into
Tesseract's `tessdata` folder. `tesseract --list-langs` shows what is installed.

To install the latest development version from source:

```bash
pip install git+https://github.com/HenokAsaye/pdf_to_doc_converter.git
```

## Try it

The repository has two sample PDFs: `report.pdf`, whose page has real text, and
`scan.pdf`, a scan of the same page. A short script converts both and shows what was
in them before and after:

```bash
git clone https://github.com/HenokAsaye/pdf_to_doc_converter.git
cd pdf_to_doc_converter
pip install ".[ocr]"      # and Tesseract, as above, for the scan
python examples/demo.py
```

```text
report.pdf
  Before: 169 words of text, 0 picture(s)
  After:  169 words taken from the PDF, 1 table(s)
  Saved:  .../examples/converted/report.docx

scan.pdf
  Before: 0 words of text, 1 picture(s)
  After:  169 words read with OCR, 1 table(s)
  Saved:  .../examples/converted/scan.docx

OCR read 169 of the report's 169 words correctly.
  Added:   '©', before 'Repair the greenhouse'
  Added:   '©', before 'Add two raised'
  Added:   '¢', before 'Share the seed'
```

Open each PDF beside its `.docx` to compare the layout. The three added characters
are bullets that OCR misread; another version of Tesseract may read them
differently.

You can also download
[report.pdf](https://github.com/HenokAsaye/pdf_to_doc_converter/raw/main/examples/report.pdf)
and
[scan.pdf](https://github.com/HenokAsaye/pdf_to_doc_converter/raw/main/examples/scan.pdf),
and convert them yourself with `pdf2doc report.pdf scan.pdf`.

### What to expect

**A PDF with real text** keeps its words exactly, since they are copied and not
recognized. The layout is rebuilt to look like the PDF, not to match it to the point:
a line may break one word earlier or later, most of all when the PDF's font is not
installed. Simple pages, such as letters, reports, and resumes, come out closest.
Pages built from many text boxes, or with artwork behind the text, need the most
cleaning up. See [Current limitations](#current-limitations).

**A scan** depends on its quality. This is how many of the 169 words OCR read
correctly when the sample page was scanned at other resolutions:

| Resolution | Words read correctly |
| --- | --- |
| 150, 200, or 300 dpi | 169 (100%) |
| 100 dpi | 166 (98%) |
| 75 dpi | 114 (67%) |

That is a clean page of printed English, read with Tesseract 5, so expect less from
photos, faded or stained paper, small print, and other languages. Handwriting is
mostly not readable. Always check names, numbers, and dates.

Even when every word is right:

- The text has one plain font, without bold, italics, or color.
- Bullets may turn into characters such as "©" or "e", and lines under headings are
  left out.
- **The text of a table drawn with lines is mostly lost**, even in a sharp scan.
  This is why the table in `scan.pdf` has none. Compare such pages with the scan.

## Python usage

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

`on_progress`, if given, is called as pages are extracted, with how many of
the selected pages are done and the total so far; the CLI uses it to drive its
progress bar. Only the layout engine calls it.

`workers` sets how many worker processes convert pages at once. The default of
1 is single-process; a larger value speeds up long documents and produces the
same output. Each worker is a separate process that reopens the PDF, so it
needs its own memory; a short document is slower with several workers than with
one, because starting the processes costs more than it saves (a 12-page file
takes about 1.4 s with one worker and 2.0 s with four). Because the workers are
separate processes, call `convert` with `workers` above 1 from inside an
`if __name__ == "__main__":` block in a script, as Python's multiprocessing
requires.

The input can be a path, the PDF's bytes, or a binary stream, and the output
can be a path or a binary stream, for example in a web service:

```python
import io
import pdf2doc

output = io.BytesIO()
result = pdf2doc.convert(pdf_bytes, output)
docx_bytes = output.getvalue()
print(result.pages_converted, result.ocr_pages)  # pages in all, pages read by OCR
```

Errors the user can act on (unreadable PDF, wrong password, pages out of
range) raise `pdf2doc.ConversionError`.

### Pages that cannot be converted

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

### Extracting tables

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
`join_hyphenated` arguments work as in `convert`; a page that cannot be read has its tables left
out, with a logged warning. On the command line, use
[`pdf2doc table`](#tables-as-text-or-csv).

### Words split at line ends

A PDF may split a word over two lines with a hyphen. That hyphen is kept by
default, so the text stays as it is in the PDF, but once the text is edited it ends
up in the middle of a line: "conver-sion". With `join_hyphenated=True`, or
`--join-hyphenated` on the command line, the word becomes "conversion" again, while
"well-known" keeps its hyphen even if a line ends there. Lines may then break at
other places than in the PDF.

The two are told apart by how the rest of the document writes the word, and then by
a word list. On Linux and macOS that is `/usr/share/dict/words`, if it is installed
(`sudo apt install wamerican` on Debian and Ubuntu). For another list, such as one
for another language, give a UTF-8 text file with one word per line:

```python
from pdf2doc import LayoutConfig, convert

config = LayoutConfig(word_list="/usr/share/dict/french")
convert("rapport.pdf", join_hyphenated=True, config=config)
```

Without a word list, some words that have a hyphen of their own lose it, such as
"decision-making", if the document does not use them, or their parts, elsewhere.
Words split between two paragraphs, columns, or table cells are not joined.

### Seeing the detected layout

If a page converts badly, `debug_pdf` shows what pdf2doc found on it:

```python
pdf2doc.convert("report.pdf", debug_pdf="debug_report.pdf")
```

See [Why a page converts badly](#why-a-page-converts-badly) for what it shows.
`layout_file="layout.json"` writes the same layout as JSON, with every position
and size. Its contents follow pdf2doc's internal model and may change between
versions. Only the layout engine can write these two.

### Tuning the layout

To tune how the layout is interpreted, pass a `LayoutConfig`. Every threshold
is documented in `pdf2doc/layout/config.py`:

```python
from pdf2doc import LayoutConfig, convert

convert("report.pdf", config=LayoutConfig(segment_gap=2.0))
```

### Migrating from pdf2docx

`pdf2doc.Converter` and `pdf2doc.parse` take the same arguments in the same
order as pdf2docx's, so only the import changes:

```python
# from pdf2docx import Converter, parse
from pdf2doc import Converter, parse

parse("report.pdf", "report.docx", start=0, end=3)

cv = Converter("report.pdf")
cv.convert("report.docx", pages=[0, 2])
cv.close()
```

`Converter.convert` accepts pdf2docx's `multi_processing` and `cpu_count`
keywords, converting the pages in `cpu_count` worker processes (every core
when `cpu_count` is 0). It also accepts `ignore_page_error`, which is `True` by
default as in pdf2docx; `False` is the same as `strict=True`, and
`delete_end_line_hyphen`, which is the same as `join_hyphenated`. `convert` returns a
`ConversionResult` with `output_path`, `pages_converted`, `native_pages`,
`ocr_pages`, and `failed_pages`.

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

## Command line

```bash
pdf2doc input.pdf                       # writes input.docx
pdf2doc input.pdf -o output.docx        # choose the output path
pdf2doc a.pdf b.pdf                     # convert several PDFs
pdf2doc ./docs --out-dir ./converted    # convert every PDF in a folder
pdf2doc input.pdf --pages 0,2,5-8       # convert only these pages, counted from 0
pdf2doc input.pdf --pages 1,3 --one-based  # the first and third page
pdf2doc input.pdf --start 0 --end 5     # convert only pages 0-4
pdf2doc input.pdf --password SECRET     # open an encrypted PDF
pdf2doc input.pdf --force               # overwrite an existing output file
pdf2doc input.pdf --ocr force           # OCR every page (needs Tesseract)
pdf2doc input.pdf --lang amh            # OCR in Amharic (default: eng)
pdf2doc input.pdf --workers 4           # convert pages in 4 processes
pdf2doc input.pdf --engine pdf2docx     # use the pdf2docx engine (see below)
pdf2doc input.pdf --join-hyphenated     # rejoin words split at line ends
pdf2doc input.pdf --strict              # fail if any page cannot be converted
pdf2doc input.pdf --debug               # also show the detected layout in a PDF
pdf2doc input.pdf --quiet               # only errors, warnings, final summary
pdf2doc input.pdf --verbose             # announce each file, show elapsed time
pdf2doc table input.pdf                 # print the tables (see below)
```

If a font used in the PDF isn't installed, Word substitutes a similar one, so
lines may wrap a little differently.

While converting, a progress bar for the current file (and, with several
PDFs, one for the batch) appears on standard error when it is a terminal; it
is left out otherwise, such as when the output is redirected to a file or a
pipe, so nothing stray ends up in it. `--quiet` turns it off too, along with
the per-file "Converted ..." line; errors, warnings and, for several PDFs, the
final "Done: ..." line are still printed. `--verbose` instead adds a line before
each file naming it and its page count, and the time it took after. Output is
in color when standard output or standard error is a terminal, unless the
`NO_COLOR` environment variable is set (see [no-color.org](https://no-color.org/)).

### Choosing pages

`--pages` takes page numbers and ranges, separated by commas. A range includes both
of its ends. The pages are converted in the PDF's order, each once:

```bash
pdf2doc report.pdf --pages 0,2,4               # the first, third, and fifth page
pdf2doc report.pdf --pages 1,3,5 --one-based   # the same pages, counted from 1
pdf2doc report.pdf --pages 10-12 --one-based   # pages 10, 11, and 12
```

Pages are counted from 0, as in Python, unless you add `--one-based`. It counts
the PDF's pages, whatever number is printed on them. It also applies to `--start`
and `--end`, and to the page numbers in errors and warnings, so you can use those
as they are. The debug PDF always counts from 0, and says so.

`--start` and `--end` choose one run of pages instead. The page at `--end` is not
included, with or without `--one-based`.

A page outside the document is an error, and nothing is written:

```text
pdf2doc: page 13 is out of range: the document has 12 pages.
```

### Tables as text or CSV

`pdf2doc table` reads the tables in one PDF without converting it:

```bash
pdf2doc table report.pdf                 # print the tables
pdf2doc table report.pdf --csv ./tables  # write one CSV file per table
pdf2doc table report.pdf --borderless    # also find tables without borders
```

```text
Table 1
Metric | Before | After
Pages  | 12     | 12
Tables | 5      | 3
```

With `--csv`, the files are named after the PDF (`report-table-1.csv`,
`report-table-2.csv`, and so on) and written as UTF-8. If one of them exists,
nothing is written unless you pass `--force`. `--pages`, `--one-based`, `--start`,
`--end`, `--password`, `--ocr`, `--lang`, `--join-hyphenated`, `--workers`, and
`--strict` work as for a conversion. The exit code is 0 even if the PDF has no
tables, and 1 if it cannot be read.

To convert the PDFs in a folder named `table`, write it as `./table`.

### Why a page converts badly

`--debug` also writes a copy of the PDF with the layout pdf2doc found drawn over
each page. It goes beside the `.docx`, with `debug_` before its name:

```bash
pdf2doc report.pdf --debug   # writes report.docx and debug_report.pdf
```

Text spans, rows, paragraphs, columns, tables, rules, pictures, headers, and
footers are outlined in different colors, with a key below the page. Each is a
layer that you can hide in a PDF reader that supports layers. Blocks are numbered
in reading order, and the panel beside the page describes them, such as
`4  paragraph, left, 1 tab stop(s)`. Below a page that failed is the reason.

With a folder, use `--out-dir`, or the next run on that folder converts the debug
PDFs too. The debug PDF of an encrypted PDF is not encrypted. Only the layout
engine supports `--debug`.

### Many PDFs at once

Give any mix of files and folders. Each `.docx` is written beside its PDF, or
into `--out-dir`, which is created if needed:

```bash
pdf2doc ./docs --out-dir ./converted              # the PDFs directly in docs
pdf2doc ./docs --out-dir ./converted --recursive  # and those in its subfolders
```

With `--recursive`, subfolders are recreated in the output folder, so
`docs/2024/report.pdf` becomes `converted/2024/report.docx`. Hidden files and
folders (names starting with a dot) are skipped.

A PDF that fails does not stop the others. Its error is printed, and the run
ends with a count:

```text
Converted 3 page(s) to './converted/a.docx': 3 native, 0 via OCR.
pdf2doc: ./docs/bad.pdf: Could not open './docs/bad.pdf' as a PDF: ...
Done: 1 succeeded, 1 failed.
```

A page that fails does not stop its PDF either (see
[Pages that cannot be converted](#pages-that-cannot-be-converted)). It is printed
as a warning and counted on the PDF's line:

```text
pdf2doc: Page 1 (counting from 0) could not be converted (Exception: unexpected end of file); it was kept as an image.
Converted 2 page(s) to 'report.docx': 2 native, 0 via OCR, 1 failed.
```

Such a PDF counts as converted unless you pass `--strict`, which fails it and
writes no `.docx` for it.

The exit code is 0 when every PDF was converted and 1 when any failed. Errors go
to standard error, so `2> errors.txt` collects them. A PDF whose `.docx` already
exists counts as failed unless you pass `--force`. Two PDFs that would
be written to the same `.docx` never overwrite each other: only the first is
converted. The other options, such as `--password` and `--pages`, apply to every
PDF.

### Scanned PDFs (OCR)

Pages that are only images (scans, photos) have no text to extract. With the
`ocr` extra and Tesseract installed (see [Install](#install)), pdf2doc reads
them with OCR and rebuilds the recognized words as editable, positioned text:

```bash
pdf2doc scan.pdf             # auto: OCR only the scanned pages
pdf2doc scan.pdf --ocr force # OCR every page
pdf2doc scan.pdf --ocr off   # never OCR
pdf2doc scan.pdf --lang amh  # read Amharic
pdf2doc scan.pdf --lang eng+fra  # a page mixing English and French
```

`--lang` (`lang` in `convert()`) names the languages OCR reads, as Tesseract
language codes joined by `+`, in any case (`AMH` reads as `amh`; script codes
such as `script/Latin` are kept as written). It defaults to English (`eng`).
Each language needs its language pack (see [Install](#install)); if one is
missing, the conversion stops with a message naming it and how to install it.
Only list the languages the document uses: each extra one slows recognition and
can make it less accurate.

You don't need to know whether a PDF is scanned. `auto` (the default) checks
each page: it keeps the PDF's own text where there is some, and reads only the
scanned pages. Each run reports what it did:

```text
Converted 12 page(s) to 'report.docx': 9 native, 3 via OCR.
```

A page counts as scanned when images cover at least half of it, as one image or
as touching strips, and it has no real text. A page number, Bates number, or
download notice in the margins doesn't change that: it is kept as it is, and
OCR reads the rest. A diagonal watermark over a scan is ignored. A picture with
a caption in the margin keeps its image unless OCR reads at least 20 words in
it.

Normal text PDFs never need Tesseract. If it is not installed, a scanned page
stops the conversion with install steps, but a page that also has text of its
own, such as a stamped scan, is converted without OCR. Recognition accuracy depends on the scan
quality and the language; see `--ocr` and `--lang`, or the `ocr` and `lang`
options of `convert()`.

Both `auto` and `off` can reuse the hidden text in a searchable scan without
Tesseract. Words from that layer are grouped by line, and page-sized scan
images are removed so the same text is not drawn twice. If the layer covers
very little of the page, the original image is kept instead; with only a few
hidden characters, `auto` runs OCR as on any other scan. Isolated,
high-contrast illustrations are cropped from the scan. When one touches text or
the page edge, the whole scan is kept beside the text so the picture is not
lost; use `--ocr force` to rerun recognition and detect picture regions instead.

The recognized text keeps the scan's layout:

- Each line sits on its scanned baseline, and is spaced to the scan's width
  so Word wraps it where the scan does.
- Typewritten pages get a monospaced font.
- Pictures in the scan, and pages that are pictures rather than text (a map,
  a photo), keep their image.
- A page scanned sideways or upside down is turned upright.

## Current limitations

The layout engine is new. It does not yet handle:

- **Multi-column pages**: columns are read one after another and kept side by
  side, as cells of a table without borders, not as Word section columns, so
  text does not flow from one column into the next while you edit. Columns end
  where a table with borders or rotated text starts, even one inside a column,
  and pictures inside a column stay in line, not floated.
- **Tables without borders**: text lined up in three or more columns becomes a
  Word table without borders, one row per line, so a cell that wraps onto a
  second line takes two rows. Two columns of aligned text, such as titles with
  dates, stay tab-aligned lines.
- **Table lines**: each side of a cell gets one solid line, the widest drawn
  along it, so dashed and double lines become solid; a side drawn along less
  than half its length gets none, since Word draws a side whole or not at all.
  A table is found only if it holds some text.
- **Tables with lines in a scan**: OCR misses most of the text between the lines,
  so it is left out of the `.docx`, or parts of the table are kept as pictures.
  Tables without lines are read.
- **Text boxes and pictures under text**: a picture with text beside it
  floats at its PDF position, and the text wraps around it. A picture with
  text across it, and text boxes, are placed inline, in reading order.
- **Vector graphics**: charts, diagrams, logos, and shapes become images, with
  the text in them and the labels along their sides, so that text cannot be
  edited. Text on a plain background or in a box stays text without the box;
  this includes diagrams made only of boxes and straight lines, without
  arrowheads. Bullets and icons, shapes behind running text, and shapes inside
  table cells are left out.
- **Images**: an image that Word would show differently (turned, flipped,
  see-through, or not in plain RGB or gray) is redrawn, and one over 36
  megapixels is scaled down. An image the PDF shows only part of, through a
  clipping path, is kept whole.
- **Highlighting**: Word's highlighter has 15 colors, so text on any other color
  is shaded instead, which looks the same but is removed under Shading rather
  than Text Highlight Color.
- **Character spacing**: a single word with very wide gaps between its letters
  ("T I T L E") keeps the gaps as spaces unless the PDF sets them with its
  character spacing operator, since they could be real spaces.
- **Headers and footers**: a line, rule, or picture becomes part of the Word
  header or footer when it is at the same place, near the top or bottom edge, on
  three or more pages close together (both, in a two-page PDF). Page numbers
  become a field that Word fills in, if they count up by one per page; Roman
  numerals, and numbers that skip because `convert()` was given `pages` that are
  not in a row, stay body text, and the total in "Page 3 of 12" stays as it is. Headers drawn as a
  table, and scanned ones that OCR reads differently from page to page, stay in
  the body too.
- **Rotated or vertical text**: text turned 90 or 270 degrees (side labels,
  vertical headings) is kept and set to read in its direction. A vertical
  header inside a bordered table stays in its cell; a label elsewhere becomes a
  one-cell table placed in reading order, not floated beside the text.
  Upside-down text is kept but set upright.
- **Fonts**: they are not embedded in the `.docx`.

For documents that rely on these, the pdf2docx engine is still available as
an optional extra:

```bash
pip install "pdf2doc-layout[pdf2docx]"
pdf2doc input.pdf --engine pdf2docx
```

## Docker

```bash
docker build -t pdf2doc .
docker run --rm --user "$(id -u):$(id -g)" -v "$PWD":/data pdf2doc /data/input.pdf
```

`--user` lets the container write the `.docx` into your folder as you. To convert
every PDF in the folder, pass `/data` instead of `/data/input.pdf`.

## Troubleshooting

- **The text looks right but lines wrap differently.** The PDF uses a font
  that isn't installed, so Word substitutes a similar one. Install the font
  (its name is in Word's font box) and reopen the file.
- **The output is empty or missing text.** The PDF is probably a scan: its
  pages are images with no text layer. Install the `ocr` extra and Tesseract
  (see [Install](#install)) and convert again; `--ocr auto` reads scanned
  pages, and `--ocr force` reads every page.
- **"OCR needs the Tesseract engine".** Install the `ocr` extra and the
  Tesseract system package, as the message and [Install](#install) describe.
- **"Tesseract has no language data for ...".** A language given to `--lang`
  is not installed. Install its language pack as the message and
  [Install](#install) describe, or check the code with `tesseract --list-langs`.
- **OCR text is garbled.** The scan may be in another language: pass it with
  `--lang`, such as `--lang amh` for Amharic.
- **"is password-protected".** Remove the password with the tool that created
  the PDF, then convert again.
- **"The 'pdf2docx' engine needs the optional pdf2docx package".** Install
  the extra: `pip install "pdf2doc-layout[pdf2docx]"`.
- **Docker: "Permission denied" writing the output.** Add
  `--user "$(id -u):$(id -g)"` to `docker run`, as shown above.
- **Something else looks wrong.** Open a
  [bug report](https://github.com/HenokAsaye/pdf_to_doc_converter/issues/new/choose)
  with the command you ran and, if you can share it, the PDF.

## Contributing

Contributions are welcome. Start with [CONTRIBUTING.md](https://github.com/HenokAsaye/pdf_to_doc_converter/blob/main/CONTRIBUTING.md) for
setup and workflow, and [docs/ARCHITECTURE.md](https://github.com/HenokAsaye/pdf_to_doc_converter/blob/main/docs/ARCHITECTURE.md) for how
the code is organised. Quick reference:

```bash
uv sync --extra dev --extra pdf2docx   # exact versions from uv.lock
uv run pre-commit install              # lint and format on every commit
uv run pytest                          # all tests
uv run pytest tests/unit               # fast tests of single layout steps
uv run pytest --update-snapshots       # record an intended output change
```

Converting the same PDF twice gives byte-identical `.docx` files, and
`tests/snapshots/` records the expected output of each sample document, so
any change in output shows up in review.

## License

[MIT](https://github.com/HenokAsaye/pdf_to_doc_converter/blob/main/LICENSE)
