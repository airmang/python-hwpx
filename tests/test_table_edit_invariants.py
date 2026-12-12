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
from hwpx.errors import SaveError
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


def _direct_text(cell):
    def read(text):
        return (text.text or "") + "".join(
            ({"lineBreak": "\n", "tab": "\t"}.get(child.tag.split("}")[-1], "") + (child.tail or ""))
            for child in text
        )
    return "\n".join("".join(read(t) for t in p.findall("./{*}run/{*}t"))
                     for p in cell.findall("./{*}subList/{*}p"))


def _memo(cell, omit=None):
    # A value replacement can erase the selected words. Preserve the two
    # controls at their paragraph/run positions and the body, without claiming
    # that a selection in new text is semantically identical to the old one.
    anchors = []
    for p, paragraph in enumerate(cell.findall("./{*}subList/{*}p")):
        for r, run in enumerate(paragraph.findall("./{*}run")):
            for index, node in enumerate(run):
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
    with pytest.raises(AssertionError, match="memo anchor"):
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
