"""What every byte-preserving copy op (paragraph, row, column, row block, table) must do, tried on all of them.

* A count comes from the caller, not the file, so no check made while reading bounds it. Each copy op
  refuses a count whose result would pass what the engine accepts -- the table grid limit, or the part
  size the reader opens -- quickly and as a refusal of that op, not by building the copies first or by
  raising out of the editor.
* Content that points at something kept elsewhere cannot be copied as text (``_xml_text.mark_clone``,
  the one copy rule): a memo whose text a memogroup keeps would become a second field on one memo.
"""
from __future__ import annotations

import io
import re
import time
import zipfile
from pathlib import Path

import pytest

from hwpx import HwpxDocument
from hwpx.body_patch import apply_body_ops
from hwpx.table_patch import apply_table_ops

SRC = Path(__file__).resolve().parents[1] / "src" / "hwpx"


def _document() -> bytes:
    doc = HwpxDocument.new()
    doc.add_paragraph("section settings")  # the first paragraph holds them, and a copy of it is refused
    doc.add_paragraph("copy me")
    table = doc.add_table(rows=2, cols=2)
    table.set_cell_text(0, 0, "A")
    return doc.to_bytes()


#: Every op that takes a caller-given number of copies, with what it copies.
COPY_OPS = {
    "insert_paragraph_by_clone": (apply_body_ops, {"op": "insert_paragraph_by_clone", "ref_index": 1}),
    "insert_row_by_clone": (apply_table_ops, {"op": "insert_row_by_clone", "table_index": 0, "ref_row": 0}),
    "insert_column_by_clone": (apply_table_ops, {"op": "insert_column_by_clone", "table_index": 0, "ref_col": 0}),
    "insert_block_by_clone": (apply_table_ops, {"op": "insert_block_by_clone", "table_index": 0, "ref_rows": [0, 1]}),
    "clone_table": (apply_table_ops, {"op": "clone_table", "table_index": 0}),
}


@pytest.mark.parametrize("count", [1_000_000, 10**12])
@pytest.mark.parametrize("name", sorted(COPY_OPS))
def test_a_count_past_the_limit_is_refused_before_copying(name: str, count: int) -> None:
    apply, op = COPY_OPS[name]
    source = _document()
    started = time.monotonic()
    result = apply(source, [{**op, "count": count}])
    assert time.monotonic() - started < 5
    assert not result.ok
    (refusal,) = result.skipped
    status = refusal["status"] if isinstance(refusal, dict) else str(refusal)
    assert "copies would make" in status


@pytest.mark.parametrize("name", sorted(COPY_OPS))
def test_a_small_count_still_copies(name: str) -> None:
    apply, op = COPY_OPS[name]
    result = apply(_document(), [{**op, "count": 2}])
    assert result.ok, result.skipped


#: Where core reads a caller's ``count``: (file, occurrences). The copy ops above go through
#: ``check_copies``; the other occurrences are the number of matches a replacement expects, which
#: allocates nothing. A new occurrence fails here until its op is sized and listed.
COUNT_READS = {"body_patch.py": 3, "table_patch.py": 8}


def test_every_caller_count_is_accounted_for() -> None:
    found = {}
    for path in sorted(SRC.rglob("*.py")):
        hits = len(re.findall(r"""\.get\(\s*["']count["']""", path.read_text(encoding="utf-8")))
        if hits and path.name.endswith("_patch.py"):
            found[path.name] = hits
    assert found == COUNT_READS


#: A memo field as Hancom wrote it before memos carried their text: the text is in a memogroup.
MEMO_IN_A_MEMOGROUP = (
    '<hp:ctrl><hp:fieldBegin id="30" type="MEMO" name="" editable="1" dirty="0" zorder="1" fieldid="111">'
    '<hp:parameters cnt="2" name=""><hp:stringParam name="ID">memo1</hp:stringParam>'
    '<hp:integerParam name="Number">1</hp:integerParam></hp:parameters></hp:fieldBegin></hp:ctrl>'
    "<hp:t>{text}</hp:t>"
    '<hp:ctrl><hp:fieldEnd beginIDRef="30" fieldid="111"/></hp:ctrl>'
)


def _with_memogroup_memos(data: bytes) -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(data)) as zin, zipfile.ZipFile(out, "w") as zout:
        for info in zin.infolist():
            payload = zin.read(info.filename)
            if info.filename == "Contents/section0.xml":
                text = payload.decode("utf-8")
                for word in ("copy me", "A"):
                    assert text.count(f"<hp:t>{word}</hp:t>") == 1
                    text = text.replace(f"<hp:t>{word}</hp:t>", MEMO_IN_A_MEMOGROUP.format(text=word))
                payload = text.encode("utf-8")
            zout.writestr(info, payload)
    return out.getvalue()


@pytest.mark.parametrize("name", sorted(COPY_OPS))
def test_a_memo_kept_in_a_memogroup_is_not_copied(name: str) -> None:
    apply, op = COPY_OPS[name]
    result = apply(_with_memogroup_memos(_document()), [{**op, "count": 1}])
    assert not result.ok
    (refusal,) = result.skipped
    assert "memogroup" in (refusal["status"] if isinstance(refusal, dict) else str(refusal))
