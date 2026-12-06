# SPDX-License-Identifier: Apache-2.0
import io
import zipfile
from pathlib import Path

import pytest
from lxml import etree

from hwpx import HwpxDocument
from hwpx.body_patch import apply_body_ops
from hwpx.errors import HwpxValueError
from hwpx.tools.document_merge import append_document

SECTION = "Contents/section0.xml"
HP = "http://www.hancom.co.kr/hwpml/2011/paragraph"
PICTURE = (
    Path(__file__).parent
    / "fixtures/hancom_saved/pages_empty_paragraph_picture_down_1600.hwpx"
)


def _parts(data):
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        return {item: archive.read(item) for item in archive.namelist()}


def _edit_section(data, edit):
    result = io.BytesIO()
    with (
        zipfile.ZipFile(io.BytesIO(data)) as archive,
        zipfile.ZipFile(result, "w") as out,
    ):
        for info in archive.infolist():
            payload = archive.read(info)
            out.writestr(info, edit(payload) if info.filename == SECTION else payload)
    return result.getvalue()


@pytest.mark.parametrize("prefix", ["alias", ""])
def test_delete_targets_index_with_mixed_paragraph_prefixes(prefix):
    doc = HwpxDocument.new()
    for text in ("첫째", "남겨 둘 둘째", "지울 셋째", "남겨 둘 넷째"):
        doc.add_paragraph(text)

    def alias_second(xml):
        start = xml.rindex(b"<hp:p ", 0, xml.index("남겨 둘 둘째".encode()))
        end = xml.index(b"</hp:p>", start) + len(b"</hp:p>")
        tag = f"{prefix}:p" if prefix else "p"
        decl = f"xmlns:{prefix}" if prefix else "xmlns"
        block = xml[start:end].replace(b"<hp:p ", f'<{tag} {decl}="{HP}" '.encode(), 1)
        return xml[:start] + block.replace(b"</hp:p>", f"</{tag}>".encode()) + xml[end:]

    original = _edit_section(doc.to_bytes(), alias_second)
    result = apply_body_ops(
        original, [{"op": "delete_paragraph", "index": 2}], partial=False
    )
    assert result.ok
    assert [p.text for p in HwpxDocument.open(result.data).paragraphs] == [
        "첫째",
        "남겨 둘 둘째",
        "남겨 둘 넷째",
    ]


@pytest.mark.parametrize("op", ["replace_text", "restyle_text"])
def test_text_search_matches_decoded_characters_and_preserves_other_references(op):
    doc = HwpxDocument.new()
    doc.add_paragraph("한 & 둘 & 셋")
    raw = _edit_section(doc.to_bytes(), lambda xml: xml.replace(b"&amp;", b"&#38;", 1))
    args = {"replace": "lt"} if op == "replace_text" else {"text_color": "#FF0000"}
    refused = apply_body_ops(raw, [{"op": op, "find": "amp", **args}], partial=False)
    assert refused.skipped and refused.data == raw
    good = apply_body_ops(raw, [{"op": op, "find": "& 둘", **args}], partial=False)
    assert good.ok
    if op == "replace_text":
        assert HwpxDocument.open(good.data).paragraphs[0].text == "한 lt & 셋"
        assert b"&amp;" in _parts(good.data)[SECTION]


def test_picture_clones_have_unique_identities_and_keep_the_picture_data():
    raw = PICTURE.read_bytes()
    op = {"op": "insert_paragraph_by_clone", "ref_index": 3, "count": 2}
    result = apply_body_ops(raw, [op, op], partial=False)
    assert result.ok
    before, after = _parts(raw), _parts(result.data)
    pics = list(etree.fromstring(after[SECTION]).iter(f"{{{HP}}}pic"))
    assert len(pics) == 5
    for key in ("id", "instid"):
        assert len({pic.attrib[key] for pic in pics}) == len(pics)
    assert len({pic.xpath(".//@binaryItemIDRef")[0] for pic in pics}) == 1
    assert {k: v for k, v in before.items() if k != SECTION} == {
        k: v for k, v in after.items() if k != SECTION
    }


def test_merge_refusal_for_missing_fill_image_preserves_target_package():
    source = HwpxDocument.new()
    name, data = next(
        (n, v)
        for n, v in _parts(PICTURE.read_bytes()).items()
        if n.startswith("BinData/")
    )
    image_id = source.media.add_image(data, Path(name).suffix.lstrip("."))
    source.add_table(1, 1).set_cell_fill_image(0, 0, image_id)
    image = next(
        n for n in source.parts.headers[0].element.iter() if n.get("binaryItemIDRef")
    )
    image.set("binaryItemIDRef", "missingImage")
    target = HwpxDocument.new()
    target.add_paragraph("keep my edits")
    before = _parts(target.to_bytes())
    with pytest.raises(HwpxValueError, match="missingImage"):
        append_document(target, source)
    assert _parts(target.to_bytes()) == before


def test_copy_keeps_lexical_text_and_field_ends_follow_their_own_begin():
    doc = HwpxDocument.new()
    heading = doc.add_heading("원본", level=1)
    holder = doc.add_paragraph("field")
    doc.refs.add_cross_reference(heading, paragraph=holder)
    raw = _edit_section(
        doc.to_bytes(), lambda xml: xml.replace(b">field<", b">&#102;ield<")
    )
    result = apply_body_ops(
        raw, [{"op": "insert_paragraph_by_clone", "ref_index": 1}], partial=False
    )
    assert result.ok
    section = _parts(result.data)[SECTION]
    assert section.count(b">&#102;ield<") == 2
    holder, clone = etree.fromstring(section).findall(f"{{{HP}}}p")[-2:]
    begin, copied_begin = (
        next(p.iter(f"{{{HP}}}fieldBegin")).get("id") for p in (holder, clone)
    )
    assert copied_begin != begin
    assert next(clone.iter(f"{{{HP}}}fieldEnd")).get("beginIDRef") == copied_begin


def test_dangling_fill_in_an_unselected_section_does_not_block_merge():
    source = HwpxDocument.new()
    source.add_paragraph("selected")
    source.add_section()
    name, data = next(
        (n, v)
        for n, v in _parts(PICTURE.read_bytes()).items()
        if n.startswith("BinData/")
    )
    source.add_table(1, 1, section=source.sections[-1]).set_cell_fill_image(
        0, 0, source.media.add_image(data, Path(name).suffix.lstrip("."))
    )
    image = next(
        n for n in source.parts.headers[0].element.iter() if n.get("binaryItemIDRef")
    )
    image.set("binaryItemIDRef", "unusedMissingImage")
    target = HwpxDocument.new()
    append_document(target, source, source_section_index=0)
    assert HwpxDocument.open(target.to_bytes()).paragraphs[-1].text == "selected"
