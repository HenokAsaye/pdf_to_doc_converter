# Command line

`pdf2doc` converts PDFs to Word, and `pdf2doc table` reads only their tables. This
page explains the options; `pdf2doc --help` and `pdf2doc table --help` list them all.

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
pdf2doc input.pdf --engine pdf2docx     # use the pdf2docx engine (an extra)
pdf2doc input.pdf --join-hyphenated     # rejoin words split at line ends
pdf2doc input.pdf --strict              # fail if any page cannot be converted
pdf2doc input.pdf --debug               # also show the detected layout in a PDF
pdf2doc input.pdf --quiet               # only errors, warnings, final summary
pdf2doc input.pdf --verbose             # announce each file, show elapsed time
pdf2doc table input.pdf                 # print the tables (see below)
```

For `--ocr` and `--lang`, see [Scanned PDFs](SCANS.md). `--join-hyphenated` is
explained under [Words split at line ends](PYTHON.md#words-split-at-line-ends).

If a font used in the PDF isn't installed, Word substitutes a similar one, so
lines may wrap a little differently.

While converting, a progress bar for the current file (and, with several PDFs, one
for the batch) appears on standard error when it is a terminal; it is left out
otherwise, such as when the output is redirected to a file or a pipe, so nothing
stray ends up in it. `--quiet` turns it off too, along with the per-file
"Converted ..." line; errors, warnings and, for several PDFs, the final "Done:
..." line are still printed. `--verbose` instead adds a line before each file
naming it and its page count, and the time it took after. Output is in color when
standard output or standard error is a terminal, unless the `NO_COLOR` environment
variable is set (see [no-color.org](https://no-color.org/)).

## Choosing pages

`--pages` takes page numbers and ranges, separated by commas. A range includes
both of its ends. The pages are converted in the PDF's order, each once:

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

## Tables as text or CSV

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

## Why a page converts badly

`--debug` also writes a copy of the PDF with the layout pdf2doc found drawn over
each page. It goes beside the `.docx`, with `debug_` before its name:

```bash
pdf2doc report.pdf --debug   # writes report.docx and debug_report.pdf
```

Text spans, rows, paragraphs, columns, tables, rules, pictures, headers, and
footers are outlined in different colors, with a key below the page. Each is a
layer that you can hide in a PDF reader that supports layers. Blocks are numbered
in reading order, and the panel beside the page describes them, such as `4
paragraph, left, 1 tab stop(s)`. Below a page that failed is the reason.

With a folder, use `--out-dir`, or the next run on that folder converts the debug
PDFs too. The debug PDF of an encrypted PDF is not encrypted. Only the layout
engine supports `--debug`.

## Many PDFs at once

Give any mix of files and folders. Each `.docx` is written beside its PDF, or into
`--out-dir`, which is created if needed:

```bash
pdf2doc ./docs --out-dir ./converted              # the PDFs directly in docs
pdf2doc ./docs --out-dir ./converted --recursive  # and those in its subfolders
```

With `--recursive`, subfolders are recreated in the output folder, so
`docs/2024/report.pdf` becomes `converted/2024/report.docx`. Hidden files and
folders (names starting with a dot) are skipped.

A PDF that fails does not stop the others. Its error is printed, and the run ends
with a count:

```text
Converted 3 page(s) to './converted/a.docx': 3 native, 0 via OCR.
pdf2doc: ./docs/bad.pdf: Could not open './docs/bad.pdf' as a PDF: ...
Done: 1 succeeded, 1 failed.
```

A page that fails does not stop its PDF either (see [Pages that cannot be
converted](PYTHON.md#pages-that-cannot-be-converted)). It is printed as a warning and
counted on the PDF's line:

```text
pdf2doc: Page 1 (counting from 0) could not be converted (Exception: unexpected end of file); it was kept as an image.
Converted 2 page(s) to 'report.docx': 2 native, 0 via OCR, 1 failed.
```

Such a PDF counts as converted unless you pass `--strict`, which fails it and
writes no `.docx` for it.

The exit code is 0 when every PDF was converted and 1 when any failed. Errors go
to standard error, so `2> errors.txt` collects them. A PDF whose `.docx` already
exists counts as failed unless you pass `--force`. Two PDFs that would be written
to the same `.docx` never overwrite each other: only the first is converted. The
other options, such as `--password` and `--pages`, apply to every PDF.
