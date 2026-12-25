# Scanned PDFs (OCR)

Pages that are only images (scans, photos) have no text to extract. pdf2doc reads
them with OCR (optical character recognition) and rebuilds the recognized words as
editable, positioned text.

## Install

OCR needs pdf2doc's `ocr` extra, which the README's
[install command](../README.md#install) includes, and the Tesseract engine, which is
a separate program:

```bash
sudo apt install tesseract-ocr    # Debian/Ubuntu
brew install tesseract            # macOS
choco install tesseract           # Windows
```

Tesseract reads English out of the box. For other languages, install their language
packs, named by Tesseract's language codes (`amh` for Amharic, `fra` for French,
`chi_sim` for Simplified Chinese, and so on):

```bash
sudo apt install tesseract-ocr-amh tesseract-ocr-fra   # Debian/Ubuntu
brew install tesseract-lang                            # macOS: every language
```

On Windows, choose the languages in the Tesseract installer. Anywhere, you can also
download a language's `.traineddata` file from
[tesseract-ocr/tessdata](https://github.com/tesseract-ocr/tessdata) into Tesseract's
`tessdata` folder. `tesseract --list-langs` shows what is installed.

## Use

```bash
pdf2doc scan.pdf             # auto: OCR only the scanned pages
pdf2doc scan.pdf --ocr force # OCR every page
pdf2doc scan.pdf --ocr off   # never OCR
pdf2doc scan.pdf --lang amh  # read Amharic
pdf2doc scan.pdf --lang eng+fra  # a page mixing English and French
```

`--lang` (`lang` in `convert()`) names the languages OCR reads, as Tesseract
language codes joined by `+`, in any case (`AMH` reads as `amh`; script codes such
as `script/Latin` are kept as written). It defaults to English (`eng`). Each
language needs its [language pack](#install); if one is missing, the
conversion stops with a message naming it and how to install it. Only list the
languages the document uses: each extra one slows recognition and can make it less
accurate.

You don't need to know whether a PDF is scanned. `auto` (the default) checks each
page: it keeps the PDF's own text where there is some, and reads only the scanned
pages. Each run reports what it did:

```text
Converted 12 page(s) to 'report.docx': 9 native, 3 via OCR.
```

## Which pages are read

A page counts as scanned when images cover at least half of it, as one image or as
touching strips, and it has no real text. A page number, Bates number, or download
notice in the margins doesn't change that: it is kept as it is, and OCR reads the
rest. A diagonal watermark over a scan is ignored. A picture with a caption in the
margin keeps its image unless OCR reads at least 20 words in it.

Normal text PDFs never need Tesseract. If it is not installed, a scanned page
stops the conversion with install steps, but a page that also has text of its own,
such as a stamped scan, is converted without OCR. Recognition accuracy depends on
the scan quality and the language; see `--ocr` and `--lang`, or the `ocr` and
`lang` options of `convert()`.

Both `auto` and `off` can reuse the hidden text in a searchable scan without
Tesseract. Words from that layer are grouped by line, and page-sized scan images
are removed so the same text is not drawn twice. If the layer covers very little
of the page, the original image is kept instead; with only a few hidden
characters, `auto` runs OCR as on any other scan. Isolated, high-contrast
illustrations are cropped from the scan. When one touches text or the page edge,
the whole scan is kept beside the text so the picture is not lost; use `--ocr
force` to rerun recognition and detect picture regions instead.

## What is kept

The recognized text keeps the scan's layout:

- Each line sits on its scanned baseline, and is spaced to the scan's width so
  Word wraps it where the scan does.
- Typewritten pages get a monospaced font.
- Pictures in the scan, and pages that are pictures rather than text (a map, a
  photo), keep their image.
- A page scanned sideways or upside down is turned upright.

## How accurate it is

It depends on the scan. This is how many of the 169 words OCR read correctly when the
[sample page](../examples/scan.pdf) was scanned at different resolutions:

| Resolution | Words read correctly |
| --- | --- |
| 150, 200, or 300 dpi | 169 (100%) |
| 100 dpi | 166 (98%) |
| 75 dpi | 114 (67%) |

That is a clean page of printed English, read with Tesseract 5.5. Expect less from
photos, faded or stained paper, small print, and other languages. Handwriting is
mostly not readable. Always check names, numbers, and dates.

Even when every word is right:

- The text has one plain font, without bold, italics, or color.
- Bullets may turn into characters such as "©" or "e", and lines under headings are
  left out.
- **The text of a table drawn with lines is mostly lost**, even in a sharp scan. This
  is why the table in the sample scan has none. Compare such pages with the scan.
