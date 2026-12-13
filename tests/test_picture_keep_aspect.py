# SPDX-License-Identifier: Apache-2.0
"""Picture insertion by source pixel ratio and the unchanged 7.x defaults (#989)."""

from __future__ import annotations

import struct
import warnings
from datetime import datetime, timezone
from inspect import signature
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile

import pytest
from lxml import etree
from PIL import Image

from hwpx import HwpxDocument
from hwpx._document.media import _image_dimensions
from hwpx.errors import HwpxError, HwpxValueError
from hwpx.oxml.namespaces import HP

_NOW = datetime(2026, 12, 13, tzinfo=timezone.utc)
_FORMATS = ("png", "jpg", "gif", "bmp", "tiff")


def _image(fmt: str, size: tuple[int, int] = (400, 100)) -> bytes:
    buf = BytesIO()
    Image.new("RGB", size).save(buf, format="JPEG" if fmt == "jpg" else fmt.upper())
    return buf.getvalue()


def _insert(doc, cell, data, fmt, **kwargs):
    if cell:
        para = doc.add_table(1, 1).cell(0, 0).paragraphs[0]
        return para.add_picture(str(doc.media.add_image(data, fmt)), **kwargs)
    return doc.add_picture(data, fmt, **kwargs)


@pytest.mark.parametrize("fmt", _FORMATS)
@pytest.mark.parametrize("cell", [False, True])
def test_picture_default_matches_legacy_size_and_bytes(fmt, cell):
    data = _image(fmt)
    # Explicit sizes reproduce main's defaults, bypassing both inference and warning decisions.
    legacy_height = 14400 if cell else (2000 if fmt == "png" else 8000)
    with HwpxDocument.new(seed=989, now=_NOW) as before, HwpxDocument.new(seed=989, now=_NOW) as doc:
        with warnings.catch_warnings(record=True) as notices:
            warnings.simplefilter("always")
            expected = _insert(before, cell, data, fmt, width=8000, height=legacy_height)
            assert not notices
            actual = _insert(doc, cell, data, fmt, width=8000)
        assert len(notices) == int(cell or fmt != "png")
        for notice in notices:
            assert issubclass(notice.category, UserWarning)
            assert "keep_aspect=True" in str(notice.message)
            assert notice.filename == __file__
        assert type(actual) is type(expected)
        assert (actual.item_id, actual.width, actual.height) == (expected.item_id, 8000, legacy_height)
        assert etree.tostring(actual.element) == etree.tostring(expected.element)
        assert doc.to_bytes() == before.to_bytes()


@pytest.mark.parametrize("fmt", _FORMATS)
@pytest.mark.parametrize("cell", [False, True])
@pytest.mark.parametrize("size", [{"width": 8000}, {"height": 2000}])
def test_picture_keeps_pixel_ratio_in_saved_xml(fmt, cell, size):
    with HwpxDocument.new() as doc, warnings.catch_warnings():
        warnings.simplefilter("error", UserWarning)
        picture = _insert(doc, cell, _image(fmt), fmt, **size, keep_aspect=True)
        assert (picture.width, picture.height) == (8000, 2000)
        with ZipFile(BytesIO(doc.to_bytes())) as package:
            section = etree.fromstring(package.read("Contents/section0.xml"))
            sz = section.find(f".//{HP}pic/{HP}sz")
            assert (sz.get("width"), sz.get("height")) == ("8000", "2000")


def test_picture_keeps_aspect_of_image_from_hancom_manifest():
    source = Path(__file__).parent / "fixtures" / "hancom_saved" / "picture_adjusted_and_bordered.hwpx"
    with HwpxDocument.open(source) as doc:
        (original,) = doc.media.pictures
        assert (original.width, original.height) == (20000, 10000)
        copy = original.paragraph.add_picture(original.item_id, height=10000, keep_aspect=True)
        assert (copy.width, copy.height) == (original.width, original.height)


def test_picture_hancom_png_with_bad_ihdr_crc_keeps_its_ratio():
    source = Path(__file__).parent / "fixtures" / "hancom_saved" / "flip_picture_both_ways.hwpx"
    with ZipFile(source) as package:
        assert _image_dimensions(package.read("BinData/image1.PNG")) == (2, 1)
    with HwpxDocument.open(source) as doc:
        original = doc.media.pictures[0]
        assert (original.item_id, original.width, original.height) == ("image1", 12000, 6000)
        copy = original.paragraph.add_picture(original.item_id, width=12000, keep_aspect=True)
        assert (copy.width, copy.height) == (12000, 6000)
        with pytest.warns(UserWarning, match="14400"):
            original.paragraph.add_picture(original.item_id, width=12000)


@pytest.mark.parametrize("arguments,code", [
    ({"width": -5, "brightness": 500}, "shape-picture-image-value"),
    ({"width": -5, "line_width_mm": -1}, "shape-picture-border-value"),
    ({"width": "x", "effect": "BOGUS"}, "shape-picture-image-value"),
    ({"width": 8000, "brightness": 500}, "shape-picture-image-value"),
])
def test_picture_in_cell_preserves_validation_order_without_warnings(arguments, code):
    with HwpxDocument.new(seed=989, now=_NOW) as doc, warnings.catch_warnings(record=True) as notices:
        para = doc.add_table(1, 1).cell(0, 0).paragraphs[0]
        item = doc.media.add_image(_image("png"), "png")
        before = doc.to_bytes()
        warnings.simplefilter("always")
        with pytest.raises(HwpxValueError) as caught:
            para.add_picture(item, **arguments)
        assert caught.value.code == code
        assert not notices
        assert doc.to_bytes() == before


@pytest.mark.parametrize("arguments,code", [
    ({"crop": (8000, 0, 0, 0)}, "shape-picture-crop-value"),
    ({"soft_edge": -1}, "shape-picture-effect-value"),
    ({"style": "no such style"}, "style-not-found"),
])
def test_picture_document_refusal_does_not_warn_about_square_fallback(arguments, code):
    with HwpxDocument.new(seed=989, now=_NOW) as doc, warnings.catch_warnings(record=True) as notices:
        before = doc.to_bytes()
        warnings.simplefilter("always")
        with pytest.raises(HwpxError) as caught:
            doc.add_picture(_image("jpg"), "jpg", width=8000, **arguments)
        assert caught.value.code == code
        assert not notices
        assert doc.to_bytes() == before


@pytest.mark.parametrize("cell", [False, True])
def test_picture_invalid_run_attributes_fail_before_warning(cell):
    with HwpxDocument.new(seed=989, now=_NOW) as doc, warnings.catch_warnings(record=True) as notices:
        data = _image("jpg")
        item = doc.media.add_image(data, "jpg")
        before = doc.to_bytes()
        warnings.simplefilter("always")
        with pytest.raises(ValueError):
            if cell:
                doc.paragraphs[0].add_picture(item, width=8000, run_attributes={"bad attr": "1"})
            else:
                doc.add_picture(data, "jpg", width=8000, char_pr_id_ref="\x00")
        assert not notices
        assert doc.to_bytes() == before


@pytest.mark.parametrize("size,given,width", [
    ((300, 700), {"height": 14400}, 6171),
    ((700, 300), {"width": 33601}, 33601),
])
def test_picture_default_height_accepts_rounding_in_either_direction(size, given, width):
    with HwpxDocument.new() as doc, warnings.catch_warnings():
        warnings.simplefilter("error", UserWarning)
        para = doc.paragraphs[0]
        item = doc.media.add_image(_image("png", size), "png")
        picture = para.add_picture(item, **given, keep_aspect=True)
        assert (picture.width, picture.height) == (width, 14400)
        assert para.add_picture(item, width=picture.width).height == 14400
        with pytest.warns(UserWarning, match="14400"):
            para.add_picture(item, width=width + 1)


@pytest.mark.parametrize("width,height,keep_aspect,expected,warns", [
    (None, 2000, True, (8000, 2000), False),
    (8000, None, True, (8000, 2000), False),
    (None, None, True, (14400, 3600), False),
    (None, 2000, False, (14400, 2000), False),
    (8000, None, False, (8000, 14400), True),
    (None, None, False, (14400, 14400), True),
])
def test_picture_paragraph_none_means_omitted(width, height, keep_aspect, expected, warns):
    with HwpxDocument.new() as doc, warnings.catch_warnings(record=True) as notices:
        para = doc.add_table(1, 1).cell(0, 0).paragraphs[0]
        params = signature(para.add_picture).parameters
        assert params["width"].default == params["height"].default == 14400
        item = doc.media.add_image(_image("png"), "png")
        warnings.simplefilter("always")
        picture = para.add_picture(item, width=width, height=height, keep_aspect=keep_aspect)
        assert (picture.width, picture.height) == expected
        assert len(notices) == int(warns)


def test_picture_in_paragraph_reads_image_buffer_before_save():
    with HwpxDocument.new() as doc:
        item = doc.media.add_image(memoryview(_image("png")), "png")
        para = doc.paragraphs[0]
        with pytest.warns(UserWarning, match="14400"):
            assert para.add_picture(item, width=8000).height == 14400
        assert para.add_picture(item, width=8000, keep_aspect=True).height == 2000


def test_picture_unknown_ratio_only_warns_for_document_fallback():
    with HwpxDocument.new() as doc:
        with pytest.warns(UserWarning, match="keep_aspect"):
            picture = doc.add_picture(b"<svg/>", "svg", width=8000)
        assert picture.height == 8000
        with warnings.catch_warnings():
            warnings.simplefilter("error", UserWarning)
            assert picture.paragraph.add_picture(picture.item_id, width=8000).height == 14400
            with pytest.raises(HwpxValueError, match="keep_aspect"):
                picture.paragraph.add_picture("missing", width=8000, keep_aspect=True)


def test_picture_partial_png_keeps_legacy_default_but_cannot_opt_in():
    data = _image("png")[:24]
    with HwpxDocument.new() as doc:
        assert doc.add_picture(data, "png", width=8000).height == 2000
        with pytest.raises(HwpxValueError, match="keep_aspect"):
            doc.add_picture(data, "png", width=8000, keep_aspect=True)


def test_picture_default_and_explicit_14400_are_distinct():
    with HwpxDocument.new() as doc, warnings.catch_warnings():
        warnings.simplefilter("error", UserWarning)
        data = _image("jpg")
        item = doc.media.add_image(data, "jpg")
        para = doc.paragraphs[0]
        assert para.add_picture(item, height=14400).width == 14400
        assert para.add_picture(item, width=57600).height == 14400  # default already fits
        assert para.add_picture(item, height=14400, keep_aspect=True).width == 57600
        assert para.add_picture(item, keep_aspect=True).height == 3600
        assert doc.add_picture(data, "jpg", keep_aspect=True).height == 3600
        assert doc.add_picture(data, "jpg", width_mm=25.4, keep_aspect=True).height == 1800
        assert doc.add_picture(data, "jpg", height_mm=25.4, keep_aspect=True).width == 28800
        assert doc.add_picture(data, "jpg", width=8000, height_mm=25.4).height == 7200
        with pytest.raises(HwpxValueError, match="keep_aspect"):
            doc.add_picture(data, "jpg", width=8000, height_mm=25.4, keep_aspect=True)


@pytest.mark.parametrize("arguments,code", [
    ({"width": -5, "brightness": 500}, "shape-picture-image-value"),
    ({"width": -5, "contrast": 500, "line_width_mm": -1}, "shape-picture-image-value"),
    ({"width": "x", "effect": "BOGUS"}, "shape-picture-image-value"),
    ({"height": 0, "alpha": 256}, "shape-picture-image-value"),
    ({"width": -5, "line_width_mm": -1}, "shape-picture-border-value"),
    ({"width": -5, "line_color": "red"}, "style-color-invalid"),
    ({"width": -5, "height": 5}, "shape-size-value"),
    ({"width": 5, "height": -5}, "shape-size-value"),
    ({"width": "x"}, "shape-size-value"),
    ({"width": True}, "shape-size-value"),
    ({"height": False}, "shape-size-value"),
    ({"width": 0}, "media-picture-aspect"),
    ({"height": 0}, "media-picture-aspect"),
    ({"width": 0, "height": 5}, "media-picture-aspect"),
])
def test_picture_aspect_validation_order_matches_in_document_and_paragraph(arguments, code):
    with HwpxDocument.new(seed=989, now=_NOW) as doc, warnings.catch_warnings():
        data = _image("png")
        item = doc.media.add_image(data, "png")
        para = doc.paragraphs[0]
        before = doc.to_bytes()
        warnings.simplefilter("error", UserWarning)
        with pytest.raises(HwpxValueError) as document_error:
            doc.add_picture(data, "png", keep_aspect=True, **arguments)
        with pytest.raises(HwpxValueError) as paragraph_error:
            para.add_picture(item, keep_aspect=True, **arguments)
        assert document_error.value.code == paragraph_error.value.code == code
        if code == "media-picture-aspect":
            assert document_error.value.context == paragraph_error.value.context == {"reason": "zero-size"}
        assert doc.to_bytes() == before


@pytest.mark.parametrize("dimension", ["width_mm", "height_mm"])
def test_picture_aspect_rejects_mm_rounded_to_zero(dimension):
    with HwpxDocument.new() as doc:
        with pytest.raises(HwpxValueError) as caught:
            doc.add_picture(_image("png"), "png", keep_aspect=True, **{dimension: 0.001})
        assert caught.value.code == "media-picture-aspect"
        assert caught.value.context == {"reason": "zero-size"}


@pytest.mark.parametrize("cell", [False, True])
@pytest.mark.parametrize("width,height", [(0, 2000), (8000, 0)])
def test_picture_zero_size_still_allowed_by_default(cell, width, height):
    with HwpxDocument.new() as doc:
        picture = _insert(doc, cell, _image("png"), "png", width=width, height=height)
        assert (picture.width, picture.height) == (width, height)


@pytest.mark.parametrize("cell", [False, True])
@pytest.mark.parametrize("data,fmt,size", [
    (_image("png"), "png", {"width": 14400, "height": 14400}),
    (b"<svg/>", "svg", {"width": 8000}),
    (b"\xff\xd8\xff", "jpg", {"height": 2000}),
])
def test_picture_aspect_refusal_leaves_document_unchanged(cell, data, fmt, size):
    with HwpxDocument.new(seed=989, now=_NOW) as doc:
        if cell:
            para = doc.add_table(1, 1).cell(0, 0).paragraphs[0]
            item = doc.media.add_image(data, fmt)
        before = doc.to_bytes()
        with pytest.raises(HwpxValueError) as caught:
            if cell:
                para.add_picture(item, keep_aspect=True, **size)
            else:
                doc.add_picture(data, fmt, keep_aspect=True, **size)
        assert caught.value.code == "media-picture-aspect"
        assert caught.value.context == {"reason": "both-sizes" if len(size) == 2 else "unreadable"}
        assert doc.to_bytes() == before


@pytest.mark.parametrize("cell", [False, True])
def test_picture_warning_as_error_precedes_mutation(cell):
    with HwpxDocument.new(seed=989, now=_NOW) as doc, warnings.catch_warnings():
        data = _image("gif")
        item = doc.media.add_image(data, "gif")
        before = doc.to_bytes()
        warnings.simplefilter("error", UserWarning)
        with pytest.raises(UserWarning, match="keep_aspect"):
            if cell:
                doc.paragraphs[0].add_picture(item, width=8000)
            else:
                doc.add_picture(data, "gif", width=8000)
        assert doc.to_bytes() == before


@pytest.mark.parametrize("marker", range(0xC0, 0xD0))
def test_jpeg_image_frame_markers(marker):
    # APP payload contains a spurious SOF. Only the marker following the segment counts.
    frame = struct.pack(">HBHHBBBB", 11, 8, 100, 400, 1, 1, 0x11, 0)
    data = b"\xff\xd8\xff\xe0\x00\x04\xff\xc0\xff\xff" + bytes([marker]) + frame + b"\xff\xd9"
    assert _image_dimensions(data) == (None if marker in (0xC4, 0xC8, 0xCC) else (400, 100))


def test_image_dimensions_top_down_bmp_and_big_endian_tiff():
    bmp = bytearray(_image("bmp"))
    struct.pack_into("<i", bmp, 22, -100)
    assert _image_dimensions(bytes(bmp)) == (400, 100)
    tiff = (b"MM\x00*\x00\x00\x00\x08\x00\x02"
            + struct.pack(">HHIHH", 256, 3, 1, 400, 0)
            + struct.pack(">HHII", 257, 4, 1, 100) + bytes(4))
    assert _image_dimensions(tiff) == (400, 100)


@pytest.mark.parametrize("data", [
    b"", b"<svg/>", b"\x01\x00\x09\x00" + bytes(40), b"\x01" + bytes(39) + b" EMF",
    _image("png")[:24], _image("png")[:16] + bytes(4) + _image("png")[20:],
    _image("png")[:8] + struct.pack(">I", 12) + _image("png")[12:],
    _image("png")[:12] + b"IDAT" + _image("png")[16:],
    _image("png")[:20] + struct.pack(">I", 2**31) + _image("png")[24:],
    b"\xff\xd8\xff\xe0\x00\x00", b"\xff\xd8\xff\xc2\x00\x0b\x08\x00\x01",
    b"GIF89a" + bytes(7), _image("gif")[:9], _image("bmp")[:25], b"BM" + bytes(60),
    b"II*\x00\xff\xff\xff\xff", _image("tiff")[:22],
])
def test_unreadable_image_dimensions(data):
    assert _image_dimensions(data) is None
