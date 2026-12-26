# Benchmark: pdf2doc and pdf2docx

The same PDFs, converted by pdf2doc and by
[pdf2docx](https://github.com/ArtifexSoftware/pdf2docx), and scored by the same rules.
Every week, CI runs it again and updates the results below.

## Results

A higher score is better, except in the columns marked ↓.

<!-- results: start -->

Measured on 26 December 2026 with pdf2doc 0.2.0, pdf2docx 0.5.13, PyMuPDF 2.2, LibreOffice 26.2.7.3, Tesseract 5.5.0, Python 3.12.16 on Linux x86_64 with 4 processors.

### All 33 documents

| Metric                       | pdf2doc | pdf2docx |   Better |
| ---------------------------- | ------: | -------: | -------: |
| Visual match (%)             |    94.7 |     73.2 |  pdf2doc |
| Character errors (%) ↓       |     1.7 |     11.7 |  pdf2doc |
| Reading order (%)            |    99.8 |     88.9 |  pdf2doc |
| Page count (%)               |   100.0 |     93.9 |  pdf2doc |
| Paragraphs (%)               |    90.4 |     81.5 |  pdf2doc |
| Tables (%)                   |    84.8 |     72.7 |  pdf2doc |
| Table cells (%)              |    83.6 |     71.4 |  pdf2doc |
| Images (%)                   |    97.0 |     87.9 |  pdf2doc |
| Converted without errors (%) |   100.0 |    100.0 |     same |
| Time per page (s) ↓          |    0.46 |     0.19 | pdf2docx |
| Memory per page (MB) ↓       |      26 |       15 | pdf2docx |
| Peak memory (MB) ↓           |     106 |      132 |  pdf2doc |

### The 30 documents that are not scans

| Metric                       | pdf2doc | pdf2docx |   Better |
| ---------------------------- | ------: | -------: | -------: |
| Visual match (%)             |    94.9 |     71.5 |  pdf2doc |
| Character errors (%) ↓       |     0.9 |      2.8 |  pdf2doc |
| Reading order (%)            |    99.8 |     97.8 |  pdf2doc |
| Page count (%)               |   100.0 |     93.3 |  pdf2doc |
| Paragraphs (%)               |    89.4 |     89.7 | pdf2docx |
| Tables (%)                   |    86.7 |     76.7 |  pdf2doc |
| Table cells (%)              |    86.7 |     75.2 |  pdf2doc |
| Images (%)                   |   100.0 |     96.7 |  pdf2doc |
| Converted without errors (%) |   100.0 |    100.0 |     same |
| Time per page (s) ↓          |    0.06 |     0.12 |  pdf2doc |
| Memory per page (MB) ↓       |      11 |       13 |  pdf2doc |
| Peak memory (MB) ↓           |      92 |      130 |  pdf2doc |

### By document type

Each cell is pdf2doc / pdf2docx.

| Document type       | Visual match (%) | Character errors (%) ↓ | Reading order (%) | Page count (%) |
| ------------------- | ---------------: | ---------------------: | ----------------: | -------------: |
| Paragraphs          |      96.4 / 95.2 |              0.0 / 0.0 |     100.0 / 100.0 |  100.0 / 100.0 |
| Lists               |      85.4 / 60.6 |              0.4 / 0.5 |     100.0 / 100.0 |  100.0 / 100.0 |
| Bordered tables     |      98.1 / 77.5 |              0.0 / 0.0 |     100.0 / 100.0 |  100.0 / 100.0 |
| Borderless tables   |      96.3 / 70.6 |              5.0 / 2.8 |       98.4 / 99.2 |  100.0 / 100.0 |
| Columns             |      78.7 / 46.3 |             0.4 / 24.3 |       99.9 / 79.1 |   100.0 / 66.7 |
| Images              |      99.6 / 47.4 |              0.0 / 0.0 |     100.0 / 100.0 |   100.0 / 66.7 |
| Charts              |      98.7 / 68.1 |              3.5 / 0.0 |     100.0 / 100.0 |  100.0 / 100.0 |
| Rotated text        |      97.5 / 56.8 |              0.0 / 0.6 |     100.0 / 100.0 |  100.0 / 100.0 |
| Headers and footers |      98.8 / 96.9 |              0.0 / 0.0 |     100.0 / 100.0 |  100.0 / 100.0 |
| Scans               |      93.0 / 90.2 |            9.8 / 100.0 |       100.0 / 0.0 |  100.0 / 100.0 |
| Damaged files       |      99.6 / 96.1 |              0.0 / 0.0 |     100.0 / 100.0 |  100.0 / 100.0 |

| Document type       | Paragraphs (%) |    Tables (%) | Table cells (%) |    Images (%) |
| ------------------- | -------------: | ------------: | --------------: | ------------: |
| Paragraphs          |    90.5 / 83.2 | 100.0 / 100.0 |   100.0 / 100.0 | 100.0 / 100.0 |
| Lists               |    84.8 / 91.9 |  100.0 / 33.3 |    100.0 / 33.3 | 100.0 / 100.0 |
| Bordered tables     |  100.0 / 100.0 | 100.0 / 100.0 |   100.0 / 100.0 | 100.0 / 100.0 |
| Borderless tables   |   77.8 / 100.0 |  66.7 / 100.0 |     66.7 / 85.0 | 100.0 / 100.0 |
| Columns             |    96.5 / 62.3 |    0.0 / 66.7 |      0.0 / 66.7 | 100.0 / 100.0 |
| Images              |   77.8 / 100.0 | 100.0 / 100.0 |   100.0 / 100.0 | 100.0 / 100.0 |
| Charts              |  100.0 / 100.0 |  100.0 / 33.3 |    100.0 / 33.3 |  100.0 / 66.7 |
| Rotated text        |    75.6 / 73.0 |  100.0 / 33.3 |    100.0 / 33.3 | 100.0 / 100.0 |
| Headers and footers |    91.1 / 86.5 | 100.0 / 100.0 |   100.0 / 100.0 | 100.0 / 100.0 |
| Scans               |    100.0 / 0.0 |   66.7 / 33.3 |     52.6 / 33.3 |    66.7 / 0.0 |
| Damaged files       |  100.0 / 100.0 | 100.0 / 100.0 |   100.0 / 100.0 | 100.0 / 100.0 |

| Document type       | Converted without errors (%) | Time per page (s) ↓ | Memory per page (MB) ↓ | Peak memory (MB) ↓ |
| ------------------- | ---------------------------: | ------------------: | ---------------------: | -----------------: |
| Paragraphs          |                100.0 / 100.0 |         0.07 / 0.08 |                12 / 12 |           93 / 130 |
| Lists               |                100.0 / 100.0 |         0.07 / 0.11 |                14 / 14 |           92 / 129 |
| Bordered tables     |                100.0 / 100.0 |         0.08 / 0.17 |                13 / 14 |           91 / 129 |
| Borderless tables   |                100.0 / 100.0 |         0.06 / 0.15 |                13 / 14 |           91 / 129 |
| Columns             |                100.0 / 100.0 |         0.09 / 0.27 |                15 / 15 |           93 / 130 |
| Images              |                100.0 / 100.0 |         0.07 / 0.09 |                14 / 15 |           92 / 130 |
| Charts              |                100.0 / 100.0 |         0.06 / 0.12 |                13 / 21 |           91 / 135 |
| Rotated text        |                100.0 / 100.0 |         0.06 / 0.10 |                11 / 12 |           92 / 129 |
| Headers and footers |                100.0 / 100.0 |         0.08 / 0.09 |                  6 / 6 |           96 / 133 |
| Scans               |                100.0 / 100.0 |         4.45 / 0.93 |               171 / 33 |          250 / 148 |
| Damaged files       |                100.0 / 100.0 |         0.03 / 0.03 |                  4 / 4 |           91 / 130 |

Of these 132 comparisons, pdf2doc is better in 58, pdf2docx in 13, and 61 are the same.

<!-- results: end -->

## Run it yourself

It needs [LibreOffice](https://www.libreoffice.org/) and Tesseract:

```bash
sudo apt install libreoffice-writer tesseract-ocr
uv run --extra benchmark python scripts/benchmark.py
```

`--types Lists Charts` runs only some document types, and `--repeat 1` is quicker but
measures time and memory less exactly. The PDFs, the `.docx` files of both libraries, and
the scores of each document (`results.json`) are kept in `build/benchmark/`, so you can
open a pair and see why it scored as it did.

## The documents

There are three documents of each type. They are drawn in code, in
[`benchmarks/corpus.py`](../benchmarks/corpus.py), which writes down what each one holds
as it draws it. So the right answer is known, and does not depend on how a library reads
the PDF. Scans are pictures of such pages: gray, slightly crooked, and grainy. The damaged
files have lost their end, hold a broken picture, or have invalid drawing commands.

## The scores

Each library runs with its default options. Scores are averages over the documents.

| Score | What it measures |
| --- | --- |
| Visual match | LibreOffice renders the `.docx`, and each page is compared with the PDF's by structural similarity (SSIM), only where either page has something on it. Text that is one point off scores above 90%, five points off much less, and a blank page about 10%. A missing or extra page scores 0. |
| Character errors | Letters to add, remove, or change to get the PDF's text, per letter of it (the character error rate). Chart labels and running titles may be anywhere in the text, but have to be there. |
| Reading order | Of the word pairs that are once in both texts, the largest share in the same order. |
| Page count | The smaller number of pages divided by the larger. |
| Paragraphs | Paragraphs, headings, and list items that are one Word paragraph with the same text (up to 10% of letters may differ). |
| Tables | Tables of the PDF that are Word tables with at least half of their structure right. |
| Table cells | Pairs of neighbouring cells with the right text. |
| Images | Pictures and charts that are pictures in Word, with sides within 25% of the right size. |
| Converted without errors | Files that became a `.docx` that opens, with no page reported as failed. |
| Time per page | Time to convert, without starting Python and loading the library. |
| Memory per page | Memory added while converting, divided by the pages. |
| Peak memory | The most memory used, including Python, the library, and Tesseract. |

Paragraphs, tables, cells, and images are F1 scores: both what is missing and what is
there but should not be lower them. A document without tables scores 100% if the `.docx`
has none, and 0% if it has one.

If a file cannot be converted, it gets the worst score for everything but time and memory.

## What to keep in mind

- **The documents are made for this benchmark**, by the authors of pdf2doc. They are
  short and clean, and all come from one PDF writer. PDFs from Word, LaTeX, or a web
  browser may give other results.
- **Tables used for layout count as wrong.** pdf2doc keeps columns side by side in a table
  without borders, so it loses points for tables there.
- **A scan is scored as the page that was scanned.** pdf2docx has no OCR and keeps the scan
  as a picture. That looks right, but has no text, and counts as a picture too many.
  pdf2doc reads the text, which takes more time and memory.
- **LibreOffice is not Word**, which may lay out the same file a little differently.
- **Time and memory** depend on the computer. Compare the libraries, not the numbers
  of two different runs.
