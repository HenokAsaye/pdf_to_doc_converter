"""Optical character recognition for scanned and image-only pages.

Tesseract reads a rendered page and reports lines of words with their baseline
and font height. Every word of a line becomes a Span on the line's baseline at
one shared size, positioned in PDF points, so the rest of the pipeline rebuilds
rows, paragraphs, and alignment from them and the scan's layout is kept.
Regions Tesseract finds to be pictures are kept as cropped images, and a page
that reads as a picture rather than text (a map, a photo) keeps its image. A
page whose text runs sideways or upside down is turned upright first.

pytesseract, Pillow, and the Tesseract engine are optional, so they are
imported lazily and a missing piece raises a ConversionError that says how to
install it.
"""

from __future__ import annotations

import io
import math
import re
import statistics
from dataclasses import dataclass
from enum import Enum
from itertools import groupby, pairwise

import pymupdf

from pdf2doc.errors import ConversionError
from pdf2doc.layout.config import LayoutConfig
from pdf2doc.layout.extract.hocr import Box, OcrLine, OcrWord, parse_hocr
from pdf2doc.layout.extract.scan import Scan, box_around, is_hidden, scan_images
from pdf2doc.layout.extract.scan_pictures import scan_pictures
from pdf2doc.layout.fonts import FLAG_MONO, clean_text, resolve_font
from pdf2doc.layout.model import DESCENT, Picture, Span

INSTALL_HINT = (
    "OCR needs the Tesseract engine and its Python bindings. Install the Python "
    "extra with `pip install 'pdf2doc-layout[ocr]'`, then install Tesseract: "
    "`apt install tesseract-ocr` (Debian/Ubuntu), `brew install tesseract` (macOS), "
    "or `choco install tesseract` (Windows)."
)

LANGUAGE = re.compile(r"[A-Za-z0-9_-]+(/[A-Za-z0-9_-]+)?")
"""One Tesseract language code, such as "eng", "chi_sim", or "script/Latin"."""
LISTED_LANGUAGE = re.compile(r"[a-z_]+")
"""The language codes pytesseract.get_languages() reports; it skips others."""

_NOT_STARTED = "Could not initialize tesseract"
"""What Tesseract prints when it cannot load the data for the languages asked for."""

SIZE_PER_HEIGHT = 1.08
"""Font size of proportional text as a multiple of Tesseract's line height
(x_size), measured on rendered Helvetica and Times."""
MONO_SIZE_PER_HEIGHT = 1.24
"""The same for monospaced (typewriter) text, measured on rendered Courier."""

_SANS = (resolve_font("Helvetica", 0), pymupdf.Font("helv"))
_MONO = (resolve_font("Courier", FLAG_MONO), pymupdf.Font("cour"))

Word = tuple[str, Box]


@dataclass
class RecognizedPage:
    """What was read from a scanned page, laid out on the page turned upright."""

    width: float
    height: float
    spans: list[Span]
    pictures: list[Picture]
    from_ocr: bool = False
    """Whether Tesseract read the text, rather than it being in the PDF."""
    has_stamps: bool = False
    """Whether spans include the scan's stamps, which are otherwise left out."""
    turn: int = 0
    """Degrees the page was turned clockwise to make its text upright."""


class OcrMode(str, Enum):
    """When to read text from the page image instead of the PDF's text layer."""

    OFF = "off"
    """Never run OCR."""
    AUTO = "auto"
    """Run OCR only on scanned pages without a usable text layer."""
    FORCE = "force"
    """Run OCR on every converted page."""


def check_language(language: str) -> str:
    """Return language, Tesseract language codes joined by "+" such as "eng" or
    "eng+fra", with each language code lowercased; raise ValueError for other
    text. Script codes such as "script/Latin" keep their case, since Tesseract
    finds a code's data by its exact file name."""
    codes = language.split("+")
    if not all(LANGUAGE.fullmatch(code) for code in codes):
        raise ValueError(
            f"{language!r} is not Tesseract language codes joined by '+', "
            "such as 'eng' or 'eng+fra'."
        )
    return "+".join(code if "/" in code else code.lower() for code in codes)


def ensure_available(language: str = "eng") -> None:
    """Raise ConversionError with install steps unless OCR can run in language
    (Tesseract codes joined by "+")."""
    if not _is_installed():
        raise ConversionError(INSTALL_HINT)
    import pytesseract

    try:
        installed = set(pytesseract.get_languages())
    except Exception:
        return  # Recognition itself reports a language it cannot load.
    missing = [
        code
        for code in language.split("+")
        if LISTED_LANGUAGE.fullmatch(code) and code not in installed
    ]
    if missing:
        raise ConversionError(_missing_languages(missing, installed))


def _is_installed() -> bool:
    try:
        import pytesseract

        pytesseract.get_tesseract_version()
    except Exception:
        return False
    return True


def _missing_languages(missing: list[str], installed: set[str]) -> str:
    packages = " ".join(f"tesseract-ocr-{code.replace('_', '-')}" for code in missing)
    return (
        f"Tesseract has no language data for {', '.join(missing)} "
        f"(installed: {', '.join(sorted(installed)) or 'none'}). Install the language "
        f"packs, then convert again: `apt install {packages}` (Debian/Ubuntu), "
        "`brew install tesseract-lang` (macOS), or choose the languages in the "
        "Tesseract installer (Windows). Or download each <code>.traineddata file "
        "from https://github.com/tesseract-ocr/tessdata into Tesseract's tessdata "
        "folder."
    )


def read_scan(
    page: pymupdf.Page,
    scan: Scan,
    pictures: list[Picture],
    text_chars: int,
    mode: OcrMode,
    config: LayoutConfig,
) -> RecognizedPage | None:
    """Read a scanned page from its hidden text layer or, in AUTO when that is not
    usable, with OCR. Return None to keep what the PDF itself holds.

    text_chars counts the page's extractable characters. A page that has some is
    not certain to be a scan, so it is left alone if Tesseract is not installed or
    finds too few words to justify replacing the image.
    """
    embedded = embedded_ocr(page, scan, pictures, config)
    if mode is not OcrMode.AUTO or (embedded is not None and embedded.spans):
        return embedded
    unsure = text_chars > config.ocr_text_char_threshold
    if unsure and not _is_installed():
        return embedded
    ensure_available(config.ocr_language)
    recognized = recognize_page(page, pictures, config, scan)
    if recognized is None or (unsure and len(recognized.spans) < config.ocr_unsure_min_words):
        return embedded
    return recognized


def embedded_ocr(
    page: pymupdf.Page, scan: Scan, pictures: list[Picture], config: LayoutConfig
) -> RecognizedPage | None:
    """Reuse a searchable scan's unpainted text, without running Tesseract."""
    scan_box = pymupdf.Rect(*box_around(scan.images))
    fragments: list[OcrLine] = []
    for trace in page.get_texttrace():
        chars = [(chr(codepoint), origin, bbox) for codepoint, _, origin, bbox in trace["chars"]]
        if not is_hidden(trace) or not any(char.strip() for char, _, _ in chars):
            continue
        if (
            trace["dir"][0] <= 0
            or abs(trace["dir"][1]) > config.ocr_embedded_direction_tolerance
            or not scan_box.contains(pymupdf.Rect(trace["bbox"]))
        ):
            return None

        words = []
        for is_space, group in groupby(chars, key=lambda char: char[0].isspace()):
            if is_space:
                continue
            members = list(group)
            text = "".join(char for char, _, _ in members)
            box = (
                min(bbox[0] for _, _, bbox in members),
                min(bbox[1] for _, _, bbox in members),
                max(bbox[2] for _, _, bbox in members),
                max(bbox[3] for _, _, bbox in members),
            )
            words.append(OcrWord(text, box, 100.0))
        bounds = trace["bbox"]
        baseline = next(origin[1] for char, origin, _ in chars if char.strip())
        fragments.append(OcrLine(bounds, baseline, bounds[3] - bounds[1], words))

    if not fragments:
        return None
    # A few hidden words do not establish that the raster is mostly text.
    # Keep the image rather than dropping possible illustrations or overlaying
    # its baked-in text with the same words again.
    words = [word for fragment in fragments for word in fragment.words]
    letters = sum(len(word.text) for word in words)
    word_area = sum(pymupdf.Rect(word.box).get_area() for word in words)
    if (
        letters <= config.ocr_text_char_threshold
        or word_area < config.ocr_embedded_min_text_coverage * scan_box.get_area()
    ):
        return RecognizedPage(page.rect.width, page.rect.height, [], pictures)

    kept = [picture for picture in pictures if _box(picture) not in scan.images]
    lines = _embedded_lines(fragments, config)
    taken = [*(_box(picture) for picture in kept), *scan.stamps]
    spans = _spans(lines, taken, 1.0, config)
    if not spans:
        return None
    blocked = [pymupdf.Rect(word.box) for line in lines for word in line.words]
    blocked.extend(pymupdf.Rect(box) for box in taken)
    crops = scan_pictures(page, scan_box, blocked, config)
    remaining = pictures if crops is None else kept + crops
    return RecognizedPage(page.rect.width, page.rect.height, spans, remaining)


def _embedded_lines(fragments: list[OcrLine], config: LayoutConfig) -> list[OcrLine]:
    """Join neighboring fragments before choosing a font size for each line.

    Tesseract writes individual words as separate spans. Find rows by baseline,
    then split wide horizontal gaps so unrelated labels aren't fitted together.
    """
    rows: list[list[OcrLine]] = []
    for fragment in sorted(fragments, key=lambda item: item.baseline):
        anchor = rows[-1][0] if rows else None
        if anchor is None or (
            fragment.baseline - anchor.baseline
            > config.ocr_embedded_baseline_tolerance * min(anchor.height, fragment.height)
        ):
            rows.append([])
        rows[-1].append(fragment)

    lines = []
    for row in rows:
        runs: list[list[OcrLine]] = []
        for fragment in sorted(row, key=lambda item: item.box[0]):
            previous = runs[-1][-1] if runs else None
            if previous is None or (
                fragment.box[0] - previous.box[2]
                > config.ocr_embedded_word_gap * min(previous.height, fragment.height)
            ):
                runs.append([])
            runs[-1].append(fragment)
        for run in runs:
            box = (
                min(item.box[0] for item in run),
                min(item.box[1] for item in run),
                max(item.box[2] for item in run),
                max(item.box[3] for item in run),
            )
            words = sorted((word for item in run for word in item.words), key=lambda w: w.box[0])
            lines.append(
                OcrLine(
                    box,
                    statistics.median(item.baseline for item in run),
                    statistics.median(item.height for item in run),
                    words,
                )
            )
    return lines


def recognize_page(
    page: pymupdf.Page, pictures: list[Picture], config: LayoutConfig, scan: Scan | None = None
) -> RecognizedPage | None:
    """Read the page with OCR and return its text and the pictures to keep, or
    None when the page reads as a picture rather than text. The stamps of scan
    are left out where the PDF's own text for them still fits the result."""
    import pytesseract
    from PIL import Image

    pixmap = page.get_pixmap(dpi=_render_dpi(page, config), colorspace=pymupdf.csRGB)
    scale = page.rect.width / pixmap.width
    image = Image.frombytes("RGB", (pixmap.width, pixmap.height), pixmap.samples)
    turn = _upright_turn(image, config)
    if turn:
        image = image.rotate(-turn, expand=True)
    try:
        hocr = pytesseract.image_to_pdf_or_hocr(
            image.convert("L"), lang=config.ocr_language, extension="hocr"
        )
    except pytesseract.TesseractError as exc:
        message = f"Tesseract could not read the page: {exc}"
        # A ConversionError stops the conversion; anything else fails this page
        # only. Without its language data Tesseract can read no page at all.
        error = ConversionError if _NOT_STARTED in str(exc) else RuntimeError
        raise error(message) from exc
    result = parse_hocr(hocr)

    words = [word for line in result.lines for word in line.words]
    reliable = sum(word.confidence >= config.ocr_min_confidence for word in words)
    if not words or reliable < config.ocr_min_reliable_share * len(words):
        return None

    if scan is None:
        scan = Scan(scan_images([_box(p) for p in pictures], page.rect, config))
    kept = [p for p in pictures if _box(p) not in scan.images]
    if turn:
        size = (page.rect.width, page.rect.height)
        kept = [_crop(image, _turned(_box(p), turn, *size), scale, config) for p in kept]
    kept_boxes = [_box(p) for p in kept]
    photos = [
        box
        for box in (_scaled(photo, scale) for photo in result.photos)
        if min(box[2] - box[0], box[3] - box[1]) >= config.min_image_side
        and not any(_overlaps(box, other) for other in kept_boxes)
    ]
    crops = [_crop(image, box, scale, config) for box in photos]
    stamps = [] if turn else [*scan.stamps]
    spans = _spans(result.lines, kept_boxes + photos + stamps, scale, config)
    return RecognizedPage(
        image.width * scale,
        image.height * scale,
        spans,
        kept + crops,
        from_ocr=True,
        has_stamps=bool(turn),
        turn=turn,
    )


def _upright_turn(image, config: LayoutConfig) -> int:
    """Degrees to turn the page image clockwise so its text reads upright, by
    Tesseract's orientation detection; 0 when it is unsure or cannot tell (too
    little text, or no orientation data installed)."""
    import pytesseract

    try:
        found = pytesseract.image_to_osd(image.convert("L"), output_type=pytesseract.Output.DICT)
    except pytesseract.TesseractError:
        return 0
    if found["orientation_conf"] < config.ocr_orientation_confidence:
        return 0
    return int(found["rotate"]) % 360


def _turned(box: Box, turn: int, width: float, height: float) -> Box:
    """box on a width x height page, after the page is turned clockwise by turn
    degrees (0, 90, 180, or 270)."""
    corners = [_turned_point(x, y, turn, width, height) for x, y in (box[:2], box[2:])]
    xs, ys = zip(*corners, strict=True)
    return min(xs), min(ys), max(xs), max(ys)


def _turned_point(
    x: float, y: float, turn: int, width: float, height: float
) -> tuple[float, float]:
    if turn == 90:
        return height - y, x
    if turn == 180:
        return width - x, height - y
    if turn == 270:
        return y, width - x
    return x, y


def _render_dpi(page: pymupdf.Page, config: LayoutConfig) -> int:
    """config.ocr_dpi, lowered for very large pages so the rendered image stays
    within config.ocr_max_pixels."""
    dpi = float(config.ocr_dpi)
    square_inches = page.rect.get_area() / 72.0**2
    if square_inches > 0:
        dpi = min(dpi, math.sqrt(config.ocr_max_pixels / square_inches))
    return max(1, int(dpi))


def _spans(
    lines: list[OcrLine], blocked: list[Box], scale: float, config: LayoutConfig
) -> list[Span]:
    """One Span per word, each line on its own baseline, with sizes shared
    across lines of the same size and a typewriter font for typewritten pages."""
    mono = _is_monospaced(lines, config)
    font, metrics = _MONO if mono else _SANS
    per_height = MONO_SIZE_PER_HEIGHT if mono else SIZE_PER_HEIGHT

    rows: list[tuple[OcrLine, list[Word]]] = []
    for line in lines:
        if all(word.confidence < config.ocr_min_confidence for word in line.words):
            continue
        words = [
            (text, word.box)
            for word in line.words
            if (text := clean_text(word.text).strip()) and not _blocked(word.box, blocked, scale)
        ]
        if words:
            rows.append((line, words))

    fits = [_width_fit(words, scale, metrics) for _, words in rows]
    letters = [sum(len(text) for text, _ in words) for _, words in rows]
    heights = [line.height * scale * per_height for line, _ in rows]
    factor = _height_factor(fits, heights, letters, config)
    measured = [
        _line_size(fit, height * factor, config) for fit, height in zip(fits, heights, strict=True)
    ]
    sizes = [_half_point_below(size) for size in _shared_sizes(measured, letters, config)]

    spans = []
    for (line, words), size in zip(rows, sizes, strict=True):
        baseline = line.baseline * scale
        spacings = _spacings(words, size, scale, metrics, config)
        for index, ((text, box), spacing) in enumerate(zip(words, spacings, strict=True)):
            spans.append(
                Span(
                    text=text if index == len(words) - 1 else f"{text} ",
                    x0=box[0] * scale,
                    y0=baseline - (1 - DESCENT) * size,
                    x1=box[2] * scale,
                    y1=baseline + DESCENT * size,
                    baseline=baseline,
                    size=size,
                    font=font,
                    color="000000",
                    spacing=spacing,
                )
            )
    return spans


def _spacings(
    words: list[Word], size: float, scale: float, metrics: pymupdf.Font, config: LayoutConfig
) -> list[float]:
    """Character spacing for each word, so that every run of words set in the
    chosen font is as wide as in the scan, less config.ocr_width_slack, and
    Word breaks its lines where the scan does. Runs end at gaps wide enough to
    become tabs. Rounded down to the twentieth of a point Word stores."""
    spacings: list[float] = []
    limit = config.ocr_max_spacing * size
    for run in _runs(words, size, scale, config):
        text = " ".join(word for word, _ in run)
        target = (run[-1][1][2] - run[0][1][0]) * scale - config.ocr_width_slack * size
        gaps = len(text) - 1
        spacing = (target - size * _ink_width(text, metrics)) / gaps if gaps else 0.0
        spacing = math.floor(max(-limit, min(limit, spacing)) * 20) / 20
        spacings += [spacing] * len(run)
    return spacings


def _runs(words: list[Word], size: float, scale: float, config: LayoutConfig) -> list[list[Word]]:
    runs = [[words[0]]]
    for previous, word in pairwise(words):
        if (word[1][0] - previous[1][2]) * scale > config.segment_gap * size:
            runs.append([])
        runs[-1].append(word)
    return runs


def _width_fit(words: list[Word], scale: float, metrics: pymupdf.Font) -> float | None:
    """The largest font size at which the line, set in the chosen font, is no
    wider than in the scan, so Word wraps it in the same place: the smaller of
    the sizes that match the words' widths and the whole line's width. Both
    compare ink with ink, since the scan shows no space around the glyphs."""
    texts = [text for text, _ in words]
    ink = sum(box[2] - box[0] for _, box in words) * scale
    extent = (max(box[2] for _, box in words) - min(box[0] for _, box in words)) * scale
    fits = [
        width / em
        for width, em in (
            (ink, sum(_ink_width(text, metrics) for text in texts)),
            (extent, _ink_width(" ".join(texts), metrics)),
        )
        if em > 0
    ]
    return min(fits) if fits else None


def _height_factor(
    fits: list[float | None], heights: list[float], letters: list[int], config: LayoutConfig
) -> float:
    """How this scan's font sizes compare with the sizes its line heights
    suggest. Tesseract's line heights vary with the scan's resolution and
    typeface, so lines long enough for their width to be a sure measure set
    the factor for the page."""
    ratios = [
        fit / height
        for fit, height, count in zip(fits, heights, letters, strict=True)
        if fit and height > 0 and count >= config.ocr_calibration_letters
    ]
    return statistics.median(ratios) if ratios else 1.0


def _line_size(fit: float | None, expected: float, config: LayoutConfig) -> float:
    """The line's width fit, unless it strays from the size its height
    suggests (as from a misread word), when that size is used instead."""
    if fit and abs(fit - expected) <= config.ocr_size_tolerance * expected:
        return fit
    return expected


def _ink_width(text: str, metrics: pymupdf.Font) -> float:
    """Width of the text's ink at font size 1: its advance without the empty
    space before the first glyph and after the last."""
    first, last = ord(text[0]), ord(text[-1])
    lead = metrics.glyph_bbox(first).x0
    trail = metrics.glyph_advance(last) - metrics.glyph_bbox(last).x1
    return metrics.text_length(text, fontsize=1) - lead - trail


def _shared_sizes(sizes: list[float], weights: list[int], config: LayoutConfig) -> list[float]:
    """Give lines of nearly the same size one size, the weighted median of the
    group, so body text does not change size from line to line."""
    shared = list(sizes)
    group: list[int] = []
    for index in sorted(range(len(sizes)), key=sizes.__getitem__):
        if group and sizes[index] > sizes[group[0]] * (1 + config.ocr_size_group):
            _assign(shared, group, sizes, weights)
            group = []
        group.append(index)
    if group:
        _assign(shared, group, sizes, weights)
    return shared


def _assign(shared: list[float], group: list[int], sizes: list[float], weights: list[int]) -> None:
    half = sum(weights[i] for i in group) / 2
    running = 0
    median = sizes[group[-1]]
    for index in group:
        running += weights[index]
        if running >= half:
            median = sizes[index]
            break
    for index in group:
        shared[index] = median


def _is_monospaced(lines: list[OcrLine], config: LayoutConfig) -> bool:
    """True when word widths follow pitch x letters, as in typewriter and other
    monospaced text. A straight-line fit absorbs the ink missing at each end
    of a word, so only the spread around it matters."""
    points = [
        (len(word.text), (word.box[2] - word.box[0]) / line.height)
        for line in lines
        if line.height > 0
        for word in line.words
        if word.confidence >= config.ocr_min_confidence and len(word.text) >= 2
    ]
    letters = [count for count, _ in points]
    if len(points) < config.ocr_mono_min_words or len(set(letters)) < 2:
        return False
    widths = [width for _, width in points]
    pitch, offset = statistics.linear_regression(letters, widths)
    if pitch <= 0:
        return False
    spread = statistics.pstdev(w - (pitch * n + offset) for n, w in points)
    return spread / pitch < config.ocr_mono_residual


def _crop(image, box: Box, scale: float, config: LayoutConfig) -> Picture:
    """Cut a picture region out of the rendered page, at config.image_dpi."""
    x0, y0, x1, y1 = box
    region = image.crop(tuple(round(value / scale) for value in box))
    width = max(1, round((x1 - x0) * config.image_dpi / 72))
    if width < region.width:
        height = max(1, round((y1 - y0) * config.image_dpi / 72))
        region = region.resize((width, height))
    buffer = io.BytesIO()
    region.save(buffer, format="PNG")
    return Picture(x0, y0, x1, y1, buffer.getvalue())


def _half_point_below(size: float) -> float:
    """Word sets text in half points; rounding down keeps every line at most
    as wide as in the scan."""
    return max(1.0, math.floor(size * 2) / 2)


def _box(picture: Picture) -> Box:
    return picture.x0, picture.y0, picture.x1, picture.y1


def _scaled(box: Box, scale: float) -> Box:
    return box[0] * scale, box[1] * scale, box[2] * scale, box[3] * scale


def _blocked(box: Box, blocked: list[Box], scale: float) -> bool:
    x = (box[0] + box[2]) / 2 * scale
    y = (box[1] + box[3]) / 2 * scale
    return any(x0 <= x <= x1 and y0 <= y <= y1 for x0, y0, x1, y1 in blocked)


def _overlaps(a: Box, b: Box) -> bool:
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]
