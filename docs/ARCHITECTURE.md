# Architecture

This guide explains how pdf2doc turns a PDF into a `.docx`, what each module
does, and where to make a change. Read it before your first contribution.

## Overview

```
pdf2doc input.pdf        pdf2doc.convert(...)      pdf2doc.Converter / parse
   │                            │                         │
   ▼                            │                         │
cli.py ──► batch.py             │                compat.py (pdf2docx-style API)
   │                            │                         │
   └────────────────────────────┼─────────────────────────┘
                                ▼
api.convert() ──► read the source, open + unlock the PDF, choose the pages
                                │
                                ▼  ConversionJob
engines/ registry ──► the selected Engine
                        ├── layout_engine.py   (default)  ──► layout/
                        └── pdf2docx_engine.py (optional extra)
```

Reading tables (`pdf2doc table`, `pdf2doc.extract_tables`, and
`Converter.extract_tables`) takes the same path through `api.extract_tables`, but
goes straight to `layout/` instead of through an engine.

- **`cli.py`** parses arguments, converts each planned PDF with `api.convert`,
  and prints results. It carries on after a PDF fails and contains no conversion
  logic. It shows progress with `on_progress` (see below) and colors output
  itself; neither is part of the conversion. `pdf2doc table` has its own parser
  and calls `api.extract_tables`.
- **`page_list.py`** reads page lists such as `1,3,5-8`. Everything but the command
  line counts pages from 0. Name pages in messages with `errors.page_number`, so
  that `--one-based` can count them from 1.
- **`table_output.py`** formats extracted tables as plain text or CSV files.
- **`batch.py`** turns the files and folders on the command line into a list of
  PDFs, each with its output path or the reason it cannot be converted. It checks
  paths with `validation.py` and never opens a PDF.
- **`api.py`** is the public Python API (`pdf2doc.convert` and
  `pdf2doc.extract_tables`). It accepts a PDF path, bytes, or binary stream and
  a `.docx` path or binary stream. It opens the PDF, unlocks it with the password, and resolves `start`/`end` or `pages`
  into a list of page indexes. Problems the user can act on raise
  `ConversionError`; invalid arguments raise `TypeError` or `ValueError`.
- **`compat.py`** provides `Converter` and `parse` with pdf2docx's argument
  names and order, as thin wrappers around `api.py`. Keep them in step
  with pdf2docx; `tests/integration/test_compat.py` compares the signatures.
- **`engines/`** maps engine names to implementations of the `Engine`
  protocol in `engines/base.py`. An engine receives one `ConversionJob`
  holding the open document, the page indexes, the output, the original
  source and password, the `LayoutConfig`, the worker-process count, an
  `on_progress` callback, and whether a failed page stops the conversion
  (`strict`), and where to write debug output. The CLI's `--engine` choices come
  from this registry.
- **`layout/`** is the default engine: pdf2doc's own layout reconstruction.
  Most contributions land here.

Everything exported from `pdf2doc/__init__.py` is public API: `convert`,
`extract_tables`, `Converter`, `parse`, `ConversionResult`, `ConversionError`,
`LayoutConfig`.
Changing how these behave is a breaking change for library users.

## The layout engine

The layout engine is a pipeline of three steps. Each step is a set of plain
functions. Data passes between steps only as the dataclasses in
`layout/model.py`.

```
PDF page ──extract──► PageContent ──analyze──► PageLayout ──render──► .docx
            (spans, rules,          (paragraphs, tables,
             pictures, tables)       rules, pictures, columns;
                                     spacing, page breaks)
```

`layout/pipeline.py` is the only module that knows all three steps. It runs:

1. **extract** each page to a `PageContent`, in this process or, when
   `workers > 1`, across that many worker processes (`layout/parallel.py`);
2. take consecutive pages of the same size together, find the header and footer
   they repeat, and find the margins from where the rest of the content sits;
3. **analyze** each page into a `PageLayout` of blocks and assign vertical
   spacing, and divide the pages into `Section`s that share their headers and
   footers;
4. **paginate**: decide where Word needs a hard page break and rejoin
   paragraphs the PDF split across pages; then, with `join_hyphenated`, mark the
   rows whose last hyphen only splits a word;
5. **render** all sections into one `.docx`, one Word section each.

`build_docx` runs all five steps. `read_tables` runs the first four, so that it
finds the same tables, and then renders only the text of their cells.

### Headers and footers

`analyze/running.py` reads each page inward from its top and bottom edges and
stops at the first thing that other pages do not repeat at the same place. A line
is compared as it is, and once more for each number in it with that number taken
for the page number; the reading that most pages share wins. Whatever is found is
left out of a copy of the `PageContent`, so the steps after it see only the body.

Word sets headers per section: one for all pages, plus one each for the first
page and for even pages. `analyze/sections.py` makes each section as long as that
allows. The renderer leaves a header linked to the section before when it is the
same, and restarts the page numbers only where the PDF does.

### Pages that fail

An exception while one page is extracted, analyzed, or rendered costs only that
page. Extraction puts a `PageFailure` in the page's place, holding the reason as
text, because not every exception can be sent back from a worker process.
Analysis and rendering try every page, then raise `PageErrors` with the ones
that failed, and nothing is saved. `pipeline.py` handles both the same way: it
replaces the page's `PageContent` with one that holds only an image of the page
(`page_as_image`), logs a warning, and lays the document out again. `read_tables` leaves the page
out instead. Starting over is needed because pages share margins, fonts, and paragraphs that run from
one page to the next; it is safe because analysis does not change the
`PageContent` it reads. Keep it that way.

The image is anchored to the page and has no extent, so it does not affect the
margins of the other pages. If the image cannot be written to the `.docx`
either, the conversion stops.

A `ConversionError` raised during extraction means that the problem is not the
page's, such as OCR that is not installed, and it always stops the conversion.
For a fault in one page, raise any other exception.

### Debug output

`layout/debug.py` draws the layout over a copy of the PDF's pages (`--debug`), or
writes it as JSON. It gets the `PageContent`s and `Section`s that the `.docx` was
made from, after the last page that failed was replaced, so it shows what was
really used. When you add a new kind of block, draw it there too.

Two things in the model are there for it: `PageContent.turn`, since OCR may have
turned the page, and `PageLayout.continued`, since a paragraph joined over a page
break holds rows of both pages.

### Module map

| Module | Responsibility |
| --- | --- |
| `layout/model.py` | Every data type passed between steps, plus measurements of how Word lays out text (`DESCENT`, `CELL_PADDING`, ...). |
| `layout/config.py` | `LayoutConfig`: every tuning threshold, documented. |
| `layout/parallel.py` | Extracts pages, optionally in worker processes that each reopen the PDF, for long documents. |
| `layout/debug.py` | The detected layout drawn over the pages, or as JSON. |
| `layout/fonts.py` | PDF font name → Word font family, bold/italic, icon and symbol fonts. |
| `layout/geometry.py` | Small shared geometry helpers. |
| `layout/extract/text.py` | Text spans, split where links, marks, or spacing change; markers for icon-only links; rotated and vertical text as separate lines. |
| `layout/extract/letters.py` | The letters of a line and the extra space set between them; takes out the spaces PyMuPDF inserts in widely spaced words. |
| `layout/extract/marks.py` | Strike-through and highlighting, told apart from rules, cell shading, and boxes by ending where the text does. |
| `layout/extract/drawings.py` | Horizontal rules, underlines, the strokes that outline tables (with the line each draws), and the filled rectangles that shade cells. |
| `layout/extract/tables.py` | Tables drawn with lines: grid, merged cells, the text in each cell, the line along each side, shading, and tables inside cells. |
| `layout/extract/rotation.py` | Turns pages with a `/Rotate` setting to how they are displayed, so no other module has to handle page rotation. Also copies pages for the debug PDF. |
| `layout/extract/diagnostics.py` | Keeps MuPDF from printing its own errors. |
| `layout/extract/images.py` | Raster images, embedded as stored when Word shows those bytes as the PDF does, and the image of a whole page that stands in for one that failed. |
| `layout/extract/redraw.py` | Draws one image by itself, for those Word would show differently: turned, flipped, transparent, in other color spaces, or very large. |
| `layout/extract/graphics.py` | Charts, diagrams, logos, and shapes drawn as vector paths: groups the drawings that are not rules, table lines, or boxes behind text into regions, and renders each as an image. |
| `layout/extract/scan.py` | Decides whether a page is a scan, from the images that cover it (one, or touching strips) and the text drawn on it; finds the stamps in its margins. |
| `layout/extract/ocr.py` | Optional Tesseract OCR turns a scanned page upright and reads it as positioned text spans at shared sizes, with spacing that matches the scan's widths. It can also reuse an embedded OCR text layer, grouping it by line and retaining the raster when that text is sparse. |
| `layout/extract/scan_pictures.py` | Finds isolated picture regions in a flattened searchable scan using raster edges outside the embedded word boxes, and reports when one has no clean crop so the scan is kept. |
| `layout/extract/hocr.py` | Parses Tesseract's hOCR output into lines, words, and picture regions. |
| `layout/extract/metadata.py` | Title, author, and dates from the PDF's metadata. |
| `layout/analyze/rows.py` | Spans → visual lines (rows) → horizontally separated segments; bullets; subscripts. |
| `layout/analyze/paragraphs.py` | Rows → paragraphs; alignment, indents, tab stops, line pitch. |
| `layout/analyze/borderless.py` | Tables without borders: lines whose text falls into the same three or more columns, told apart from lists and tab-aligned lines. |
| `layout/analyze/columns.py` | Side-by-side columns: finds the gutters between them and gives each column its own lines, pictures, and rules. |
| `layout/analyze/floats.py` | Pictures with text beside them → floating, anchored to the first line beside them. |
| `layout/analyze/rules.py` | Rules → paragraph bottom borders or standalone rule blocks. |
| `layout/analyze/tables.py` | Paragraphs and tables inside each table cell. |
| `layout/analyze/spacing.py` | Space-before for each block, so it lands at its PDF position. |
| `layout/analyze/pagination.py` | Page extents, bottom margin, hard breaks, joining split paragraphs. |
| `layout/analyze/hyphens.py` | Which hyphens at line ends only split a word, by the document's own words and a word list. The renderer leaves them out. |
| `layout/analyze/running.py` | Headers and footers: what pages repeat near their edges, and which number is the page number. |
| `layout/analyze/sections.py` | Pages → sections that share their headers and footers. |
| `layout/render/document.py` | Document defaults, fonts, page geometry, properties, reproducible save. |
| `layout/render/headers.py` | Word headers and footers, linked to the section before when they are the same. |
| `layout/render/text.py` | Paragraphs, runs, and hyperlinks. |
| `layout/render/table.py` | Tables with or without borders, each cell's lines and shading, tables inside cells, and columns as a one-row table without borders. |
| `layout/render/cell_text.py` | The text of a table's cells as rows of strings, for `extract_tables`. |
| `layout/render/spacer.py` | Empty paragraphs that hold the space above a table, keep Word from joining two tables, and end a cell that ends with a table. |
| `layout/render/graphics.py` | Pictures (inline, or floating at their PDF position), the image of a failed page, and standalone rules. |
| `layout/render/rotated.py` | Rotated and vertical text, in a one-cell table with a text direction. |
| `layout/render/oxml.py` | WordprocessingML that python-docx has no API for. |

### Dependency rules

- `extract` and `analyze` never import from `render`, and `extract` never
  imports from `analyze`.
- Every step may use `model`, `config`, `fonts`, and `geometry`.
- Only `pipeline.py` imports all three steps.
- `debug.py` is not a step. It draws with PyMuPDF, and only `pipeline.py` uses it.
- `extract` is the only step that reads the PDF (PyMuPDF), and `render` is the
  only step that writes Word (python-docx). That is what lets `analyze` be
  unit-tested with plain dataclasses.

`tests/unit/test_architecture.py` checks these rules, so a change that breaks
them fails CI.

### Coordinates and units

All coordinates are PDF points (1/72 inch) with the origin at the top-left of
the page. Thresholds in `LayoutConfig` are either points or multiples of the
font size, and each field's docstring says which.

### Tuning thresholds

Do not add numbers to the code that decide *whether* something is a
paragraph, a bullet, a tab stop, and so on. Add a field to `LayoutConfig`
with a docstring instead, and pass `config` to the function that needs it.
Numbers that describe Word itself, not a judgement about the PDF, belong as
named constants in `model.py`.

## Where to make a change

**A new engine** (a different way to convert the whole PDF)
1. Create `pdf2doc/engines/<name>_engine.py` with a class that has `name`,
   `description`, and `convert(job)`, taking a `ConversionJob` and returning
   `PageCounts`: the pages converted, how many were read by OCR, and which
   failed. If the engine needs a new option, add a field to `ConversionJob` and
   a matching argument to `api.convert`.
2. Register an instance in `pdf2doc/engines/__init__.py`.
3. If it needs extra packages, add an optional extra to `pyproject.toml`,
   import them inside `convert`, and raise `ConversionError` with an install
   hint when they are missing (see `pdf2docx_engine.py`).

**Something new to extract** (for example OCR, #8, or text colour from fills)
- Add the field to the relevant dataclass in `model.py`, fill it in the
  matching `extract/` module, and use it in `analyze/` or `render/`. OCR is an
  example: `extract/ocr.py` reads a scanned page's image back into the same
  `Span`s the text layer produces, so `analyze` and `render` need no changes.

**A new layout rule** (for example detecting headings)
- Add the logic to the `analyze/` module that owns the concept, add any
  thresholds to `LayoutConfig`, and add unit tests that build model objects
  with `tests/factories.py`.

**A change in how something is written to Word**
- Change the matching `render/` module. If python-docx has no API for it, add
  a helper to `render/oxml.py`, and keep elements in schema order.

## Reproducibility

- Converting the same PDF twice gives byte-identical output.
  `render/document.py` saves every zip entry with a fixed timestamp, and
  document properties come from the PDF rather than the clock. Converting with
  several workers gives the same bytes as a single process: workers only
  extract pages, which is deterministic, and the pages are rejoined in order
  before analysis and rendering.
- With `join_hyphenated`, the output also depends on the word list. The default is
  the system's, so machines may differ; set `LayoutConfig.word_list` to avoid that.
- `uv.lock` pins every dependency. CI, the Docker image, and `uv sync` all
  install from it, and CI fails if it is out of date.
- PyMuPDF 2.x needs Python 3.11 or newer, so on Python 3.10 the lock installs
  PyMuPDF 1.28. CI tests both.

## Tests

| Location | What it covers |
| --- | --- |
| `tests/unit/` | One step at a time, using model objects built by `tests/factories.py`. Fast; no PDF involved. |
| `tests/integration/` | The API, CLI, engines, and full PDF → `.docx` conversions using PDFs built in code (`tests/pdfs.py`). |
| `tests/integration/test_examples.py` | Runs `examples/demo.py` on the sample PDFs for users, with and without Tesseract. |
| `tests/integration/test_snapshots.py` | Converts each document in `tests/samples.py` and compares a readable description of the result with `tests/snapshots/`. |
| `tests/unit/test_benchmark.py`, `tests/integration/test_benchmark.py` | The documents and scores of the benchmark, and its command, if LibreOffice is installed. |

`tests/unit/test_docs.py` checks that the guides link to places that exist and use
options that exist. The README is for new users, so keep it short, and put details in
the guides: `COMMAND_LINE.md`, `PYTHON.md`, `SCANS.md`, and `LIMITATIONS.md`.

`scripts/benchmark.py` compares the output with pdf2docx's, using the code in
`benchmarks/`. It is not a test: nothing fails if a score drops, so run it before and
after a change to the layout. [BENCHMARK.md](BENCHMARK.md) explains the scores. Its
documents are not those of `tests/samples.py`, so that the converter is not judged only
on what it was tuned for.

When a change alters the output on purpose, run `pytest --update-snapshots`
and commit the updated snapshots, so the change is visible in review. To
cover a new kind of layout, add a builder to `tests/samples.py`.
