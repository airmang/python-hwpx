# SPDX-License-Identifier: Apache-2.0
"""Regression tests for Round-4 HWP5, archive CLI, and TextExtractor hardening."""

from __future__ import annotations

import base64
import io
import zipfile
from pathlib import Path

import pytest
from lxml import etree

from hwpx import HwpxDocument
from hwpx.hwp5 import docinfo as di
from hwpx.hwp5.package import read_hwp5
from hwpx.hwp5.writer import _link_doc, _manifest, write_hwp5
from hwpx.opc.security import HwpxSecurityError
from hwpx.tools import archive_cli, text_extract_cli
from hwpx.tools.text_extractor import TextExtractor

_TINY_PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII="
)


def test_hwp5_writer_manifest_includes_images_outside_bindata_and_linked_bindata_paths() -> None:
    doc = HwpxDocument.new(empty_first_line=True)
    raw = doc.to_bytes()
    with zipfile.ZipFile(io.BytesIO(raw), "r") as zin:
        files = {name: zin.read(name) for name in zin.namelist()}

    manifest_root = etree.fromstring(files["Contents/content.hpf"])
    opf_manifest = manifest_root.find("{http://www.idpf.org/2007/opf/}manifest")
    opf_manifest.append(
        opf_manifest.makeelement(
            "{http://www.idpf.org/2007/opf/}item",
            {"id": "imgOutside", "href": "Media/logo.png", "media-type": "image/png", "isEmbeded": "1"},
        )
    )
    opf_manifest.append(
        opf_manifest.makeelement(
            "{http://www.idpf.org/2007/opf/}item",
            {"id": "linkedBin", "href": "BinData/external.jpg", "media-type": "image/jpeg", "isEmbeded": "0"},
        )
    )
    files["Contents/content.hpf"] = etree.tostring(manifest_root, encoding="utf-8", xml_declaration=True)
    files["Media/logo.png"] = _TINY_PNG

    _, _, binaries = _manifest(files)
    assert ("imgOutside", "Media/logo.png") in binaries
    assert ("linkedBin", "BinData/external.jpg") in binaries

    hwp_bytes = write_hwp5(files)
    parsed = read_hwp5(hwp_bytes)
    bin_items = di.decode_docinfo(parsed.docinfo).bin_data
    assert any(item.kind == di.BIN_EMBEDDING for item in bin_items)
    assert any(item.kind == di.BIN_LINK and item.abs_path == "BinData/external.jpg" for item in bin_items)


def test_hwp5_writer_link_doc_does_not_split_utf16_surrogate_pair() -> None:
    # 258 BMP chars (516 bytes) + 1 non-BMP emoji (4 bytes = surrogate pair) -> 520 bytes;
    # slicing to 518 would leave an unpaired high surrogate without the fix.
    long_path = ("a" * 258) + "\U0001f600"
    head = etree.fromstring(
        f'<hh:head xmlns:hh="http://www.hancom.co.kr/hwpml/2011/head">'
        f'<hh:docOption><hh:linkinfo path="{long_path}" pageInherit="1" footnoteInherit="0"/></hh:docOption>'
        f"</hh:head>".encode("utf-8")
    )
    payload = _link_doc(head)
    assert len(payload) == 524
    decoded = payload[:520].decode("utf-16-le", errors="strict").rstrip("\0")
    assert decoded == "a" * 258


def test_archive_cli_read_pack_metadata_rejects_symlink_and_oversized(tmp_path: Path) -> None:
    pkg_dir = tmp_path / "pkg"
    pkg_dir.mkdir()
    outside = tmp_path / "secret.json"
    outside.write_text('{"entries":[]}', encoding="utf-8")
    meta = pkg_dir / ".hwpx-pack-metadata.json"
    meta.symlink_to(outside)

    with pytest.raises(HwpxSecurityError, match="symlink"):
        archive_cli._read_pack_metadata(pkg_dir)

    meta.unlink()
    meta.write_bytes(b"x" * (archive_cli._MAX_PACK_METADATA_BYTES + 1))
    with pytest.raises(HwpxSecurityError, match="exceeds size limit"):
        archive_cli._read_pack_metadata(pkg_dir)


def test_archive_cli_pack_hwpx_enforces_entry_member_and_total_limits(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    src_dir = tmp_path / "unpacked"
    src_dir.mkdir()
    (src_dir / "mimetype").write_bytes(b"application/hwp+zip")
    (src_dir / "extra1.xml").write_bytes(b"a" * 50)
    (src_dir / "extra2.xml").write_bytes(b"b" * 50)

    monkeypatch.setattr(archive_cli, "MAX_ZIP_ENTRIES", 2)
    with pytest.raises(HwpxSecurityError, match="too many entries"):
        archive_cli.pack_hwpx(src_dir, tmp_path / "out1.hwpx")

    monkeypatch.setattr(archive_cli, "MAX_ZIP_ENTRIES", 100)
    monkeypatch.setattr(archive_cli, "MAX_ZIP_MEMBER_BYTES", 30)
    with pytest.raises(HwpxSecurityError, match="exceeds size limit"):
        archive_cli.pack_hwpx(src_dir, tmp_path / "out2.hwpx")

    monkeypatch.setattr(archive_cli, "MAX_ZIP_MEMBER_BYTES", 1000)
    monkeypatch.setattr(archive_cli, "MAX_ZIP_TOTAL_UNCOMPRESSED_BYTES", 80)
    with pytest.raises(HwpxSecurityError, match="exceeds total size limit"):
        archive_cli.pack_hwpx(src_dir, tmp_path / "out3.hwpx")


def test_text_extractor_closes_owned_zip_when_guard_fails(tmp_path: Path) -> None:
    bad_zip = tmp_path / "bad.hwpx"
    with zipfile.ZipFile(bad_zip, "w") as zout:
        zout.writestr("../escape.xml", b"<x/>")

    extractor = TextExtractor(bad_zip)
    with pytest.raises(HwpxSecurityError):
        extractor.open()
    assert extractor._zip is None
    assert extractor._owns_zip is False


def test_text_extract_cli_closes_converted_hwp_zip(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    hwp_path = tmp_path / "dummy.hwp"
    hwp_path.write_bytes(b"dummy")

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zout:
        zout.writestr("Contents/section0.xml", b'<hs:sec xmlns:hs="http://www.hancom.co.kr/hwpml/2011/section"/>')
    tracked_zip = zipfile.ZipFile(io.BytesIO(buf.getvalue()), "r")
    original_close = tracked_zip.close
    closed = {"count": 0}

    def _counting_close() -> None:
        closed["count"] += 1
        original_close()

    tracked_zip.close = _counting_close  # type: ignore[method-assign]
    monkeypatch.setattr(text_extract_cli, "_hwpx_source", lambda _path: tracked_zip)
    monkeypatch.setattr(text_extract_cli, "extract_plain", lambda _src, include_tables=False: "ok")
    monkeypatch.setattr("hwpx.tools.archive_cli._input_file_problem", lambda *_a, **_kw: None)

    rc = text_extract_cli.main([str(hwp_path)])
    assert rc == 0
    assert closed["count"] == 1
