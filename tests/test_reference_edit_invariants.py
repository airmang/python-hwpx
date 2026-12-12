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
        before = ET.tostring(paragraph.element)
        with pytest.raises(HwpxValueError) as fault:
            paragraph.text = "대상이 사라짐"
        assert fault.value.code == "ref-text-range-unsupported"
        assert ET.tostring(paragraph.element) == before
