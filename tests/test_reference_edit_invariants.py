# SPDX-License-Identifier: Apache-2.0
"""Read reference destinations and boundaries directly from the saved section."""

from __future__ import annotations

from xml.etree import ElementTree as ET

import pytest

from hwpx import HwpxDocument
from hwpx.errors import HwpxValueError
from hwpx.table_patch import fill_cells

from .test_table_edit_invariants import (
    FIXTURES,
    SECTION,
    TABLE,
    _read,
    read_archive_members,
)


def _references(para):
    """Return (kind, name, begin ID, parameters, start, end, display) per reference."""
    active, records = {}, []
    text = ""
    for node in para.findall("./{*}run/*"):
        if node.tag.endswith("}t"):
            text += _read(node)
        elif node.tag.endswith("}ctrl"):
            for field in node:
                if field.tag.endswith("}bookmark"):
                    records.append(("point", field.get("name"), None, (), len(text), len(text), ""))
                elif field.tag.endswith("}fieldBegin"):
                    key = field.get("id")
                    assert key and key not in active, "duplicate reference"
                    params = tuple((p.get("name"), p.text) for p in field.findall("./{*}parameters/*"))
                    active[key] = (field.get("type"), field.get("name"), key, params, len(text))
                elif field.tag.endswith("}fieldEnd"):
                    key = field.get("beginIDRef")
                    assert key in active, "dangling end"
                    entry = active.pop(key)
                    records.append((*entry, len(text), text[entry[4]:]))
    assert not active, "dangling start"
    return text, records


CASES = [
    ("mid_text_bookmark", 1, "가나다라", "새 가나다라", "point", 7, ""),
    ("hyperlink_field_runs_word_import", 1, "mixed link", "new link", "HYPERLINK", 11, "new link"),
    ("form_field_unnamed_before", 1, "이름: 이름", "이름: 김하늘", "CLICK_HERE", 4, "김하늘"),
    ("form_field_line_break", 1, "서울", "경기도", "CLICK_HERE", 4, "경기도\n종로구"),
    ("memos_in_fields", 0, "참가", "참여자", "MEMO", 16, "참여자"),
]


@pytest.mark.parametrize("case", CASES, ids=[row[0] for row in CASES])
def test_hancom_saved_paragraph_edit_retains_the_reference(case):
    name, index, old, value, kind, offset, display = case
    source = (FIXTURES / "hancom_saved" / (name + ".hwpx")).read_bytes()
    orig = ET.fromstring(read_archive_members(source)[SECTION]).findall("./{*}p")[index]
    text, [before] = _references(orig)
    assert before[0] == kind and old in text
    if kind == "HYPERLINK":
        assert dict(before[3])["Path"] == "https://example.com/"
    new = text.replace(old, value)
    with HwpxDocument.open(source) as doc:
        doc.paragraphs[index].text = new
        out = doc.to_bytes()
    edited = ET.fromstring(read_archive_members(out)[SECTION]).findall("./{*}p")[index]
    actual, [after] = _references(edited)
    assert actual == new
    assert after[:4] == before[:4], "reference target"
    assert after[4:] == (offset, offset + len(display), display), "reference selection"
    with HwpxDocument.open(out) as reopened:
        assert reopened.paragraphs[index].text == new
        if kind == "HYPERLINK":
            link = reopened.paragraphs[index].hyperlinks[0]
            assert (link.url, link.text) == ("https://example.com/", display)


def _linked_table():
    # A bookmark made in Hancom stays outside the copied table.
    with HwpxDocument.open(FIXTURES / "hancom_saved/mid_text_bookmark.hwpx") as doc:
        table = doc.add_table(1, 2)
        left = table.cell(0, 0).paragraphs[0]
        left.text = "참조 "
        left.add_hyperlink("#가운데", "이동")
        right = table.cell(0, 1).paragraphs[0]
        right.text = "학년 "
        right.add_form_field("반", prompt="입력")
        return doc.to_bytes()


def _check_copy(before, after, *, copied=False):
    source_text, source = _references(before)
    text, fields = _references(after)
    assert source_text == text
    for a, b in zip(source, fields, strict=True):
        assert a[:2] + a[3:] == b[:2] + b[3:], "reference target or display"
        assert (a[2] != b[2]) == copied, "copy identity"


@pytest.mark.parametrize("operation", ["row", "table"])
def test_copied_reference_keeps_target_and_gets_its_own_pair(operation):
    source = _linked_table()
    with HwpxDocument.open(source) as doc:
        if operation == "row":
            doc.tables[0].copy_rows(0, to=1)
        else:
            doc.tables[0].copy_after()
        result = doc.to_bytes()
    original = ET.fromstring(read_archive_members(source)[SECTION]).find(TABLE)
    tables = ET.fromstring(read_archive_members(result)[SECTION]).findall(TABLE)
    path = "./{*}tc/{*}subList/{*}p"
    rows = [r for table in tables for r in table.findall("./{*}tr")]
    assert len(rows) == 2
    for i, row in enumerate(rows):
        for old, new in zip(original.find("./{*}tr").findall(path), row.findall(path), strict=True):
            _check_copy(old, new, copied=bool(i))
    with HwpxDocument.open(result) as doc:
        assert [b.name for b in doc.refs.bookmarks] == ["가운데"]
        assert [(link.url, link.text) for link in doc.refs.hyperlinks] == [("#가운데", "이동")] * 2
        assert [f.value for f in doc.fields.all] == ["입력", "입력"]
        doc.refs.bookmarks[0].rename("목적지")
        with HwpxDocument.open(doc.to_bytes()) as renamed:
            assert [h.url for h in renamed.refs.hyperlinks] == ["#목적지"] * 2


@pytest.mark.parametrize("route", ["cell", "paragraph", "bytes", "replace"])
def test_cell_edit_leaves_label_outside_link_and_form_field(route):
    data = _linked_table()
    values = ["참조 찾아가기", "학년 일학년"]
    with HwpxDocument.open(data) as doc:
        if route == "bytes":
            result = fill_cells(data, [{"table_index": 0, "row": 0, "col": i, "text": value}
                                       for i, value in enumerate(values)])
            assert result.ok and len(result.applied) == 2
            out = result.data
        else:
            for i, value in enumerate(values):
                cell = doc.tables[0].cell(0, i)
                if route == "cell":
                    cell.text = value
                elif route == "paragraph":
                    cell.paragraphs[0].text = value
                else:
                    assert doc.text.replace(["이동", "입력"][i], value.split()[1], everywhere=True) == 1
            out = doc.to_bytes()
    with HwpxDocument.open(out) as doc:
        assert [(link.url, link.text) for link in doc.refs.hyperlinks] == [("#가운데", "찾아가기")]
        assert [f.value for f in doc.fields.all] == ["일학년"]
        assert [doc.tables[0].cell(0, i).text for i in (0, 1)] == values


def test_misdirected_link_and_broken_pair_are_detected():
    source = _linked_table()
    path = TABLE + "/{*}tr/{*}tc/{*}subList/{*}p"
    a, b = [ET.fromstring(read_archive_members(source)[SECTION]).find(path) for _ in range(2)]
    command = b.find("./{*}run/{*}ctrl/{*}fieldBegin/{*}parameters/*[@name='Command']")
    command.text = "other"
    with pytest.raises(AssertionError, match="reference target"):
        _check_copy(a, b)
    b.find("./{*}run/{*}ctrl/{*}fieldEnd").set("beginIDRef", "missing")
    with pytest.raises(AssertionError, match="dangling end"):
        _references(b)


def test_ambiguous_bookmark_replacement_does_not_silently_retarget():
    source = FIXTURES / "hancom_saved/mid_text_bookmark.hwpx"
    with HwpxDocument.open(source) as doc:
        paragraph = doc.paragraphs[1]
        name = doc.refs.bookmarks[0].name
        with pytest.warns(UserWarning, match="ref-position-replaced"):
            paragraph.text = "대상이 사라짐"
        with HwpxDocument.open(doc.to_bytes()) as saved:
            text, refs = _references(saved.paragraphs[1].element)
            assert text == "대상이 사라짐"
            assert refs == [("point", name, None, (), len(text), len(text), "")]


def _edit(data, route, value):
    if route == "bytes":
        result = fill_cells(data, [{"table_index": 0, "row": 0, "col": 0, "text": value}])
        assert result.ok and len(result.applied) == 1 and not result.skipped
        return result.data
    with HwpxDocument.open(data) as doc:
        cell = doc.tables[0].cell(0, 0)
        if route == "cell":
            cell.text = value
        else:
            cell.paragraphs[0].text = value
        return doc.to_bytes()


@pytest.mark.parametrize("route", ["cell", "paragraph", "bytes"])
@pytest.mark.parametrize("prompt", ["이름", ""])
def test_single_form_fill_can_replace_its_label(route, prompt):
    with HwpxDocument.new() as doc:
        p = doc.add_table(1, 1).cell(0, 0).paragraphs[0]
        p.text = "이름: "
        p.add_form_field("name", prompt=prompt)
        data = doc.to_bytes()
    with HwpxDocument.open(_edit(data, route, "홍길동")) as saved:
        assert saved.tables[0].cell(0, 0).text == "홍길동"
        assert [(f.name, f.value) for f in saved.fields.all] == [("name", "홍길동")]


@pytest.mark.parametrize("two", [False, True])
def test_empty_fields_follow_unchanged_context(two):
    with HwpxDocument.new() as doc:
        p = doc.add_paragraph("이름:")
        p.add_form_field("이름")
        p.add_run(" 학번: " if two else " (서명)")
        if two:
            p.add_form_field("학번")
        p.text = "이름: 홍길동 학번: 123" if two else "이름: 홍길동 (서명)"
        with HwpxDocument.open(doc.to_bytes()) as saved:
            assert [f.value for f in saved.fields.all] == ([" 홍길동", "123"] if two else [" 홍길동"])


def test_bookmark_with_equation_keeps_the_object_and_anchor():
    with HwpxDocument.new() as doc:
        p = doc.add_paragraph("앞뒤")
        p.add_bookmark("지점", offset=1)
        p.add_equation("x + y")
        with pytest.warns(UserWarning, match="ref-position-replaced"):
            p.text = "다른 글"
        with HwpxDocument.open(doc.to_bytes()) as saved:
            assert saved.paragraphs[-1].text == "다른 글"
            assert saved.paragraphs[-1].element.find(".//{*}script").text == "x + y"
            assert [b.name for b in saved.refs.bookmarks] == ["지점"]


@pytest.mark.parametrize("route", ["cell", "paragraph", "bytes"])
@pytest.mark.parametrize("memo", [True, False])
def test_edit_one_end_of_cross_run_highlight(route, memo):
    with HwpxDocument.new() as doc:
        p = doc.add_table(1, 1).cell(0, 0).paragraphs[0]
        p.text = "첫째 런 "
        p.add_run("둘째 런", bold=True)
        if memo:
            doc.notes.add_memo("메모", paragraph=p, match="둘째")
        p.add_highlight(color="#FFFF00", start=1, end=7)
        data = doc.to_bytes()
    out = _edit(data, route, "1째 런 둘째 런")
    root = ET.fromstring(read_archive_members(out)[SECTION])
    assert len(root.findall(".//{*}markpenBegin")) == len(root.findall(".//{*}markpenEnd")) == 1
    with HwpxDocument.open(out) as saved:
        assert [(h.text, h.color) for h in saved.text.highlights] == [("째 런 둘째", "#FFFF00")]


def test_tracked_text_cannot_be_overwritten_or_lose_its_marks():
    with HwpxDocument.new() as doc:
        p = doc.add_paragraph("원문")
        doc.tracking.insert(p, "추가")
        p.add_bookmark("위치", offset=1)
        before = doc.to_bytes()
        with pytest.raises(HwpxValueError) as exc:
            p.text = "원문수정"
        assert exc.value.code == "paragraph-range-splits-mark"
        assert doc.to_bytes() == before


@pytest.mark.parametrize(("prompt", "value", "expected"), [
    ("이름", "이름", "이름"),
    ("", "이재민", "이재민"),
    ("이름", "이름: 이름 (서명)", "이름"),
])
def test_form_value_is_distinct_from_a_matching_label(prompt, value, expected):
    with HwpxDocument.new() as doc:
        p = doc.add_paragraph("이름: ")
        p.add_form_field("name", prompt=prompt)
        p.text = value
        with HwpxDocument.open(doc.to_bytes()) as saved:
            assert saved.fields.all[0].value == expected
            assert saved.paragraphs[-1].text == value


@pytest.mark.parametrize("kind", ["insert", "delete"])
@pytest.mark.parametrize("route", ["cell", "paragraph", "bytes"])
def test_safe_edit_next_to_tracked_text_keeps_ids_and_payload(kind, route):
    with HwpxDocument.new() as doc:
        p = doc.add_table(1, 1).cell(0, 0).paragraphs[0]
        p.text = "앞말"
        if kind == "insert":
            doc.tracking.insert(p, "기록")
        else:
            p.text += "기록"
            doc.tracking.delete(p, match="기록")
        data = doc.to_bytes()
    out = _edit(data, route, "긴 앞말기록")

    def marks(source):
        root = ET.fromstring(read_archive_members(source)[SECTION])
        return [(m.tag, m.attrib, m.tail) for m in root.findall(".//{*}t/*") if kind in m.tag]

    assert len(marks(data)) == 2
    assert marks(out) == marks(data)
    with HwpxDocument.open(out) as saved:
        assert saved.tables[0].cell(0, 0).text == "긴 앞말기록"
    result = fill_cells(data, [{"table_index": 0, "row": 0, "col": 0, "text": "앞말수정"}])
    assert result.data == data
    assert [item.reason for item in result.skipped] == ["paragraph-range-splits-mark"]


@pytest.mark.parametrize("route", ["cell", "paragraph", "bytes"])
def test_form_and_changed_suffix_do_not_share_the_value(route):
    with HwpxDocument.new() as doc:
        p = doc.add_table(1, 1).cell(0, 0).paragraphs[0]
        p.text = "성명: "
        p.add_form_field("name", prompt="홍길동")
        p.add_run(" (서명)")
        data = doc.to_bytes()
    with pytest.warns(UserWarning, match="ref-form-range-replaced"):
        out = _edit(data, route, "성명: 김철수 (인)")
    with HwpxDocument.open(out) as saved:
        assert saved.fields.all[0].value == "김철수"
        assert saved.tables[0].cell(0, 0).text == "성명: 김철수 (인)"


@pytest.mark.parametrize(("value", "expected"), [
    ("이름: 홍길동 학번: ", [" 홍길동", ""]),
    ("이름: 학번: 123", ["", "123"]),
])
def test_only_one_of_two_empty_fields_is_filled(value, expected):
    with HwpxDocument.new() as doc:
        p = doc.add_paragraph("이름:")
        p.add_form_field("n")
        p.add_run(" 학번: ")
        p.add_form_field("id")
        p.text = value
        with HwpxDocument.open(doc.to_bytes()) as saved:
            assert [f.value for f in saved.fields.all] == expected


def test_byte_patch_after_an_equation_uses_the_object_span():
    with HwpxDocument.new() as doc:
        p = doc.add_table(1, 1).cell(0, 0).paragraphs[0]
        p.text = "수식:"
        p.add_highlight(color="#FFFF00", start=0, end=2)
        p.add_equation("x + y")
        data = doc.to_bytes()
    with HwpxDocument.open(_edit(data, "bytes", "수식: 참고")) as saved:
        p = saved.tables[0].cell(0, 0).paragraphs[0]
        assert p.text == "수식: 참고"
        assert p.element.find(".//{*}script").text == "x + y"
        assert [h.text for h in saved.text.highlights] == ["수식"]


def test_highlight_only_fill_keeps_fit_and_clears_stale_lines():
    with HwpxDocument.new() as doc:
        cell = doc.add_table(1, 1).cell(0, 0)
        cell.text = "앞말"
        cell.paragraphs[0].add_highlight(color="#FFFF00", start=0, end=2)
        cell.add_paragraph("지울 줄")
        data = doc.to_bytes()
    value = "가나다라마바사아자차" * 6
    result = fill_cells(data, [{"table_index": 0, "row": 0, "col": 0, "text": value}],
                        fit_max_lines=1, min_font_pt=4)
    assert result.applied and not result.skipped
    with HwpxDocument.open(result.data) as saved:
        cell = saved.tables[0].cell(0, 0)
        assert [p.text for p in cell.paragraphs] == [value, ""]
        assert [h.text for h in saved.text.highlights] == [value]
        assert cell.paragraphs[0].element.find("./{*}run").get("charPrIDRef") != "0"
