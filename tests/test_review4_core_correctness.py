# SPDX-License-Identifier: Apache-2.0
"""Regression tests for Round-4 core correctness & table/patch integrity fixes."""

from __future__ import annotations

import io
import re
import zipfile

from lxml import etree

from hwpx import HwpxDocument
from hwpx.body_patch import apply_body_ops, direct_paragraph_spans
from hwpx.opc.security import (
    _SharedReadZipFile,
    is_known_well_formed,
    note_well_formed,
)
from hwpx.table_patch import (
    _charpr_height,
    _materialize_charpr,
    apply_table_ops,
)

SECTION = "Contents/section0.xml"
HP = "{http://www.hancom.co.kr/hwpml/2011/paragraph}"


def test_materialize_charpr_handles_self_closing_without_duplicating_following() -> None:
    header = (
        b'<hh:head xmlns:hh="http://www.hancom.co.kr/hwpml/2011/head">'
        b'<hh:refList><hh:charProperties itemCnt="2">'
        b'<hh:charPr id="0" height="1000" textColor="#000000"/>'
        b'<hh:charPr id="1" height="1200"><hh:bold/></hh:charPr>'
        b"</hh:charProperties></hh:refList></hh:head>"
    )
    updated, new_id = _materialize_charpr(header, "0", 800, {})
    assert new_id == "2"
    root = etree.fromstring(updated)
    ids = [el.get("id") for el in root.iter("{http://www.hancom.co.kr/hwpml/2011/head}charPr")]
    assert ids == ["0", "1", "2"]
    assert root.find(".//{http://www.hancom.co.kr/hwpml/2011/head}charProperties").get("itemCnt") == "3"


def test_materialize_charpr_inserts_height_when_missing() -> None:
    header = (
        b'<hh:head xmlns:hh="http://www.hancom.co.kr/hwpml/2011/head">'
        b'<hh:refList><hh:charProperties itemCnt="1">'
        b'<hh:charPr id="0" textColor="#000000"/>'
        b"</hh:charProperties></hh:refList></hh:head>"
    )
    updated, new_id = _materialize_charpr(header, "0", 750, {})
    assert new_id == "1"
    root = etree.fromstring(updated)
    cloned = next(
        el for el in root.iter("{http://www.hancom.co.kr/hwpml/2011/head}charPr") if el.get("id") == "1"
    )
    assert cloned.get("height") == "750"


def test_charpr_height_reads_regardless_of_attribute_order() -> None:
    header = b'<hh:charProperties><hh:charPr height="1100" id="7"/></hh:charProperties>'
    assert _charpr_height(header, "7") == 1100


def test_body_patch_handles_self_closing_paragraphs() -> None:
    doc = HwpxDocument.new()
    doc.add_paragraph("first")
    doc.add_paragraph("second")
    doc.add_paragraph("third")
    raw = doc.to_bytes()

    with zipfile.ZipFile(io.BytesIO(raw), "r") as zin:
        sec_xml = zin.read(SECTION).decode("utf-8")
    # Convert middle paragraph ("second") to a self-closing <hp:p .../>
    sec_xml, replaced = re.subn(
        r"(<hp:p\b[^>]*?)>(?:(?!</hp:p>).)*?<hp:t>second</hp:t>(?:(?!</hp:p>).)*?</hp:p>",
        r"\1/>",
        sec_xml,
        count=1,
        flags=re.DOTALL,
    )
    assert replaced == 1
    etree.fromstring(sec_xml.encode("utf-8"))
    buf = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(raw), "r") as zin, zipfile.ZipFile(buf, "w") as zout:
        for info in zin.infolist():
            zout.writestr(info, sec_xml.encode("utf-8") if info.filename == SECTION else zin.read(info.filename))
    modified = buf.getvalue()

    spans = direct_paragraph_spans(sec_xml)
    assert len(spans) == 3  # first + self-closing + third
    res = apply_body_ops(
        modified,
        [{"op": "replace_text", "find": "third", "replace": "UPDATED"}],
    )
    assert res.ok
    with zipfile.ZipFile(io.BytesIO(res.data), "r") as zcheck:
        assert "UPDATED" in zcheck.read(SECTION).decode("utf-8")

    # Deleting the last paragraph (after self-closing) must work without losing index alignment.
    res_del = apply_body_ops(modified, [{"op": "delete_paragraph", "index": len(spans) - 1}])
    assert res_del.ok


def test_body_patch_ignores_comment_and_cdata_paragraph_tokens() -> None:
    xml = (
        '<hs:sec><!-- <hp:p id="9"> --><hp:p id="1"><hp:run><hp:t>ok</hp:t></hp:run></hp:p>'
        "<![CDATA[</hp:p>]]><hp:p id=\"2\"/></hs:sec>"
    )
    spans = direct_paragraph_spans(xml)
    assert [xml[a:b] for a, b in spans] == [
        '<hp:p id="1"><hp:run><hp:t>ok</hp:t></hp:run></hp:p>',
        '<hp:p id="2"/>',
    ]


def test_clone_count_limits_reject_excessive_clones_before_allocation() -> None:
    doc = HwpxDocument.new()
    doc.add_paragraph("row_anchor")
    tbl = doc.add_table(rows=1, cols=1)
    tbl.set_cell_text(0, 0, "A")
    raw = doc.to_bytes()

    body_res = apply_body_ops(
        raw,
        [{"op": "insert_paragraph_by_clone", "ref_index": 1, "count": 100_000}],
    )
    assert not body_res.ok
    assert body_res.skipped and "exceeds maximum" in body_res.skipped[0]["status"]

    tbl_res = apply_table_ops(
        raw,
        [{"op": "insert_row_by_clone", "table_index": 0, "ref_row": 0, "count": 1_000_000}],
    )
    assert not tbl_res.ok
    assert tbl_res.skipped

    col_res = apply_table_ops(
        raw,
        [{"op": "insert_column_by_clone", "table_index": 0, "ref_col": 0, "count": 1_000_000}],
    )
    assert not col_res.ok
    assert col_res.skipped

    clone_tbl_res = apply_table_ops(
        raw,
        [{"op": "clone_table", "table_index": 0, "count": 100_000}],
    )
    assert not clone_tbl_res.ok
    assert clone_tbl_res.skipped


def test_package_snapshot_rollback_undoes_in_place_manifest_tree_mutations() -> None:
    doc = HwpxDocument.new()
    pkg = doc.package
    manifest_el = pkg.manifest_tree()
    before_count = len(list(manifest_el.find("{http://www.idpf.org/2007/opf/}manifest")))
    before_version = pkg._version.get("major")

    snap = pkg._snapshot_state()
    manifest_sub = manifest_el.find("{http://www.idpf.org/2007/opf/}manifest")
    extra = manifest_sub.makeelement("{http://www.idpf.org/2007/opf/}item", {"id": "mutated", "href": "Contents/extra.xml", "media-type": "application/xml"})
    manifest_sub.append(extra)
    pkg._version.set("major", "99")

    pkg._restore_state(snap)
    restored_manifest = pkg.manifest_tree().find("{http://www.idpf.org/2007/opf/}manifest")
    assert len(list(restored_manifest)) == before_count
    assert pkg._version.get("major") == before_version


def test_table_clone_refuses_memogroup_memo_without_inline_sublist() -> None:
    doc = HwpxDocument.new()
    tbl = doc.add_table(rows=1, cols=1)
    tbl.set_cell_text(0, 0, "placeholder")
    raw = doc.to_bytes()

    memo_without_sublist = (
        '<hp:ctrl><hp:fieldBegin id="30" type="MEMO" name="" editable="1" dirty="0" zorder="1" fieldid="111">'
        '<hp:parameters cnt="2" name="">'
        '<hp:stringParam name="ID">memo1</hp:stringParam>'
        '<hp:integerParam name="Number">1</hp:integerParam>'
        "</hp:parameters></hp:fieldBegin></hp:ctrl>"
        "<hp:t>target</hp:t>"
        '<hp:ctrl><hp:fieldEnd beginIDRef="30" fieldid="111"/></hp:ctrl>'
    )
    with zipfile.ZipFile(io.BytesIO(raw), "r") as zin:
        sec_xml = zin.read(SECTION).decode("utf-8")
    sec_xml = sec_xml.replace("<hp:t>placeholder</hp:t>", memo_without_sublist, 1)
    buf = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(raw), "r") as zin, zipfile.ZipFile(buf, "w") as zout:
        for info in zin.infolist():
            zout.writestr(info, sec_xml.encode("utf-8") if info.filename == SECTION else zin.read(info.filename))

    res = apply_table_ops(
        buf.getvalue(),
        [{"op": "insert_row_by_clone", "table_index": 0, "ref_row": 0, "count": 1}],
    )
    assert not res.ok
    assert "memogroup memo" in str(res.skipped)


def test_shared_read_zip_file_separates_duplicate_entry_names_by_offset() -> None:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zout:
        zout.writestr("dup.xml", b"<a/>")
        zout.writestr("dup.xml", b"<b/>")
    raw = buf.getvalue()

    shared = _SharedReadZipFile(raw, {}, set())
    infos = shared.infolist()
    assert len(infos) == 2
    assert shared.shared_payload(infos[0]) == b"<a/>"
    assert shared.shared_payload(infos[1]) == b"<b/>"
    note_well_formed(shared, infos[0])
    assert is_known_well_formed(shared, infos[0])
    assert not is_known_well_formed(shared, infos[1])
    assert not is_known_well_formed(shared, "missing.xml")
