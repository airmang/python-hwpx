"""A range that runs over paragraphs stays begin-then-end through every edit (088 S5).

A field (hyperlink, click-here, memo) or a tracked change may begin in one paragraph and end in another;
Hancom writes it begin first (fields over paragraphs are in the Hancom-saved corpus; an end before its
begin is in none of its 1,352 documents). Each structural edit that moves, removes, copies or rewrites
paragraphs is tried on every paragraph of such a document: it either keeps every pair as it was, or is
refused and leaves the file as it was. Nothing in between.
"""

from __future__ import annotations

import io
import zipfile

import pytest

from hwpx import HwpxDocument
from hwpx._xml_text import broken_pairs
from hwpx.body_patch import apply_body_ops, direct_paragraph_spans
from hwpx.table_patch import apply_table_ops, fill_cells
from hwpx.tools.package_validator import validate_package

SECTION = "Contents/section0.xml"


def _part(data: bytes, name: str = SECTION) -> str:
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        return archive.read(name).decode("utf-8")


def _with_section(data: bytes, xml: str) -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(data)) as source, zipfile.ZipFile(out, "w") as target:
        for info in source.infolist():
            target.writestr(info, xml.encode("utf-8") if info.filename == SECTION else source.read(info))
    return out.getvalue()


def _spanning_document(kind: str) -> bytes:
    """Five paragraphs; a *kind* range begins in paragraph 1 and ends in paragraph 3."""

    document = HwpxDocument.new()
    for text in ("zero", "one", "two", "three", "four"):
        document.add_paragraph(text)
    buffer = io.BytesIO()
    document.save(buffer)
    data = buffer.getvalue()
    xml = _part(data)
    if kind == "field":
        begin = ('<hp:run charPrIDRef="0"><hp:ctrl><hp:fieldBegin id="77" type="HYPERLINK" name="" editable="0" '
                 'dirty="0" zorder="-1" fieldid="627272811"><hp:parameters cnt="1" name="">'
                 '<hp:stringParam name="Command">https://example.com;1;0;0;</hp:stringParam></hp:parameters>'
                 '</hp:fieldBegin></hp:ctrl></hp:run>')
        end = '<hp:run charPrIDRef="0"><hp:ctrl><hp:fieldEnd beginIDRef="77" fieldid="627272811"/></hp:ctrl></hp:run>'
    else:
        begin = '<hp:run charPrIDRef="0"><hp:insertBegin Id="5" TcId="1"/></hp:run>'
        end = '<hp:run charPrIDRef="0"><hp:insertEnd Id="5" TcId="1" paraend="1"/></hp:run>'
    xml = xml.replace('<hp:run charPrIDRef="0"><hp:t>one</hp:t>', begin + '<hp:run charPrIDRef="0"><hp:t>one</hp:t>', 1)
    xml = xml.replace('<hp:t>three</hp:t></hp:run>', '<hp:t>three</hp:t></hp:run>' + end, 1)
    assert not broken_pairs(xml)
    return _with_section(data, xml)


def _index(data: bytes, text: str) -> int:
    xml = _part(data)
    return next(i for i, (a, b) in enumerate(direct_paragraph_spans(xml)) if f">{text}<" in xml[a:b])


def _body_ops(data: bytes) -> list[list[dict]]:
    n = len(direct_paragraph_spans(_part(data)))
    ops: list[list[dict]] = []
    for i in range(n):
        ops.append([{"op": "delete_paragraph", "index": i}])
        ops.append([{"op": "insert_paragraph_by_clone", "ref_index": i}])
        ops.append([{"op": "set_paragraph_text", "index": i, "text": "새 글"}])
    for start in range(n - 1):
        ops.append([{"op": "reorder_paragraphs", "start": start, "end": start + 1, "order": [1, 0]}])
    ops.append([{"op": "reorder_paragraphs", "start": 0, "end": n - 1, "order": list(range(n))[::-1]}])
    ops.append([{"op": "replace_text", "find": "two", "replace": "둘"}])
    return ops


@pytest.mark.parametrize("kind", ["field", "insert"])
def test_every_paragraph_edit_keeps_or_refuses(kind: str) -> None:
    data = _spanning_document(kind)
    kept = refused = 0
    for ops in _body_ops(data):
        result = apply_body_ops(data, ops, partial=False)
        after = broken_pairs(_part(result.data))
        assert not after, (ops, after)
        if result.ok:
            kept += 1
        else:
            refused += 1
            assert result.data == data, ops
    assert kept and refused  # both outcomes happen: the check is neither off nor everything


@pytest.mark.parametrize("kind", ["field", "insert"])
def test_an_edit_inside_the_range_is_still_applied(kind: str) -> None:
    data = _spanning_document(kind)
    result = apply_body_ops(data, [{"op": "delete_paragraph", "index": _index(data, "two")}], partial=False)
    assert result.ok, result.skipped
    result = apply_body_ops(
        data, [{"op": "reorder_paragraphs", "start": 0, "end": 4, "order": [0, 1, 2, 3, 4]}], partial=False
    )
    assert result.ok, result.skipped


def test_a_table_edit_that_splits_a_range_is_refused() -> None:
    document = HwpxDocument.new()
    document.add_paragraph("before")
    table = document.add_table(2, 1)
    table.cell(0, 0).text = "top"
    table.cell(1, 0).text = "bottom"
    buffer = io.BytesIO()
    document.save(buffer)
    data = buffer.getvalue()
    xml = _part(data)
    begin = '<hp:run charPrIDRef="0"><hp:insertBegin Id="9" TcId="1"/></hp:run>'
    end = '<hp:run charPrIDRef="0"><hp:insertEnd Id="9" TcId="1" paraend="1"/></hp:run>'
    xml = xml.replace('<hp:t>top</hp:t></hp:run>', '<hp:t>top</hp:t></hp:run>' + begin, 1)
    xml = xml.replace('<hp:t>bottom</hp:t></hp:run>', '<hp:t>bottom</hp:t></hp:run>' + end, 1)
    data = _with_section(data, xml)
    for text in ("새 값", "줄1\n줄2", ""):  # filling a cell rewrites its text, never the marks beside it
        filled = fill_cells(data, [{"table_index": 0, "row": 0, "col": 0, "text": text}])
        assert filled.applied and not broken_pairs(_part(filled.data))
    for op in ({"op": "delete_row", "table_index": 0, "row": 0},
               {"op": "reorder_rows", "table_index": 0, "order": [1, 0]}):
        result = apply_table_ops(data, [op])
        assert result.skipped, op
        assert not broken_pairs(_part(result.data))


def test_the_save_gate_sees_an_end_before_its_begin() -> None:
    data = _spanning_document("field")
    xml = _part(data)
    begin_start = xml.index('<hp:run charPrIDRef="0"><hp:ctrl><hp:fieldBegin')
    begin_end = xml.index("</hp:run>", begin_start) + len("</hp:run>")
    begin = xml[begin_start:begin_end]
    xml = xml[:begin_start] + xml[begin_end:]
    xml = xml.replace("<hp:t>four</hp:t></hp:run>", "<hp:t>four</hp:t></hp:run>" + begin, 1)
    report = validate_package(_with_section(data, xml))
    assert any("comes before its begin" in issue.message for issue in report.issues)
