# SPDX-License-Identifier: Apache-2.0
"""An image placed in a table cell through public names only (airmang/python-hwpx#1055)."""
from __future__ import annotations

import io
import struct
import zipfile
import zlib

import pytest

from hwpx import HwpxDocument
from hwpx.errors import HwpxValueError
from hwpx.tools.check import check


def _png(width: int = 40, height: int = 30) -> bytes:
    raw = b"".join(b"\x00" + b"\xff\x00\x00" * width for _ in range(height))

    def chunk(tag: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))


def _pictures_in(cell) -> list[str]:
    """The item ids of the pictures the cell's own paragraphs hold, not those of a table nested in it."""

    return [
        node.get("binaryItemIDRef")
        for paragraph in cell.paragraphs
        for run in paragraph.element.findall("{*}run")
        for node in run.findall("{*}pic/{*}img")
    ]


def _table(doc: HwpxDocument):
    table = doc.add_table(2, 2)
    for row in range(2):
        for col in range(2):
            table.set_cell_text(row, col, f"{row}{col}")
    return table


def _image_bytes(saved: bytes, doc: HwpxDocument, item_id: str) -> bytes:
    (item,) = [image for image in doc.media.images if image.item_id == item_id]
    with zipfile.ZipFile(io.BytesIO(saved)) as archive:
        return archive.read(item.href)


def test_the_picture_lands_in_the_chosen_cell_and_shows_its_own_image() -> None:
    doc = HwpxDocument.new()
    table = _table(doc)
    first, second = _png(), _png(20, 20)
    item = doc.media.add_image(first, "png")
    other = doc.media.add_image(second, "png")
    table.cell(1, 0).paragraphs[0].add_picture(item, width=8000, keep_aspect=True)
    table.cell(0, 1).paragraphs[0].add_picture(str(other), width=4000, height=4000)

    saved = doc.to_bytes()
    reopened = HwpxDocument.open(saved)
    (table,) = reopened.tables
    cells = {(row, col): _pictures_in(table.cell(row, col)) for row in range(2) for col in range(2)}
    assert cells == {(0, 0): [], (0, 1): [other.item_id], (1, 0): [item.item_id], (1, 1): []}
    assert [table.cell(row, col).text for row in range(2) for col in range(2)] == ["00", "01", "10", "11"]
    sizes = {picture.item_id: (picture.width, picture.height) for picture in reopened.media.pictures}
    assert sizes == {item.item_id: (8000, 6000), other.item_id: (4000, 4000)}
    assert _image_bytes(saved, reopened, item.item_id) == first
    assert _image_bytes(saved, reopened, other.item_id) == second
    assert check(saved).ok


def test_a_cell_of_a_nested_table_takes_a_picture() -> None:
    doc = HwpxDocument.new()
    outer = _table(doc)
    inner = outer.cell(0, 0).paragraphs[0].add_table(2, 2)
    inner.cell(1, 1).paragraphs[0].add_picture(doc.media.add_image(_png(), "png"), width=3000, height=2250)

    reopened = HwpxDocument.open(doc.to_bytes())
    outer, inner = reopened.tables.with_nested
    assert _pictures_in(outer.cell(0, 0)) == []
    assert len(_pictures_in(inner.cell(1, 1))) == 1
    assert _pictures_in(inner.cell(0, 0)) == []


def test_one_registered_image_is_stored_once_for_many_cells() -> None:
    doc = HwpxDocument.new()
    table = _table(doc)
    item = doc.media.add_image(_png(), "png")
    for col in range(2):
        table.cell(0, col).paragraphs[0].add_picture(item, width=3000, height=2250)

    reopened = HwpxDocument.open(doc.to_bytes())
    assert [picture.item_id for picture in reopened.media.pictures] == [item.item_id] * 2
    assert len(reopened.media.images) == 1


def test_png_bytes_under_a_jpg_name_are_refused_and_the_error_names_the_real_format() -> None:
    doc = HwpxDocument.new()
    table = _table(doc)
    before = doc.to_bytes()
    with pytest.raises(HwpxValueError) as excinfo:
        doc.media.add_image(_png(), "jpg")
    assert excinfo.value.code == "media-image-invalid"
    assert doc.to_bytes() == before

    item = doc.media.add_image(_png(), excinfo.value.context["detected"])
    table.cell(0, 0).paragraphs[0].add_picture(item, width=3000, height=2250)
    assert item.format == "png"

    with pytest.raises(HwpxValueError) as excinfo:
        doc.media.add_image(b"not an image", "png")
    assert excinfo.value.context["detected"] is None
