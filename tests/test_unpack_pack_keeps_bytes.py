# SPDX-License-Identifier: Apache-2.0
"""``hwpx-unpack`` then ``hwpx-pack`` with nothing changed gives every part back byte for byte (#811)."""

from __future__ import annotations

import zipfile
from pathlib import Path

from hwpx import HwpxDocument
from hwpx.tools.archive_cli import pack_hwpx, unpack_hwpx
from hwpx.tools.package_validator import validate_package


def _members(path: Path) -> dict[str, bytes]:
    with zipfile.ZipFile(path) as archive:
        return {name: archive.read(name) for name in archive.namelist()}


def _source(tmp_path: Path) -> Path:
    doc = HwpxDocument.new()
    doc.add_paragraph("첫 문단")
    doc.add_table(2, 2).cell(0, 0).text = "칸"
    source = tmp_path / "source.hwpx"
    source.write_bytes(doc.to_bytes())
    return source


def test_an_unchanged_unpack_packs_back_every_part_byte_for_byte(tmp_path: Path) -> None:
    source = _source(tmp_path)
    unpack_hwpx(source, tmp_path / "parts")
    pack_hwpx(tmp_path / "parts", tmp_path / "packed.hwpx")

    before, after = _members(source), _members(tmp_path / "packed.hwpx")
    assert list(after) == list(before)
    changed = [name for name in before if before[name] != after[name]]
    assert changed == []
    assert validate_package(tmp_path / "packed.hwpx").ok


def test_a_section_without_hancoms_root_declarations_is_still_given_them(tmp_path: Path) -> None:
    source = _source(tmp_path)
    unpack_hwpx(source, tmp_path / "parts")
    section = tmp_path / "parts" / "Contents" / "section0.xml"
    data = section.read_bytes()
    # The XML declaration without standalone="yes": the pack writes the one Hancom writes.
    body = data[data.index(b"?>") + 2 :]
    section.write_bytes(b'<?xml version="1.0" encoding="UTF-8"?>' + body)
    pack_hwpx(tmp_path / "parts", tmp_path / "packed.hwpx")

    packed = _members(tmp_path / "packed.hwpx")["Contents/section0.xml"]
    assert b"standalone='yes'" in packed.split(b"?>", 1)[0]
    assert validate_package(tmp_path / "packed.hwpx").ok
