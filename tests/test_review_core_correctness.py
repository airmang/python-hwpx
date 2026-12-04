# SPDX-License-Identifier: Apache-2.0
"""Regression tests for body_patch, patch, document_merge, save_pipeline, and metadata splicing."""

from __future__ import annotations

import io
import re
import zipfile
from pathlib import Path

import pytest
from hwpx import HwpxDocument
from hwpx.body_patch import apply_body_ops
from hwpx.errors import HwpxValueError
from hwpx.opc.package import _OPF_URI, _splice_metadata
from hwpx.patch import paragraph_patch, replace_package_text
from hwpx.quality import QualityPolicy, SavePipeline
from hwpx.quality.report import REFERENCE_INTEGRITY_FAILED
from hwpx.tools import validator as validator_module
from hwpx.tools.document_merge import _follow_paragraph_links, insert_document
from hwpx.tools.package_validator import validate_editor_open_safety
from lxml import etree

from tests.test_body_patch_color_runs import _p, _run, _table

SECTION = "Contents/section0.xml"
HEADER = "Contents/header.xml"
HP = "{http://www.hancom.co.kr/hwpml/2011/paragraph}"
LINK_RE = re.compile(r"\?#(\d+)")


def _replace_part(data: bytes, part_name: str, payload: bytes) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(data), "r") as src, zipfile.ZipFile(buf, "w") as dst:
        for info in src.infolist():
            dst.writestr(info, payload if info.filename == part_name else src.read(info.filename))
    return buf.getvalue()


def _section_xml(data: bytes) -> str:
    with zipfile.ZipFile(io.BytesIO(data), "r") as archive:
        return archive.read(SECTION).decode("utf-8")


# --------------------------------------------------------------------------- #
# 1. body_patch: empty/self-closing paragraphs, restyle_text, replace_text
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize(
    "empty_inner",
    [
        '<hp:run charPrIDRef="0"><hp:t/></hp:run>',
        '<hp:run charPrIDRef="0"/>',
        '<hp:run charPrIDRef="0"></hp:run>',
    ],
    ids=["self-closing-t", "self-closing-run", "empty-run"],
)
def test_set_paragraph_text_and_clone_keep_wrappers_on_empty_paragraphs(empty_inner: str) -> None:
    doc = HwpxDocument.new(empty_first_line=True)
    base = doc.to_bytes()
    doc.close()
    xml = _section_xml(base)
    p = f'<hp:p id="500" paraPrIDRef="0" styleIDRef="0" pageBreak="0" columnBreak="0" merged="0">{empty_inner}</hp:p>'
    source = _replace_part(base, SECTION, xml.replace("</hs:sec>", f"{p}</hs:sec>").encode("utf-8"))

    res_set = apply_body_ops(source, [{"op": "set_paragraph_text", "index": 1, "text": "채움"}])
    assert res_set.ok
    assert HwpxDocument.open(res_set.data).paragraphs[1].text == "채움"

    res_clone = apply_body_ops(
        source, [{"op": "insert_paragraph_by_clone", "ref_index": 1, "count": 1, "texts": ["복제"]}]
    )
    assert res_clone.ok
    reopened = HwpxDocument.open(res_clone.data)
    assert reopened.paragraphs[1].text == ""
    assert reopened.paragraphs[2].text == "복제"


def test_restyle_text_handles_multiple_hits_in_one_run_and_nested_runs() -> None:
    doc = HwpxDocument.new(empty_first_line=True)
    # Allocate enough charPr entries so id transitions 9 -> 10 (length change).
    for idx in range(5):
        doc.styles.ensure_run(color=f"#0{idx}0000")
    blue = str(doc.styles.ensure_run(color="#0000FF", italic=True))
    base_data = doc.to_bytes()
    doc.close()

    inner = _table(_p(201, _run(blue, "foo inner")))
    outer_p = _p(200, f'<hp:run charPrIDRef="{blue}">{inner}<hp:t>foo outer foo</hp:t></hp:run>')
    xml = _section_xml(base_data)
    source = _replace_part(base_data, SECTION, xml.replace("</hs:sec>", f"{outer_p}</hs:sec>").encode("utf-8"))

    result = apply_body_ops(
        source,
        [{"op": "restyle_text", "find": "foo", "count": 3, "text_color": "#000000"}],
    )
    assert result.ok
    out_xml = _section_xml(result.data)
    etree.fromstring(out_xml.encode("utf-8"))
    # Two unique runs restyled (inner and outer) -> both restyled once with one new charPr.
    assert len(result.transcript[0]["charPr"]) == 2
    assert result.transcript[0]["hits"] == 3


def test_replace_text_does_not_overlap_and_rejects_empty_find() -> None:
    doc = HwpxDocument.new(empty_first_line=True)
    doc.add_paragraph("aaa")
    source = doc.to_bytes()
    doc.close()

    non_overlap = apply_body_ops(source, [{"op": "replace_text", "find": "aa", "replace": "XYZ", "count": 1}])
    assert non_overlap.ok
    assert HwpxDocument.open(non_overlap.data).paragraphs[1].text == "XYZa"

    empty_find = apply_body_ops(source, [{"op": "replace_text", "find": "", "replace": "X", "count": 1}])
    assert not empty_find.ok
    assert empty_find.byte_identical


# --------------------------------------------------------------------------- #
# 2. patch.py: unpaired surrogates & BodyOpsResult.discarded on gate refusal
# --------------------------------------------------------------------------- #
def test_byte_patches_reject_unpaired_surrogates_with_coded_error() -> None:
    doc = HwpxDocument.new()
    doc.add_paragraph("hello")
    source = doc.to_bytes()
    doc.close()

    for call in (
        lambda: paragraph_patch(source, [{"paragraph_index": 0, "text": "bad\ud800text"}]),
        lambda: replace_package_text(source, {"hello": "bad\ud800text"}),
        lambda: apply_body_ops(source, [{"op": "set_paragraph_text", "index": 0, "text": "bad\ud800text"}]),
    ):
        with pytest.raises(HwpxValueError) as excinfo:
            call()
        assert excinfo.value.code == "text-invalid-xml-character"


def test_refused_body_ops_populates_discarded_when_open_safety_fails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    doc = HwpxDocument.new(empty_first_line=True)
    doc.add_paragraph("alpha")
    source = tmp_path / "doc.hwpx"
    source.write_bytes(doc.to_bytes())
    doc.close()

    def fail_validation(_source: object) -> object:
        raise RuntimeError("schema unavailable")

    monkeypatch.setattr(validator_module, "validate_document", fail_validation)
    result = apply_body_ops(source, [{"op": "set_paragraph_text", "index": 1, "text": "beta"}])

    assert not result.ok
    assert result.byte_identical
    assert result.transcript[0]["status"] == "discarded"
    assert len(result.discarded) == 1
    assert result.discarded[0]["status"] == "discarded"


# --------------------------------------------------------------------------- #
# 3. document_merge: insert_document(..., after_paragraph_index=-1)
# --------------------------------------------------------------------------- #
def test_insert_document_at_front_keeps_connectors_and_links_synced_after_secpr_move() -> None:
    source = HwpxDocument.new(empty_first_line=False)
    p0 = source.sections[0].paragraphs[0]
    p0.text = "이어진 도형과 제목"
    r1 = p0.add_rectangle(4000, 3000, treat_as_char=False)
    r2 = p0.add_rectangle(4000, 3000, treat_as_char=False)
    r2.set_position(horizontal_offset=10000)
    p0.add_connector(r1, r2)

    heading = source.add_heading("도입 장", level=1)
    holder = source.add_paragraph("링크: ")
    source.refs.add_cross_reference(heading, paragraph=holder)
    source.refs.add_table_of_contents()
    source_bytes = source.to_bytes()
    source.close()

    target = HwpxDocument.new(empty_first_line=True)
    target.page.set_header(text="Target Header")
    target.add_paragraph("Target Body")

    insert_document(target, source_bytes, after_paragraph_index=-1)
    merged = HwpxDocument.open(target.to_bytes())
    merged.validate()

    ends = [node.get("subjectIDRef") for node in merged.sections[0].element.iter(f"{HP}startPt", f"{HP}endPt")]
    shapes = [node.get("instid") for node in merged.sections[0].element.iter(f"{HP}rect")]
    assert ends == shapes
    assert all(val not in (None, "", "0", "None") for val in ends)

    para_by_id = {
        p.get("id"): "".join(t.text or "" for t in p.iter(f"{HP}t"))
        for p in merged.sections[0].element.iter(f"{HP}p")
    }
    links = [
        found
        for param in merged.sections[0].element.iter(f"{HP}stringParam")
        for found in LINK_RE.findall(param.text or "")
    ]
    assert links and all(link in para_by_id for link in links)
    assert any(para_by_id[link] == "도입 장" for link in links)


def test_insert_document_at_front_handles_empty_target_section_and_ignores_zero_ids() -> None:
    target = HwpxDocument.new(empty_first_line=True)
    sec_el = target.sections[0].element
    for child in list(sec_el):
        sec_el.remove(child)

    source = HwpxDocument.new()
    source.add_paragraph("from source")
    insert_document(target, source, after_paragraph_index=-1)
    assert any("from source" in p.text for p in target.paragraphs)

    p_zero = etree.Element(f"{HP}p", id="0")
    p_new_missing = etree.Element(f"{HP}p")
    param = etree.SubElement(p_new_missing, f"{HP}stringParam")
    param.text = "?#0;1"
    _follow_paragraph_links([p_zero, p_new_missing], [(p_new_missing, "0"), (p_zero, "99")])
    assert param.text == "?#0;1"


# --------------------------------------------------------------------------- #
# 4. SavePipeline._check_well_formed catches ValueError and checks .hpf
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("bad_part", [SECTION, "Contents/content.hpf"])
def test_save_pipeline_reports_malformed_xml_and_hpf_cleanly(bad_part: str) -> None:
    doc = HwpxDocument.new()
    doc.add_paragraph("valid")
    source = doc.to_bytes()
    doc.close()

    broken = _replace_part(source, bad_part, b"<broken><unclosed></broken>")
    report = SavePipeline().run(broken, quality=QualityPolicy.transparent())
    assert report.ok is False
    assert any(err.code == REFERENCE_INTEGRITY_FAILED for err in report.errors)


# --------------------------------------------------------------------------- #
# 5. opc/package._splice_metadata keeps direct tag names & handles special chars
# --------------------------------------------------------------------------- #
def test_splice_metadata_preserves_direct_element_name_and_refuses_raw_special_meta_keys() -> None:
    doc = HwpxDocument.new()
    raw = doc.to_bytes()
    doc.close()

    with zipfile.ZipFile(io.BytesIO(raw), "r") as archive:
        hpf = archive.read("Contents/content.hpf").decode("utf-8")
    hpf_direct = re.sub(
        r'<opf:meta\s+name="creator"[^>]*/>|<opf:meta\s+name="creator"[^>]*>.*?</opf:meta>',
        "<opf:creator>Old</opf:creator>",
        hpf,
        count=1,
    )
    if "<opf:creator>" not in hpf_direct:
        hpf_direct = hpf_direct.replace("</opf:metadata>", "<opf:creator>Old</opf:creator></opf:metadata>")

    doc2 = HwpxDocument.open(_replace_part(raw, "Contents/content.hpf", hpf_direct.encode("utf-8")))
    doc2.parts.set_document_metadata(creator="NewAuthor")
    saved = doc2.to_bytes()
    doc2.close()

    with zipfile.ZipFile(io.BytesIO(saved), "r") as archive:
        out_hpf = archive.read("Contents/content.hpf")
    root = etree.fromstring(out_hpf)
    opf_ns = _OPF_URI.decode("ascii")
    creator_el = root.find(f".//{{{opf_ns}}}creator")
    assert creator_el is not None and creator_el.text == "NewAuthor"
    assert all(m.get("name") for m in root.iter(f"{{{opf_ns}}}meta"))
    assert validate_editor_open_safety(saved).ok

    # Special XML characters in a new meta key fall back to None (lxml serialization) rather than raw XML injection.
    meta_el = etree.Element(f"{{{opf_ns}}}metadata")
    meta_child = etree.SubElement(meta_el, f"{{{opf_ns}}}meta", name='bad"key&name', content="text")
    meta_child.text = "value"
    assert _splice_metadata(hpf_direct.encode("utf-8"), meta_el) is None
