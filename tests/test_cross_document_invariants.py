# SPDX-License-Identifier: Apache-2.0
"""Compare both sides of a transfer after saving, including the objects their IDs resolve to."""
from __future__ import annotations

import copy
import hashlib
from collections import Counter
from xml.etree import ElementTree as ET

import pytest

from hwpx import HwpxDocument
from hwpx.errors import HwpxValueError
from hwpx.tools.document_merge import (
    _strip_embedded_section_properties,
    append_document,
    insert_document,
)

from .test_merge_references import FIXTURES, TARGET, _Definitions, _named
from .test_reference_edit_invariants import _references
from .test_table_edit_invariants import SECTION, read_archive_members

SAVED = FIXTURES / "hancom_saved"
EXTERNAL = FIXTURES / "hwpxlib_corpus"
ROUTES = ("append", "insert", "paragraph")
FORM = SAVED / "form_fields_spanning_before.hwpx"
BOOKMARK = SAVED / "mid_text_bookmark.hwpx"
MEMOS = SAVED / "memos_numbered.hwpx"
PICTURE = SAVED / "picture_cropped.hwpx"


def transfer(target, source, route, index):
    position = len(target.paragraphs)
    if route == "paragraph":
        source.paragraphs[index].copy_to(target.paragraphs[-1])
        return position, 1
    if route == "insert":
        report = insert_document(target, source, after_paragraph_index=0)
        return 1, report["paragraphsInserted"]
    report = append_document(target, source)
    return position, report["paragraphsInserted"]


def _definitions(doc, paragraphs):
    copies = [copy.deepcopy(p.element) for p in paragraphs]
    _strip_embedded_section_properties(copies)
    return _named(copies, _Definitions(doc))


SOURCES = [
    (SAVED / "form_field_line_break.hwpx", 1),
    (SAVED / "hyperlink_field_runs_word_import.hwpx", 1),
    (MEMOS, 1),
    (EXTERNAL / "reader_writer__SimpleEquation.hwpx", 0),
    (EXTERNAL / "reader_writer__SimpleTable.hwpx", 0),
    (EXTERNAL / "reader_writer__SimplePicture.hwpx", 0),
    (EXTERNAL / "reader_writer__SimpleOLE.hwpx", 0),
]


@pytest.mark.parametrize("path,index", SOURCES, ids=[p.stem for p, _ in SOURCES])
@pytest.mark.parametrize("route", ROUTES)
def test_definitions_of_both_documents_survive_transfer(path, index, route):
    with HwpxDocument.open(path) as source, HwpxDocument.open(TARGET) as target:
        original = source.to_bytes()
        expected = _definitions(source, [source.paragraphs[index]] if route == "paragraph" else source.paragraphs)
        ours = _definitions(target, target.paragraphs)
        assert expected and ours
        start, count = transfer(target, source, route, index)
        data = target.to_bytes()
        assert source.to_bytes() == original
    with HwpxDocument.open(data) as merged:
        ps = list(merged.paragraphs)
        assert _definitions(merged, ps[start:start + count]) == expected
        assert _definitions(merged, ps[:start] + ps[start + count:]) == ours


@pytest.mark.parametrize("kind", ["style", "paraPr", "charPr", "font"])
def test_missing_source_definition_cannot_fall_through_to_the_receivers_id(kind):
    with HwpxDocument.open(BOOKMARK) as source, HwpxDocument.open(BOOKMARK) as target:
        header = source.parts.headers[0].element
        para = source.paragraphs[1].element
        run = para.find("./{*}run")
        char = header.find(".//{{*}}charPr[@id='{}']".format(run.get("charPrIDRef")))
        if kind == "font":
            key = char.find("./{*}fontRef").get("hangul")
            lost = header.find(f".//{{*}}fontface[@lang='HANGUL']/{{*}}font[@id='{key}']")
        else:
            key = (run if kind == "charPr" else para).get(kind + "IDRef")
            lost = header.find(f".//{{*}}{kind}[@id='{key}']")
        lost.getparent().remove(lost)
        before = target.to_bytes()
        with pytest.raises(HwpxValueError) as fault:
            source.paragraphs[1].copy_to(target.paragraphs[0])
        assert fault.value.code == "document-merge-unsupported-reference"
        assert target.to_bytes() == before


@pytest.mark.parametrize("route", ROUTES)
def test_only_the_incoming_link_follows_a_renamed_bookmark(route):
    with HwpxDocument.open(BOOKMARK) as source, HwpxDocument.open(BOOKMARK) as target:
        source.paragraphs[1].add_hyperlink("#가운데", "원본")
        target.paragraphs[1].add_hyperlink("#가운데", "기존")
        target.paragraphs[2].add_bookmark("가운데_1")
        transfer(target, source, route, 1)
        data = target.to_bytes()
    with HwpxDocument.open(data) as merged:
        assert {b.name for b in merged.refs.bookmarks} == {"가운데", "가운데_1", "가운데_2"}
        links = {link.text: link.url for p in merged.paragraphs for link in p.hyperlinks}
        assert links == {"원본": "#가운데_2", "기존": "#가운데"}
        next(b for b in merged.refs.bookmarks if b.name == "가운데_2").rename("복사본")
        assert {link.text: link.url for p in merged.paragraphs for link in p.hyperlinks} == {
            "원본": "#복사본", "기존": "#가운데"}


def _memo_snapshot(data):
    rows = []
    for para in ET.fromstring(read_archive_members(data)[SECTION]).findall("./{*}p"):
        # A real Hancom file with two memos numbered 1 already has no end
        # for the second. Its extent is unknown, it must not acquire a guessed end.
        begin = para.find("./{*}run/{*}ctrl/{*}fieldBegin")
        if begin is not None and para.find("./{*}run/{*}ctrl/{*}fieldEnd") is None:
            params = [(p.get("name"), p.text) for p in begin.findall("./{*}parameters/*")]
            text = "".join(n.text or "" for n in para.findall("./{*}run/{*}t"))
            refs = [("MEMO", "", begin.get("id"), params, None, None, None)]
        else:
            text, refs = _references(para)
        for kind, _, key, params, start, end, display in refs:
            assert kind == "MEMO"
            field = para.find(f".//{{*}}fieldBegin[@id='{key}']")
            body = "".join(field.find("./{*}subList").itertext())
            values = dict(params)
            number = values["Number"]
            assert field.get("zorder") == values["Command"].split("/")[2] == number
            rows.append((key, values["ID"], number, (text, start, end, display, body)))
    return rows


@pytest.mark.parametrize("route", ROUTES)
@pytest.mark.parametrize("file", [MEMOS, SAVED / "memos_same_number.hwpx"])
def test_imported_memos_have_independent_numbers_bodies_and_selections(file, route):
    with HwpxDocument.open(file) as source, HwpxDocument.open(MEMOS) as target:
        before = _memo_snapshot(target.to_bytes())
        expected = _memo_snapshot(source.to_bytes())
        if route == "paragraph":
            expected = expected[:1]
        transfer(target, source, route, 1)
        out = target.to_bytes()
    rows = _memo_snapshot(out)
    assert len(rows) == len(before) + len(expected)
    assert all(r in rows for r in before)
    assert [r[-1] for r in rows if r not in before] == [r[-1] for r in expected]
    for i in range(3):
        assert len({r[i] for r in rows}) == len(rows)
    with HwpxDocument.open(out) as merged:
        assert len(merged.notes.memos) == len(rows)


@pytest.mark.parametrize("index", [2, 5])
def test_copying_one_end_of_a_spanning_form_does_not_bind_to_a_foreign_field(index):
    with HwpxDocument.open(FORM) as source, HwpxDocument.open(FORM) as target:
        before = target.to_bytes()
        with pytest.raises(HwpxValueError) as err:
            source.paragraphs[index].copy_to(target.paragraphs[-1])
        assert err.value.code == "document-merge-unsupported-reference"
        assert target.to_bytes() == before


def _parts(data):
    parts = read_archive_members(data)
    manifest = ET.fromstring(parts["Contents/content.hpf"])
    items = {n.get("id"): n for n in manifest.findall(".//{*}item")}
    section = ET.fromstring(parts[SECTION])
    refs = [v for node in section.iter() for k, v in node.attrib.items()
            if k in ("binaryItemIDRef", "fileIDRef", "imageIDRef") and v]
    hashes = {k: hashlib.sha256(v).hexdigest() for k, v in parts.items() if k.startswith("BinData/")}
    targets = [hashes.get(items[key].get("href"), items[key].get("href")) for key in refs]
    equations = [n.text for n in section.findall(".//{*}equation/{*}script")]
    tables = [tuple("".join(c.itertext()) for c in n.findall("./{*}tr/{*}tc")) for n in section.findall(".//{*}tbl")]
    return Counter(hashes.values()), targets, equations, tables


@pytest.mark.parametrize("kind", ["Picture", "OLE", "Video", "Table", "Equation"])
@pytest.mark.parametrize("route", ROUTES)
def test_repeated_import_reuses_identical_parts_and_preserves_each_instance(kind, route):
    path = EXTERNAL / ("reader_writer__Simple" + kind + ".hwpx")
    source_parts, src, equations, tables = _parts(path.read_bytes())
    dest_parts, dst, _, _ = _parts(PICTURE.read_bytes())
    assert src or equations or tables
    with HwpxDocument.open(path) as source, HwpxDocument.open(PICTURE) as target:
        transfer(target, source, route, 0)
        first = target.to_bytes()
        with HwpxDocument.open(first) as again:
            transfer(again, source, route, 0)
            out = again.to_bytes()
    hashes, actual, eq, cells = _parts(out)
    assert actual == (src * 2 + dst if route == "insert" else dst + src * 2)
    assert (eq, cells) == (equations * 2, tables * 2)
    assert hashes == dest_parts | source_parts


@pytest.mark.parametrize("route", ["append", "insert"])
def test_table_and_bookmark_cross_references_follow_their_own_namespaces(route):
    with HwpxDocument.open(BOOKMARK) as source, HwpxDocument.open(BOOKMARK) as target:
        table = source.add_table(1, 1)
        table.cell(0, 0).text = "가져온 표"
        source.refs.add_cross_reference(table, paragraph=source.paragraphs[1])
        source.refs.add_cross_reference("가운데", paragraph=source.paragraphs[1])
        target.refs.add_cross_reference("가운데", paragraph=target.paragraphs[1])
        transfer(target, source, route, 1)
        data = target.to_bytes()
    with HwpxDocument.open(data) as merged:
        destination = "#" + merged.tables[0].element.get("id")
        cross = list(merged.refs.cross_references)
        assert sorted(x.target for x in cross) == sorted([destination, "가운데", "가운데_1"])
        for x in cross:
            params = {n.get("name"): n.text for n in x.element.findall("./{*}parameters/*")}
            assert params["Command"].startswith(params["RefPath"])


def test_field_bookmark_and_forward_link_keep_their_destination_and_link_options():
    from lxml.etree import SubElement

    from hwpx.oxml.namespaces import HP

    with HwpxDocument.open(BOOKMARK) as target, HwpxDocument.new() as source:
        link = source.add_paragraph("먼저")
        link.add_hyperlink("#가운데", "본문으로")
        command = link.element.find(".//{*}stringParam[@name='Command']")
        command.text = "?가운데|도움말;0;0;0;"
        for tag, attrs in [("fieldBegin", {"type": "BOOKMARK", "name": " 가운데 ", "id": "123"}),
                           ("fieldEnd", {"beginIDRef": "123"})]:
            run = source.add_paragraph("범위").runs[0].element
            SubElement(SubElement(run, HP + "ctrl"), HP + tag, attrs)
        append_document(target, source)
        data = target.to_bytes()
    with HwpxDocument.open(data) as merged:
        assert sorted(b.name for b in merged.refs.bookmarks) == ["가운데", "가운데_1"]
        assert merged.refs.hyperlinks[0].url == "#가운데_1"
        assert merged.sections[0].element.find(".//{*}stringParam[@name='Command']").text == "?가운데_1|도움말;0;0;0;"


def test_copying_a_link_without_its_bookmark_cannot_capture_a_foreign_destination():
    with HwpxDocument.open(BOOKMARK) as target, HwpxDocument.open(BOOKMARK) as source:
        source.paragraphs[2].add_hyperlink("#가운데", "연결")
        before = target.to_bytes()
        with pytest.raises(HwpxValueError) as err:
            source.paragraphs[2].copy_to(target.paragraphs[-1])
        assert err.value.code == "document-merge-unsupported-reference"
        assert before == target.to_bytes()


def test_replacing_one_of_two_identical_imports_does_not_modify_the_other():
    with HwpxDocument.new() as target, HwpxDocument.open(EXTERNAL / "reader_writer__SimplePicture.hwpx") as source:
        append_document(target, source)
        append_document(target, source)
        data = target.to_bytes()
        hashes, refs, _, _ = _parts(data)
        assert len(hashes) == 1 and refs[0] == refs[1]
        png = next(v for k, v in read_archive_members(PICTURE.read_bytes()).items() if k.startswith("BinData/"))
        target.media.replace_picture(png, "png", index=0)
        new, pictures, _, _ = _parts(target.to_bytes())
        assert len(new) == 2 and pictures == [hashlib.sha256(png).hexdigest(), refs[1]]


def test_merge_report_counts_inline_memo_bodies_even_when_their_source_id_is_shared():
    with HwpxDocument.open(SAVED / "memos_same_number.hwpx") as source, HwpxDocument.open(MEMOS) as target:
        report = append_document(target, source)
        assert report["memosCopied"] == 2


def test_numbered_links_do_not_reinterpret_other_target_types_as_paragraph_ids():
    from hwpx.oxml.namespaces import HP
    from hwpx.tools.document_merge import _follow_paragraph_links

    paragraph = ET.Element(f"{HP}p", id="21")
    table = ET.SubElement(paragraph, f"{HP}tbl", id="22")
    paths = []
    for kind in ("TARGET_OUTLINE", "TARGET_TABLE", "TARGET_PICTURE", "TARGET_EQUATION"):
        field = ET.SubElement(paragraph, f"{HP}fieldBegin", type="CROSSREF")
        params = ET.SubElement(field, f"{HP}parameters")
        ET.SubElement(params, f"{HP}stringParam", name="RefType").text = kind
        path = ET.SubElement(params, f"{HP}stringParam", name="RefPath")
        path.text = "?#12;"
        paths.append(path)
    _follow_paragraph_links([paragraph], [(paragraph, "12")], [(table, "12")])
    assert [p.text for p in paths] == ["?#21;", "?#22;", "?#12;", "?#12;"]


def test_imported_memo_command_and_parameter_share_the_new_shape():
    with HwpxDocument.open(MEMOS) as source, HwpxDocument.open(MEMOS) as target:
        shape = source.styles.ensure_memo_shape(fill_color="#FEDCBA")
        other = target.styles.ensure_memo_shape(fill_color="#123456")
        assert shape == other
        # The fixture uses the default sentinel. Supply an explicit field override.
        params = {n.get("name"): n for n in source.paragraphs[1].element.findall(
            ".//{*}fieldBegin/{*}parameters/*")}
        params["MemoShapeIDRef"].text = shape
        params["Command"].text = params["Command"].text.replace("MEMO/65535/", f"MEMO/{shape}/")
        source.sections[0].mark_dirty()
        with HwpxDocument.open(source.to_bytes()) as prepared:
            index, _ = transfer(target, prepared, "paragraph", 1)
        data = target.to_bytes()
    saved = ET.fromstring(read_archive_members(data)[SECTION]).findall("./{*}p")[index]
    _, [memo] = _references(saved)
    values = dict(memo[3])
    new_id = values["MemoShapeIDRef"]
    assert new_id != other
    assert values["Command"].split("/")[1] == new_id
    with HwpxDocument.open(data) as merged:
        assert merged.styles.memo_shapes[other].fill_color == "#123456"
        assert merged.styles.memo_shapes[new_id].fill_color == "#FEDCBA"
