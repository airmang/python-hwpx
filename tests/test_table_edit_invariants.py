# SPDX-License-Identifier: Apache-2.0
"""Shared table edit checks. Compare the request and source with actual ZIP/XML,
without consulting the editor for expected cell text, coordinates or notices.
"""
from __future__ import annotations

import hashlib
import io
import json
import warnings
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from xml.etree import ElementTree as ET

import pytest

from hwpx import HwpxDocument, QualityPolicy
from hwpx._write_guard import WRITES
from hwpx.errors import HwpxValueError, SaveError
from hwpx.mutation_report import read_archive_members
from hwpx.table_patch import fill_cells

FIXTURES = Path(__file__).parent / "fixtures"
CORPUS = FIXTURES / "hwpxlib_corpus"
SECTION = "Contents/section0.xml"
TABLE = "./{*}p/{*}run/{*}tbl"
FLOW = "table-taller-than-page"
SEQUENCES = ("direct", "once", "twice", "retry")


@dataclass(frozen=True)
class Edit:
    entry: str
    text: str | None = None
    delta: int = 0
    selection: tuple[int, int] | None = None
    height: int | None = None

    def apply(self, table):
        if self.text is not None:
            table.cell(0, 0).text = self.text
        elif self.height is not None:
            table.set_row_height(0, self.height)
        else:
            table.insert_rows(0, self.delta)


SHORT = Edit("TableCell.text", text="확인")
EDITS = (SHORT, Edit("TableCell.text", text="\n".join(["한줄"] * 80)),
         Edit("Table.set_row_height", height=140000), Edit("Table.insert_rows", delta=80))


def _external_tables():
    samples = json.loads((CORPUS / "manifest.json").read_text(encoding="utf-8"))["samples"]
    names = []
    inline = []
    for entry in samples:
        path = CORPUS / entry["file"]
        members = read_archive_members(path.read_bytes())
        if SECTION not in members:
            continue
        table = ET.fromstring(members[SECTION]).find(TABLE)
        if table is None:
            continue
        assert hashlib.sha256(path.read_bytes()).hexdigest() == entry["sha256"]
        names.append(path)
        if table.find("./{*}pos").get("treatAsChar") == "1":
            inline.append(path)
    assert (len(names), len(inline)) == (11, 5)
    return names, inline


def _read(text):
    return (text.text or "") + "".join(
        ({"lineBreak": "\n", "tab": "\t", "fwSpace": "\u3000", "nbSpace": "\xa0", "hyphen": "\xad"}.get(
            child.tag.split("}")[-1], "") + (child.tail or ""))
        for child in text
    )


def _direct_text(cell):
    return "\n".join("".join(_read(t) for t in p.findall("./{*}run/{*}t"))
                     for p in cell.findall("./{*}subList/{*}p"))


def _selections(cell, omit=None):
    # Read actual offsets independently of the editor. Nested memo bodies do
    # not contribute to the offset in the text the reader sees in the cell.
    begins, ends = {}, {}
    for pi, para in enumerate(cell.findall("./{*}subList/{*}p")):
        pos = 0
        for node in para.findall("./{*}run/*"):
            if node.tag.endswith("}t"):
                pos += len(_read(node))
            elif node.tag.endswith("}ctrl"):
                for field in node:
                    if field.tag.endswith("}fieldBegin") and field.get("type") == "MEMO":
                        key = field.get("id")
                        assert key and key not in begins
                        begins[key] = (pi, pos)
                    if field.tag.endswith("}fieldEnd"):
                        key = field.get("beginIDRef")
                        if key in begins:
                            assert key not in ends
                            ends[key] = (pi, pos)
    assert begins.keys() == ends.keys(), "memo range pair"
    return {key: (begin, ends[key]) for key, begin in begins.items() if key != omit}


def _memo(cell, omit=None):
    anchors = []
    for p, paragraph in enumerate(cell.findall("./{*}subList/{*}p")):
        for r, run in enumerate(paragraph.findall("./{*}run")):
            for index, node in enumerate(n for n in run if not n.tag.endswith("}t")):
                if node.tag.endswith("}ctrl"):
                    for field in node:
                        if not field.tag.endswith(("}fieldBegin", "}fieldEnd")):
                            continue
                        key = field.get("id") or field.get("beginIDRef")
                        if omit is None or key != omit:
                            anchors.append((p, r, index, field.tag, key, "".join(field.itertext())))
    return anchors


def _cache_signature(cell):
    return [ET.tostring(cache) for cache in cell.findall("./{*}subList/{*}p/{*}linesegarray")]


def _geometry(cell):
    addr, span = cell.find("./{*}cellAddr"), cell.find("./{*}cellSpan")
    return tuple(int(node.get(attr)) for node, attr in (
        (addr, "rowAddr"), (addr, "colAddr"), (span, "rowSpan"), (span, "colSpan")))


def _verify_table(before, after, edit, *, delete_memo=None):
    assert after.get("id") == before.get("id"), "table identity"
    for node, attr in ((".", "pageBreak"), ("./{*}pos", "treatAsChar")):
        assert before.find(node).get(attr) == after.find(node).get(attr), "unsolicited flow edit"
    rows = before.findall("./{*}tr")
    new = after.findall("./{*}tr")
    assert len(new) == len(rows) + edit.delta == int(after.get("rowCnt")), "row count"
    for i, row in enumerate(rows):
        mapped = new[i + (edit.delta if i else 0)]
        for j, (old, cell) in enumerate(zip(row.findall("./{*}tc"), mapped.findall("./{*}tc"), strict=True)):
            r, c, h, w = _geometry(old)
            expected = (r + (edit.delta if r else 0), c, h + (edit.delta if not r and h > 1 else 0), w)
            assert _geometry(cell) == expected, "merge or address"
            assert _memo(old, delete_memo) == _memo(cell), "memo anchor or body"
            expected_ranges = _selections(old, delete_memo)
            if i == j == 0 and edit.text is not None and expected_ranges:
                # The two external variants have one range. The two original
                # matrix values replace the whole title, with a warning.
                [key] = expected_ranges
                start, end = edit.selection or (0, len(edit.text))
                expected_ranges = {key: ((0, start), (0, end))}
            assert _selections(cell) == expected_ranges, "memo selection"
            # Resizing invalidates each cell crossing that row. Text invalidates
            # the target cell alone. Neither operation owns another row's cache.
            resized = edit.height is not None and r == 0
            rewritten = i == j == 0 and edit.text is not None
            if not (resized or rewritten):
                assert _cache_signature(old) == _cache_signature(cell), "unrelated cache"
            if i == j == 0 and edit.text is not None:
                assert _direct_text(cell) == edit.text, "requested value"
            else:
                assert _direct_text(cell) == _direct_text(old), "neighbor text"
            if i == 0 and edit.height is not None and h == 1:
                assert int(cell.find("./{*}cellSz").get("height")) == edit.height, "row height"
    for index, row in enumerate(new[1:edit.delta + 1], 1):
        for cell in row.findall("./{*}tc"):
            assert _geometry(cell)[0] == index and not _direct_text(cell) and not _memo(cell), "inserted row"


def _verify_parts(source, result, reported, notices):
    assert source.keys() == result.keys(), "member set"
    assert len(reported) == len(set(reported)), "duplicate receipt part"
    assert {k for k in source if source[k] != result[k]} == {SECTION} == set(reported), "receipt parts"
    assert not any("table-page-overflow-fixed" in text for text in notices), "false fix"


def _run(path, edit, sequence):
    before = read_archive_members(path.read_bytes())
    with HwpxDocument.open(path) as doc, warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        table = doc.tables[0]
        edit.apply(table)
        if edit.text is not None and _selections(ET.fromstring(before[SECTION]).find(TABLE).find("./{*}tr/{*}tc")):
            assert any("memo-range-replaced" in str(w.message) for w in caught)
        if sequence == "retry":
            held = ET.tostring(table.element)
            stream = io.BytesIO(b"prior output")
            with pytest.raises(SaveError) as refused:
                doc.save(stream, mode="patch", quality=QualityPolicy.strict())
            assert refused.value.code == "quality-gate-failed" and stream.getvalue() == b"prior output"
            assert ET.tostring(table.element) == held == ET.tostring(doc.tables[0].element)
        for _ in range({"once": 1, "twice": 2}.get(sequence, 0)):
            doc.to_bytes()
        caught.clear()
        out = io.BytesIO()
        receipt = doc.save(out, mode="patch")
        alerts = sorted(str(item.message) for item in caught if FLOW in str(item.message))
        assert alerts == sorted(note for note in receipt.notices if FLOW in note)
    result = read_archive_members(out.getvalue())
    _verify_parts(before, result, [p.path for p in receipt.changed_parts], receipt.notices)
    _verify_table(ET.fromstring(before[SECTION]).find(TABLE), ET.fromstring(result[SECTION]).find(TABLE), edit)
    return alerts


ALL_TABLES, INLINE = _external_tables()


@pytest.mark.parametrize("path", INLINE, ids=lambda p: p.name)
@pytest.mark.parametrize("edit", EDITS, ids=("short", "lines", "height", "rows"))
def test_save_order(path, edit):
    results = [(seq, _run(path, edit, seq)) for seq in SEQUENCES]
    _require_sequences(results)
    direct = results[0][1]
    for _, alerts in results[1:]:
        assert alerts == direct
    if edit == SHORT:
        assert not direct
    if edit.height or edit.text and "\n" in edit.text:
        assert direct


@pytest.mark.parametrize("path", [p for p in ALL_TABLES if p not in INLINE], ids=lambda p: p.name)
def test_other_external_tables(path):
    _run(path, SHORT, "direct")


def _require_sequences(results):
    assert Counter(key for key, _ in results) == Counter({"direct": 1, "once": 1, "twice": 1, "retry": 1})


# The pilot covers two object types. Every other existing writer keeps
# its original write-guard tests. A new table writer must be classified.
OTHER_WRITES = {
    "Table": {
        "add_cell_zone", "alignment", "border_fill_id_ref", "cell_spacing", "copy_after", "copy_rows",
        "copy_to", "delete_columns", "delete_rows", "equalize_column_widths", "equalize_row_heights",
        "insert_columns", "merge_cells", "move_rows", "move_to", "no_adjust", "numbering_type",
        "page_split", "remove", "remove_cell_zone", "repeat_header", "set_borders",
        "set_cell_border_fill", "set_cell_borders", "set_cell_fill_gradient", "set_cell_fill_image",
        "set_cell_shading", "set_cell_text", "set_cell_zone", "set_column_width", "set_column_widths",
        "set_header_rows", "set_in_margins", "set_out_margins", "set_position", "set_row_heights",
        "set_shading", "set_width", "split_cell", "split_merged_cell", "z_order",
    },
    "TableCell": {
        "add_paragraph", "add_table", "border_fill_id_ref", "clear", "editable", "is_header",
        "protected", "remove", "set_margins", "set_size", "set_span", "set_text", "text_direction",
        "vertical_alignment",
    },
}


def _require_registration(edits, writes=WRITES):
    locked = json.loads((FIXTURES.parent / "data/public_surface.json").read_text(encoding="utf-8"))["model"]
    registered = {edit.entry for edit in edits}
    required = {f"{obj}.{name}" for obj, known in OTHER_WRITES.items()
                for name in writes["model." + obj] - known}
    assert registered and registered == required, "unclassified table writer"
    for entry in registered:
        obj, name = entry.split(".")
        assert name in writes["model." + obj] and name in locked[obj]["members"]


def test_registration_and_execution_omissions_do_not_pass():
    _require_registration(EDITS)
    with pytest.raises(AssertionError):
        _require_registration(EDITS[:-1])
    expanded = {**WRITES, "model.Table": WRITES["model.Table"] | {"new_operation"}}
    with pytest.raises(AssertionError, match="unclassified"):
        _require_registration(EDITS, expanded)
    keys = [(key, None) for key in SEQUENCES]
    for invalid in (keys[:-1], keys + keys[:1], []):
        with pytest.raises(AssertionError):
            _require_sequences(invalid)


def test_mutated_result_is_rejected_for_the_right_reason():
    path = CORPUS / "error__20251107__test.hwpx"
    source = read_archive_members(path.read_bytes())
    old = ET.fromstring(source[SECTION]).find(TABLE)
    with HwpxDocument.open(path) as doc:
        EDITS[-1].apply(doc.tables[0])
        result = read_archive_members(doc.to_bytes())
    table = ET.fromstring(result[SECTION]).find(TABLE)
    _verify_table(old, table, EDITS[-1])
    original = table.find("./{*}tr/{*}tc")
    other = table.findall("./{*}tr")[1].find("./{*}tc")
    start = original.find(".//{*}fieldBegin[@type='MEMO']")
    memo_id = start.get("id")
    controls = [node for node in original.findall("./{*}subList/{*}p/{*}run/{*}ctrl")
                if any(memo_id in (child.get("id"), child.get("beginIDRef")) for child in node)]
    assert len(controls) == 2
    first_run = original.find("./{*}subList/{*}p/{*}run")
    first_run.remove(controls[0])
    first_run.insert(0, controls[0])
    with pytest.raises(AssertionError, match="memo selection"):
        _verify_table(old, table, EDITS[-1])
    for ctrl in controls:
        parent = next(run for run in original.findall("./{*}subList/{*}p/{*}run") if ctrl in run)
        parent.remove(ctrl)
    with pytest.raises(AssertionError, match="memo anchor"):
        _verify_table(old, table, EDITS[-1])
    _verify_table(old, table, EDITS[-1], delete_memo=memo_id)
    other.find("./{*}subList/{*}p/{*}run").extend(controls)
    with pytest.raises(AssertionError, match="memo anchor"):
        _verify_table(old, table, EDITS[-1])
    with pytest.raises(AssertionError, match="false fix"):
        _verify_parts(source, result, [SECTION], ["table-page-overflow-fixed"])
    with pytest.raises(AssertionError, match="receipt parts"):
        _verify_parts(source, result, [], [])


def test_wrong_cell_and_wrong_neighbor_are_detected():
    source = read_archive_members((CORPUS / "reader_writer__SimpleTable.hwpx").read_bytes())
    old = ET.fromstring(source[SECTION]).find(TABLE)
    after = ET.fromstring(source[SECTION]).find(TABLE)
    with pytest.raises(AssertionError, match="requested value"):
        _verify_table(old, after, SHORT)
    target, neighbor = after.findall("./{*}tr/{*}tc")[:2]
    target.find(".//{*}t").text = SHORT.text
    neighbor.find(".//{*}t").text = "unrequested"
    with pytest.raises(AssertionError, match="neighbor text"):
        _verify_table(old, after, SHORT)


@pytest.mark.parametrize(("name", "index", "identifier"), [
    ("form_002.hwpx", 0, "2103043260"),
    ("gov_donation_report_form.hwpx", 2, "1917212404"),
    ("public_official_table.hwpx", 1, "2015030385"),
])
def test_independent_byte_edit(name, index, identifier):
    # M2 external forms, first single-paragraph body cell in each. Byte patch
    # indexes all tables, including those outside body paragraphs.
    source = (FIXTURES / "m2_corpus" / name).read_bytes()
    result = fill_cells(source, [{"table_index": index, "row": 0, "col": 0, "text": SHORT.text}])
    assert result.ok and len(result.applied) == 1
    before, after = read_archive_members(source), read_archive_members(result.data)
    _verify_parts(before, after, result.changed_parts, ())

    def target(parts):
        [table] = [t for t in ET.fromstring(parts[SECTION]).findall(TABLE) if t.get("id") == identifier]
        return table

    _verify_table(target(before), target(after), SHORT)


MEMO_FILES = [p for p in INLINE if "20251107" in p.name]


@pytest.mark.parametrize("path", MEMO_FILES, ids=lambda p: p.name)
@pytest.mark.parametrize("route", ["cell", "table", "paragraph", "bytes"])
@pytest.mark.parametrize("case", ["shift", "replace", "whole", "delete"])
def test_external_memo_selection(path, route, case):
    data = path.read_bytes()
    parts = read_archive_members(data)
    old = ET.fromstring(parts[SECTION]).find(TABLE)
    first = old.find("./{*}tr/{*}tc")
    original = _direct_text(first)
    [span] = _selections(first).values()
    assert span == ((0, 18), (0, 21)) and original[18:21] == "화학Ⅱ"
    prefix = "📝\t개정\n"
    value, selected, warning = {
        "shift": (prefix + original + " (안)", (18 + len(prefix), 21 + len(prefix)), None),
        "replace": (original.replace("화학Ⅱ", "생명과학Ⅰ"), (18, 23), None),
        "whole": ("MEMOCHECK89", (0, 11), "memo-range-replaced"),
        "delete": (original.replace("화학Ⅱ", ""), (18, 18), "memo-range-empty"),
    }[case]
    with warnings.catch_warnings(record=True) as seen:
        warnings.simplefilter("always")
        if route == "bytes":
            result = fill_cells(data, [{"table_index": 0, "row": 0, "col": 0, "text": value}])
            assert result.ok and len(result.applied) == 1
            output = result.data
            assert result.applied[0].original_text == original
        else:
            with HwpxDocument.open(data) as doc:
                if route == "cell":
                    doc.tables[0].cell(0, 0).text = value
                elif route == "paragraph":
                    doc.tables[0].cell(0, 0).paragraphs[0].text = value
                else:
                    doc.tables[0].set_cell_text(0, 0, value)
                doc.to_bytes()
                output = doc.to_bytes()
        assert [str(w.message).split(" ")[0] for w in seen if "memo-range-" in str(w.message)] == (
            [warning] if warning else []
        )
    new = ET.fromstring(read_archive_members(output)[SECTION]).find(TABLE)
    _verify_table(old, new, Edit("TableCell.text", text=value, selection=selected))
    with HwpxDocument.open(output) as again:
        assert again.tables[0].cell(0, 0).text == value


def test_memo_selection_drift_with_same_controls_and_body_is_detected():
    cell_xml = read_archive_members(MEMO_FILES[0].read_bytes())[SECTION]
    old, new = [ET.fromstring(cell_xml).find(TABLE) for _ in range(2)]
    a, b = new.findall("./{*}tr/{*}tc/{*}subList/{*}p/{*}run/{*}t")[:2]
    a.text, b.text = a.text + b.text, ""
    with pytest.raises(AssertionError, match="memo selection"):
        _verify_table(old, new, Edit("TableCell.text", text=_direct_text(old.find("./{*}tr/{*}tc")),
                                     selection=(18, 21)))


@pytest.mark.parametrize("route", ["cell", "bytes"])
@pytest.mark.parametrize("old,mark,new,expected", [
    ("화학", "화학", "앞 화학 뒤", (2, 4)),
    ("가나다", "가", "X가나다", (1, 2)),
    ("가나다", "다", "가나다X", (2, 3)),
    ("가나다", "나", "가안\t녕\n!다", (1, 6)),
    ("가나다", "나다", "가나☆다", (1, 4)),
])
def test_range_at_edges_or_across_inline_characters(route, old, mark, new, expected):
    with HwpxDocument.new() as doc:
        cell = doc.add_table(1, 1).cell(0, 0)
        cell.text = old
        doc.notes.add_memo("별도 본문", paragraph=cell.paragraphs[0], match=mark)
        data = doc.to_bytes()
        if route == "cell":
            cell.text = new
            output = doc.to_bytes()
        else:
            result = fill_cells(data, [{"table_index": 0, "row": 0, "col": 0, "text": new}])
            assert result.ok and len(result.applied) == 1
            output = result.data
    with HwpxDocument.open(output) as reopened:
        target = reopened.tables[0].cell(0, 0)
        assert target.text == new
        assert [m.text for m in reopened.notes.memos] == ["별도 본문"]
        assert list(_selections(target.element).values()) == [((0, expected[0]), (0, expected[1]))]


def test_ambiguous_memo_or_warning_as_error_leaves_the_input_intact():
    source = MEMO_FILES[0].read_bytes()
    duplicate = "새 화학Ⅱ와 화학Ⅱ 중 하나"
    with HwpxDocument.open(source) as doc:
        cell = doc.tables[0].cell(0, 0)
        before = ET.tostring(cell.element)
        with pytest.raises(HwpxValueError) as fault:
            cell.text = duplicate
        assert fault.value.code == "table-cell-memo-range-unsupported"
        with warnings.catch_warnings():
            warnings.simplefilter("error", UserWarning)
            with pytest.raises(UserWarning, match="memo-range-replaced"):
                cell.text = "MEMOCHECK89"
        with pytest.raises(HwpxValueError):
            cell.set_text("한 줄\n두 줄", split_paragraphs=True)
        assert before == ET.tostring(cell.element)
        assert not doc.sections[0].dirty
    result = fill_cells(source, [{"table_index": 0, "row": 0, "col": 0, "text": duplicate}])
    assert not result.applied and result.data == source
    assert [s.reason for s in result.skipped] == ["table-cell-memo-range-unsupported"]


def test_two_memos_follow_their_own_words_and_cannot_merge_implicitly():
    with HwpxDocument.new() as doc:
        cell = doc.add_table(1, 1).cell(0, 0)
        cell.text = "첫째 중간 둘째"
        for word in ("첫째", "둘째"):
            doc.notes.add_memo(word + " 메모", paragraph=cell.paragraphs[0], match=word)
        ids = list(_selections(cell.element))
        cell.text = "A 첫째 중간 둘째 B"
        assert _selections(cell.element) == {ids[0]: ((0, 2), (0, 4)), ids[1]: ((0, 8), (0, 10))}
        before = ET.tostring(cell.element)
        with pytest.raises(HwpxValueError):
            cell.text = "한 구간"
        assert ET.tostring(cell.element) == before


def test_byte_patch_leaves_memo_bytes_alone_and_does_not_claim_a_refused_fill():
    from hwpx import _xml_text

    def memo_bytes(data):
        xml = read_archive_members(data)[SECTION].decode("latin-1")
        return [xml[a:b] for a, b in _xml_text.element_spans(xml, "fieldBegin") if 'type="MEMO"' in xml[a:b]]

    data = MEMO_FILES[0].read_bytes()
    request = [{"table_index": 0, "row": 0, "col": 0, "text": "MEMOCHECK89"}]
    with warnings.catch_warnings():
        warnings.simplefilter("error", UserWarning)
        result = fill_cells(data, request, fit_max_lines=1)
    assert result.data == data and not result.applied and result.skipped
    with pytest.warns(UserWarning, match="memo-range-replaced"):
        edited = fill_cells(data, request)
    assert edited.ok and edited.applied
    assert memo_bytes(data) and memo_bytes(data) == memo_bytes(edited.data)


@pytest.mark.parametrize("path", MEMO_FILES, ids=lambda p: p.name)
@pytest.mark.parametrize("route", ["replace", "row", "table"])
def test_external_memo_replace_or_copy(path, route):
    data = path.read_bytes()
    original = ET.fromstring(read_archive_members(data)[SECTION]).find(TABLE)
    old = original.find("./{*}tr/{*}tc")
    with HwpxDocument.open(data) as doc:
        if route == "replace":
            assert doc.text.replace("화학Ⅱ", "생명과학Ⅰ", everywhere=True, limit=1) == 1
        elif route == "row":
            doc.tables[0].copy_rows(0, to=1)
        else:
            doc.tables[0].copy_after()
        output = doc.to_bytes()
    tables = ET.fromstring(read_archive_members(output)[SECTION]).findall(TABLE)
    if route == "replace":
        value = _direct_text(old).replace("화학Ⅱ", "생명과학Ⅰ")
        _verify_table(original, tables[0], Edit("text.replace", text=value, selection=(18, 23)))
        return
    source = tables[0].find("./{*}tr/{*}tc")
    copy = (tables[0].findall("./{*}tr")[1].find("./{*}tc") if route == "row"
            else tables[1].find("./{*}tr/{*}tc"))
    assert _direct_text(old) == _direct_text(source) == _direct_text(copy)
    assert _selections(old) == _selections(source)
    assert len(_selections(copy)) == 1
    assert list(_selections(old).values()) == list(_selections(copy).values())
    assert not _selections(old).keys() & _selections(copy).keys()
    bodies = [c.find("./{*}subList/{*}p/{*}run/{*}ctrl/{*}fieldBegin/{*}subList") for c in (old, source, copy)]
    assert len({"".join(body.itertext()) for body in bodies}) == 1
    with HwpxDocument.open(output) as reopened:
        assert reopened.tables[0].cell(0, 0).text == _direct_text(old)
        assert reopened.tables[int(route == "table")].cell(int(route == "row"), 0).text == _direct_text(old)


def _write_cell(source, value, route):
    if route == "bytes":
        result = fill_cells(source, [{"table_index": 0, "row": 0, "col": 0, "text": value}])
        assert result.ok and result.applied[0].original_text == _direct_text(
            ET.fromstring(read_archive_members(source)[SECTION]).find(TABLE).find("./{*}tr/{*}tc")
        )
        return result.data
    with HwpxDocument.open(source) as doc:
        doc.tables[0].cell(0, 0).set_text(value, split_paragraphs=route == "split")
        return doc.to_bytes()


@pytest.mark.parametrize("route", ["cell", "split", "bytes"])
def test_multiple_paragraphs_with_separate_memos_and_styled_selection(route):
    with HwpxDocument.open(MEMO_FILES[0]) as doc:
        cell = doc.tables[0].cell(0, 0)
        cell.add_paragraph("중간 문단")
        last = cell.add_paragraph("과학")
        last.add_run("Ⅱ", bold=True)
        doc.notes.add_memo("둘째 설명", paragraph=last, section=0)
        data = doc.to_bytes()
        ids = list(_selections(cell.element))
        styles = [r.get("charPrIDRef") for r in last.element.findall("./{*}run") if r.find("./{*}t") is not None]
        assert len(set(styles)) == 2
        value = cell.text.replace("화학Ⅱ", "생명과학Ⅰ").replace("중간", "수정한").replace("\n과학Ⅱ", "\n물리학Ⅱ")
    output = _write_cell(data, value, route)
    with HwpxDocument.open(output) as doc:
        cell = doc.tables[0].cell(0, 0)
        assert cell.text == value and len(cell.paragraphs) == 3
        assert _selections(cell.element) == {ids[0]: ((0, 18), (0, 23)), ids[1]: ((2, 0), (2, 4))}
        runs = cell.paragraphs[-1].element.findall("./{*}run")
        assert [(r.get("charPrIDRef"), r.findtext("./{*}t")) for r in runs if r.find("./{*}t") is not None] == [
            (styles[0], "물리학"), (styles[1], "Ⅱ")
        ]


def test_refusing_a_later_memo_preserves_earlier_text_and_caches():
    with HwpxDocument.open(MEMO_FILES[0]) as doc:
        cell = doc.tables[0].cell(0, 0)
        last = cell.add_paragraph("앞 둘째 뒤")
        doc.notes.add_memo("메모", paragraph=last, match="둘째", section=0)
        original = doc.to_bytes()
        held = ET.tostring(cell.element)
        for value in ("새 제목\n둘째 혹은 둘째", "한 문단으로 통합"):
            with warnings.catch_warnings():
                warnings.simplefilter("error", UserWarning)
                with pytest.raises(HwpxValueError, match="memo"):
                    cell.text = value
            assert held == ET.tostring(cell.element)
            result = fill_cells(original, [{"table_index": 0, "row": 0, "col": 0, "text": value}])
            assert result.skipped and result.data == original


@pytest.mark.parametrize("route", ["cell", "bytes"])
def test_one_memo_spans_two_paragraphs_without_collecting_their_unselected_text(route):
    with HwpxDocument.new() as doc:
        cell = doc.add_table(1, 1).cell(0, 0)
        cell.text = "앞 시작"
        p = cell.paragraphs[0]
        doc.notes.add_memo("범위 메모", paragraph=p, match="시작")
        end_run = p.element.find("./{*}run")
        end = end_run.findall("./{*}ctrl")[-1]
        end_run.remove(end)
        second = cell.add_paragraph("끝")
        second.element.find("./{*}run").append(end)
        second.add_run(" 뒤")
        data = doc.to_bytes()
        [key] = _selections(cell.element)
    output = _write_cell(data, "새 앞 시작\n끝 뒤 수정", route)
    with HwpxDocument.open(output) as doc:
        cell = doc.tables[0].cell(0, 0)
        assert cell.text == "새 앞 시작\n끝 뒤 수정"
        assert _selections(cell.element) == {key: ((0, 4), (1, 1))}
        assert [m.text for m in doc.notes.memos] == ["범위 메모"]


@pytest.mark.parametrize("route", ["cell", "bytes"])
def test_independent_replacements_of_two_memos_keep_their_roles(route):
    with HwpxDocument.new() as doc:
        cell = doc.add_table(1, 1).cell(0, 0)
        cell.text = "과목 수학 / 학년 삼학년"
        for word in ("수학", "삼학년"):
            doc.notes.add_memo(word + " 설명", paragraph=cell.paragraphs[0], match=word)
        data = doc.to_bytes()
        first, second = _selections(cell.element)
    output = _write_cell(data, "과목 생명과학 / 학년 일학년", route)
    with HwpxDocument.open(output) as doc:
        cell = doc.tables[0].cell(0, 0)
        assert _selections(cell.element) == {first: ((0, 3), (0, 7)), second: ((0, 13), (0, 16))}


@pytest.mark.parametrize("workload", ["long-cell", "merged-rows"])
def test_overflow_repair_preserves_a_complete_edited_grid_across_previews(workload):
    """A saved table can retain every value even when Hancom cuts it at the paper edge."""
    from hwpx.tools.check import check

    path = FIXTURES / "m105_evalplan" / "blank_form_3hak.hwpx"

    def grid(table):
        cells = table.findall("./{*}tr/{*}tc")
        result = {_geometry(c): _direct_text(c) for c in cells}
        assert len(result) == len(cells)
        return result

    original = ET.fromstring(read_archive_members(path.read_bytes())[SECTION]).findall(TABLE)[2]
    expected = grid(original)
    if workload == "long-cell":
        edits = {
            (1, 5): "\n".join(f"EV{i:03} 관찰 기록" for i in range(1, 97)),
            (4, 4): "\n".join(f"MT{i:03} 실기 점검" for i in range(1, 17)),
        }
    else:
        # Both vertical merges in row 3 must extend over the new rows.
        expected = {
            (r + (64 if r > 3 else 0), c, h + (64 if r <= 3 < r + h - 1 else 0), w): text
            for (r, c, h, w), text in expected.items()
        }
        for row in range(4, 68):
            for col in (0, 1, 4, 5):
                expected[row, col, 1, 1] = ""
        edits = {(row, 5): f"RS{row - 3:03}" for row in range(4, 68)}
    for (row, col), value in edits.items():
        expected[row, col, 1, 1] = value

    outputs = []
    for previews in (0, 2):
        with HwpxDocument.open(path, seed=89) as doc:
            table = doc.tables[2]
            if workload == "merged-rows":
                table.treat_as_char = True
                table.page_split = "CELL"
                table.insert_rows(3, 64)
            for (row, col), value in edits.items():
                table.cell(row, col).text = value
            for _ in range(previews):
                doc.to_bytes()
            saved = io.BytesIO()
            with pytest.warns(UserWarning, match=FLOW):
                doc.save(saved, mode="patch")
            fixed, = doc.tables.fix_page_overflow(scope="edited")
            assert fixed.element is table.element
            repaired = doc.to_bytes(mode="patch")
            assert doc.tables.fix_page_overflow(scope="edited") == ()

        before = read_archive_members(saved.getvalue())
        after = read_archive_members(repaired)
        assert before.keys() == after.keys()
        assert {k for k in before if before[k] != after[k]} == {SECTION}
        root = ET.fromstring(before[SECTION])
        target = root.findall(TABLE)[2]
        assert grid(target) == expected
        unsafe = check(saved.getvalue())
        assert unsafe.complete and not unsafe.ok
        finding, = [f for f in unsafe.findings if f.code == "table-past-paper-edge"]
        assert finding.where["table_id"] == target.get("id")
        if workload == "long-cell":
            target.set("pageBreak", "CELL")
        else:
            target.find("./{*}pos").set("treatAsChar", "0")
        assert ET.tostring(root) == ET.tostring(ET.fromstring(after[SECTION]))
        safe = check(repaired)
        assert safe.complete and safe.ok
        outputs.append((before[SECTION], after[SECTION]))
    assert outputs[0] == outputs[1]
