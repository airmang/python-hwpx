# SPDX-License-Identifier: Apache-2.0
"""Saved references after removal, relocation and replacement on real HWPX inputs."""
from __future__ import annotations

from xml.etree import ElementTree as ET

import pytest

from hwpx import HwpxDocument
from hwpx.errors import HwpxValueError
from hwpx.tools.document_merge import append_document

from .test_cross_document_invariants import (
    BOOKMARK,
    EXTERNAL,
    FORM,
    MEMOS,
    PICTURE,
    _parts,
)
from .test_reference_edit_invariants import _references
from .test_table_edit_invariants import SECTION, read_archive_members


def _delete(doc, route, index):
    if route == "single":
        doc.paragraphs[index].remove()
    else:
        assert doc.sections[0].remove_paragraphs([index, index]) == 1


@pytest.mark.parametrize("route", ["single", "batch"])
def test_delete_form_start_preserves_other_stories_and_removes_its_end(route):
    with HwpxDocument.open(FORM) as doc:
        forms = [(f.name, f.value) for f in doc.fields.all if f.name != "본문"]
        key = doc.paragraphs[2].element.find("./{*}run/{*}ctrl/{*}fieldBegin").get("id")
        _delete(doc, route, 2)
        data = doc.to_bytes()
    root = ET.fromstring(read_archive_members(data)[SECTION])
    assert not any(e.get("beginIDRef") == key for e in root.iterfind(".//{*}fieldEnd"))
    with HwpxDocument.open(data) as saved:
        assert [(f.name, f.value) for f in saved.fields.all] == forms
        assert saved.paragraphs[4].text == "끝 앞 뒤 글"


@pytest.mark.parametrize("route", ["single", "batch"])
@pytest.mark.parametrize("kind", ["form-end", "memo-start", "memo-end"])
def test_partial_deletion_does_not_abandon_the_field_or_erase_a_surviving_memo(kind, route):
    with HwpxDocument.open(FORM if kind == "form-end" else MEMOS) as doc:
        if kind.startswith("memo"):
            doc.paragraphs[1].split_at(4)
        index = {"form-end": 5, "memo-start": 1, "memo-end": 2}[kind]
        before = doc.to_bytes()
        with pytest.raises(HwpxValueError, match="field") as error:
            if route == "batch":
                doc.sections[0].remove_paragraphs([0, index])
            else:
                doc.paragraphs[index].remove()
        assert error.value.code == "ref-text-range-unsupported"
        assert doc.to_bytes() == before


@pytest.mark.parametrize("kind", ["memo", "form"])
def test_deleting_both_ends_together_is_allowed(kind):
    with HwpxDocument.open(MEMOS if kind == "memo" else FORM) as doc:
        if kind == "memo":
            doc.paragraphs[1].split_at(4)
        indices = [2, 1] if kind == "memo" else [5, 4, 3, 2]
        assert doc.sections[0].remove_paragraphs(indices) == len(indices)
        data = doc.to_bytes()
    with HwpxDocument.open(data) as saved:
        if kind == "memo":
            assert [m.text for m in saved.notes.memos] == ["메모 2"]
        else:
            assert [f.name for f in saved.fields.all] == ["칸", "붙음", "한줄"]


@pytest.mark.parametrize("kind", ["form", "memo"])
@pytest.mark.parametrize("move", ["start", "end", "insert", "other-section"])
def test_move_cannot_change_which_paragraphs_a_field_selects(kind, move):
    with HwpxDocument.open(MEMOS if kind == "memo" else FORM) as doc:
        if kind == "memo":
            doc.paragraphs[1].split_at(4)
        ps = doc.paragraphs
        start, end = (ps[1], ps[2]) if kind == "memo" else (ps[2], ps[5])
        other = doc.add_section().paragraphs[0]
        before = doc.to_bytes()
        with pytest.raises(HwpxValueError) as error:
            if move == "start":
                start.move_after(end)
            elif move == "end":
                end.move_before(start)
            elif move == "insert":
                ps[-1].move_after(start)
            else:
                end.move_before(other)
        assert error.value.code == "ref-text-range-unsupported"
        assert doc.to_bytes() == before


@pytest.mark.parametrize("route", ["single", "batch"])
def test_shared_image_survives_move_and_replacement_until_last_reference_leaves(route):
    with HwpxDocument.new() as doc:
        for _ in range(2):
            append_document(doc, EXTERNAL / "reader_writer__SimplePicture.hwpx")
        first, second = [p for p in doc.paragraphs if p.pictures]
        second.move_before(first)
        raw = next(v for k, v in read_archive_members(PICTURE.read_bytes()).items() if k.startswith("BinData/"))
        doc.media.replace_picture(raw, "png", index=0)
        _, refs, _, _ = _parts(doc.to_bytes())
        assert len(set(refs)) == 2
        _delete(doc, route, 1)
        hashes, remaining, _, _ = _parts(doc.to_bytes())
        assert remaining == [refs[1]] and list(hashes.elements()) == remaining
        _delete(doc, route, 1)
        assert _parts(doc.to_bytes())[:2] == ({}, [])


@pytest.mark.parametrize("place", ["body", "cell", "other-section"])
def test_rename_after_move_keeps_cross_references_and_link_options(place):
    with HwpxDocument.open(BOOKMARK) as doc:
        mark = doc.refs.bookmarks[0]
        host = doc.paragraphs[2]
        host.add_hyperlink("#가운데", "이동")
        host.element.find(".//{*}stringParam[@name='Command']").text = "?가운데|안내;0;0;0;"
        doc.refs.add_cross_reference("가운데", paragraph=host)
        if place == "cell":
            target = doc.add_table(1, 1).cell(0, 0).paragraphs[0]
        elif place == "other-section":
            target = doc.add_section().paragraphs[0]
        else:
            target = doc.paragraphs[-1]
        doc.paragraphs[1].move_after(target)
        doc.to_bytes()
        mark.rename("새 위치")
        data = doc.to_bytes()
    with HwpxDocument.open(data) as saved:
        assert [m.name for m in saved.refs.bookmarks] == ["새 위치"]
        assert [x.target for x in saved.refs.cross_references] == ["새 위치"]
        link, = saved.refs.hyperlinks
        assert (link.url, link.text) == ("#새 위치", "이동")
        assert link.element.find("./{*}parameters/*[@name='Command']").text == "?새 위치|안내;0;0;0;"
        cross = saved.refs.cross_references[0]
        assert cross.element.find("./{*}parameters/*[@name='Command']").text == "?새 위치;6;0;0;0;"


def test_complete_memo_can_move_and_its_selection_follows_replacement():
    with HwpxDocument.open(MEMOS) as doc:
        p = doc.paragraphs[1]
        p.move_after(doc.paragraphs[2])
        doc.to_bytes()
        p.text = "변경한 문단 1"
        data = doc.to_bytes()
    last = ET.fromstring(read_archive_members(data)[SECTION]).findall("./{*}p")[-1]
    text, [memo] = _references(last)
    assert memo[0] == "MEMO" and memo[-1] == text == "변경한 문단 1"


@pytest.mark.parametrize("name", ["중복", "#위치", "위치;설명", "위치|설명"])
def test_rename_refuses_ambiguous_or_unrepresentable_targets_before_writing(name):
    with HwpxDocument.open(BOOKMARK) as doc:
        doc.paragraphs[2].add_bookmark("중복")
        doc.paragraphs[2].add_hyperlink("#가운데", "찾기")
        doc.refs.add_cross_reference("가운데", paragraph=doc.paragraphs[2])
        before = doc.to_bytes()
        with pytest.raises(HwpxValueError) as error:
            doc.refs.bookmarks[0].rename(name)
        assert error.value.code == ("ref-bookmark-name-conflict" if name == "중복" else "ref-bookmark-name-unsupported")
        assert doc.to_bytes() == before


def test_repeated_rename_uses_the_right_spelling_for_each_field_type():
    with HwpxDocument.open(BOOKMARK) as doc:
        doc.paragraphs[2].add_hyperlink("#가운데", "찾기")
        doc.refs.add_cross_reference("가운데", paragraph=doc.paragraphs[2])
        mark = doc.refs.bookmarks[0]
        for name in ("첫째:위치", "둘째?위치", "끝"):
            mark.rename(name)
            with HwpxDocument.open(doc.to_bytes()) as saved:
                assert saved.refs.hyperlinks[0].url == "#" + name
                assert saved.refs.cross_references[0].target == name


@pytest.mark.parametrize("remove", ["bookmark", "paragraph", "table"])
def test_check_reports_deleted_destinations_without_erasing_link_text(remove):
    from hwpx.tools.check import check

    def missing(data):
        report = check(data)
        assert report.complete
        return sorted((f.where["fieldType"], f.where["target"]) for f in report.findings
                      if f.code == "reference-target-missing" and f.level == "note")

    with HwpxDocument.open(BOOKMARK) as doc:
        host = doc.paragraphs[2]
        host.add_hyperlink("#가운데", "찾기")
        host.add_hyperlink("https://example.com/#가운데", "외부")
        doc.refs.add_cross_reference("가운데", paragraph=host)
        table = doc.add_table(1, 1)
        table_id = table.element.get("id")
        doc.refs.add_cross_reference(table, paragraph=host)
        assert not missing(doc.to_bytes())
        if remove == "bookmark":
            doc.refs.bookmarks[0].remove()
        elif remove == "paragraph":
            doc.paragraphs[1].remove()
        else:
            table.remove()
        data = doc.to_bytes()
        expected = [("CROSSREF", "#" + table_id)] if remove == "table" else [
            ("CROSSREF", "가운데"), ("HYPERLINK", "가운데")]
        assert missing(data) == expected
    with HwpxDocument.open(data) as saved:
        assert [link.text for link in saved.refs.hyperlinks] == ["찾기", "외부"]


def test_check_finds_a_deleted_outline_in_a_hancom_table_of_contents():
    from hwpx.tools.check import check

    from .test_native_cross_references import GOLD

    with HwpxDocument.open(GOLD) as doc:
        reference, = doc.refs.cross_references
        target = reference.target
        heading = next(p for p in doc.paragraphs if p.element.get("id") == target[1:])
        assert not [f for f in check(doc.to_bytes()).findings if f.code == "reference-target-missing"]
        heading.remove()
        report = check(doc.to_bytes())
        assert report.complete
        missing = [f.where for f in report.findings if f.code == "reference-target-missing"]
        assert sorted(f["fieldType"] for f in missing) == ["CROSSREF", "HYPERLINK"]
        assert all(f["target"] == target and f["targetType"] == "TARGET_OUTLINE" for f in missing)


def test_reordering_an_interior_paragraph_keeps_it_inside_its_form():
    with HwpxDocument.open(FORM) as doc:
        ps = doc.paragraphs
        before = doc.to_bytes()
        with pytest.raises(HwpxValueError) as error:
            ps[3].move_after(ps[-1])
        assert error.value.code == "ref-text-range-unsupported"
        assert doc.to_bytes() == before
        ps[3].move_after(ps[4])
        with HwpxDocument.open(doc.to_bytes()) as saved:
            assert saved.fields.all[0].value == "첫 줄\n\n가운데 문단\n끝 앞"


def test_insertion_exactly_at_a_bookmark_keeps_it_before_the_inserted_text():
    with HwpxDocument.open(BOOKMARK) as doc:
        paragraph = doc.paragraphs[1]
        text, [point] = _references(paragraph.element)
        offset = point[4]
        paragraph.text = text[:offset] + "추가" + text[offset:]
        data = doc.to_bytes()
    saved = ET.fromstring(read_archive_members(data)[SECTION]).findall("./{*}p")[1]
    actual, [mark] = _references(saved)
    assert actual == text[:offset] + "추가" + text[offset:]
    assert mark == point


@pytest.mark.parametrize("terminator", [";", ""])
def test_rename_keeps_the_link_name_and_nondefault_cross_reference_options(terminator):
    with HwpxDocument.open(BOOKMARK) as doc:
        host = doc.paragraphs[2]
        host.add_hyperlink("#가운데", "이동")
        cross = doc.refs.add_cross_reference(
            "가운데", paragraph=host, content_type="OBJECT_TYPE_CONTENTS", hyperlink=True,
        )
        # The reader also accepts RefPath without a trailing delimiter.
        cross.element.find("./{*}parameters/*[@name='RefPath']").text = "?가운데" + terminator
        before = doc.to_bytes()
    with HwpxDocument.open(before) as doc:
        doc.refs.bookmarks[0].rename("목표")
        data = doc.to_bytes()
    saved = ET.fromstring(read_archive_members(data)[SECTION]).findall("./{*}p")[2]
    _, [link, cross] = _references(saved)
    assert link[1] == "#목표"
    assert dict(link[3])["Command"] == "?목표;0;0;0;"
    params = dict(cross[3])
    assert params["RefPath"] == "?목표" + terminator
    assert params["Command"] == "?목표;6;2;1;0;"
    assert (params["RefContentType"], params["RefHyperLink"]) == ("OBJECT_TYPE_CONTENTS", "true")


def test_missing_bookmark_is_reported_at_the_master_page_link():
    from hwpx.tools.check import check

    with HwpxDocument.open(BOOKMARK) as doc:
        page = doc.parts.add_master_page(text="바탕쪽", section=0)
        page.paragraphs[0].add_hyperlink("#가운데", "이동")
        before = check(doc.to_bytes())
        assert before.complete
        assert not [f for f in before.findings if f.code == "reference-target-missing"]
        doc.refs.bookmarks[0].remove()
        after = check(doc.to_bytes())
        assert after.complete
        missing = [(f.part, f.where["target"]) for f in after.findings
                   if f.code == "reference-target-missing"]
        assert missing == [(page.part_name, "가운데")]


def test_range_bookmark_start_cannot_move_past_its_end():
    with HwpxDocument.open(FORM) as doc:
        ps = doc.paragraphs
        mark = ps[2].element.find("./{*}run/{*}ctrl/{*}fieldBegin")
        mark.set("type", "BOOKMARK")
        before = ET.tostring(doc.sections[0].element)
        with pytest.raises(HwpxValueError) as exc:
            ps[2].move_after(ps[5])
        assert exc.value.code == "ref-text-range-unsupported"
        assert ET.tostring(doc.sections[0].element) == before


@pytest.mark.parametrize("native", [False, True])
def test_cross_paragraph_fields_exclude_other_stories_and_keep_direct_indices(native):
    from lxml import etree

    from hwpx.oxml._reference_text import _spans
    from hwpx.oxml.namespaces import HP

    make = etree if native else ET
    parent = make.Element("story")

    def marker(story, name, **attrs):
        para = make.SubElement(story, HP + "p")
        run = make.SubElement(para, HP + "run")
        return make.SubElement(make.SubElement(run, HP + "ctrl"), HP + name, attrs)

    marker(parent, "fieldBegin", type="BOOKMARK", id="7")
    middle = make.SubElement(parent, HP + "p")
    nested = make.SubElement(middle, HP + "subList")
    marker(nested, "fieldBegin", type="MEMO", id="7")
    marker(nested, "fieldEnd", beginIDRef="7")
    make.SubElement(parent, "metadata")
    end = marker(parent, "fieldEnd", beginIDRef="7")
    assert list(_spans(parent)) == [(0, 2, "BOOKMARK", end)]


def test_local_link_does_not_require_iterating_all_paragraphs():
    from lxml import etree

    from hwpx.oxml._reference_text import _spans
    from hwpx.oxml.namespaces import HP

    class NoParagraphWalk(etree.ElementBase):
        def iterfind(self, path, *args, **kwargs):
            pytest.fail(f"unexpected paragraph scan for a local link: {path}")

    parser = etree.XMLParser()
    parser.set_element_class_lookup(etree.ElementDefaultClassLookup(element=NoParagraphWalk))
    parent = parser.makeelement("story")
    run = etree.SubElement(etree.SubElement(parent, HP + "p"), HP + "run")
    etree.SubElement(etree.SubElement(run, HP + "ctrl"), HP + "fieldBegin", type="HYPERLINK", id="7")
    etree.SubElement(etree.SubElement(run, HP + "ctrl"), HP + "fieldEnd", beginIDRef="7")
    assert list(_spans(parent)) == []
