# pdf2doc

[![CI](https://github.com/HenokAsaye/pdf_to_doc_converter/actions/workflows/ci.yml/badge.svg)](https://github.com/HenokAsaye/pdf_to_doc_converter/actions/workflows/ci.yml)
[![PyPI](https://img.shields.io/pypi/v/pdf2doc-layout)](https://pypi.org/project/pdf2doc-layout/)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue)](https://github.com/HenokAsaye/pdf_to_doc_converter/blob/main/LICENSE)

pdf2doc turns a PDF into a Word document (`.docx`) that looks like the PDF and that
you can edit. Use it from the command line or from Python. It runs on your own
computer, so your files are not uploaded anywhere.

```bash
pdf2doc report.pdf    # writes report.docx
```

**What works well, and what doesn't:**

| Your PDF | What you get |
| --- | --- |
| Has real text (you can select it in a PDF reader) | Works well. The words are copied exactly, and the layout comes out close to the PDF. |
| Is a scan or photo | Needs [Tesseract](#scanned-pdfs), a free OCR program. Clean printed pages read well, but check the result. |
| Is a scan of a table drawn with lines | Works badly. Most of the table's text is lost. |
| Has many text boxes, or artwork behind its text | Converts, but needs cleaning up in Word. |

> **Status:** early development. The Python API may still change before version 1.0.

**Contents:** [Install](#install) · [First conversion](#your-first-conversion) ·
[Command line](#command-line) · [Python](#python) · [Scanned PDFs](#scanned-pdfs) ·
[What is kept](#what-is-kept) · [Troubleshooting](#troubleshooting) ·
[How it works](#how-it-works) · [Contributing](#contributing)

## Install

You need [Python](https://www.python.org/downloads/) 3.10 or newer. Create a virtual
environment, which keeps pdf2doc apart from your other Python packages, and activate
it:

```bash
# Linux and macOS
python3 -m venv .venv
source .venv/bin/activate
```

```powershell
# Windows (PowerShell)
py -m venv .venv
.venv\Scripts\Activate.ps1
```

Then install the latest version from GitHub:

```bash
pip install "pdf2doc-layout[ocr] @ https://github.com/HenokAsaye/pdf_to_doc_converter/archive/refs/heads/main.zip"
pdf2doc --help
```

Activate the environment again whenever you open a new terminal. To update pdf2doc
later, or to replace the PyPI version, run `pip uninstall pdf2doc-layout` first and then
the install command again. Otherwise pip sees the same version number and changes
nothing.

> **Do not use the PyPI version yet.** `pip install pdf2doc-layout` installs 0.1.0, the
> first release. It has no OCR, table extraction, `--pages`, or folder conversion, and
> much of what this page describes is missing from it. The
> [changelog](https://github.com/HenokAsaye/pdf_to_doc_converter/blob/main/CHANGELOG.md)
> lists what is new since then, under *Unreleased*.

To read scans, also [install Tesseract](#scanned-pdfs). There is a
[Docker image](#docker) to build too.

## Your first conversion

Take any PDF of your own, or download the
[sample report](https://github.com/HenokAsaye/pdf_to_doc_converter/raw/main/examples/report.pdf),
and run this in the folder it is in:

```bash
pdf2doc report.pdf
```

```text
Converted 1 page(s) to 'report.docx': 1 native, 0 via OCR.
```

Open `report.docx` in Word or LibreOffice. "Native" pages had real text, and pages "via
OCR" were read from a picture.

To see a scan converted as well, get the repository and run its demo. It converts two
[samples](https://github.com/HenokAsaye/pdf_to_doc_converter/tree/main/examples), a
page with real text and a scan of it, and shows what OCR got wrong:

```bash
git clone https://github.com/HenokAsaye/pdf_to_doc_converter.git
cd pdf_to_doc_converter
python examples/demo.py    # the scan needs Tesseract
```

## Command line

```bash
pdf2doc report.pdf                           # writes report.docx beside the PDF
pdf2doc report.pdf -o final.docx             # choose the output file
pdf2doc report.pdf --force                   # replace a .docx that already exists
pdf2doc report.pdf --pages 1,3-5 --one-based  # only these pages
pdf2doc secret.pdf --password SECRET         # a PDF with a password
pdf2doc a.pdf b.pdf                          # several PDFs
pdf2doc ./pdfs --out-dir ./word              # every PDF in a folder
pdf2doc table report.pdf --csv ./tables      # only the tables, as CSV files
```

Without `--one-based`, pages are counted from 0, as in Python.

`pdf2doc --help` lists every option. The
[command line guide](https://github.com/HenokAsaye/pdf_to_doc_converter/blob/main/docs/COMMAND_LINE.md)
explains them, including how to convert long PDFs faster and how to see
[why a page converts badly](https://github.com/HenokAsaye/pdf_to_doc_converter/blob/main/docs/COMMAND_LINE.md#why-a-page-converts-badly).

## Python

```python
import pdf2doc

result = pdf2doc.convert("report.pdf", "report.docx")
print(result.pages_converted, "pages,", result.ocr_pages, "read with OCR")

pdf2doc.convert("report.pdf", "part.docx", pages=[0, 2, 4])  # pages count from 0

for table in pdf2doc.extract_tables("report.pdf"):
    for row in table:
        print(row)  # such as ['Lettuce', '4', '38.5', '$42.00']
```

An unreadable PDF, a wrong password, or a page that does not exist raises
`pdf2doc.ConversionError`.

The [Python guide](https://github.com/HenokAsaye/pdf_to_doc_converter/blob/main/docs/PYTHON.md)
covers streams for web services, progress, parallel conversion, and failed pages.

**Coming from pdf2docx?** Change the import to `from pdf2doc import Converter, parse`.
They take the same arguments; the guide lists the
[few differences](https://github.com/HenokAsaye/pdf_to_doc_converter/blob/main/docs/PYTHON.md#migrating-from-pdf2docx).

## Scanned PDFs

A scanned page is a picture, so its text has to be recognized. pdf2doc does this by
itself for the pages that need it, once Tesseract is installed:

```bash
sudo apt install tesseract-ocr    # Debian/Ubuntu
brew install tesseract            # macOS
choco install tesseract           # Windows, with Chocolatey
```

```bash
pdf2doc scan.pdf                  # English
pdf2doc scan.pdf --lang amh       # Amharic; needs Tesseract's language pack
```

On our clean, printed sample page, OCR read every word at 150 dpi or more, 98% at
100 dpi, and 67% at 75 dpi. Expect less from photos, faded paper, and small print, and
always check names and numbers. Bold, colors, and the original font are not kept, and
bullets may come out as "©" or "e".

The [scan guide](https://github.com/HenokAsaye/pdf_to_doc_converter/blob/main/docs/SCANS.md)
covers other languages, searchable scans, and accuracy.

## What is kept

pdf2doc rebuilds each page as normal Word paragraphs, not floating text boxes, so you
can edit the result like any document. It keeps:

- **Text:** fonts, sizes, colors, bold, italics, highlighting, strike-through, and
  links.
- **Paragraphs:** alignment, indents, spacing, bullets, and text lined up with tabs.
- **Tables:** lines, shading, merged cells, and tables inside cells.
- **Pictures:** images at their place. Charts and drawings become images.
- **Pages:** page breaks, side-by-side columns, headers, footers, and page numbers.

It is close to the PDF, not identical. A line may break one word earlier or later, most
of all when the PDF's font is not installed on your computer. The
[limitations](https://github.com/HenokAsaye/pdf_to_doc_converter/blob/main/docs/LIMITATIONS.md)
say exactly what is not handled yet.

The [benchmark](https://github.com/HenokAsaye/pdf_to_doc_converter/blob/main/docs/BENCHMARK.md)
compares pdf2doc with pdf2docx on the same PDFs, and shows where each does better.

## Docker

With Docker you don't need Python. The image has no Tesseract, so it cannot read scans.

```bash
git clone https://github.com/HenokAsaye/pdf_to_doc_converter.git
docker build -t pdf2doc pdf_to_doc_converter
docker run --rm --user "$(id -u):$(id -g)" -v "$PWD":/data pdf2doc /data/report.pdf
```

The last command converts `report.pdf` in the current folder. `--user` makes the
`.docx` belong to you. To convert every PDF in the folder, pass `/data` alone.

## Troubleshooting

| Problem | What to do |
| --- | --- |
| `pdf2doc: command not found` | Activate the virtual environment again (see [Install](#install)). |
| `error: externally-managed-environment` | Your system protects its own Python. Use a virtual environment (see [Install](#install)). |
| `unrecognized arguments: --pages`, or another option from this page | You have the old PyPI version. Run `pip uninstall pdf2doc-layout`, then install from GitHub (see [Install](#install)). |
| `OCR needs the Tesseract engine` | The PDF has scanned pages. Install Tesseract (see [Scanned PDFs](#scanned-pdfs)). |
| `Tesseract has no language data for ...` | Install that language's pack, as the message says. `tesseract --list-langs` shows what you have. |
| Text from a scan is garbled | Name the document's language, such as `--lang fra`. A sharper scan helps too. |
| Text is missing or cannot be selected | Those pages are probably pictures. Try `--ocr force`. |
| Lines break in other places than in the PDF | Install the PDF's font (its name is in Word's font box) and open the file again. |
| `already exists` | Add `--force` to replace the file, or choose another with `-o`. |
| `is password-protected` | Pass the password with `--password`. |
| Docker: `Permission denied` | Add `--user "$(id -u):$(id -g)"`, as shown under [Docker](#docker). |

For anything else, open a
[bug report](https://github.com/HenokAsaye/pdf_to_doc_converter/issues/new/choose) with
the command you ran and, if you may share it, the PDF.

## How it works

Each page goes through three steps:

1. **Extract:** read the text, lines, tables, and pictures from the PDF, or run OCR if
   the page is a scan.
2. **Analyze:** work out the rows, paragraphs, columns, headers, and page breaks.
3. **Render:** write them as a Word document.

| Folder | What is in it |
| --- | --- |
| [`pdf2doc/`](https://github.com/HenokAsaye/pdf_to_doc_converter/tree/main/pdf2doc) | The package: command line, Python API, and conversion |
| [`pdf2doc/layout/`](https://github.com/HenokAsaye/pdf_to_doc_converter/tree/main/pdf2doc/layout) | The three steps, in `extract/`, `analyze/`, and `render/` |
| [`examples/`](https://github.com/HenokAsaye/pdf_to_doc_converter/tree/main/examples) | Sample PDFs and the demo |
| [`docs/`](https://github.com/HenokAsaye/pdf_to_doc_converter/tree/main/docs) | Guides for users and contributors |
| [`tests/`](https://github.com/HenokAsaye/pdf_to_doc_converter/tree/main/tests) | Unit and integration tests |

[docs/ARCHITECTURE.md](https://github.com/HenokAsaye/pdf_to_doc_converter/blob/main/docs/ARCHITECTURE.md)
explains the design in detail.

## Contributing

Bug reports, ideas, and pull requests are welcome. To work on the code, install
[uv](https://docs.astral.sh/uv/) and run:

```bash
git clone https://github.com/HenokAsaye/pdf_to_doc_converter.git
cd pdf_to_doc_converter
uv sync --extra dev --extra pdf2docx
uv run pytest
```

[CONTRIBUTING.md](https://github.com/HenokAsaye/pdf_to_doc_converter/blob/main/CONTRIBUTING.md)
takes you from there to a pull request.

## License

[MIT](https://github.com/HenokAsaye/pdf_to_doc_converter/blob/main/LICENSE): you may use,
change, and share pdf2doc, also in commercial projects, if you keep the license notice.
