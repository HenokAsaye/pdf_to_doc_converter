"""Tuning thresholds for the layout engine.

Values described as "x font size" are multiplied by the size of the text they
apply to, so they scale with the document. All other distances are in PDF
points (1/72 inch).
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class LayoutConfig:
    # Extraction
    min_rule_length: float = 10.0
    """Shortest horizontal stroke treated as a rule."""
    max_rule_thickness: float = 2.0
    """Thickest horizontal stroke treated as a rule rather than a filled shape."""
    max_edge_thickness: float = 2.5
    """Thickest filled rectangle treated as a table border line."""
    edge_merge: float = 2.5
    """Table grid lines closer than this are the same line."""
    min_cell_side: float = 3.0
    """Table cells narrower or shorter than this are border slivers, not cells."""
    min_border_cover: float = 0.5
    """Share of a cell's side that drawn lines must cover for the side to get
    a border. Word draws a side whole or not at all."""
    min_shading_cover: float = 0.5
    """Share of a cell that a filled rectangle must cover to shade it."""
    min_image_side: float = 4.0
    """Images smaller than this on either side are ignored."""
    image_dpi: int = 150
    """Resolution for rendering vector graphics, stencil images, and the image that
    stands in for a page that could not be converted. Images set at an angle get
    at least this resolution."""
    image_max_pixels: int = 36_000_000
    """Largest image kept at its own resolution, enough for a page scanned at 600
    dpi; larger ones are scaled down to it."""
    image_max_shift: float = 1.0
    """An image whose edges are all within this many points of an upright one is
    upright."""
    image_color_tolerance: int = 8
    """Color values, out of 255, that an image may be off by when Word shows it
    without its color profile."""
    page_image_max_pixels: int = 25_000_000
    """Largest image that stands in for a page; very large pages get a lower
    resolution so they fit."""
    picture_min_level: float = 0.5
    """Pictures share a line when they are level for at least this share of the lower
    one's height."""
    min_graphic_side: float = 12.0
    """Vector graphics smaller than this on either side, such as bullets and
    icons, are ignored."""
    graphic_gap: float = 12.0
    """Shapes at most this far apart belong to the same vector graphic."""
    graphic_max_page_cover: float = 0.8
    """A drawing that covers at least this share of the page is its background,
    not a graphic."""
    graphic_max_text_cover: float = 0.3
    """Drawings with text over more than this share of their area decorate the
    text, which is kept instead of an image of both."""
    graphic_max_texts: int = 100
    """Drawings with more pieces of text than this among them are a form or a page of
    boxes, not a graphic: its text is kept, and its shapes are left out. The figures
    of research papers have up to 40, and a page of a tax form over 200."""
    graphic_label_gap: float = 5.0
    """Text at most this far from a vector graphic can be a label of it,
    such as those along a chart's axes."""
    graphic_max_label: float = 0.5
    """Longest label, as a share of the graphic's width and height. Longer text
    beside a graphic is a caption or a paragraph."""
    graphic_max_filled_cells: float = 0.7
    """Lines that shapes reach across are a chart's grid rather than a table
    only when at most this share of the cells hold text."""

    # Text styles
    min_strike_height: float = 0.12
    """Lowest a line can cross text to strike it through (x font size above the
    baseline). Lower lines are underlines."""
    max_strike_height: float = 0.5
    """Highest a line can cross text to strike it through (x font size above the
    baseline)."""
    min_highlight_height: float = 0.7
    """Lowest filled box that highlights text (x font size)."""
    max_highlight_height: float = 2.0
    """Tallest filled box that highlights text (x font size); taller ones are
    boxes around it."""
    mark_slack: float = 0.5
    """How far a line or fill can reach past the text it strikes through or
    highlights (x font size). Rules and shaded boxes reach further."""
    min_char_spacing: float = 0.02
    """Smallest gap between letters kept as character spacing (x font size)."""
    max_char_spacing: float = 0.6
    """Largest gap between letters kept as character spacing (x font size)."""
    char_spacing_tolerance: float = 0.02
    """Allowed variation (x font size) of the gaps between evenly spaced
    letters."""
    min_spaced_letters: int = 3
    """Fewest equal gaps in a row that make character spacing. Fewer are
    kerning, which moves single pairs of letters."""
    min_subscript_drop: float = 0.05
    """Smallest distance (x the line's font size) of a subscript's baseline below
    the line's."""
    max_subscript_size: float = 0.85
    """Largest subscript, as a fraction of the line's font size."""
    subscript_gap: float = 0.3
    """Furthest a subscript is from the text it belongs to (x the line's font
    size)."""

    # Lines and segments
    row_baseline_tolerance: float = 0.4
    """Spans whose baselines differ by less than this (x font size) share a line."""
    segment_gap: float = 1.5
    """A horizontal gap wider than this (x font size) splits a line into tab-separated
    segments."""
    word_gap: float = 0.15
    """A gap wider than this (x font size) between two spans is a space."""

    # Paragraphs
    max_line_pitch: float = 1.7
    """Lines further apart than this (x font size) start a new paragraph."""
    min_line_pitch: float = 1.0
    """Smallest height (x font size) a line at the top of a page is cut down to, so
    that the text of all pages can start where it should. Word cuts off the tops of
    letters in lower lines."""
    pitch_tolerance: float = 0.25
    """Allowed variation (x font size) of line spacing within a paragraph."""
    size_tolerance: float = 0.6
    """Lines whose font sizes differ by more than this belong to different paragraphs."""
    max_first_line_indent: float = 4.0
    """Largest first-line indent (x font size) of a wrapped paragraph."""
    indent_tolerance: float = 2.5
    """Allowed variation of the left edge of a paragraph's wrapped lines."""

    # Words split across lines
    join_hyphenated: bool = False
    """Whether to take out the hyphen of a word split at the end of a line, and
    keep those that belong to the word. Set by the `join_hyphenated` argument of
    convert() and the --join-hyphenated flag."""
    word_list: str | None = None
    """Path of a UTF-8 text file with one word per line, which join_hyphenated
    uses to tell the two apart. None uses /usr/share/dict/words if it exists."""

    # Alignment
    edge_tolerance: float = 3.0
    """Text ending this close to the right margin ends at the margin."""
    shared_edge_tolerance: float = 1.0
    """Right edges this close together are the same tab stop."""
    justify_tolerance: float = 1.5
    """Allowed variation of the right edge of a justified paragraph's lines."""
    center_tolerance: float = 2.0
    """Text whose centre is this close to the margin centre is centred."""
    ragged_gap: float = 2.0
    """A wrapped line ending further than this (x font size) from the margin marks
    ragged-right text."""
    min_center_offset: float = 0.1
    """A single centred line must start at least this fraction of the text width in."""
    min_right_offset: float = 0.4
    """A single right-aligned line must start at least this fraction of the text width
    in."""

    # Rules
    min_rule_width: float = 0.5
    """Rules narrower than this fraction of the text width are ignored."""
    rule_attach_distance: float = 2.0
    """A rule this close (x font size) below a paragraph becomes its bottom border."""

    # Pictures
    float_min_rows: int = 1
    """Fewest lines of text beside a picture for it to float at its PDF position,
    with the text wrapping around it, instead of taking its own lines."""

    # Columns
    column_min_gutter: float = 4.0
    """Narrowest strip, free of text from top to bottom, that separates two
    columns. Scanned pages are often slightly skewed, which narrows the strip
    that stays clear all the way down."""
    column_min_lines: int = 3
    """Fewest lines each column needs; fewer side by side are tab-separated
    text on shared lines instead."""
    column_min_width: float = 12.0
    """Narrowest column (x font size). Narrower runs of text beside each other,
    such as dates beside job titles, are tab-separated text on shared lines."""
    column_max_split: float = 0.5
    """Largest share of a column's lines that may be split into pieces, such as
    the rows of a table inside it. A column split on more of its lines is a
    column only beside one of running text; otherwise it is part of a wide
    table."""
    column_edge_gap: float = 0.75
    """A line at the top or bottom of a column, with no other column beside it,
    that is further than this (x font size) from the rest of its column but
    no further from the text just above or below the columns, belongs to that
    text."""

    # Tables without borders
    table_min_rows: int = 3
    """Fewest lines with text in two or more columns that make a table."""
    table_min_columns: int = 3
    """Fewest columns a table without borders needs. Two columns of aligned text,
    such as titles with dates or labels with values, stay tab-aligned lines."""
    table_min_column_rows: int = 2
    """Fewest lines each column of a table without borders has words or numbers
    in."""
    table_min_column_width: float = 0.5
    """Narrowest column (x font size) of a table without borders. Narrower ones
    are marks, such as the edges of a scanned box read as "|"."""
    table_min_shared: float = 0.5
    """A table's columns have text in another column too on more than this
    share of their lines. A column whose lines mostly stand alone is running
    text beside the table, such as the next column of a page."""
    table_column_gap: float = 1.0
    """Narrowest gap (x font size), kept clear on every line, that separates two
    columns of a table without borders."""
    table_max_row_gap: float = 2.5
    """Lines further apart than this (x font size) belong to different tables."""
    table_cell_slack: float = 1.0
    """Points added to the right of each column of a table without borders, so
    rounding in Word cannot wrap its widest line."""

    # Headers and footers
    running_zone: float = 0.15
    """Headers and footers lie entirely within this fraction of the page's height
    from its top or bottom edge."""
    running_min_pages: int = 3
    """Pages that must repeat a line for it to be a header or footer. In a
    document of two pages, both must."""
    running_max_step: int = 4
    """Pages that repeat a header are at most this many pages apart. Two-sided
    documents repeat one on every other page and may skip a chapter's first."""
    running_tolerance: float = 3.0
    """Points a header or footer may move from page to page."""
    running_gap: float = 1.0
    """Smallest space between a header or footer and the body, as a multiple of the
    body's font size. Less than that is line spacing, as below the column titles
    of a table that goes on over several pages."""
    max_page_number_size: float = 1.2
    """Largest font size of a line with a page number, as a multiple of the body's.
    Larger text that counts up with the pages is a heading, such as "Chapter 3"."""
    alternating_min_pages: int = 4
    """Pages in a row whose headers must alternate before odd and even pages get
    headers of their own."""

    # Pagination
    max_bottom_margin: float = 72.0
    """Largest bottom margin taken from the PDF on pages without a footer."""
    max_footer_gap: float = 36.0
    """Largest space between the body and the footer taken from the PDF."""
    bottom_margin_slack: float = 1.5
    """Points taken off the measured bottom margin so that rounding in Word's
    line layout cannot push a page's last line onto the next page. Smaller
    than any line, so no extra line can fit."""
    right_margin_slack: float = 0.25
    """Points taken off the measured right margin so that rounding in Word cannot
    wrap the longest line, which ends exactly there."""

    # OCR
    ocr_language: str = "eng"
    """Tesseract language(s) to recognize, as codes joined by "+", e.g. "eng" or
    "eng+deu". Set by the `lang` argument of convert() and the --lang flag."""
    ocr_dpi: int = 300
    """Resolution at which pages are rendered for OCR; 300 suits most scans, and
    higher resolutions read no better."""
    ocr_max_pixels: int = 25_000_000
    """Largest page image rendered for OCR; very large pages are read at a lower
    resolution so they fit."""
    ocr_min_confidence: float = 40.0
    """Tesseract confidence (0-100) a word needs to count as reliable. A line
    with no reliable word is noise and dropped; a less certain word beside
    reliable ones is real text read imperfectly and kept."""
    ocr_min_reliable_share: float = 0.75
    """A page is read as text only if at least this share of its recognized words
    reach ocr_min_confidence; otherwise it is a picture (a map, a photo) and its
    image is kept as it is."""
    ocr_size_tolerance: float = 0.25
    """A font size measured from word widths is used only if it is within this
    fraction of the size the line's height suggests."""
    ocr_calibration_letters: int = 15
    """Letters a line needs for its width to calibrate the page's font sizes
    against its line heights."""
    ocr_size_group: float = 0.15
    """Lines whose font sizes differ by less than this fraction get one shared size."""
    ocr_max_spacing: float = 0.15
    """Largest character spacing, as a fraction of the font size, used to make
    recognized text as wide as in the scan; more than that suggests a misread."""
    ocr_width_slack: float = 0.25
    """How much narrower than in the scan, as a fraction of the font size, a run
    of recognized text is set, so rounding cannot make a line that fills the
    text width wrap. Less than any word, so no extra word fits."""
    ocr_mono_residual: float = 0.35
    """A page is typewritten, and gets a monospaced font, when its word widths fit
    pitch x letters to within this many characters (standard deviation). Scanned
    typewriter text measures 0.1-0.25, proportional fonts 0.45 or more."""
    ocr_mono_min_words: int = 5
    """Fewest words of two or more letters needed to judge a page typewritten."""
    ocr_text_char_threshold: int = 8
    """A page with more visible characters than this outside its margins is not a
    scan. A page with no more characters than this at all has no usable text."""
    ocr_image_coverage: float = 0.5
    """A page is a scan only when one image, or several touching ones, cover at least
    this fraction of it; such images are replaced by the recognized text."""
    ocr_unsure_min_words: int = 20
    """A page with an image over it that also has some text of its own may be a scan
    with a stamp or a picture with a caption. OCR must read at least this many words
    for its text to replace the image."""
    scan_tile_gap: float = 1.0
    """Images at most this many points apart are strips or tiles of one scan."""
    scan_tile_fill: float = 0.9
    """Touching images are one scan only when they fill at least this share of the
    box around them."""
    scan_stamp_margin: float = 0.1
    """Text entirely within this fraction of the page's width or height from an edge
    is a stamp, such as a page number, and does not stop a page being a scan."""
    scan_watermark_slope: float = 0.1
    """Text is a diagonal watermark when both parts of its direction exceed this
    (about 6 degrees off level or upright)."""
    ocr_embedded_direction_tolerance: float = 0.001
    """Largest vertical component of embedded OCR text we treat as horizontal."""
    ocr_embedded_baseline_tolerance: float = 0.3
    """Maximum baseline difference for fragments on a line, relative to text height."""
    ocr_embedded_word_gap: float = 2.0
    """Maximum horizontal gap between fragments on a line, in text heights."""
    ocr_embedded_min_text_coverage: float = 0.005
    """Minimum word-box coverage of the scan before we replace it with embedded text."""
    ocr_embedded_picture_analysis_dpi: int = 48
    """Raster resolution for detecting pictures in searchable scans."""
    ocr_embedded_picture_max_side: int = 640
    """Cap either raster analysis dimension, even on very large pages."""
    ocr_embedded_picture_tile: float = 10.0
    """Tile size in points for connecting nearby edges into picture regions."""
    ocr_embedded_picture_text_padding: float = 2.0
    """Extra margin in points around hidden word boxes when checking for edges."""
    ocr_embedded_picture_contrast: int = 32
    """Minimum grayscale change, out of 255, counted as an edge."""
    ocr_embedded_picture_edge_share: float = 0.06
    """Fraction of edge pixels that marks a tile as part of a possible picture."""
    ocr_embedded_picture_min_tiles: int = 4
    """Minimum extent in tiles for a possible picture in both directions."""
    ocr_embedded_picture_component_share: float = 0.13
    """Minimum share of connected edge tiles inside the proposed crop."""
    ocr_embedded_ruled_mixed_share: float = 0.3
    """Boxes and tables have edges in both directions in less than this share of their
    edge tiles, since straight lines meet only at corners; pictures have more."""
    ocr_embedded_ruled_ink_share: float = 0.3
    """Boxes and tables also cover less than this share of their area with ink,
    unlike bar charts and flat-colored figures."""
    ocr_orientation_confidence: float = 14.0
    """Tesseract's confidence in a page's orientation needed before a page whose
    text runs sideways or upside down is turned upright; below it the page is
    read as it is."""


DEFAULT_CONFIG = LayoutConfig()
