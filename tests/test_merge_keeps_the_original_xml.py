# SPDX-License-Identifier: Apache-2.0
"""What bringing paragraphs in from another document leaves of the receiving document's own XML
(airmang/python-hwpx#1059; docs/safe-write-contract.md states it)."""
from __future__ import annotations

import io
import re
import struct
import zipfile
import zlib
from collections import Counter
from collections.abc import Callable
from pathlib import Path

import pytest

from hwpx import HwpxDocument
from hwpx.errors import HwpxStateError
from hwpx.mutation_report import PreservationDowngradeError
from hwpx.tools.check import check
from hwpx.tools.document_merge import append_document, insert_document

FIXTURES = Path(__file__).parent / "fixtures"
#: Documents Hancom saved: pictures with captions; CRLF inside a picture's description; many shapes and
#: tables; an exam paper; two sections with endnotes.
DOCUMENTS = [
    "hancom_saved/pages_captions_on_inline_pictures.hwpx",
    "hwpxlib_corpus/reader_writer__SimplePicture.hwpx",
    "m2_corpus/public_official_table.hwpx",
    "exam/A_form.hwpx",
    "hancom_saved/pages_endnotes_at_each_sections_end.hwpx",
]


def _png() -> bytes:
    def chunk(tag: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 4, 2, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress((b"\x00" + b"\xff\x00\x00" * 4) * 2)) + chunk(b"IEND", b""))


def _attachment(*, picture: bool) -> HwpxDocument:
    doc = HwpxDocument.new()
    doc.add_paragraph("별첨 1")
    table = doc.add_table(3, 2)
    table.set_cell_text(0, 0, "가")
    table.merge_cells(0, 0, 0, 1)
    table.cell(1, 1).paragraphs[0].add_table(1, 2)
    if picture:
        doc.add_picture(_png(), "png", width_mm=20, height_mm=10)
    return HwpxDocument.open(doc.to_bytes())


def _at_the_end(doc: HwpxDocument, source: HwpxDocument) -> None:
    append_document(doc, source)


def _in_the_middle(doc: HwpxDocument, source: HwpxDocument) -> None:
    insert_document(doc, source, after_paragraph_index=len(doc.sections[0].paragraphs) // 2)


def _at_the_front(doc: HwpxDocument, source: HwpxDocument) -> None:
    source.paragraphs[0].copy_to(doc.sections[0].paragraphs[0], before=True)


def _twice(doc: HwpxDocument, source: HwpxDocument) -> None:
    _in_the_middle(doc, source)
    _at_the_end(doc, source)


PLACES: list[Callable[[HwpxDocument, HwpxDocument], None]] = [
    _at_the_end, _in_the_middle, _at_the_front, _twice,
]


def _parts(archive: bytes) -> dict[str, bytes]:
    with zipfile.ZipFile(io.BytesIO(archive)) as opened:
        return {name: opened.read(name) for name in opened.namelist()}


def _pieces(xml: bytes) -> list[bytes]:
    return re.findall(rb"<[^>]*>|[^<]+", xml)


def _missing(original: list[bytes], result: list[bytes]) -> list[bytes]:
    """The pieces of *original* that are not found, in order, in *result*."""

    missing, at = [], 0
    for piece in original:
        try:
            at = result.index(piece, at) + 1
        except ValueError:
            missing.append(piece)
    return missing


@pytest.mark.parametrize("place", PLACES, ids=lambda place: place.__name__.strip("_"))
@pytest.mark.parametrize("name", DOCUMENTS)
def test_the_original_xml_stays_and_only_new_xml_comes_in(name: str, place) -> None:
    source_bytes = (FIXTURES / name).read_bytes()
    doc = HwpxDocument.open(source_bytes)
    place(doc, _attachment(picture=True))
    before, after = _parts(source_bytes), _parts(doc.to_bytes())

    assert set(before) <= set(after)
    changed = {part for part in before if before[part] != after[part]}
    assert changed <= {"Contents/header.xml", "Contents/content.hpf"} | {
        part for part in before if re.fullmatch(r"Contents/section\d+\.xml", part)
    }
    for part in changed:
        original = _pieces(before[part].replace(b"\r\n", b"\n"))
        missing = _missing(original, _pieces(after[part]))
        if part == "Contents/header.xml":  # a list that grew says so
            missing = [piece for piece in missing if not re.search(rb' (?:itemCnt|fontCnt)="\d+"', piece)]
        elif part == "Contents/content.hpf":  # white space between elements
            missing = [piece for piece in missing if piece.strip()]
        elif place is _at_the_front:  # the section settings move into the new first paragraph
            continue
        assert missing == [], part


def test_text_and_tables_come_in_under_the_patch_grade_and_a_picture_does_not() -> None:
    source_bytes = (FIXTURES / DOCUMENTS[0]).read_bytes()
    doc = HwpxDocument.open(source_bytes)
    append_document(doc, _attachment(picture=False))
    doc.to_bytes(mode="patch", fallback="error")

    doc = HwpxDocument.open(source_bytes)
    append_document(doc, _attachment(picture=True))
    with pytest.raises(PreservationDowngradeError):
        doc.to_bytes(mode="patch", fallback="error")
    assert doc.save(io.BytesIO()).actual_mode == "rebuild"


@pytest.mark.parametrize("name", DOCUMENTS)
def test_findings_the_document_had_are_told_from_new_ones_by_count(name: str) -> None:
    def kinds(data: bytes) -> Counter:
        return Counter((finding.level, finding.code, finding.part) for finding in check(data).findings)

    source_bytes = (FIXTURES / name).read_bytes()
    doc = HwpxDocument.open(source_bytes)
    append_document(doc, _attachment(picture=True))
    assert not kinds(doc.to_bytes()) - kinds(source_bytes)

    doc.sections[0].paragraphs[0].element.set("paraPrIDRef", "99999")
    doc.sections[0].mark_dirty()
    added = kinds(doc.to_bytes()) - kinds(source_bytes)
    assert {code for _, code, _ in added} == {"reference-dangling"}


@pytest.mark.parametrize("place", [_at_the_end, _in_the_middle, _at_the_front])
def test_a_document_without_a_header_part_is_refused_by_name(place) -> None:
    """It ended in a bare ``IndexError``."""

    headerless = FIXTURES / "reader_robustness" / "irb_form_blank.hwpx"
    doc = HwpxDocument.open(headerless)
    texts = [paragraph.text for paragraph in doc.paragraphs]
    with pytest.raises(HwpxStateError) as excinfo:
        place(doc, _attachment(picture=False))
    assert excinfo.value.code == "document-header-missing"
    assert excinfo.value.context["document"] == "target"
    assert [paragraph.text for paragraph in doc.paragraphs] == texts

    target = HwpxDocument.new()
    with pytest.raises(HwpxStateError) as excinfo:
        append_document(target, HwpxDocument.open(headerless))
    assert excinfo.value.context["document"] == "source"
