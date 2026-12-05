# SPDX-License-Identifier: Apache-2.0
"""Round-2 security & parser hardening regression tests (H-01..H-04, M-01..M-04, L-01..L-02)."""

from __future__ import annotations

import io
import struct
import zipfile
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

import pytest
from hwpx import HwpxDocument, body_patch, mutation_report, table_patch
from hwpx.errors import Hwp5Error
from hwpx.hwp5 import cfb, controls, docinfo as di, records as rec, section_xml, summary
from hwpx.hwp5.binary import Builder, Cursor
from hwpx.hwp5.cfb import (
    ENDOFCHAIN,
    MAX_STORAGE_DEPTH,
    NOSTREAM,
    TYPE_ROOT,
    TYPE_STORAGE,
    TYPE_STREAM,
    CompoundFile,
    build_compound_file,
)
from hwpx.hwp5.controls import MAX_PARAM_DEPTH, PIT_ARRAY, PIT_SET, FormObject, ParameterSet
from hwpx.hwp5.fileheader import FileHeader
from hwpx.hwp5.package import convert
from hwpx.hwp5.records import MAX_RECORD_DEPTH, Record, parse_records, serialize_records
from hwpx.opc import security
from hwpx.opc.relationships import parse_manifest_relationships
from hwpx.opc.security import HwpxSecurityError, ZipGuardLimits, read_zip_members
from hwpx.oxml.schema import load_schema
from hwpx.tools import exporter, idempotence, ir_equality, package_validator
from hwpx.tools.recover import RecoverError, recover_entries
from hwpx.tools.repair import _read_entries
from hwpx.tools.text_extractor import TextExtractor
from lxml import etree


def _minimal_section_xml(text: str) -> bytes:
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<hs:sec xmlns:hs="http://www.hancom.co.kr/hwpml/2011/section" '
        'xmlns:hp="http://www.hancom.co.kr/hwpml/2011/paragraph">'
        f"<hp:p><hp:run><hp:t>{text}</hp:t></hp:run></hp:p>"
        "</hs:sec>"
    ).encode("utf-8")


def _zip_from_pairs(pairs: list[tuple[str, bytes]]) -> bytes:
    buf = io.BytesIO()
    with ZipFile(buf, "w", compression=ZIP_DEFLATED) as zf:
        for name, data in pairs:
            zf.writestr(name, data)
    return buf.getvalue()


def _base_hwpx_bytes() -> bytes:
    doc = HwpxDocument.new()
    doc.add_paragraph("hello")
    return doc.to_bytes()


# ---------------------------------------------------------------------------
# H-01: Duplicate ZIP entry amplification
# ---------------------------------------------------------------------------


def test_h01_duplicate_zip_entries_deduplicated_with_last_entry_semantics(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sec_small = _minimal_section_xml("old")
    sec_final = _minimal_section_xml("final-" + ("X" * 2048))
    pairs = [("mimetype", b"application/hwp+zip")]
    for _ in range(30):
        pairs.append(("Contents/section0.xml", sec_small))
    pairs.append(("Contents/section0.xml", sec_final))
    raw = _zip_from_pairs(pairs)

    # exporter._section_xmls returns 1 section with last entry content
    sections = exporter._section_xmls(raw)
    assert len(sections) == 1
    assert "final-" in "".join(sections[0].itertext())

    # TextExtractor yields 1 section with last entry content
    with TextExtractor(io.BytesIO(raw)) as extractor:
        extracted = list(extractor.iter_sections())
    assert len(extracted) == 1
    assert "final-" in "".join(extracted[0].element.itertext())

    # ir_equality.project_document projects 1 section with last entry content
    proj = ir_equality.project_document(raw)
    assert len(proj) == 1
    assert "final-" in str(proj[0])

    # package_validator._parse_all_xml reads each unique name only once
    read_calls: list[str] = []
    real_safe_read = package_validator._safe_read

    def _counting_safe_read(zf: ZipFile, part_name: str, *, limit: int = security.MAX_ZIP_MEMBER_BYTES):
        read_calls.append(part_name)
        return real_safe_read(zf, part_name, limit=limit)

    monkeypatch.setattr(package_validator, "_safe_read", _counting_safe_read)
    with ZipFile(io.BytesIO(raw), "r") as zf:
        names = [info.filename for info in zf.infolist() if not info.is_dir()]
        issues: list[package_validator.PackageValidationIssue] = []
        roots = package_validator._parse_all_xml(zf, names, issues)
    assert read_calls.count("Contents/section0.xml") == 1
    assert "final-" in "".join(roots["Contents/section0.xml"].itertext())


# ---------------------------------------------------------------------------
# H-02: Cumulative uncompressed size cap & per-entry overshoot prevention
# ---------------------------------------------------------------------------


def test_h02_read_zip_members_repair_and_recover_prevent_per_entry_overshoot(
    tmp_path: Path,
) -> None:
    raw = _zip_from_pairs(
        [
            ("mimetype", b"application/hwp+zip"),
            ("Contents/a.bin", b"A" * 3000),
            ("Contents/b.bin", b"B" * 3000),
        ]
    )
    limits = ZipGuardLimits(max_member_bytes=4096, max_total_uncompressed_bytes=4500)
    with ZipFile(io.BytesIO(raw), "r") as zf:
        with pytest.raises(HwpxSecurityError, match="total uncompressed size limit"):
            read_zip_members(zf, limits=limits)

    src = tmp_path / "overshoot.hwpx"
    src.write_bytes(raw)
    with pytest.raises(ValueError, match="max_total_size"):
        _read_entries(src, max_entry_size=4096, max_total_size=4500)

    with pytest.raises(RecoverError, match="max_total_size"):
        recover_entries(src, max_entry_size=4096, max_total_size=4500)


def test_h02_multi_member_readers_enforce_cumulative_cap(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sec0 = _minimal_section_xml("A" * 2500)
    sec1 = _minimal_section_xml("B" * 2500)
    header = b'<?xml version="1.0" encoding="UTF-8"?><hh:head xmlns:hh="http://www.hancom.co.kr/hwpml/2011/head"/>'
    raw = _zip_from_pairs(
        [
            ("mimetype", b"application/hwp+zip"),
            ("Contents/header.xml", header),
            ("Contents/section0.xml", sec0),
            ("Contents/section1.xml", sec1),
        ]
    )

    monkeypatch.setattr(security, "MAX_ZIP_TOTAL_UNCOMPRESSED_BYTES", 3500)

    with pytest.raises(HwpxSecurityError, match="total uncompressed size limit"):
        exporter._section_xmls(raw)

    with pytest.raises(HwpxSecurityError, match="total uncompressed size limit"):
        with TextExtractor(io.BytesIO(raw)) as extractor:
            list(extractor.iter_sections())

    with pytest.raises(HwpxSecurityError, match="total uncompressed size limit"):
        ir_equality.project_document(raw)

    with pytest.raises(HwpxSecurityError, match="total uncompressed size limit"):
        idempotence.check_idempotent_pair(raw, raw)

    with pytest.raises(HwpxSecurityError, match="total uncompressed size limit"):
        mutation_report.read_archive_members(raw)

    with pytest.raises(HwpxSecurityError, match="total uncompressed size limit"):
        table_patch._sections(raw)

    with pytest.raises(HwpxSecurityError, match="total uncompressed size limit"):
        table_patch.resolve_cell_target(raw, {"tableIndex": 0, "row": 0, "col": 0})

    with pytest.raises(HwpxSecurityError, match="total uncompressed size limit"):
        body_patch.apply_body_ops(raw, [])

    with pytest.raises(HwpxSecurityError, match="total uncompressed size limit"):
        body_patch.recolor_runs_by_color(raw, from_hexes=["#0000FF"], to_color="#000000")

    with pytest.raises(HwpxSecurityError, match="total uncompressed size limit"):
        body_patch.strip_runs_by_color(raw, hex_colors=["#0000FF"])


# ---------------------------------------------------------------------------
# H-03: Manifest <opf:spine> duplicate itemref amplification DoS
# ---------------------------------------------------------------------------


def test_h03_duplicate_spine_itemrefs_deduplicated_in_relationships_open_and_extractor() -> None:
    manifest_xml = (
        '<opf:package xmlns:opf="http://www.idpf.org/2007/opf/">'
        "<opf:manifest>"
        '<opf:item id="header" href="Contents/header.xml" media-type="application/xml"/>'
        '<opf:item id="section0" href="Contents/section0.xml" media-type="application/xml"/>'
        "</opf:manifest>"
        "<opf:spine>"
        '<opf:itemref idref="header"/>'
        '<opf:itemref idref="header"/>'
        + ('<opf:itemref idref="section0"/>' * 500)
        + "</opf:spine>"
        "</opf:package>"
    ).encode("utf-8")

    rel = parse_manifest_relationships(
        etree.fromstring(manifest_xml),
        "Contents/content.hpf",
        known_parts=["Contents/header.xml", "Contents/section0.xml"],
    )
    assert rel.spine_paths == ("Contents/header.xml", "Contents/section0.xml")
    assert rel.spine_ids == ("header", "section0")

    # Replace Contents/content.hpf in a real HWPX with 500 duplicate itemrefs
    base = _base_hwpx_bytes()
    out_buf = io.BytesIO()
    with ZipFile(io.BytesIO(base), "r") as zin, ZipFile(out_buf, "w", compression=ZIP_DEFLATED) as zout:
        for info in zin.infolist():
            data = zin.read(info)
            if info.filename == "Contents/content.hpf":
                text = data.decode("utf-8")
                text = text.replace(
                    '<opf:itemref idref="section0"/>',
                    '<opf:itemref idref="section0"/>' * 500,
                )
                data = text.encode("utf-8")
            zout.writestr(info, data)
    amplified = out_buf.getvalue()

    doc = HwpxDocument.open(io.BytesIO(amplified))
    try:
        assert len(doc.sections) == 1
        assert len(doc._package.header_paths()) == 1
    finally:
        doc.close()

    with TextExtractor(io.BytesIO(amplified)) as extractor:
        assert len(list(extractor.iter_sections())) == 1


# ---------------------------------------------------------------------------
# H-04: CFB storage nesting depth limit
# ---------------------------------------------------------------------------


def _build_deep_storage_cfb(depth: int) -> bytes:
    """Build a minimal v3 CFB with a chain of *depth* nested TYPE_STORAGE entries."""
    sector_size = 512
    # Directory entries: 0 = Root Entry, 1..depth = nested storages, depth+1 = leaf stream
    num_entries = depth + 2
    dir_sectors = (num_entries * 128 + sector_size - 1) // sector_size
    fat_sectors = 1
    # Sector layout: 0 = FAT, 1..dir_sectors = directory
    header = bytearray(sector_size)
    header[0:8] = cfb.SIGNATURE
    struct.pack_into("<H", header, 0x18, 0x003E)  # minor
    struct.pack_into("<H", header, 0x1A, 3)  # major v3
    struct.pack_into("<H", header, 0x1C, 0xFFFE)  # byte order
    struct.pack_into("<H", header, 0x1E, 9)  # sector shift = 512
    struct.pack_into("<H", header, 0x20, 6)  # mini sector shift = 64
    struct.pack_into("<I", header, 0x2C, fat_sectors)
    struct.pack_into("<I", header, 0x30, 1)  # first directory sector = 1
    struct.pack_into("<I", header, 0x38, 4096)  # mini cutoff
    struct.pack_into("<I", header, 0x3C, ENDOFCHAIN)  # first minifat
    struct.pack_into("<I", header, 0x40, 0)  # minifat count
    struct.pack_into("<I", header, 0x44, ENDOFCHAIN)  # first difat
    struct.pack_into("<I", header, 0x48, 0)  # difat count
    difat = [cfb.FREESECT] * 109
    difat[0] = 0
    struct.pack_into("<109I", header, 0x4C, *difat)

    fat = [cfb.FREESECT] * 128
    fat[0] = cfb.FATSECT
    for i in range(dir_sectors):
        fat[1 + i] = (1 + i + 1) if (i + 1 < dir_sectors) else ENDOFCHAIN
    fat_bytes = struct.pack("<128I", *fat)

    dir_bytes = bytearray(dir_sectors * sector_size)

    def _pack_entry(sid: int, name: str, kind: int, child: int) -> None:
        encoded = name.encode("utf-16-le") + b"\x00\x00"
        raw_name = encoded.ljust(64, b"\x00")
        cfb._DIRENT.pack_into(
            dir_bytes,
            sid * 128,
            raw_name,
            len(encoded),
            kind,
            1,  # black
            NOSTREAM,
            NOSTREAM,
            child,
            b"\x00" * 16,
            0,
            0,
            0,
            ENDOFCHAIN,
            0,
        )

    _pack_entry(0, "Root Entry", TYPE_ROOT, 1)
    for sid in range(1, depth + 1):
        _pack_entry(sid, f"S{sid}", TYPE_STORAGE, sid + 1)
    _pack_entry(depth + 1, "Leaf", TYPE_STREAM, NOSTREAM)

    return bytes(header) + fat_bytes + bytes(dir_bytes)


def test_h04_cfb_rejects_excessive_storage_nesting_depth() -> None:
    deep_raw = _build_deep_storage_cfb(MAX_STORAGE_DEPTH + 1)
    with pytest.raises(Hwp5Error) as excinfo:
        CompoundFile(deep_raw)
    assert excinfo.value.code == "hwp5-limit-exceeded"


# ---------------------------------------------------------------------------
# M-01: Unhardened XML parsing in add_chart and load_schema
# ---------------------------------------------------------------------------


def test_m01_add_chart_rejects_doctype_and_load_schema_disables_entities(tmp_path: Path) -> None:
    doc = HwpxDocument.new()
    xxe_chart = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<!DOCTYPE foo [<!ENTITY xxe "boom">]>'
        '<c:chartSpace xmlns:c="http://schemas.openxmlformats.org/drawingml/2006/chart">'
        "<c:chart/>"
        "</c:chartSpace>"
    )
    with pytest.raises(HwpxSecurityError, match="DTD/entity"):
        doc.shapes.add_chart(xxe_chart)

    # Verify load_schema does not resolve external/internal entities
    secret = tmp_path / "secret.txt"
    secret.write_text("TOP_SECRET_VALUE", encoding="utf-8")
    xsd_path = tmp_path / "evil.xsd"
    xsd_path.write_text(
        '<?xml version="1.0" encoding="UTF-8"?>'
        f'<!DOCTYPE xs:schema [<!ENTITY ext SYSTEM "{secret.as_uri()}">]>'
        '<xs:schema xmlns:xs="http://www.w3.org/2001/XMLSchema">'
        '<xs:annotation><xs:documentation>&ext;</xs:documentation></xs:annotation>'
        '<xs:element name="root" type="xs:string"/>'
        "</xs:schema>",
        encoding="utf-8",
    )
    schema = load_schema(xsd_path)
    assert schema.validate(etree.fromstring(b"<root>ok</root>"))


# ---------------------------------------------------------------------------
# M-02: Unsanitized HWP5 BIN_DATA extension & CFB entry names
# ---------------------------------------------------------------------------


def test_m02_cfb_rejects_slash_and_nul_in_entry_names() -> None:
    base = bytearray(build_compound_file([("StreamA", b"hello")]))
    target = "StreamA".encode("utf-16-le")
    idx = base.index(target)

    with_slash = bytearray(base)
    with_slash[idx : idx + len(target)] = "Bad/Dir".encode("utf-16-le")
    with pytest.raises(Hwp5Error) as exc_slash:
        CompoundFile(bytes(with_slash))
    assert exc_slash.value.code == "hwp5-damaged"

    with_nul = bytearray(base)
    with_nul[idx : idx + len(target)] = "Bad\x00Dir".encode("utf-16-le")
    with pytest.raises(Hwp5Error) as exc_nul:
        CompoundFile(bytes(with_nul))
    assert exc_nul.value.code == "hwp5-damaged"


def test_m02_hwp5_bin_data_extension_sanitized() -> None:
    # Build a minimal HWP5 document with a malicious BIN_DATA extension ("..evil")
    # Note: stream in BinData is named "BIN0001...evil" (valid CFB name without '/',
    # but invalid extension for HWPX Zip entry).
    doc_props = struct.pack("<HHHHHHIIIIII", 1, 1, 1, 1, 1, 1, 0, 0, 0, 0, 0, 0)
    id_mappings = struct.pack("<18i", 1, *([0] * 17))
    malicious_ext = "..evil"
    bin_item = di.BinDataItem(di.BIN_EMBEDDING, bin_id=1, extension=malicious_ext)
    docinfo_records = [
        Record(rec.DOCUMENT_PROPERTIES, 0, doc_props),
        Record(rec.ID_MAPPINGS, 0, id_mappings),
        Record(rec.BIN_DATA, 1, bin_item.encode()),
    ]
    para_header = struct.pack("<IIHHIIHH", 0x80000000, 0, 0, 0, 0, 0, 0, 0)
    section_records = [Record(rec.PARA_HEADER, 0, para_header)]
    raw_hwp = build_compound_file(
        [
            ("FileHeader", FileHeader((5, 1, 1, 0), 1).to_bytes()),
            ("DocInfo", rec.deflate(serialize_records(docinfo_records))),
            ("BodyText/Section0", rec.deflate(serialize_records(section_records))),
            (f"BinData/BIN0001.{malicious_ext}", rec.deflate(b"\x89PNG\r\n\x1a\n")),
        ]
    )
    converted = convert(raw_hwp)
    assert "BinData/image1.bin" in converted.files
    assert all(".." not in name for name in converted.files)


# ---------------------------------------------------------------------------
# M-03: recover_entries rejects unsafe ZIP paths
# ---------------------------------------------------------------------------


def test_m03_recover_entries_rejects_path_traversal_and_absolute_paths(tmp_path: Path) -> None:
    for unsafe_name in ("../evil.xml", "/etc/passwd", "C:/windows/evil.xml"):
        buf = io.BytesIO()
        with ZipFile(buf, "w", compression=ZIP_DEFLATED) as zf:
            zf.writestr(unsafe_name, b"boom")
        path = tmp_path / f"unsafe_{abs(hash(unsafe_name))}.hwpx"
        path.write_bytes(buf.getvalue())
        with pytest.raises(RecoverError, match="unsafe ZIP member path"):
            recover_entries(path)


# ---------------------------------------------------------------------------
# M-04: Bounded recursion in ParameterSet.read and parse_records
# ---------------------------------------------------------------------------


def test_m04_parameter_set_and_records_enforce_recursion_depth() -> None:
    # Nested PIT_SET deeper than MAX_PARAM_DEPTH
    b = Builder()
    for _ in range(MAX_PARAM_DEPTH + 5):
        b.u16(1).i16(1).u16(0)  # set_id=1, count=1, reserved=0
        b.u16(1).u16(PIT_SET)  # item_id=1, kind=PIT_SET
    b.u16(1).i16(0).u16(0)  # innermost empty set
    payload = b.bytes()

    with pytest.raises(Hwp5Error) as exc_set:
        ParameterSet.read(Cursor(payload, "CTRL_DATA"))
    assert exc_set.value.code == "hwp5-limit-exceeded"
    assert ParameterSet.decode(payload) is None

    # Nested PIT_ARRAY deeper than MAX_PARAM_DEPTH
    ba = Builder()
    ba.u16(1).i16(1).u16(0).u16(1).u16(PIT_ARRAY)
    for _ in range(MAX_PARAM_DEPTH + 5):
        ba.u16(1).u16(0).u16(PIT_ARRAY)
    ba.u16(0).u16(0)
    with pytest.raises(Hwp5Error) as exc_arr:
        ParameterSet.read(Cursor(ba.bytes(), "CTRL_DATA"))
    assert exc_arr.value.code == "hwp5-limit-exceeded"

    # Deeply nested records deeper than MAX_RECORD_DEPTH
    deep_records = [Record(rec.PARA_HEADER, level, b"") for level in range(MAX_RECORD_DEPTH + 2)]
    raw_records = serialize_records(deep_records)
    with pytest.raises(Hwp5Error) as exc_rec:
        parse_records(raw_records, "BodyText/Section0")
    assert exc_rec.value.code == "hwp5-limit-exceeded"


# ---------------------------------------------------------------------------
# L-01: filetime_text overflow & FormObject / _command_values malformed inputs
# ---------------------------------------------------------------------------


def test_l01_filetime_text_overflow_and_form_command_non_ascii_digits() -> None:
    assert summary.filetime_text(0) == ""
    assert summary.filetime_text(10**30) == ""
    assert summary.filetime_text(-(10**30)) == ""

    # FormObject.decode with non-ASCII superscript digit "²"
    def _form_payload(text: str) -> bytes:
        return Builder().u32(0x2B636274).u32(0x2B636274).u32(len(text)).wstr(text).bytes()

    for bad_text in (
        "NoColonsAtAll",
        "SetA:set:²:body",
        "SetA:set:999:short",
        "SetA:set:10:baditem123",
        "SetA:set:14:k:wstring:²:ab",
        "SetA:set:15:k:wstring:99:ab",
    ):
        with pytest.raises(Hwp5Error) as excinfo:
            FormObject.decode(_form_payload(bad_text))
        assert excinfo.value.code == "hwp5-damaged"

    # section_xml._command_values with non-ASCII superscript digit "²"
    assert section_xml._command_values("Kind:set:1:Key:wstring:²:val") == {}
    assert section_xml._command_values("Kind:set:1:Key:wstring:no_colon") == {}
    assert section_xml._command_values("Kind:set:1:Key:wstring:3:abc") == {"Key": "abc"}


# ---------------------------------------------------------------------------
# L-02: Cursor._take rejects negative size
# ---------------------------------------------------------------------------


def test_l02_cursor_rejects_negative_size() -> None:
    c = Cursor(b"abcdef", "TEST")
    assert c.raw(2) == b"ab"
    with pytest.raises(Hwp5Error) as excinfo:
        c.raw(-2)
    assert excinfo.value.code == "hwp5-damaged"
    assert c.pos == 2
