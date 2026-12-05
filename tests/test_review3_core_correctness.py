# SPDX-License-Identifier: Apache-2.0
"""Regression tests for Round-3 core correctness & document-integrity fixes
(C-01, H-01, H-02, H-03, M-01, M-02, M-03, L-01).
"""

from __future__ import annotations

import base64
import io
import re
import zipfile

import pytest
from lxml import etree

from hwpx import HwpxDocument
from hwpx.body_patch import apply_body_ops
from hwpx.mutation_report import (
    ChangedPart,
    PreservationCounts,
    PreservationDowngradeError,
    PreservationMeasurement,
    PreservationSummary,
)
from hwpx.table_patch import TableStructureError, _reorder_rows
from hwpx.tools.document_merge import append_document
from hwpx.tools.id_integrity import check_id_integrity

SECTION = "Contents/section0.xml"
HP = "{http://www.hancom.co.kr/hwpml/2011/paragraph}"
HH = "{http://www.hancom.co.kr/hwpml/2011/head}"
HC = "{http://www.hancom.co.kr/hwpml/2011/core}"

# Minimal valid 1x1 PNG bytes
_TINY_PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII="
)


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
# C-01: validate() / refused save()/to_bytes() preserves unsaved _manifest_tree
# --------------------------------------------------------------------------- #
def test_c01_validate_preserves_unsaved_added_section_manifest() -> None:
    doc = HwpxDocument.new()
    doc.add_section()
    doc.sections[-1].add_paragraph("hi")
    assert doc.validate().ok
    data = doc.to_bytes()

    reopened = HwpxDocument.open(data)
    assert len(reopened.sections) == 2
    assert "hi" in reopened.sections[-1].paragraphs[-1].text


def test_c01_validate_preserves_unsaved_removed_section_manifest() -> None:
    base = HwpxDocument.new()
    base.add_section()
    base.sections[-1].add_paragraph("second section")
    doc = HwpxDocument.open(base.to_bytes())
    assert len(doc.sections) == 2

    doc.remove_section(1)
    assert doc.validate().ok
    reopened = HwpxDocument.open(doc.to_bytes())
    assert len(reopened.sections) == 1


def test_c01_refused_save_preserves_unsaved_added_section_manifest(monkeypatch: pytest.MonkeyPatch) -> None:
    def _refuse(*_args: object, **_kwargs: object) -> PreservationMeasurement:
        return PreservationMeasurement(
            changed_parts=(ChangedPart(path="Contents/header.xml", reason="unexpected", ranges=None),),
            preservation=PreservationSummary(
                untouched_part_payloads=PreservationCounts(verified=9, changed=1),
                untouched_local_zip_records=PreservationCounts(verified=10, changed=0),
                whole_package_identical=False,
            ),
            offending_parts=("Contents/header.xml",),
        )

    doc = HwpxDocument.open(HwpxDocument.new().to_bytes())
    doc.add_section()
    doc.sections[-1].add_paragraph("kept after refusal")

    monkeypatch.setattr("hwpx._document.persistence.measure_save", _refuse)
    with pytest.raises(PreservationDowngradeError):
        doc.to_bytes(mode="patch", fallback="error")

    # Restore normal save and confirm the unsaved manifest addition is intact.
    monkeypatch.undo()
    reopened = HwpxDocument.open(doc.to_bytes())
    assert len(reopened.sections) == 2
    assert "kept after refusal" in reopened.sections[-1].paragraphs[-1].text


# --------------------------------------------------------------------------- #
# H-01: document_merge preserves binary images in borderFill & bullet, and
#       remaps non-sentinel paraHead/@charPrIDRef
# --------------------------------------------------------------------------- #
def test_h01_merge_preserves_border_fill_image() -> None:
    src = HwpxDocument.new()
    img = src.media.add_image(_TINY_PNG, "png")
    tbl = src.add_table(1, 1)
    tbl.set_cell_fill_image(0, 0, img)

    dst = HwpxDocument.new()
    dst.add_paragraph("target intro")
    append_document(dst, src)

    assert len(dst.media.images) == 1
    assert check_id_integrity(dst).dangling == []

    # Round-trip save and reopen to ensure header + BinData persist cleanly.
    reopened = HwpxDocument.open(dst.to_bytes())
    assert len(reopened.media.images) == 1
    assert check_id_integrity(reopened).dangling == []


def test_h01_merge_preserves_bullet_image_and_parahead_charpr() -> None:
    src = HwpxDocument.new()
    src_header = src.parts.headers[0]
    src_img = src.media.add_image(_TINY_PNG, "png")

    # Create a custom charPr in src that is ONLY referenced by paraHead/@charPrIDRef
    custom_char_pr = src_header.ensure_char_property(
        modifier=lambda el: el.set("textColor", "#123456"),
    )
    custom_char_id = custom_char_pr.get("id")
    assert custom_char_id is not None

    # Add a bullet definition with an image AND a paraHead referencing custom_char_id
    bullets = src_header._bullets_element(create=True)
    bullet_id = src_header._allocate_ref_id(bullets, f"{HH}bullet")
    bullet_el = bullets.makeelement(f"{HH}bullet", {"id": bullet_id, "char": "•", "useImage": "1"})
    bullet_el.append(bullet_el.makeelement(f"{HC}img", {"binaryItemIDRef": str(src_img), "bright": "0", "contrast": "0", "effect": "REAL_PIC", "alpha": "0"}))
    bullet_el.append(
        bullet_el.makeelement(
            f"{HH}paraHead",
            {"level": "0", "align": "LEFT", "useInstWidth": "0", "autoIndent": "1", "widthAdjust": "0", "textOffsetType": "PERCENT", "textOffset": "50", "numFormat": "DIGIT", "charPrIDRef": custom_char_id},
        )
    )
    bullets.append(bullet_el)
    src_header._update_item_count(bullets, f"{HH}bullet")

    # Add a paraPr pointing to this bullet
    para_props = src_header._para_properties_element(create=True)
    base_para_pr = para_props.find(f"{HH}paraPr")
    assert base_para_pr is not None
    new_para_pr = etree.fromstring(etree.tostring(base_para_pr))
    new_para_pr_id = src_header._allocate_ref_id(para_props, f"{HH}paraPr")
    new_para_pr.set("id", new_para_pr_id)
    heading = new_para_pr.find(f"{HH}heading")
    if heading is None:
        heading = new_para_pr.makeelement(f"{HH}heading", {})
        new_para_pr.append(heading)
    heading.set("type", "BULLET")
    heading.set("idRef", bullet_id)
    heading.set("level", "0")
    para_props.append(new_para_pr)
    src_header._update_item_count(para_props, f"{HH}paraPr")
    src_header.mark_dirty()

    p = src.add_paragraph("bullet item")
    p.element.set("paraPrIDRef", new_para_pr_id)

    # Give dst an existing image and extra charPr so IDs must shift during merge
    dst = HwpxDocument.new()
    dst.media.add_image(_TINY_PNG, "png")
    dst.parts.headers[0].ensure_char_property(modifier=lambda el: el.set("textColor", "#ABCDEF"))
    dst.parts.headers[0].ensure_char_property(modifier=lambda el: el.set("textColor", "#654321"))

    append_document(dst, src)

    assert len(dst.media.images) == 2
    assert check_id_integrity(dst).dangling == []

    # Verify the copied bullet's img binaryItemIDRef and paraHead charPrIDRef were remapped
    dst_header = dst.parts.headers[0]
    dst_bullets = dst_header._bullets_element()
    assert dst_bullets is not None
    copied_bullets = dst_bullets.findall(f"{HH}bullet")
    assert len(copied_bullets) >= 1
    copied = copied_bullets[-1]
    img_el = copied.find(f"{HC}img")
    assert img_el is not None
    dst_image_ids = {str(item) for item in dst.media.images}
    assert img_el.get("binaryItemIDRef") in dst_image_ids
    # Must point to the newly added image, not dst's pre-existing BIN0001
    assert img_el.get("binaryItemIDRef") != "BIN0001"

    ph_el = copied.find(f"{HH}paraHead")
    assert ph_el is not None
    remapped_char_id = ph_el.get("charPrIDRef")
    assert remapped_char_id is not None and remapped_char_id != "4294967295"
    dst_char = dst_header.element.find(f".//{HH}charPr[@id='{remapped_char_id}']")
    assert dst_char is not None
    assert dst_char.get("textColor") == "#123456"


# --------------------------------------------------------------------------- #
# H-02: document_merge transitively copies nextStyleIDRef / charStyleIDRef
#       targets (including cycles)
# --------------------------------------------------------------------------- #
def test_h02_merge_transitively_copies_chained_and_cyclic_styles() -> None:
    src = HwpxDocument.new()
    src_header = src.parts.headers[0]

    # Create distinct charPrs for styles B, C, D (not directly used by body text)
    cp_b = src_header.ensure_char_property(modifier=lambda el: el.set("textColor", "#111111")).get("id")
    cp_c = src_header.ensure_char_property(modifier=lambda el: el.set("textColor", "#222222")).get("id")
    cp_d = src_header.ensure_char_property(modifier=lambda el: el.set("textColor", "#333333")).get("id")

    style_d = src_header.ensure_style("CharD", style_type="CHAR", char_pr_id_ref=cp_d)
    style_c = src_header.ensure_style("ParaC", style_type="PARA", char_pr_id_ref=cp_c)
    style_b = src_header.ensure_style(
        "ParaB", style_type="PARA", char_pr_id_ref=cp_b, next_style_id_ref=style_c
    )
    style_a = src_header.ensure_style(
        "ParaA", style_type="PARA", next_style_id_ref=style_b
    )

    # Wire charStyleIDRef on style_b -> style_d, and close a cycle style_c -> style_a
    styles_el = src_header._styles_element()
    assert styles_el is not None
    for st in styles_el.findall(f"{HH}style"):
        if st.get("id") == style_b:
            st.set("charStyleIDRef", style_d)
        elif st.get("id") == style_c:
            st.set("nextStyleIDRef", style_a)
    src_header.mark_dirty()

    p = src.add_paragraph("styled paragraph")
    p.element.set("styleIDRef", style_a)

    dst = HwpxDocument.new()
    # Add extra styles to dst so style IDs shift
    dst.parts.headers[0].ensure_style("DstExtra1", style_type="PARA")
    dst.parts.headers[0].ensure_style("DstExtra2", style_type="PARA")

    append_document(dst, src)

    assert check_id_integrity(dst).dangling == []
    dst_styles = dst.parts.headers[0]._styles_element()
    assert dst_styles is not None
    dst_style_names = {st.get("name") for st in dst_styles.findall(f"{HH}style")}
    assert {"ParaA", "ParaB", "ParaC", "CharD"}.issubset(dst_style_names)

    # Verify round-trip integrity too
    reopened = HwpxDocument.open(dst.to_bytes())
    assert check_id_integrity(reopened).dangling == []


# --------------------------------------------------------------------------- #
# H-03: body_patch._T_CONTENT_RE rejects self-closing <hp:t .../>
# --------------------------------------------------------------------------- #
def test_h03_body_patch_ignores_self_closing_t_and_does_not_touch_string_param() -> None:
    doc = HwpxDocument.new()
    doc.add_paragraph("placeholder")
    base_bytes = doc.to_bytes()

    sec_xml = _read_part(base_bytes, SECTION)
    injected = (
        '<hp:t xml:space="preserve"/>'
        '<hp:ctrl><hp:fieldBegin id="999" type="CLICK_HERE" name="" editable="1" dirty="1" zorder="-1" fieldid="627272811">'
        '<hp:parameters cnt="1" name=""><hp:stringParam name="Command">Hello</hp:stringParam></hp:parameters>'
        "</hp:fieldBegin></hp:ctrl>"
        "<hp:t>Hello</hp:t>"
    )
    assert "<hp:t>placeholder</hp:t>" in sec_xml
    patched_sec = sec_xml.replace("<hp:t>placeholder</hp:t>", injected, 1)
    fixture = _replace_part(base_bytes, SECTION, patched_sec.encode("utf-8"))

    # 1. replace_text must match ONLY <hp:t>Hello</hp:t> and leave <hp:stringParam>Hello</hp:stringParam> intact
    res_replace = apply_body_ops(
        fixture,
        [{"op": "replace_text", "find": "Hello", "replace": "World", "count": 1}],
        partial=False,
    )
    assert res_replace.ok and not res_replace.skipped
    out_replace = _read_part(res_replace.data, SECTION)
    assert '<hp:stringParam name="Command">Hello</hp:stringParam>' in out_replace
    assert "<hp:t>World</hp:t>" in out_replace

    # 2. restyle_text must also match ONLY <hp:t>Hello</hp:t> (count=1) and leave stringParam intact
    res_restyle = apply_body_ops(
        fixture,
        [{"op": "restyle_text", "find": "Hello", "text_color": "#FF0000", "count": 1}],
        partial=False,
    )
    assert res_restyle.ok and not res_restyle.skipped
    out_restyle = _read_part(res_restyle.data, SECTION)
    assert '<hp:stringParam name="Command">Hello</hp:stringParam>' in out_restyle
    assert "<hp:t>Hello</hp:t>" in out_restyle


# --------------------------------------------------------------------------- #
# M-01: HwpxOxmlTable.split_merged_cell preserves subList/p formatting & clears
#       anchor <hp:linesegarray>
# --------------------------------------------------------------------------- #
def test_m01_split_merged_cell_preserves_formatting_and_clears_anchor_linesegarray() -> None:
    doc = HwpxDocument.new()
    tbl = doc.add_table(2, 2)
    tbl.merge_cells(0, 0, 0, 1)

    anchor = tbl.cell(0, 0)
    sublist = anchor.element.find(f"{HP}subList")
    assert sublist is not None
    sublist.set("vertAlign", "TOP")
    sublist.set("lineWrap", "SQUEEZE")

    p_el = sublist.find(f"{HP}p")
    assert p_el is not None
    p_el.set("paraPrIDRef", "7")
    p_el.set("styleIDRef", "3")
    anchor_p_id = p_el.get("id")

    # Attach a stale <hp:linesegarray> to the anchor cell's paragraph
    ls_arr = p_el.makeelement(f"{HP}linesegarray", {})
    ls_arr.append(
        p_el.makeelement(
            f"{HP}lineseg",
            {
                "textpos": "0",
                "vertpos": "0",
                "vertsize": "1000",
                "textheight": "1000",
                "baseline": "850",
                "spacing": "600",
                "horzpos": "0",
                "horzsize": "10000",
                "flags": "0",
            },
        )
    )
    p_el.append(ls_arr)

    tbl.split_merged_cell(0, 0)

    # Anchor cell's stale linesegarray must be cleared
    assert anchor.element.find(f".//{HP}linesegarray") is None

    # Newly created split cell (0, 1) must inherit subList and p formatting attributes
    split_cell = tbl.cell(0, 1)
    split_sublist = split_cell.element.find(f"{HP}subList")
    assert split_sublist is not None
    assert split_sublist.get("vertAlign") == "TOP"
    assert split_sublist.get("lineWrap") == "SQUEEZE"

    split_p = split_sublist.find(f"{HP}p")
    assert split_p is not None
    assert split_p.get("paraPrIDRef") == "7"
    assert split_p.get("styleIDRef") == "3"
    assert split_p.get("id") != anchor_p_id


# --------------------------------------------------------------------------- #
# M-02: body_patch._op_insert_paragraph_by_clone allocates unique <hp:p id>
#       across repeated clones of the same ref_index
# --------------------------------------------------------------------------- #
def test_m02_repeated_insert_paragraph_by_clone_produces_unique_paragraph_ids() -> None:
    doc = HwpxDocument.new()
    doc.add_paragraph("first line")
    doc.add_paragraph("template line")
    data = doc.to_bytes()

    # Clone ref_index=1 twice in one call, then clone ref_index=1 again in a second call
    res1 = apply_body_ops(
        data,
        [
            {"op": "insert_paragraph_by_clone", "ref_index": 1, "count": 1, "texts": ["clone 1"]},
            {"op": "insert_paragraph_by_clone", "ref_index": 1, "count": 1, "texts": ["clone 2"]},
        ],
        partial=False,
    )
    assert res1.ok and not res1.skipped
    res2 = apply_body_ops(
        res1.data,
        [{"op": "insert_paragraph_by_clone", "ref_index": 1, "count": 2, "texts": ["clone 3", "clone 4"]}],
        partial=False,
    )
    assert res2.ok and not res2.skipped

    sec_xml = _read_part(res2.data, SECTION)
    ids = re.findall(r'<hp:p\b[^>]*\bid="(\d+)"', sec_xml)
    # Exclude sentinel "0" if present on skeleton's first paragraph; all non-zero IDs must be unique
    nonzero_ids = [pid for pid in ids if pid != "0"]
    assert len(nonzero_ids) >= 5
    assert len(nonzero_ids) == len(set(nonzero_ids))


# --------------------------------------------------------------------------- #
# M-03: lxml trees accept makeelement / _append_child (no stdlib ET mismatch)
# --------------------------------------------------------------------------- #
def test_m03_header_ensure_char_property_on_empty_lxml_char_properties() -> None:
    doc = HwpxDocument.new()
    header = doc.parts.headers[0]
    char_props = header._char_properties_element(create=True)
    assert char_props is not None
    # Remove all existing charPr children so base_element is None
    for child in list(char_props.findall(f"{HH}charPr")):
        char_props.remove(child)

    created = header.ensure_char_property(modifier=lambda el: el.set("height", "1200"))
    assert created.get("height") == "1200"
    assert created in list(char_props)


def test_m03_table_cell_span_and_size_on_lxml_tree() -> None:
    doc = HwpxDocument.new()
    tbl = doc.add_table(1, 1)
    cell = tbl.cell(0, 0)
    for tag in (f"{HP}cellSpan", f"{HP}cellSz"):
        el = cell.element.find(tag)
        if el is not None:
            cell.element.remove(el)

    span = cell._span_element()
    size = cell._size_element()
    assert span.get("colSpan") == "1" and span.get("rowSpan") == "1"
    assert size.get("width") == "0" and size.get("height") == "0"
    assert span in list(cell.element)
    assert size in list(cell.element)


# --------------------------------------------------------------------------- #
# L-01: table_patch._reorder_rows validates and remaps hp:cellzone row addrs
# --------------------------------------------------------------------------- #
def _sample_table_with_cellzone(start_row: int, end_row: int) -> str:
    rows = []
    for r in range(4):
        cells = []
        for c in range(2):
            cells.append(
                f'<hp:tc borderFillIDRef="3">'
                f'<hp:subList><hp:p id="{100 + r * 10 + c}"><hp:run charPrIDRef="0"><hp:t>R{r}C{c}</hp:t></hp:run></hp:p></hp:subList>'
                f'<hp:cellAddr colAddr="{c}" rowAddr="{r}"/>'
                f'<hp:cellSpan colSpan="1" rowSpan="1"/>'
                f'<hp:cellSz width="5000" height="1000"/>'
                f"</hp:tc>"
            )
        rows.append(f"<hp:tr>{''.join(cells)}</hp:tr>")
    return (
        '<hp:tbl id="1" rowCnt="4" colCnt="2" borderFillIDRef="3">'
        "<hp:cellzoneList>"
        f'<hp:cellzone startRowAddr="{start_row}" startColAddr="0" endRowAddr="{end_row}" endColAddr="1" borderFillIDRef="4"/>'
        "</hp:cellzoneList>"
        f"{''.join(rows)}"
        "</hp:tbl>"
    )


def test_l01_reorder_rows_remaps_contiguous_cellzone() -> None:
    table = _sample_table_with_cellzone(start_row=1, end_row=2)
    # Move rows (1, 2) to (0, 1) — still contiguous
    reordered = _reorder_rows(table, [2, 1, 0, 3])
    assert 'startRowAddr="0"' in reordered
    assert 'endRowAddr="1"' in reordered


def test_l01_reorder_rows_refuses_splitting_cellzone() -> None:
    table = _sample_table_with_cellzone(start_row=1, end_row=2)
    # Move row 1 -> 0 and row 2 -> 2 (row 0 lands between them at 1)
    with pytest.raises((TableStructureError, ValueError), match="cellzone"):
        _reorder_rows(table, [1, 0, 2, 3])
