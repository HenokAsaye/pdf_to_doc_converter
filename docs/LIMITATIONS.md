# Limitations

The layout engine is new. It does not yet handle:

- **Multi-column pages**: columns are read one after another and kept side by
  side, as cells of a table without borders, not as Word section columns, so text
  does not flow from one column into the next while you edit. Columns end where a
  table with borders or rotated text starts, even one inside a column, and
  pictures inside a column stay in line, not floated.
- **Tables without borders**: text lined up in three or more columns becomes a
  Word table without borders, one row per line, so a cell that wraps onto a second
  line takes two rows. Two columns of aligned text, such as titles with dates,
  stay tab-aligned lines.
- **Table lines**: each side of a cell gets one solid line, the widest drawn along
  it, so dashed and double lines become solid; a side drawn along less than half
  its length gets none, since Word draws a side whole or not at all. A table is
  found only if it holds some text.
- **Tables with lines in a scan**: OCR misses most of the text between the lines,
  so it is left out of the `.docx`, or parts of the table are kept as pictures.
  Tables without lines are read.
- **Text boxes and pictures under text**: a picture with text beside it floats at
  its PDF position, and the text wraps around it. A picture with text across it,
  and text boxes, are placed inline, in reading order.
- **Vector graphics**: charts, diagrams, logos, and shapes become images, with the
  text in them and the labels along their sides, so that text cannot be edited.
  Text on a plain background or in a box stays text without the box; this includes
  diagrams made only of boxes and straight lines, without arrowheads. Bullets and
  icons, shapes behind running text, and shapes inside table cells are left out.
- **Images**: an image that Word would show differently (turned, flipped,
  see-through, or not in plain RGB or gray) is redrawn, and one over 36 megapixels
  is scaled down. An image the PDF shows only part of, through a clipping path, is
  kept whole.
- **Highlighting**: Word's highlighter has 15 colors, so text on any other color
  is shaded instead, which looks the same but is removed under Shading rather than
  Text Highlight Color.
- **Character spacing**: a single word with very wide gaps between its letters ("T
  I T L E") keeps the gaps as spaces unless the PDF sets them with its character
  spacing operator, since they could be real spaces.
- **Headers and footers**: a line, rule, or picture becomes part of the Word
  header or footer when it is at the same place, near the top or bottom edge, on
  three or more pages close together (both, in a two-page PDF). Page numbers
  become a field that Word fills in, if they count up by one per page; Roman
  numerals, and numbers that skip because `convert()` was given `pages` that are
  not in a row, stay body text, and the total in "Page 3 of 12" stays as it is.
  Headers drawn as a table, and scanned ones that OCR reads differently from page
  to page, stay in the body too.
- **Rotated or vertical text**: text turned 90 or 270 degrees (side labels,
  vertical headings) is kept and set to read in its direction. A vertical header
  inside a bordered table stays in its cell. A label beside everything else on the page
  becomes a text box at its place, one for each line, and one among the text becomes a
  one-cell table in reading order. Upside-down text is kept but set upright.
- **Forms**: a page full of small boxes, such as a tax form, keeps its text, but its
  layout comes out rough, and it can take up several pages.
- **Dense papers**: pages full of formulas, footnotes, and wide tables can run over, so
  a long paper may get some extra pages.
- **Google Docs**: it places text within a line differently from LibreOffice, so text may
  sit a point or two too high or too low there.
- **Fonts**: they are not embedded in the `.docx`.

For documents that rely on these, the pdf2docx engine is still available as an
optional extra:

```bash
pip install "pdf2doc-layout[pdf2docx]"
pdf2doc input.pdf --engine pdf2docx
```
