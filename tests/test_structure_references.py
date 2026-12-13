# SPDX-License-Identifier: Apache-2.0
"""A paragraph break or a change of grid must not duplicate or retarget a reference."""
from xml.etree import ElementTree as ET

import pytest

from hwpx import HwpxDocument
from hwpx.errors import HwpxValueError
from hwpx.table_patch import apply_table_ops

from .test_reference_edit_invariants import CASES, _linked_table, _references
from .test_table_edit_invariants import (
    FIXTURES,
    MEMO_FILES,
    SECTION,
    TABLE,
    _selections,
    read_archive_members,
)


def _first_cell(data):
    return ET.fromstring(read_archive_members(data)[SECTION]).find(TABLE).find("./{*}tr/{*}tc")


@pytest.mark.parametrize("source", MEMO_FILES)
@pytest.mark.parametrize("at, expected", [
    (0, ((1, 18), (1, 21))), (18, ((1, 0), (1, 3))), (19, ((0, 18), (1, 2))),
    (21, ((0, 18), (0, 21))), (22, ((0, 18), (0, 21))),
])
def test_memo_split_then_join_across_saves(source, at, expected):
    with HwpxDocument.open(source) as doc:
        cell = doc.tables[0].cell(0, 0)
        p = cell.paragraphs[0]
        text = p.text
        [key] = _selections(cell.element)
        bodies = [m.text for m in doc.notes.memos]
        right = p.split_at(at)
        assert p.id != right.id and [p.text, right.text] == [text[:at], text[at:]]
        assert not p.line_segments and not right.line_segments
        data = doc.to_bytes()
    assert _selections(_first_cell(data)) == {key: expected}
    with HwpxDocument.open(data) as doc:
        p, right = doc.tables[0].cell(0, 0).paragraphs
        assert p.merge_with_next() is p
        assert p.text == text and [m.text for m in doc.notes.memos] == bodies
        with pytest.raises(HwpxValueError):
            right.split_at(0)
        joined = doc.to_bytes()
    assert _selections(_first_cell(joined)) == {key: ((0, 18), (0, 21))}


@pytest.mark.parametrize("case", CASES)
def test_field_edges_and_point_marks_use_the_character_offset(case):
    name, index, *_ = case
    with HwpxDocument.open(FIXTURES / "hancom_saved" / (name + ".hwpx")) as doc:
        p = doc.paragraphs[index]
        text, [field] = _references(p.element)
        start, end = field[4:6]
        if field[0] not in {"MEMO", "point"}:
            before = ET.tostring(p.element)
            with pytest.raises(HwpxValueError) as err:
                p.split_at(start + 1)
            assert err.value.code == "paragraph-range-splits-field"
            assert ET.tostring(p.element) == before and not doc.sections[0].dirty
        new = p.split_at(start)
        assert _references(p.element) == (text[:start], [])
        assert _references(new.element) == (text[start:], [(*field[:4], 0, end - start, field[6])])
        p.merge_with_next()
        if start != end:
            p.split_at(end)
            assert _references(p.element) == (text[:end], [field])
            p.merge_with_next()
        output = doc.to_bytes()
    original = ET.fromstring(read_archive_members(output)[SECTION]).findall("./{*}p")[index]
    assert _references(original) == (text, [field])


def test_cell_break_changes_are_not_text_replacements():
    with HwpxDocument.open(MEMO_FILES[0]) as doc:
        cell = doc.tables[0].cell(0, 0)
        text = cell.text
        [key] = _selections(cell.element)
        for cuts in [(18, 19), (19, 21), (0, 21), (18, 18)]:
            a, b = cuts
            parts = [text[:a], text[a:b], text[b:]]
            cell.set_text("\n".join(parts), split_paragraphs=True)
            assert [p.text for p in cell.paragraphs] == parts
            assert _selections(cell.element) == {key: (
                (sum(x <= 18 for x in cuts), 18 - max([0] + [x for x in cuts if x <= 18])),
                (sum(x < 21 for x in cuts), 21 - max([0] + [x for x in cuts if x < 21])))}
        cell.set_text(text, split_paragraphs=True)
        assert _selections(cell.element) == {key: ((0, 18), (0, 21))}
        assert len(cell.paragraphs) == 1


def test_characters_runs_and_paragraph_settings_and_refusal():
    with HwpxDocument.new() as doc:
        p = doc.paragraphs[0]
        p.text = "가😀\t나"
        p.add_run("둘\n째", bold=True)
        text = p.text
        for at in range(len(text) + 1):
            q = p.split_at(at)
            assert (p.text, q.text) == (text[:at], text[at:])
            assert q.style_id_ref == p.style_id_ref and q.para_pr_id_ref == p.para_pr_id_ref
            assert q.element.find(".//{*}secPr") is None
            p.merge_with_next()
            assert "".join(run.text for run in p.runs if run.bold) == "둘\n째"
        with pytest.raises(HwpxValueError):
            p.merge_with_next()
        with pytest.raises(HwpxValueError):
            p.split_at(len(text) + 1)
        assert [x.text for x in doc.paragraphs] == [text]


@pytest.mark.parametrize("name", ["hancom_saved/cell_blank_lines_saved",
                                  "hwpxlib_corpus/tool__finder__TestFinder",
                                  "hwpxlib_corpus/tool__textextractor__Table"])
@pytest.mark.parametrize("route", ["object", "bytes"])
def test_only_the_first_part_is_the_original_named_field(name, route):
    source = (FIXTURES / (name + ".hwpx")).read_bytes()
    with HwpxDocument.open(source) as doc:
        table = doc.tables[0]
        names = [c.field_name for row in table.rows for c in row.cells if c.field_name]
        if route == "object":
            table.split_cell(0, 0, rows=2, cols=2)
            data = doc.to_bytes()
        else:
            result = apply_table_ops(source, [{"op": "split_cell", "table_index": 0, "row": 0, "col": 0, "rows": 2, "cols": 2}])
            assert result.ok and not result.byte_identical
            data = result.data
    with HwpxDocument.open(data) as doc:
        table = doc.tables[0]
        assert table.cell(0, 0).field_name == names[0]
        assert [c.field_name for row in table.rows for c in row.cells if c.field_name] == names


def test_merge_name_conflict_does_not_destroy_a_target():
    with HwpxDocument.open(FIXTURES / "hancom_saved/cell_blank_lines_saved.hwpx") as doc:
        table = doc.tables[0]
        before = doc.to_bytes()
        with pytest.raises(HwpxValueError) as exc:
            table.merge_cells("A1:B1")
        assert exc.value.code == "table-cell-name-conflict"
        assert doc.to_bytes() == before


def test_merged_and_unmerged_field_destinations_and_neighbours():
    with HwpxDocument.open(_linked_table()) as doc:
        table = doc.tables[-1]
        table.insert_rows(0, 1)
        table.cell(1, 0).text = "이웃"
        table.cell(0, 1).field_name = "학급"
        target = [_references(table.cell(0, c).paragraphs[0].element) for c in range(2)]
        merged = table.merge_cells("A1:B1")
        assert merged.field_name == "학급"
        assert [_references(p.element) for p in merged.paragraphs] == target
        table.split_merged_cell(0, 1)
        data = doc.to_bytes()
    with HwpxDocument.open(data) as doc:
        table = doc.tables[-1]
        left, right = table.rows[0].cells
        assert left.field_name == "학급" and not right.field_name
        assert [_references(p.element) for p in left.paragraphs] == target
        assert _references(right.paragraphs[0].element) == ("", [])
        assert table.cell(1, 0).text == "이웃"


def test_edit_both_halves_of_a_split_memo_without_selecting_surrounding_text():
    with HwpxDocument.open(MEMO_FILES[0]) as doc:
        cell = doc.tables[0].cell(0, 0)
        [key] = _selections(cell.element)
        p = cell.paragraphs[0]
        q = p.split_at(19)
        q.text = q.text.replace("학Ⅱ", "학Ⅰ")
        assert _selections(cell.element) == {key: ((0, 18), (1, 2))}
        p.text = p.text[:-1] + "생명과"
        p.merge_with_next()
        assert p.text[18:23] == "생명과학Ⅰ"
        assert _selections(_first_cell(doc.to_bytes())) == {key: ((0, 18), (0, 23))}


def test_late_unsafe_break_rolls_back_the_first_split_and_keeps_the_held_objects():
    with HwpxDocument.open(_linked_table()) as doc:
        cell = doc.tables[-1].cell(0, 0)
        [p] = cell.paragraphs
        link = p.hyperlinks[0]
        original = doc.to_bytes()
        before = ET.tostring(cell.element)
        with pytest.raises(HwpxValueError, match="field"):
            cell.set_text("참\n조 이\n동", split_paragraphs=True)
        assert before == ET.tostring(cell.element) and doc.to_bytes() == original
        assert p.element is cell.paragraphs[0].element and link.text == "이동"


@pytest.mark.parametrize("flag", ["page_break", "column_break"])
def test_join_does_not_erase_an_explicit_break(flag):
    with HwpxDocument.new() as doc:
        p = doc.add_paragraph("앞")
        q = p.insert_after("뒤")
        setattr(q, flag, True)
        before = doc.to_bytes()
        with pytest.raises(HwpxValueError) as exc:
            p.merge_with_next()
        assert exc.value.code == "paragraph-merge-break"
        assert doc.to_bytes() == before


def test_ambiguous_field_ids_do_not_become_one_story_on_merge():
    with HwpxDocument.open(_linked_table()) as doc:
        table = doc.tables[-1]
        left, right = table.rows[0].cells
        key = left.element.find(".//{*}fieldBegin").get("id")
        right.element.find(".//{*}fieldBegin").set("id", key)
        right.element.find(".//{*}fieldEnd").set("beginIDRef", key)
        before = ET.tostring(table.element)
        with pytest.raises(HwpxValueError) as exc:
            table.merge_cells("A1:B1")
        assert exc.value.code == "ref-text-range-unsupported"
        assert ET.tostring(table.element) == before


def test_empty_run_before_the_end_control_does_not_split_the_pair():
    with HwpxDocument.open(_linked_table()) as doc:
        p = doc.tables[-1].cell(0, 0).paragraphs[0]
        run = next(r for r in p.element.findall("./{*}run") if r.find("./{*}ctrl/{*}fieldEnd") is not None)
        ctrl = run.find("./{*}ctrl/{*}fieldEnd").getparent()
        run.insert(list(run).index(ctrl), run.makeelement(ctrl.tag.replace("}ctrl", "}t"), {}))
        expected = _references(p.element)
        p.split_at(len(p.text))
        assert _references(p.element) == expected
