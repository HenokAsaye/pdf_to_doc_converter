# Changelog

All notable changes to pdf2doc are listed here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow
[Semantic Versioning](https://semver.org/). Until 1.0, minor versions may
include breaking changes.

## [Unreleased]

## [0.2.0] - 2026-12-26

The first beta. It reads scans, keeps much more of a page's layout, and converts many
PDFs at once. In the [benchmark](docs/BENCHMARK.md), on the 30 PDFs that are not scans, the
result looks like the PDF by 94.9%, against 71.5% for pdf2docx 0.5.13, has 0.9% wrong or
missing characters against 2.8%, and takes 0.06 seconds per page against 0.12. The looks
were measured with LibreOffice, not with Word.

### Added
- A benchmark that converts the same PDFs with pdf2doc and pdf2docx and scores both on
  looks, text, structure, speed, memory, and errors: `scripts/benchmark.py`. The
  results are in `docs/BENCHMARK.md` and are updated every week.
- Guides for the command line, Python, scanned PDFs, and limitations, in `docs/`. The
  README is shorter: it takes a new user from installing pdf2doc to a first
  conversion, and says what works well and what does not.
- Sample PDFs in `examples/`, one with real text and one scanned, and
  `examples/demo.py`, which converts both and shows them before and after. The
  README says what quality to expect, with measured OCR accuracy.
- `--pages` on the command line takes page numbers and ranges, such as `0,2,5-8`.
  With `--one-based`, pages are counted from 1 in `--pages`, `--start`, and
  `--end`, and in errors and warnings. Errors about pages outside the document say
  how many pages it has.
- `--join-hyphenated`, or `join_hyphenated=True` in Python, rejoins words split
  with a hyphen at the end of a line ("conver-" + "sion") and keeps hyphens that
  belong to the word ("well-known"), judging by the rest of the document and a word
  list. `Converter` takes pdf2docx's `delete_end_line_hyphen` for it. It is off by
  default. With or without it, a line that ends with a Unicode hyphen (U+2010) no
  longer gets a space after it.
- `--debug` also writes `debug_<name>.pdf`, a copy of the PDF with the text spans,
  rows, paragraphs, columns, tables, rules, pictures, headers, and footers that
  were found drawn over each page, to see why a page converts badly. In Python,
  pass `debug_pdf` to `convert()`, and `layout_file` for the same layout as JSON.
  `Converter.debug_page()` takes pdf2docx's arguments.
- `pdf2doc.extract_tables()` returns the text of a PDF's tables as lists of rows,
  without writing a `.docx`, and `pdf2doc table` prints them or, with `--csv`,
  writes each to a CSV file. `Converter.extract_tables()` takes pdf2docx's
  arguments, so code that calls it only needs to change the import. Tables
  without borders are included on request. A folder named `table` must now be
  given to the `pdf2doc` command as `./table`.
- Running titles and page numbers become real Word headers and footers, along
  with the rules and logos beside them, instead of interrupting the text on
  every page. The page number is a field that Word keeps up to date. A first page
  that differs, odd and even pages, and titles that change from chapter to
  chapter are kept, with a new Word section only where Word needs one.
- More text styles are kept: strike-through, from lines drawn through text;
  highlighting, from filled boxes behind it, including highlight and strike-out
  annotations; subscripts; and character spacing. Spaced-out titles are words
  again ("SPACED OUT", not "S P A C E D O U T").
- A page that cannot be converted no longer stops the whole PDF. The other pages
  are converted, and the failed one is kept as an image of the page, or left
  blank if it cannot be drawn. A warning gives its number and the reason, and
  `ConversionResult.failed_pages` lists it. The `strict` argument to `convert()`,
  `--strict`, or pdf2docx's `ignore_page_error=False` on `Converter.convert`
  fails the PDF instead.
- Charts, diagrams, logos, and shapes drawn as vector paths are kept, as images
  at their PDF size and position, with the text in them and the labels along
  their sides. They used to be lost, or, for a chart with gridlines, turned into
  an empty table. Text in boxes or on colored backgrounds stays editable text.
- Tables keep more of their look. Each side of a cell keeps the width and
  color of the line drawn along it, and a side the PDF leaves undrawn has none,
  instead of every table getting the same thin grid. Cells keep their shading.
  A table drawn inside a cell becomes a table in that cell, instead of its text
  being repeated in the cell and the table following the outer one. Column
  widths are kept in LibreOffice too.
- Tables without borders become Word tables without borders, with one row per
  line and each column aligned as in the PDF. A table is text lined up in three
  or more columns over three or more lines; bullet and numbered lists, two
  columns of tab-aligned text, and box edges that a scan reads as "|" stay as
  they were. A table inside a column of a multi-column page stays in that
  column, and a wide table is no longer taken for two columns.
- Pages set in side-by-side columns keep them: each column is read to its end
  before the next and stays beside the others, as a cell of a table without
  borders, instead of the columns' lines being mixed or joined by tabs. A
  scanned page counts too, even when slightly skewed.
- Pictures with text beside them float at their PDF position, with the text
  wrapping square around them, instead of taking their own lines and pushing
  that text below them (and sometimes onto the next page). A picture with text
  across it stays in line, as before.
- Friendlier command-line output: a progress bar on standard error while a
  large PDF converts (and, with several PDFs, one for the batch too), left out
  when it is not a terminal; `--quiet`, which drops the bar and the per-file
  lines but keeps errors and the final summary; `--verbose`, which announces
  each file with its page count and adds how long it took; and color (green
  for success, red for errors and failures), off automatically when the
  output is not a terminal or `NO_COLOR` is set. `convert()` gained a matching
  `on_progress` argument, called as pages are extracted; only the layout
  engine calls it.
- Convert many PDFs in one command: `pdf2doc` accepts several files and folders,
  `--recursive` includes subfolders, and `--out-dir` sets the output folder. A
  PDF that fails does not stop the others, and the run ends with a count of
  successes and failures.
- Report how many pages were read by OCR: on the command line ("12 page(s) ...:
  9 native, 3 via OCR"), and as `ocr_pages` and `native_pages` on
  `ConversionResult`.
- Choose the languages OCR reads with `--lang` or the `lang` argument to
  `convert()`, as Tesseract codes joined by `+` (such as `amh` or `eng+fra`).
  Language codes are lowercased, so `ENG` works. English stays the default. A
  language whose Tesseract language pack is not installed stops the conversion
  with a message naming it and how to install it.
- Keep rotated and vertical text instead of dropping it. Text turned 90 or 270
  degrees (side labels, vertical headings) is set to read in its direction; a
  vertical header inside a bordered table stays in its cell, a label beside the
  rest of the page, such as the stamp arXiv puts on papers, stands at its place
  in a text box, and one among the text becomes a one-cell table. Text at other
  angles is kept upright so none is lost.
- Convert pages in parallel worker processes for long documents, with
  identical output. Set it with the `workers` argument to `convert()`, the
  `--workers` flag, or pdf2docx's `multi_processing` and `cpu_count` on
  `Converter.convert`. The layout engine uses it; the pdf2docx engine ignores
  it.
- OCR for scanned and image-only PDFs, via Tesseract (the `ocr` extra:
  `pip install "pdf2doc-layout[ocr]"`). Recognized words are rebuilt as
  positioned, editable text, so the page's layout is kept. Choose it with the
  `--ocr` flag (`auto`, the default, `force`, or `off`) or the `ocr` argument
  to `convert()`. A missing Tesseract raises a clear install message.
  Each recognized line sits on its scanned baseline at one shared font size,
  with character spacing that matches the scan's line widths so Word wraps
  lines where the scan does. Typewritten pages get a monospaced font, pictures
  in a scan keep their image, and sideways or upside-down pages are turned
  upright.

### Fixed
- Lines of text are at the height they have in the PDF. They were about half a point
  too high, and up to a few points on a page that starts in the middle of a paragraph.
  Text in and below a table with borders was too low by the width of its lines.
- Tables with borders stand where they do in the PDF. They were 5.4 points too far to
  the left, and each row was too tall by the width of a line, which pushed down
  everything below a long table.
- A line as long as the text is wide no longer wraps early because of rounding,
  which could push the end of every page onto an extra one.
- Fonts made to replace a well-known one, such as Nimbus Roman in LaTeX papers,
  Liberation Sans, or Helvetica Neue, become the font Word has: Times New Roman or
  Arial. Word could not find them under their own names, and the font shown instead
  could be wider, so that lines wrapped and pages ran over.
- Where the page size changes, the empty paragraph before the change is gone. After
  a full page it could become a blank page.
- A form or a page full of small boxes, such as a tax form, keeps its text. The boxes
  used to turn most of the page into one picture, whose text could not be edited.
- Images look as they do in the PDF. Turned and flipped images keep their
  orientation, transparent ones stay see-through, and CMYK, spot, and other
  colors become the right RGB. Images over 36 megapixels are scaled down, and an
  image that hangs over the page's edge is cut off there instead of squeezed.
- Pages with a `/Rotate` setting convert as they are displayed: their text,
  links, tables, images, and graphics come out as on a page without it.
- MuPDF's own error messages, such as for images it cannot decode, are no longer
  printed by `convert()` or by worker processes.
- A page with both a web link and rotated text is converted, instead of being
  kept as an image because reading its text failed.
- Superscripts keep their size. Word shrinks them itself, so they came out about
  a third too small.
- Text in a table cell whose outer side the PDF leaves undrawn is no longer
  lost. With PyMuPDF 1.x (as on Python 3.10) such cells were left out of the
  table, and their text dropped.
- `--ocr auto` now reads scanned pages it used to leave as images: those with a
  page number, Bates number, or notice in the margins, a diagonal watermark, or
  a hidden text layer that cannot be reused, and those stored as strips or
  tiles. Text in the margins is kept as it is.
- Reuse the hidden text layer of searchable scans without duplicating full-page
  raster layers. Group hidden words by line, and keep the original image when
  there is too little text to safely replace it. Crop isolated, high-contrast
  illustrations without rerunning OCR, and keep the scan when an illustration
  has no clean crop.
- Pictures beside each other stay on one line. They used to be stacked, which pushed the
  text below them down, often onto another page.

### Changed
- `pages_converted` no longer counts pages that the pdf2docx engine left out
  because it could not write them. They are listed in `failed_pages`.
- Two tables that follow each other directly get an empty 1-point paragraph
  between them, so Word keeps them apart instead of joining them into one.
- An engine's `convert` returns `PageCounts` (pages converted, pages read by
  OCR) instead of a number.
- Pages of different sizes become separate Word sections, each with its own
  page size and margins.
- A paragraph's line spacing is the average distance between its lines, so it
  is as tall as in the PDF.
- The bottom margin leaves 1.5 points of slack so rounding in Word cannot push
  a page's last line onto the next page.

## [0.1.0] - 2026-12-13

First public release.

### Added
- Layout reconstruction engine (the default) that rebuilds each PDF page as
  editable Word paragraphs. It keeps alignment, indents, tab-aligned columns,
  bullets, line spacing, rules, links, bordered tables, and page breaks.
- Python API: `pdf2doc.convert()` accepts a PDF path, bytes, or binary stream,
  writes to a path or binary stream, and supports `start`/`end`, `pages`,
  `password`, `engine`, and `LayoutConfig`.
- `pdf2doc.Converter` and `pdf2doc.parse` with pdf2docx's argument names and
  order, for migrating from pdf2docx by changing only the import.
- `pdf2doc` command-line tool with `--output`, `--start`, `--end`,
  `--password`, `--force`, and `--engine`.
- Optional pdf2docx engine: `pip install "pdf2doc-layout[pdf2docx]"`.
- Byte-identical output for identical input, with document properties taken
  from the PDF's metadata.
- Type hints (`py.typed`).

[Unreleased]: https://github.com/HenokAsaye/pdf_to_doc_converter/compare/v0.2.0...HEAD
[0.2.0]: https://github.com/HenokAsaye/pdf_to_doc_converter/compare/v0.1.0...v0.2.0
[0.1.0]: https://github.com/HenokAsaye/pdf_to_doc_converter/releases/tag/v0.1.0
