"""Images look the same in the .docx as on the PDF page."""

from __future__ import annotations

import subprocess
import sys
from dataclasses import replace
from io import BytesIO

import pymupdf
import pytest
from docx import Document

from pdf2doc.api import convert
from pdf2doc.layout.config import DEFAULT_CONFIG
from pdf2doc.layout.extract import extract_page
from tests.pdfs import build_pdf, place_image

WIDTH, HEIGHT = 60, 40
RED, GREEN, BLUE, YELLOW = (255, 0, 0), (0, 200, 0), (0, 0, 255), (255, 255, 0)
BACKDROP = ".8 .8 1 rg 60 60 280 180 re f"
"""A light blue area behind the image, to see through it."""
UPRIGHT = (120, 0, 0, 80, 100, 100)


def _pixels(top_left, top_right, bottom_left, bottom_right) -> bytes:
    """An image of WIDTH x HEIGHT pixels with a different color in each quarter."""
    half, rows = WIDTH // 2, HEIGHT // 2
    top = (bytes(top_left) * half + bytes(top_right) * half) * rows
    return top + (bytes(bottom_left) * half + bytes(bottom_right) * half) * rows


def _entries(space: str, rest: str = "", bits: int = 8) -> str:
    size = f"/Width {WIDTH} /Height {HEIGHT} /BitsPerComponent {bits}"
    return f"{size} {space and f'/ColorSpace {space}'} {rest}"


def _jpeg(pixels: bytes, space: pymupdf.Colorspace = pymupdf.csRGB) -> bytes:
    return pymupdf.Pixmap(space, WIDTH, HEIGHT, pixels, False).tobytes("jpeg")


RGB = _entries("/DeviceRGB")
COLORS = _pixels(RED, GREEN, BLUE, YELLOW)
CMYK = _pixels((0, 255, 255, 0), (255, 0, 255, 50), (255, 255, 0, 0), (0, 0, 255, 0))
FADE = bytes(255 * x // (WIDTH - 1) for x in range(WIDTH)) * HEIGHT
STENCIL = ("/Width 2 /Height 2 /BitsPerComponent 1 /ImageMask true", b"\x40\x80")
"""Lets color through at the top left and bottom right."""
SPOT = (
    "[/Separation /Spot /DeviceRGB <</FunctionType 2 /Domain [0 1] /C0 [1 1 1] /C1 [1 .4 0] /N 1>>]"
)
INDEXED = "[/Indexed /DeviceRGB 3 <FF0000 00C800 0000FF FFFF00>]"
LINEAR = "[/CalRGB <</WhitePoint [.95 1 1.09] /Gamma [1 1 1]>>]"
LAB = "[/Lab <</WhitePoint [.95 1 1.09] /Range [-100 100 -100 100]>>]"
JPEG = "/Filter /DCTDecode"


def _image_page(*image, rotation: int = 0, before: str = BACKDROP, **options) -> pymupdf.Page:
    document = pymupdf.open()
    page = document.new_page(width=400, height=300)
    place_image(page, *image, before=before, **options)
    page.set_rotation(rotation)
    return pymupdf.open("pdf", document.tobytes())[0]


def _assert_looks_the_same(page: pymupdf.Page, content) -> None:
    """Compare page with one that has only the backdrop and the extracted pictures."""
    rebuilt = pymupdf.open().new_page(width=content.width, height=content.height)
    backdrop = pymupdf.Rect(60, 60, 340, 240) * page.rotation_matrix
    rebuilt.draw_rect(backdrop, color=None, fill=(0.8, 0.8, 1))
    for picture in content.pictures:
        box = (picture.x0, picture.y0, picture.x1, picture.y1)
        rebuilt.insert_image(box, stream=picture.data, keep_proportion=False)
    expected, actual = page.get_pixmap(dpi=144), rebuilt.get_pixmap(dpi=144)
    assert (actual.width, actual.height) == (expected.width, expected.height)
    pairs = zip(expected.samples, actual.samples, strict=True)
    different = sum(abs(a - b) > 24 for a, b in pairs)
    # Slanted and stencilled edges may be smoothed a little differently.
    assert different <= 0.004 * len(expected.samples)


@pytest.mark.parametrize(
    "matrix",
    [
        pytest.param((0, 120, -80, 0, 220, 100), id="turned 90"),
        pytest.param((-120, 0, 0, -80, 220, 180), id="turned 180"),
        pytest.param((0, -120, 80, 0, 100, 220), id="turned 270"),
        pytest.param((-120, 0, 0, 80, 220, 100), id="mirrored"),
        pytest.param((120, 0, 0, -80, 100, 180), id="upside down"),
        pytest.param((0, 120, 80, 0, 100, 100), id="turned and mirrored"),
        pytest.param((104, 60, -40, 69, 140, 90), id="turned 30"),
        pytest.param((120, 0, 40, 80, 100, 100), id="slanted"),
    ],
)
def test_orientation_is_kept(matrix):
    page = _image_page(RGB, COLORS, matrix)
    content = extract_page(page, DEFAULT_CONFIG)
    assert len(content.pictures) == 1
    _assert_looks_the_same(page, content)


@pytest.mark.parametrize("matrix", [UPRIGHT, (0, 120, -80, 0, 220, 100)], ids=["upright", "turned"])
@pytest.mark.parametrize(
    ("entries", "data", "mask"),
    [
        pytest.param(
            _entries("/DeviceRGB", "/SMask MASK"),
            COLORS,
            (_entries("/DeviceGray"), FADE),
            id="soft mask",
        ),
        pytest.param(
            _entries("/DeviceCMYK", "/SMask MASK"),
            CMYK,
            (_entries("/DeviceGray"), FADE),
            id="soft mask on CMYK",
        ),
        pytest.param(
            "/Width 1 /Height 1 /BitsPerComponent 8 /ColorSpace /DeviceRGB /SMask MASK",
            bytes(RED),
            (_entries("/DeviceGray"), FADE),
            id="mask finer than the image",
        ),
        pytest.param(_entries("/DeviceRGB", "/Mask MASK"), COLORS, STENCIL, id="stencil mask"),
        pytest.param(
            _entries("/DeviceRGB", "/Mask [250 255 0 5 0 5]"), COLORS, None, id="see-through color"
        ),
    ],
)
def test_transparency_is_kept(entries, data, mask, matrix):
    page = _image_page(entries, data, matrix, mask=mask)
    content = extract_page(page, DEFAULT_CONFIG)
    assert pymupdf.Pixmap(content.pictures[0].data).alpha
    _assert_looks_the_same(page, content)


@pytest.mark.parametrize(
    ("entries", "data"),
    [
        pytest.param(_entries("/DeviceCMYK"), CMYK, id="CMYK"),
        pytest.param(_entries("/DeviceCMYK", JPEG), _jpeg(CMYK, pymupdf.csCMYK), id="CMYK JPEG"),
        pytest.param(_entries(SPOT), FADE, id="spot color"),
        pytest.param(_entries(SPOT, JPEG), _jpeg(FADE, pymupdf.csGRAY), id="spot color JPEG"),
        pytest.param(_entries(INDEXED), _pixels((0,), (1,), (2,), (3,)), id="palette"),
        pytest.param(_entries(LAB), COLORS, id="Lab"),
        pytest.param(
            _entries(LINEAR, JPEG),
            _jpeg(_pixels((128, 128, 128), (60, 0, 0), (0, 60, 0), (0, 0, 60))),
            id="calibrated JPEG",
        ),
        pytest.param(
            _entries("/DeviceGray", f"/Decode [1 0] {JPEG}"),
            _jpeg(FADE, pymupdf.csGRAY),
            id="inverted JPEG",
        ),
    ],
)
def test_colors_become_rgb(entries, data):
    page = _image_page(entries, data, UPRIGHT)
    content = extract_page(page, DEFAULT_CONFIG)
    assert pymupdf.Pixmap(content.pictures[0].data).colorspace.n in (1, 3)
    _assert_looks_the_same(page, content)


def test_stencil_keeps_the_color_it_is_painted_in():
    page = _image_page(*STENCIL, UPRIGHT, before=f"{BACKDROP} .8 0 .4 rg")
    _assert_looks_the_same(page, extract_page(page, DEFAULT_CONFIG))


def test_image_past_the_page_edge_is_cut_off():
    page = _image_page(RGB, COLORS, (120, 0, 0, 80, -0.5, 100))
    _assert_looks_the_same(page, extract_page(page, DEFAULT_CONFIG))


@pytest.mark.parametrize("rotation", [0, 90, 180, 270])
def test_rotated_page_is_as_displayed(rotation):
    page = _image_page(RGB, COLORS, UPRIGHT, rotation=rotation)
    content = extract_page(page, DEFAULT_CONFIG)
    assert (content.width, content.height) == (page.rect.width, page.rect.height)
    _assert_looks_the_same(page, content)
    assert page.rotation == rotation, "the caller's document must not change"


def test_plain_jpeg_is_embedded_as_it_is():
    data = _jpeg(COLORS)
    page = _image_page(_entries("/DeviceRGB", JPEG), data, UPRIGHT)
    (picture,) = extract_page(page, DEFAULT_CONFIG).pictures
    assert picture.data == data


def test_large_image_is_scaled_down():
    config = replace(DEFAULT_CONFIG, image_max_pixels=600)
    page = _image_page(RGB, COLORS, UPRIGHT)
    content = extract_page(page, config)
    image = pymupdf.Pixmap(content.pictures[0].data)
    assert (image.width, image.height) == (30, 20)
    _assert_looks_the_same(page, content)


def test_image_mupdf_cannot_decode_prints_no_errors(tmp_path):
    data = _jpeg(COLORS)
    header = data[: data.index(b"\xff\xda")]  # Everything before the pixels.
    page = _image_page(_entries("/DeviceRGB", JPEG), header, (0, 120, -80, 0, 220, 100))
    page.parent.save(tmp_path / "input.pdf")
    # PyMuPDF prints to the output it found when it was imported, which pytest
    # cannot capture, so this needs a process of its own.
    script = "import pdf2doc; pdf2doc.convert('input.pdf')"
    run = subprocess.run(
        [sys.executable, "-c", script], cwd=tmp_path, capture_output=True, text=True, check=True
    )
    assert "MuPDF error" not in run.stdout + run.stderr


def test_docx_holds_the_image_as_displayed(tmp_path):
    page = _image_page(RGB, COLORS, UPRIGHT, rotation=90)
    out = BytesIO()
    convert(page.parent.tobytes(), out)
    document = Document(out)
    (shape,) = document.inline_shapes
    assert shape.width.pt == pytest.approx(80, abs=1)
    assert shape.height.pt == pytest.approx(120, abs=1)


def test_pictures_beside_each_other_share_a_line(tmp_path):
    def draw(page, _):
        page.insert_text((72, 80), "Before and after")
        for x in (72, 320):
            picture = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 20, 10))
            picture.clear_with(x % 256)
            page.insert_image((x, 100, x + 200, 200), pixmap=picture)
        page.insert_text((72, 240), "Text below both")

    convert(build_pdf(tmp_path, draw), tmp_path / "out.docx")

    document = Document(tmp_path / "out.docx")
    (line,) = [p for p in document.paragraphs if p._p.xpath(".//w:drawing")]
    assert len(line._p.xpath(".//w:drawing")) == 2
    (tab,) = line.paragraph_format.tab_stops
    assert abs(tab.position.pt - 248) <= 1
    for inline in document.inline_shapes:
        assert inline._inline.get("distL") == inline._inline.get("distR") == "0"
