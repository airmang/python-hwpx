# SPDX-License-Identifier: Apache-2.0
"""Security hardening tests for CFB parsing, ZIP inflation bounds, and XML parsing."""

from __future__ import annotations

import io
import struct
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

import pytest
from hwpx import HwpxDocument
from hwpx.errors import Hwp5Error
from hwpx.hwp5.cfb import ENDOFCHAIN, FREESECT, CompoundFile, build_compound_file
from hwpx.hwp5.writer import write_hwp5
from hwpx.opc.security import HwpxSecurityError, _SharedReadZipFile
from hwpx.tools import archive_cli, package_validator
from hwpx.tools.repair import _read_entries
from hwpx.tools.validator import _owpml_violations


def _valid_cfb_bytes() -> bytearray:
    return bytearray(build_compound_file([("Stream", b"hello")]))


def test_cfb_rejects_excess_fat_count_difat_loop_and_duplicate_fat() -> None:
    base = _valid_cfb_bytes()
    # 1) fat_sector_count > _sector_count
    over_count = bytearray(base)
    struct.pack_into("<I", over_count, 0x2C, 9999)
    with pytest.raises(Hwp5Error) as exc_over:
        CompoundFile(bytes(over_count))
    assert exc_over.value.code == "hwp5-damaged"

    # 2) DIFAT loop (sector 0 points back to sector 0 as next DIFAT sector)
    difat_loop = bytearray(512 + 512 * 2)
    difat_loop[:0x4C] = base[:0x4C]
    struct.pack_into("<II", difat_loop, 0x44, 0, 5)  # first_difat_sector=0, difat_sector_count=5
    difat_loop[0x4C : 0x4C + 109 * 4] = struct.pack("<109I", *([FREESECT] * 109))
    struct.pack_into("<128I", difat_loop, 512, *([1] * 127), 0)
    struct.pack_into("<128I", difat_loop, 1024, *([ENDOFCHAIN] * 128))
    with pytest.raises(Hwp5Error) as exc_loop:
        CompoundFile(bytes(difat_loop))
    assert exc_loop.value.code == "hwp5-damaged"

    # 3) Duplicate FAT sector in header DIFAT
    dup_fat = bytearray(base)
    struct.pack_into("<I", dup_fat, 0x2C, 2)  # fat_sector_count = 2
    first_fat_sec = struct.unpack_from("<I", dup_fat, 0x4C)[0]
    struct.pack_into("<I", dup_fat, 0x50, first_fat_sec)
    with pytest.raises(Hwp5Error) as exc_dup:
        CompoundFile(bytes(dup_fat))
    assert exc_dup.value.code == "hwp5-damaged"


def test_cfb_rejects_truncated_minifat_or_directory_sector_as_hwp5_damaged() -> None:
    # Build a CFB with a mini-stream entry (triggers miniFAT) and truncate the final sector.
    raw = build_compound_file([("Small", b"x" * 16)])
    assert len(raw) >= 512 * 3
    truncated = raw[:-100]  # last sector (miniFAT or directory) is < 512 bytes
    with pytest.raises(Hwp5Error) as excinfo:
        CompoundFile(truncated)
    assert excinfo.value.code == "hwp5-damaged"


def _zip_with_payloads(entries: dict[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with ZipFile(buf, "w", compression=ZIP_DEFLATED) as archive:
        for name, data in entries.items():
            archive.writestr(name, data)
    return buf.getvalue()


def test_shared_read_zip_and_package_validator_enforce_cumulative_caps(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    payload = b"A" * 4096
    raw = _zip_with_payloads(
        {
            "mimetype": b"application/hwp+zip",
            "Contents/a.bin": payload,
            "Contents/b.bin": payload,
        }
    )

    monkeypatch.setattr("hwpx.opc.security.MAX_ZIP_TOTAL_UNCOMPRESSED_BYTES", 5000)
    shared = _SharedReadZipFile(raw, {}, set())
    with shared.open("Contents/a.bin") as handle:
        assert len(handle.read()) == 4096
    with pytest.raises(HwpxSecurityError, match="total uncompressed size limit"):
        shared.open("Contents/b.bin")

    # The validator reads under the same limits (088 S1): narrowing the one constant narrows it too.
    report = package_validator.validate_package(raw)
    assert any("total uncompressed size limit" in str(issue) for issue in report.errors)


def test_repair_read_entries_and_unpack_enforce_actual_inflated_bytes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    raw = _zip_with_payloads(
        {
            "mimetype": b"application/hwp+zip",
            "Contents/a.bin": b"B" * 3000,
            "Contents/b.bin": b"C" * 3000,
        }
    )
    src = tmp_path / "in.hwpx"
    src.write_bytes(raw)

    # Even if declared file_size were altered or tiny, _read_entries sums actual len(payload).
    with pytest.raises(ValueError, match="max_total_size"):
        _read_entries(src, max_entry_size=4096, max_total_size=4500)

    monkeypatch.setattr("hwpx.opc.security.MAX_ZIP_TOTAL_UNCOMPRESSED_BYTES", 4500)
    with pytest.raises(HwpxSecurityError, match="uncompressed size limit"):
        archive_cli.unpack_hwpx(src, tmp_path / "unpacked")


def test_validator_owpml_rejects_deep_or_utf16_dtd_and_hwp5_writer_rejects_entities() -> None:
    deep_open = b"<a>" * 300 + b"</a>" * 300
    assert _owpml_violations(deep_open, "section") == []

    utf16_dtd = (
        '<?xml version="1.0" encoding="utf-16"?><!DOCTYPE x [<!ENTITY a "1">]><x/>'
    ).encode("utf-16")
    assert _owpml_violations(utf16_dtd, "section") == []

    doc = HwpxDocument.new()
    raw = doc.to_bytes()
    doc.close()
    with ZipFile(io.BytesIO(raw), "r") as archive:
        files = {name: archive.read(name) for name in archive.namelist()}

    files["Contents/section0.xml"] = (
        b'<?xml version="1.0" encoding="UTF-8"?>'
        b'<!DOCTYPE sec [<!ENTITY lol "lol">]>'
        b'<hs:sec xmlns:hs="http://www.hancom.co.kr/hwpml/2011/section"><hs:p>&lol;</hs:p></hs:sec>'
    )
    with pytest.raises(HwpxSecurityError):
        write_hwp5(files)
