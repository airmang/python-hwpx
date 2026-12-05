# SPDX-License-Identifier: Apache-2.0
"""Round-3 security & parser hardening regression tests (H-04..H-07, M-04..M-07, L-02..L-03)."""

from __future__ import annotations

import io
import os
import struct
import time
from pathlib import Path
from xml.etree import ElementTree as ET
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile, ZipInfo

import pytest
from hwpx import HwpxDocument
from hwpx.equation import (
    MAX_GROUP_DEPTH,
    EquationConversionError,
    eqedit_to_latex,
    latex_to_eqedit,
)
from hwpx.equation.measure import _Measurer, _tokenize, measure_equation
from hwpx.errors import Hwp5Error, HwpxValueError
from hwpx.hwp5 import cfb, docinfo as di, records as rec, shapes as sh
from hwpx.hwp5.binary import Builder
from hwpx.hwp5.cfb import build_compound_file
from hwpx.hwp5.controls import FormObject
from hwpx.hwp5.fileheader import FileHeader
from hwpx.hwp5.package import convert, to_hwpx_bytes
from hwpx.hwp5.records import Record, serialize_records
from hwpx.layout import lint as layout_lint
from hwpx.opc import security
from hwpx.opc.security import HwpxSecurityError, ZipGuardLimits, _guard_zip_name, guard_zip_file
from hwpx.patch import rewrite_package_parts
from hwpx.tools import archive_cli, exporter

_HP = "{http://www.hancom.co.kr/hwpml/2011/paragraph}"


def _minimal_hwp5(bin_items: list[di.BinDataItem], extra_streams: list[tuple[str, bytes]]) -> bytes:
    doc_props = struct.pack("<HHHHHHIIIIII", 1, 1, 1, 1, 1, 1, 0, 0, 0, 0, 0, 0)
    id_mappings = struct.pack("<18i", len(bin_items), *([0] * 17))
    docinfo_records = [
        Record(rec.DOCUMENT_PROPERTIES, 0, doc_props),
        Record(rec.ID_MAPPINGS, 0, id_mappings),
        *(Record(rec.BIN_DATA, 1, item.encode()) for item in bin_items),
    ]
    para_header = struct.pack("<IIHHIIHH", 0x80000000, 0, 0, 0, 0, 0, 0, 0)
    section_records = [Record(rec.PARA_HEADER, 0, para_header)]
    streams: list[tuple[str, bytes]] = [
        ("FileHeader", FileHeader((5, 1, 1, 0), 1).to_bytes()),
        ("DocInfo", rec.deflate(serialize_records(docinfo_records))),
        ("BodyText/Section0", rec.deflate(serialize_records(section_records))),
        *extra_streams,
    ]
    return build_compound_file(streams)


def _minimal_section_xml(text: str) -> bytes:
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<hs:sec xmlns:hs="http://www.hancom.co.kr/hwpml/2011/section" '
        'xmlns:hp="http://www.hancom.co.kr/hwpml/2011/paragraph">'
        f"<hp:p><hp:run><hp:t>{text}</hp:t></hp:run></hp:p>"
        "</hs:sec>"
    ).encode("utf-8")


def _minimal_header_xml() -> bytes:
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<hh:head xmlns:hh="http://www.hancom.co.kr/hwpml/2011/head" version="1.4" secCnt="1"/>'
    ).encode("utf-8")


def _zip_from_pairs(pairs: list[tuple[str, bytes]]) -> bytes:
    buf = io.BytesIO()
    with ZipFile(buf, "w", compression=ZIP_DEFLATED) as zf:
        for name, data in pairs:
            zf.writestr(name, data)
    return buf.getvalue()


# ---------------------------------------------------------------------------
# H-04: HWP5 BIN_DATA stream-reuse amplification bypass of MAX_TOTAL_INFLATED_BYTES
# ---------------------------------------------------------------------------


def test_h04_hwp5_bindata_stream_reuse_cached_and_bounded(monkeypatch: pytest.MonkeyPatch) -> None:
    payload = b"A" * 4096
    # 10 BIN_DATA records all pointing to the same BinData/BIN0001.png stream
    bin_items = [di.BinDataItem(di.BIN_EMBEDDING, bin_id=1, extension="png") for _ in range(10)]
    raw_hwp = _minimal_hwp5(bin_items, [("BinData/BIN0001.png", rec.deflate(payload))])

    inflate_calls = 0
    real_inflate_stream = rec.inflate_stream

    def _counting_inflate(compound, path, data=None):
        nonlocal inflate_calls
        if path == "BinData/BIN0001.png":
            inflate_calls += 1
        return real_inflate_stream(compound, path, data)

    monkeypatch.setattr(rec, "inflate_stream", _counting_inflate)

    # With a generous limit, the shared stream is inflated at most once
    converted = convert(raw_hwp)
    assert inflate_calls == 1
    assert "BinData/image1.png" in converted.files
    assert "BinData/image10.png" in converted.files

    # With a tighter MAX_TOTAL_INFLATED_BYTES, materialized sum (10 * 4096 = 40960) is rejected
    monkeypatch.setattr(cfb, "MAX_TOTAL_INFLATED_BYTES", 20000)
    with pytest.raises(Hwp5Error) as exc_info:
        convert(raw_hwp)
    assert exc_info.value.code == "hwp5-limit-exceeded"


def test_h04_hwp5_bin_storage_chart_xml_cached(monkeypatch: pytest.MonkeyPatch) -> None:
    ole_payload = b"not-a-real-ole" * 16
    bin_items = [di.BinDataItem(di.BIN_STORAGE, bin_id=1, extension="ole") for _ in range(5)]
    raw_hwp = _minimal_hwp5(bin_items, [("BinData/BIN0001.ole", rec.deflate(ole_payload))])

    chart_calls = 0
    real_chart_xml = sh.chart_xml

    def _counting_chart_xml(data: bytes):
        nonlocal chart_calls
        chart_calls += 1
        return real_chart_xml(data)

    monkeypatch.setattr(sh, "chart_xml", _counting_chart_xml)
    convert(raw_hwp)
    assert chart_calls == 1


# ---------------------------------------------------------------------------
# H-05: HWP5 BIN_LINK path traversal / arbitrary ZIP member injection
# ---------------------------------------------------------------------------


def test_h05_hwp5_bin_link_not_written_into_zip_and_to_hwpx_bytes_guards_names() -> None:
    malicious_links = [
        di.BinDataItem(di.BIN_LINK, abs_path="BinData/../../evil.txt", rel_path=""),
        di.BinDataItem(di.BIN_LINK, abs_path="BinData/Contents/section0.xml", rel_path=""),
    ]
    raw_hwp = _minimal_hwp5(malicious_links, [])
    converted = convert(raw_hwp)

    # Linked items must NOT be added to package files even when href starts with "BinData/"
    assert "BinData/../../evil.txt" not in converted.files
    assert "BinData/Contents/section0.xml" not in converted.files

    # to_hwpx_bytes must also reject unsafe ZIP member names directly
    for bad_name in ("../evil.xml", "BinData/../../evil.txt", "/etc/passwd", "a\x00b", "", "."):
        with pytest.raises(HwpxSecurityError, match="unsafe ZIP member path"):
            to_hwpx_bytes({"mimetype": b"application/hwp+zip", bad_name: b"x"})


# ---------------------------------------------------------------------------
# H-06: Unbounded memory / CPU DoS in tools/exporter.py
# ---------------------------------------------------------------------------


def test_h06_exporter_table_grid_bounds_roman_user_char_and_outline_level() -> None:
    # 1. _table_grid_text rejects extreme rowAddr / colAddr / colSpan / rowSpan / total grid cells
    tbl_huge_addr = ET.fromstring(
        f'<hp:tbl xmlns:hp="http://www.hancom.co.kr/hwpml/2011/paragraph">'
        f'<hp:tr><hp:tc><hp:cellAddr rowAddr="99999999" colAddr="0"/><hp:cellSpan rowSpan="1" colSpan="1"/></hp:tc></hp:tr>'
        f"</hp:tbl>"
    )
    with pytest.raises(HwpxValueError) as exc_addr:
        exporter._table_grid_text(tbl_huge_addr)
    assert exc_addr.value.code == "table-grid-too-large"

    tbl_huge_span = ET.fromstring(
        f'<hp:tbl xmlns:hp="http://www.hancom.co.kr/hwpml/2011/paragraph">'
        f'<hp:tr><hp:tc><hp:cellAddr rowAddr="0" colAddr="0"/><hp:cellSpan rowSpan="1" colSpan="99999999"/></hp:tc></hp:tr>'
        f"</hp:tbl>"
    )
    with pytest.raises(HwpxValueError) as exc_span:
        exporter._table_grid_text(tbl_huge_span)
    assert exc_span.value.code == "table-grid-too-large"

    tbl_huge_product = ET.fromstring(
        f'<hp:tbl xmlns:hp="http://www.hancom.co.kr/hwpml/2011/paragraph">'
        f'<hp:tr><hp:tc><hp:cellAddr rowAddr="2000" colAddr="2000"/><hp:cellSpan rowSpan="1" colSpan="1"/></hp:tc></hp:tr>'
        f"</hp:tbl>"
    )
    with pytest.raises(HwpxValueError) as exc_prod:
        exporter._table_grid_text(tbl_huge_product)
    assert exc_prod.value.code == "table-grid-too-large"

    # 2. _roman caps values outside 1..3999
    assert exporter._roman(1999) == "MCMXCIX"
    assert exporter._roman(0) == "0"
    assert exporter._roman(-5) == "-5"
    assert exporter._roman(4000) == "4000"
    assert exporter._roman(10**9) == str(10**9)

    # 3. _note_label USER_CHAR caps repeat count and userChar length
    fmt = ET.Element(f"{_HP}autoNumFormat", {"type": "USER_CHAR", "userChar": "*" * 100})
    label = exporter._note_label(10**9, fmt)
    assert len(label) <= 64 * 16

    # 4. _ListLabels._number_label clamps level to 1..10
    labels = exporter._ListLabels(None)
    result = labels._number_label("1", 10**9)
    assert result == "1." * 10


# ---------------------------------------------------------------------------
# H-07: Remaining ZIP cumulative-budget & duplicate-entry bypasses in patch.py and layout/lint.py
# ---------------------------------------------------------------------------


def test_h07_patch_rewrite_skips_replaced_member_and_enforces_cumulative_budget(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    raw = _zip_from_pairs(
        [
            ("mimetype", b"application/hwp+zip"),
            ("Contents/section0.xml", b"X" * 3000),
            ("Contents/section1.xml", b"Y" * 3000),
        ]
    )

    read_names: list[str] = []
    real_read_member = security.read_member

    def _tracking_read_member(zf, member, *, limit=security.MAX_ZIP_MEMBER_BYTES):
        read_names.append(member.filename if isinstance(member, ZipInfo) else member)
        return real_read_member(zf, member, limit=limit)

    monkeypatch.setattr("hwpx.patch.read_member", _tracking_read_member)

    # Replacing section0.xml must NOT read original section0.xml
    rewritten = rewrite_package_parts(raw, {"Contents/section0.xml": b"NEW"})
    assert "Contents/section0.xml" not in read_names
    assert "Contents/section1.xml" in read_names
    with ZipFile(io.BytesIO(rewritten), "r") as zf:
        assert zf.read("Contents/section0.xml") == b"NEW"

    # Cumulative budget enforced across unreplaced members
    monkeypatch.setattr(security, "MAX_ZIP_TOTAL_UNCOMPRESSED_BYTES", 4000)
    with pytest.raises(HwpxSecurityError, match="total uncompressed size limit"):
        rewrite_package_parts(raw, {})


def test_h07_layout_lint_deduplicates_enforces_budget_and_propagates_security_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sec_old = _minimal_section_xml("old")
    sec_new = _minimal_section_xml("latest-content")
    hdr_old = _minimal_header_xml()
    hdr_new = _minimal_header_xml()
    raw = _zip_from_pairs(
        [
            ("mimetype", b"application/hwp+zip"),
            ("Contents/header.xml", hdr_old),
            ("Contents/header.xml", hdr_new),
            ("Contents/section0.xml", sec_old),
            ("Contents/section0.xml", sec_old),
            ("Contents/section0.xml", sec_new),
        ]
    )

    roots = layout_lint._section_roots(raw)
    assert len(roots) == 1
    assert "latest-content" in "".join(roots[0][1].itertext())
    assert layout_lint._header_root(raw) is not None

    # DTD inside section/header must raise HwpxSecurityError (not be swallowed by except ValueError)
    dtd_section = b'<?xml version="1.0"?><!DOCTYPE foo><hs:sec/>'
    raw_dtd = _zip_from_pairs(
        [
            ("mimetype", b"application/hwp+zip"),
            ("Contents/section0.xml", dtd_section),
            ("Contents/header.xml", dtd_section),
        ]
    )
    with pytest.raises(HwpxSecurityError, match="DTD"):
        layout_lint._section_roots(raw_dtd)
    with pytest.raises(HwpxSecurityError, match="DTD"):
        layout_lint._header_root(raw_dtd)

    # Cumulative uncompressed size limit enforced in _section_roots
    big_sections = _zip_from_pairs(
        [
            ("mimetype", b"application/hwp+zip"),
            ("Contents/section0.xml", _minimal_section_xml("A" * 3000)),
            ("Contents/section1.xml", _minimal_section_xml("B" * 3000)),
        ]
    )
    monkeypatch.setattr(security, "MAX_ZIP_TOTAL_UNCOMPRESSED_BYTES", 4000)
    with pytest.raises(HwpxSecurityError, match="total uncompressed size limit"):
        layout_lint._section_roots(big_sections)


# ---------------------------------------------------------------------------
# M-04: guard_zip_file MAX_ZIP_ENTRIES bypass via empty directory entries
# ---------------------------------------------------------------------------


def test_m04_guard_zip_file_counts_empty_directory_entries() -> None:
    buf = io.BytesIO()
    with ZipFile(buf, "w", compression=ZIP_STORED) as zf:
        for i in range(10):
            zf.writestr(f"dir{i}/", b"")
        zf.writestr("mimetype", b"application/hwp+zip")

    with ZipFile(io.BytesIO(buf.getvalue()), "r") as zf:
        with pytest.raises(HwpxSecurityError, match="too many entries"):
            guard_zip_file(zf, limits=ZipGuardLimits(max_entries=5))


# ---------------------------------------------------------------------------
# M-05: Unbounded recursion (RecursionError DoS) in equation parsers
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "script",
    [
        "sqrt " * (MAX_GROUP_DEPTH + 10) + "x",
        "hat " * (MAX_GROUP_DEPTH + 10) + "x",
        "binom " * (MAX_GROUP_DEPTH + 10) + "a b",
        "LEFT ( " * (MAX_GROUP_DEPTH + 10) + "x" + " RIGHT )" * (MAX_GROUP_DEPTH + 10),
        "matrix { " * (MAX_GROUP_DEPTH + 10) + "x" + " }" * (MAX_GROUP_DEPTH + 10),
    ],
)
def test_m05_eqedit_and_measure_enforce_depth_across_prefix_and_group_recursion(script: str) -> None:
    with pytest.raises(EquationConversionError, match="nesting depth exceeded"):
        eqedit_to_latex(script)

    with pytest.raises(EquationConversionError, match="nesting depth exceeded"):
        _Measurer(_tokenize(script)).sequence(0)

    # Public measure_equation() catches it cleanly and returns the too-deep fallback
    size = measure_equation(script)
    assert size.fallback == "too-deep"
    assert size.estimated is True


@pytest.mark.parametrize(
    "latex",
    [
        r"\sqrt " * (MAX_GROUP_DEPTH + 10) + "x",
        r"\hat " * (MAX_GROUP_DEPTH + 10) + "x",
        r"\frac " * (MAX_GROUP_DEPTH + 10) + "1 2",
        r"\begin{matrix} " * (MAX_GROUP_DEPTH + 10) + "x" + r" \end{matrix}" * (MAX_GROUP_DEPTH + 10),
    ],
)
def test_m05_latex_authoring_enforces_depth_across_prefix_and_env_recursion(latex: str) -> None:
    with pytest.raises(EquationConversionError, match="nesting depth exceeded"):
        latex_to_eqedit(latex)


# ---------------------------------------------------------------------------
# M-06: Symlink following in pack_hwpx (archive_cli.py)
# ---------------------------------------------------------------------------


def test_m06_pack_hwpx_rejects_symlinks(tmp_path: Path) -> None:
    secret = tmp_path / "secret.txt"
    secret.write_text("top-secret", encoding="utf-8")

    # 1. Symlinked part inside input directory
    in_dir1 = tmp_path / "doc1"
    in_dir1.mkdir()
    (in_dir1 / "mimetype").write_bytes(b"application/hwp+zip")
    (in_dir1 / "Contents").mkdir()
    os.symlink(secret, in_dir1 / "Contents" / "leak.xml")

    with pytest.raises(HwpxSecurityError, match="symlink"):
        archive_cli.pack_hwpx(in_dir1, tmp_path / "out1.hwpx")

    # 2. Symlinked mimetype file
    in_dir2 = tmp_path / "doc2"
    in_dir2.mkdir()
    os.symlink(secret, in_dir2 / "mimetype")

    with pytest.raises(HwpxSecurityError, match="symlink"):
        archive_cli.pack_hwpx(in_dir2, tmp_path / "out2.hwpx")


# ---------------------------------------------------------------------------
# M-07: _guard_zip_name rejects NUL bytes and empty / "." member names
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("bad_name", ["", ".", "./", "a\x00b", "Contents/section0.xml\x00.txt"])
def test_m07_guard_zip_name_rejects_nul_empty_and_dot(bad_name: str) -> None:
    with pytest.raises(HwpxSecurityError, match="unsafe ZIP member path"):
        _guard_zip_name(bad_name)


# ---------------------------------------------------------------------------
# L-02: Quadratic O(N^2) string slicing eliminated in FormObject parser
# ---------------------------------------------------------------------------


def test_l02_form_object_decode_linear_time_with_many_spaces_and_sets() -> None:
    # Many spaces and many sets/items should parse in linear time
    items_body = (" " * 5000) + "".join(f"k{i}:int:{i} " for i in range(1000)) + "w:wstring:5:hello "
    set_text = f"s0:set:{len(items_body)}:{items_body} " + "".join(
        f"s{i}:set:7:a:int:1 " for i in range(1, 500)
    )
    payload = Builder().u32(0x2B636274).u32(0x2B636274).u32(len(set_text)).wstr(set_text).bytes()

    t0 = time.monotonic()
    form = FormObject.decode(payload)
    elapsed = time.monotonic() - t0

    assert len(form.sets) == 500
    assert len(form.sets[0][1]) == 1001
    assert form.sets[0][1][0] == ("k0", "int", "0")
    assert form.sets[0][1][-1] == ("w", "wstring", "hello")
    assert elapsed < 2.0


# ---------------------------------------------------------------------------
# L-03: Duplicate ZIP entries deduplicated in archive_cli.py:unpack_hwpx
# ---------------------------------------------------------------------------


def test_l03_unpack_hwpx_deduplicates_duplicate_zip_entries_last_entry_wins(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    raw = _zip_from_pairs(
        [
            ("mimetype", b"application/hwp+zip"),
            ("Contents/section0.xml", _minimal_section_xml("first")),
            ("Contents/section0.xml", _minimal_section_xml("second")),
            ("Contents/section0.xml", _minimal_section_xml("final")),
        ]
    )
    src = tmp_path / "dup.hwpx"
    src.write_bytes(raw)
    out_dir = tmp_path / "unpacked"

    read_calls: list[str] = []
    real_read_member = archive_cli.read_member

    def _counting_read(zf, member, *, limit=security.MAX_ZIP_MEMBER_BYTES):
        read_calls.append(member.filename if isinstance(member, ZipInfo) else member)
        return real_read_member(zf, member, limit=limit)

    monkeypatch.setattr(archive_cli, "read_member", _counting_read)

    result = archive_cli.unpack_hwpx(src, out_dir)
    assert read_calls.count("Contents/section0.xml") == 1
    assert len([e for e in result.entries if e.path == "Contents/section0.xml"]) == 1
    assert b"final" in (out_dir / "Contents" / "section0.xml").read_bytes()
