# SPDX-License-Identifier: Apache-2.0
"""Regression tests for Round-2 core correctness fixes (H-05..H-07, M-05..M-08, L-03)."""

from __future__ import annotations

import io
import re
import xml.etree.ElementTree as ET
import zipfile

import pytest
from hwpx import HwpxDocument
from hwpx.body_patch import (
    _materialize_restyled_charpr,
    apply_body_ops,
    recolor_runs_by_color,
)
from hwpx.errors import HwpxValueError
from hwpx.opc.package import HwpxPackage, HwpxStructureError
from hwpx.oxml.table_merge import _shift_cell_zones, collapse_merged_grid
from hwpx.patch import ParagraphTextPatch, paragraph_patch
from hwpx.table_patch import _collapse_zone_line
from hwpx.tools.document_merge import _follow_clones, append_document, insert_document
from lxml import etree

from tests.test_body_patch_color_runs import _p, _run

SECTION = "Contents/section0.xml"
HEADER = "Contents/header.xml"
HP = "{http://www.hancom.co.kr/hwpml/2011/paragraph}"
HP_URI = "http://www.hancom.co.kr/hwpml/2011/paragraph"


def _replace_part(data: bytes, part_name: str, payload: bytes) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(data), "r") as src, zipfile.ZipFile(buf, "w") as dst:
        for info in src.infolist():
            dst.writestr(info, payload if info.filename == part_name else src.read(info.filename))
    return buf.getvalue()


def _read_part(data: bytes, part_name: str) -> str:
    with zipfile.ZipFile(io.BytesIO(data), "r") as archive:
        return archive.read(part_name).decode("utf-8")


# --------------------------------------------------------------------------- #
# H-05: _follow_clones skips nested <hp:linesegarray> subtrees
# --------------------------------------------------------------------------- #
def test_h05_follow_clones_stays_synchronized_when_nested_linesegarray_is_stripped() -> None:
    copy_xml = f"""
    <hp:p xmlns:hp="{HP_URI}" id="10">
      <hp:run charPrIDRef="0">
        <hp:rect id="1" instid="100">
          <hp:drawText>
            <hp:subList>
              <hp:p id="20">
                <hp:run charPrIDRef="0"><hp:t>inside box</hp:t></hp:run>
                <hp:linesegarray>
                  <hp:lineseg textpos="0" vertpos="0" vertsize="1000" textheight="1000" baseline="850" spacing="600" horzpos="0" horzsize="10000" flags="0"/>
                </hp:linesegarray>
              </hp:p>
            </hp:subList>
          </hp:drawText>
        </hp:rect>
        <hp:rect id="2" instid="200"/>
        <hp:connectLine id="3" instid="300">
          <hp:startPt x="0" y="0" subjectIDRef="100"/>
          <hp:endPt x="100" y="100" subjectIDRef="200"/>
        </hp:connectLine>
        <hp:fieldBegin id="5" type="HYPERLINK">
          <hp:parameters>
            <hp:stringParam name="Path">?#20</hp:stringParam>
          </hp:parameters>
        </hp:fieldBegin>
      </hp:run>
      <hp:linesegarray>
        <hp:lineseg textpos="0" vertpos="0" vertsize="1000" textheight="1000" baseline="850" spacing="600" horzpos="0" horzsize="10000" flags="0"/>
      </hp:linesegarray>
    </hp:p>
    """
    # Simulate _clone_paragraph_element(): fresh ids/instids and ALL linesegarray stripped.
    clone_xml = f"""
    <hp:p xmlns:hp="{HP_URI}" id="910">
      <hp:run charPrIDRef="0">
        <hp:rect id="91" instid="1100">
          <hp:drawText>
            <hp:subList>
              <hp:p id="920">
                <hp:run charPrIDRef="0"><hp:t>inside box</hp:t></hp:run>
              </hp:p>
            </hp:subList>
          </hp:drawText>
        </hp:rect>
        <hp:rect id="92" instid="1200"/>
        <hp:connectLine id="93" instid="1300">
          <hp:startPt x="0" y="0" subjectIDRef="100"/>
          <hp:endPt x="100" y="100" subjectIDRef="200"/>
        </hp:connectLine>
        <hp:fieldBegin id="95" type="HYPERLINK">
          <hp:parameters>
            <hp:stringParam name="Path">?#20</hp:stringParam>
          </hp:parameters>
        </hp:fieldBegin>
      </hp:run>
    </hp:p>
    """
    copy_el = etree.fromstring(copy_xml.encode("utf-8"))
    clone_el = etree.fromstring(clone_xml.encode("utf-8"))

    _follow_clones([copy_el], [clone_el])

    start_pt = clone_el.find(f".//{HP}startPt")
    end_pt = clone_el.find(f".//{HP}endPt")
    assert start_pt is not None and start_pt.get("subjectIDRef") == "1100"
    assert end_pt is not None and end_pt.get("subjectIDRef") == "1200"
    param = clone_el.find(f".//{HP}stringParam")
    assert param is not None and param.text == "?#920"


# --------------------------------------------------------------------------- #
# H-06: replace_text and restyle_text skip inline XML markup inside <hp:t>
# --------------------------------------------------------------------------- #
def test_h06_replace_and_restyle_ignore_inline_markup_inside_t() -> None:
    doc = HwpxDocument.new(empty_first_line=True)
    blue = str(doc.styles.ensure_run(color="#0000FF", italic=True))
    base = doc.to_bytes()
    doc.close()

    inline_p = _p(
        100,
        f'<hp:run charPrIDRef="{blue}">'
        '<hp:t>alpha<hp:tab width="4000" leader="0" type="0"/>beta<hp:lineBreak/>gamma</hp:t>'
        "</hp:run>",
    )
    xml = _read_part(base, SECTION)
    source = _replace_part(base, SECTION, xml.replace("</hs:sec>", f"{inline_p}</hs:sec>").encode("utf-8"))

    # Searching for markup tokens ("tab", "width", "4000", "lineBreak") must not match.
    for token in ("tab", "width", "4000", "lineBreak"):
        r_rep = apply_body_ops(source, [{"op": "replace_text", "find": token, "replace": "X"}])
        assert not r_rep.ok
        assert r_rep.byte_identical

        r_sty = apply_body_ops(source, [{"op": "restyle_text", "find": token, "text_color": "#000000"}])
        assert not r_sty.ok
        assert r_sty.byte_identical

    # Replacing character data adjacent to inline markup preserves the inline markup intact.
    r_ok = apply_body_ops(source, [{"op": "replace_text", "find": "beta", "replace": "BETA"}])
    assert r_ok.ok
    out_xml = _read_part(r_ok.data, SECTION)
    etree.fromstring(out_xml.encode("utf-8"))
    assert '<hp:t>alpha<hp:tab width="4000" leader="0" type="0"/>BETA<hp:lineBreak/>gamma</hp:t>' in out_xml

    # Restyling character data adjacent to inline markup works cleanly.
    r_sty_ok = apply_body_ops(source, [{"op": "restyle_text", "find": "gamma", "text_color": "#000000"}])
    assert r_sty_ok.ok
    assert HEADER in r_sty_ok.changed_parts
    assert SECTION in r_sty_ok.changed_parts


# --------------------------------------------------------------------------- #
# H-07: _materialize_restyled_charpr handles self-closing charPr without swallowing next
# --------------------------------------------------------------------------- #
def test_h07_materialize_restyled_charpr_does_not_swallow_following_charpr() -> None:
    header = (
        '<hh:head xmlns:hh="http://www.hancom.co.kr/hwpml/2011/head">'
        '<hh:refList><hh:charProperties itemCnt="2">'
        '<hh:charPr id="5" height="1000" textColor="#0000FF"/>'
        '<hh:charPr id="6" height="1200" textColor="#FF0000"><hh:italic/></hh:charPr>'
        "</hh:charProperties></hh:refList></hh:head>"
    )
    cache: dict[tuple, str] = {}
    new_header, new_id = _materialize_restyled_charpr(header, "5", "#000000", True, cache)

    assert new_id == "7"
    root = etree.fromstring(new_header.encode("utf-8"))
    ns = {"hh": "http://www.hancom.co.kr/hwpml/2011/head"}
    props = root.find(".//hh:charProperties", ns)
    assert props is not None and props.get("itemCnt") == "3"
    char_prs = props.findall("hh:charPr", ns)
    assert [el.get("id") for el in char_prs] == ["5", "6", "7"]
    # Cloned id="7" must be self-closing (no nested charPr id="6" swallowed).
    assert len(char_prs[2]) == 0
    assert char_prs[2].get("textColor") == "#000000"
    assert char_prs[2].get("height") == "1000"
    # Original id="6" must be untouched.
    assert char_prs[1].get("textColor") == "#FF0000"
    assert len(char_prs[1]) == 1


# --------------------------------------------------------------------------- #
# M-05: restyle_text staging on failure + changed_parts includes header.xml
# --------------------------------------------------------------------------- #
def test_m05_failed_restyle_does_not_leak_charpr_into_header() -> None:
    doc = HwpxDocument.new(empty_first_line=True)
    blue = str(doc.styles.ensure_run(color="#0000FF", italic=True))
    base = doc.to_bytes()
    doc.close()

    # Two runs contain "target": first has a valid charPrIDRef, second has none.
    body = _p(100, _run(blue, "target one")) + _p(101, "<hp:run><hp:t>target two</hp:t></hp:run>")
    xml = _read_part(base, SECTION)
    source = _replace_part(base, SECTION, xml.replace("</hs:sec>", f"{body}</hs:sec>").encode("utf-8"))
    header_before = _read_part(source, HEADER)

    # Even with partial=True and a second succeeding op, the failed restyle_text must not mutate header.xml.
    result = apply_body_ops(
        source,
        [
            {"op": "restyle_text", "find": "target", "count": 2, "text_color": "#000000"},
            {"op": "replace_text", "find": "target one", "replace": "updated one"},
        ],
        partial=True,
    )
    assert not result.ok
    assert len(result.skipped) == 1
    assert _read_part(result.data, HEADER) == header_before
    assert HEADER not in result.changed_parts
    assert result.changed_parts == (SECTION,)


def test_m05_recolor_runs_by_color_reports_header_in_changed_parts() -> None:
    doc = HwpxDocument.new(empty_first_line=True)
    blue = str(doc.styles.ensure_run(color="#0000FF"))
    base = doc.to_bytes()
    doc.close()

    body = _p(100, _run(blue, "blue text"))
    xml = _read_part(base, SECTION)
    source = _replace_part(base, SECTION, xml.replace("</hs:sec>", f"{body}</hs:sec>").encode("utf-8"))

    result = recolor_runs_by_color(source, ["#0000FF"], "#000000")
    assert result.ok
    assert HEADER in result.changed_parts
    assert SECTION in result.changed_parts


# --------------------------------------------------------------------------- #
# M-06: cellzone start adjustment when collapsing row/col at start == removed
# --------------------------------------------------------------------------- #
def test_m06_shift_cell_zones_and_collapse_zone_line_keep_start_in_bounds() -> None:
    # XML Element path (_shift_cell_zones)
    table = ET.fromstring(
        f'<hp:tbl xmlns:hp="{HP_URI}" rowCnt="1" colCnt="1">'
        "<hp:cellzoneList>"
        '<hp:cellzone startRowAddr="1" endRowAddr="1" startColAddr="1" endColAddr="1" borderFillIDRef="3"/>'
        '<hp:cellzone startRowAddr="0" endRowAddr="1" startColAddr="0" endColAddr="0" borderFillIDRef="3"/>'
        "</hp:cellzoneList>"
        "</hp:tbl>"
    )
    _shift_cell_zones(table, "Row", 1)
    _shift_cell_zones(table, "Col", 1)
    zones = table.findall(f"{HP}cellzoneList/{HP}cellzone")
    assert (zones[0].get("startRowAddr"), zones[0].get("endRowAddr")) == ("0", "0")
    assert (zones[0].get("startColAddr"), zones[0].get("endColAddr")) == ("0", "0")
    assert (zones[1].get("startRowAddr"), zones[1].get("endRowAddr")) == ("0", "0")
    assert (zones[1].get("startColAddr"), zones[1].get("endColAddr")) == ("0", "0")

    # End-to-end collapse_merged_grid on a 2x1 table where row 1 is empty
    merged_tbl = ET.fromstring(
        f'<hp:tbl xmlns:hp="{HP_URI}" rowCnt="2" colCnt="1">'
        "<hp:cellzoneList>"
        '<hp:cellzone startRowAddr="1" endRowAddr="1" startColAddr="0" endColAddr="0" borderFillIDRef="3"/>'
        "</hp:cellzoneList>"
        "<hp:tr><hp:tc>"
        '<hp:cellAddr colAddr="0" rowAddr="0"/><hp:cellSpan colSpan="1" rowSpan="2"/>'
        "</hp:tc></hp:tr>"
        "<hp:tr/>"
        "</hp:tbl>"
    )
    collapse_merged_grid(merged_tbl)
    assert merged_tbl.get("rowCnt") == "1"
    z = merged_tbl.find(f"{HP}cellzoneList/{HP}cellzone")
    assert z is not None
    assert int(z.get("startRowAddr") or -1) == 0
    assert int(z.get("endRowAddr") or -1) == 0

    # Byte/regex path (_collapse_zone_line)
    prefix = (
        '<hp:tbl rowCnt="2" colCnt="2"><hp:cellzoneList>'
        '<hp:cellzone startRowAddr="1" endRowAddr="1" startColAddr="1" endColAddr="1" borderFillIDRef="3"/>'
        '<hp:cellzone startRowAddr="0" endRowAddr="0" startColAddr="0" endColAddr="0" borderFillIDRef="3"/>'
        "</hp:cellzoneList>"
    )
    after_row = _collapse_zone_line(prefix, "Row", 1)
    after_both = _collapse_zone_line(after_row, "Col", 1)
    assert 'startRowAddr="0" endRowAddr="0" startColAddr="0" endColAddr="0"' in after_both
    # Removing index 0 when start is already 0 must clamp at 0 (not -1).
    after_zero = _collapse_zone_line(after_both, "Row", 0)
    assert 'startRowAddr="-1"' not in after_zero
    assert 'endRowAddr="-1"' not in after_zero


# --------------------------------------------------------------------------- #
# M-07: HwpxPackage.write() and delete() rollback on _validate_structure failure
# --------------------------------------------------------------------------- #
def test_m07_package_write_and_delete_rollback_on_validation_failure() -> None:
    doc = HwpxDocument.new(empty_first_line=True)
    raw = doc.to_bytes()
    doc.close()

    pkg = HwpxPackage.open(io.BytesIO(raw))
    # Populate caches before attempting invalid mutations.
    orig_sections = list(pkg.section_paths())
    orig_headers = list(pkg.header_paths())
    orig_container = pkg.read("META-INF/container.xml")
    orig_hpf = pkg.read("Contents/content.hpf")
    orig_order = list(pkg._zip_order)
    orig_rootfiles = list(pkg._rootfiles)

    bad_container = (
        b'<?xml version="1.0" encoding="UTF-8"?>'
        b'<ocf:container xmlns:ocf="urn:oasis:names:tc:opendocument:xmlns:container">'
        b'<ocf:rootfiles>'
        b'<ocf:rootfile full-path="Contents/does-not-exist.hpf" media-type="application/hwpml-package+xml"/>'
        b"</ocf:rootfiles></ocf:container>"
    )
    with pytest.raises(HwpxStructureError):
        pkg.write("META-INF/container.xml", bad_container)

    assert pkg.read("META-INF/container.xml") == orig_container
    assert list(pkg._zip_order) == orig_order
    assert list(pkg._rootfiles) == orig_rootfiles
    assert pkg.section_paths() == orig_sections
    assert pkg.header_paths() == orig_headers

    with pytest.raises(HwpxStructureError):
        pkg.delete("Contents/content.hpf")

    assert pkg.has_part("Contents/content.hpf")
    assert pkg.read("Contents/content.hpf") == orig_hpf
    assert list(pkg._zip_order) == orig_order
    assert pkg.section_paths() == orig_sections
    assert pkg.header_paths() == orig_headers


# --------------------------------------------------------------------------- #
# M-08: append_document validates target_section_index early; dangling binaryItemIDRef
# --------------------------------------------------------------------------- #
def test_m08_append_document_validates_target_section_index_before_mutating_target() -> None:
    target = HwpxDocument.new(empty_first_line=True)
    source = HwpxDocument.new(empty_first_line=True)
    source.add_paragraph("incoming text")
    char_count_before = len(target.oxml.headers[0].element.findall(".//{http://www.hancom.co.kr/hwpml/2011/head}charPr"))

    with pytest.raises(IndexError):
        append_document(target, source, target_section_index=99)

    char_count_after = len(target.oxml.headers[0].element.findall(".//{http://www.hancom.co.kr/hwpml/2011/head}charPr"))
    assert char_count_after == char_count_before
    assert [p.text for p in target.paragraphs] == [""]
    target.close()
    source.close()


def test_m08_dangling_binary_item_ref_raises_documented_value_error() -> None:
    source = HwpxDocument.new(empty_first_line=True)
    # Add a manifest item whose BinData payload does not exist in the package.
    source.package.add_manifest_item("image99", "BinData/image99.png", "image/png")
    p = source.add_paragraph("pic holder")
    run = p.element.find(f"{HP}run")
    assert run is not None
    pic = etree.SubElement(run, f"{HP}pic", {"id": "777", "instid": "777"})
    etree.SubElement(pic, "{http://www.hancom.co.kr/hwpml/2011/core}img", {"binaryItemIDRef": "image99"})

    target = HwpxDocument.new(empty_first_line=True)
    with pytest.raises(HwpxValueError) as exc_info:
        insert_document(target, source, after_paragraph_index=0)
    assert exc_info.value.code == "document-merge-unsupported-reference"
    target.close()
    source.close()


# --------------------------------------------------------------------------- #
# L-03: paragraph_patch skips duplicate paragraph_index in the same section
# --------------------------------------------------------------------------- #
def test_l03_paragraph_patch_skips_duplicate_paragraph_index_cleanly() -> None:
    doc = HwpxDocument.new(empty_first_line=True)
    doc.add_paragraph("first")
    doc.add_paragraph("second")
    source = doc.to_bytes()
    doc.close()

    result = paragraph_patch(
        source,
        [
            ParagraphTextPatch(SECTION, 1, "one"),
            ParagraphTextPatch(SECTION, 1, "two"),
        ],
    )
    assert not result.ok
    assert result.byte_identical
    assert result.applied == ()
    assert len(result.skipped) == 1
    assert result.skipped[0].paragraph_index == 1
    assert "duplicate" in result.skipped[0].reason.lower()
