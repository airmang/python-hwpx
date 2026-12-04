# SPDX-License-Identifier: Apache-2.0
"""The traversal recipe for merged headers and nested tables does what its text says.

The recipe in docs/recipes-traversal.md reads ``input.hwpx``, so the documentation
gate only classifies it. This runs the fenced code itself on a synthetic table: a
two-level merged header, a vertically merged condition cell, a caption, and tables
nested two deep.
"""

from __future__ import annotations

import ast
import contextlib
import io
import re
from pathlib import Path

import pytest

from hwpx import HwpxDocument

ROOT = Path(__file__).resolve().parents[1]
HEADING = "## 병합 머리글·중첩 표를 원문 위치와 함께 읽기"


def _recipe_code() -> str:
    text = (ROOT / "docs" / "recipes-traversal.md").read_text(encoding="utf-8")
    section = text[text.index(HEADING):]
    match = re.search(r"^```python\n(.*?)^```", section, re.MULTILINE | re.DOTALL)
    assert match is not None
    return match.group(1)


def _write_fixture(path: Path) -> None:
    doc = HwpxDocument.new()
    doc.add_paragraph("제1조 요금")
    table = doc.add_table(5, 4)
    table.merge_cells(0, 0, 1, 0)  # 대상: two header rows
    table.merge_cells(0, 1, 0, 2)  # 지점 over 기한·금액
    table.merge_cells(0, 3, 1, 3)  # 비고: two header rows
    table.merge_cells(2, 3, 3, 3)  # 조건 A covers the 회원 and 비회원 rows
    table.merge_cells(4, 1, 4, 2)  # the nested table's cell spans 기한·금액
    for (row, col), text in {
        (0, 0): "대상", (0, 1): "지점", (0, 3): "비고",
        (1, 1): "기한", (1, 2): "금액",
        (2, 0): "회원", (2, 1): "8일", (2, 2): "500원", (2, 3): "조건 A",
        (3, 0): "비회원", (3, 1): "10일", (3, 2): "1,000원",
        (4, 0): "법인", (4, 3): "없음",
    }.items():
        table.cell(row, col).text = text
    table.set_header_rows(2)
    table.set_caption("요금표")
    inner = table.cell(4, 1).add_table(3, 2)
    for (row, col), text in {
        (0, 0): "구분", (0, 1): "금액", (1, 0): "일반", (1, 1): "300원", (2, 0): "할인", (2, 1): "200원",
    }.items():
        inner.cell(row, col).text = text
    inner.set_header_rows(1)
    deepest = inner.cell(2, 1).add_table(1, 2)
    deepest.cell(0, 0).text = "단서"
    deepest.cell(0, 1).text = "첫 달만"
    partial = doc.add_table(2, 2)
    for (row, col), text in {(0, 0): "항목", (0, 1): "값", (1, 0): "가", (1, 1): "1"}.items():
        partial.cell(row, col).text = text
    partial.cell(0, 0).is_header = True  # only part of the first row is marked
    doc.save(path)


@pytest.fixture
def records(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> list[dict]:
    _write_fixture(tmp_path / "input.hwpx")
    monkeypatch.chdir(tmp_path)
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        exec(compile(_recipe_code(), "recipes-traversal.md", "exec"), {"__name__": "recipe"})
    return [ast.literal_eval(line) for line in out.getvalue().splitlines()]


def _values(records: list[dict]) -> list[dict]:
    return [record for record in records if "text" in record]


def _by_text(records: list[dict], text: str) -> list[dict]:
    return [record for record in _values(records) if record["text"] == text]


def test_horizontal_merged_header_names_each_value(records: list[dict]) -> None:
    [days] = _by_text(records, "8일")
    [fee] = _by_text(records, "500원")
    [member] = _by_text(records, "회원")
    assert days["headers"] == [("지점", "기한")]
    assert fee["headers"] == [("지점", "금액")]
    assert member["headers"] == [("대상",)]
    assert days["where"][:4] == fee["where"][:4] == member["where"][:4] == ("구역 1", "문단 2", "표 1", "행 3")
    [spanning] = [r for r in _values(records) if r["where"][-2:] == ("행 5", "열 2")]
    assert spanning["headers"] == [("지점", "기한"), ("지점", "금액")]


def test_vertical_merge_reaches_the_covered_row_without_inventing_values(records: list[dict]) -> None:
    first, covered = _by_text(records, "조건 A")
    assert first["where"][-2:] == ("행 3", "열 4") and first["merged_from_row"] is None
    assert covered["where"][-2:] == ("행 4", "열 4") and covered["merged_from_row"] == 3
    assert covered["anchor"] == (2, 3) and covered["span"] == (2, 1)
    # 법인's 비고 is its own cell, not a copy of the merged condition above it.
    [none] = _by_text(records, "없음")
    assert none["merged_from_row"] is None


def test_nested_tables_carry_their_parent_cell(records: list[dict]) -> None:
    parent = ("구역 1", "문단 2", "표 1", "행 5", "열 2")
    [discount] = _by_text(records, "200원")
    assert discount["parent"] == parent
    assert discount["where"] == (*parent, "표 1", "행 3", "열 2")
    assert discount["headers"] == [("금액",)]
    [proviso] = _by_text(records, "첫 달만")
    assert proviso["parent"] == (*parent, "표 1", "행 3", "열 2")
    assert proviso["headers"] == [()]  # no title cells: no header path


def test_caption_and_partial_title_marking(records: list[dict]) -> None:
    tables = [record for record in records if "caption" in record]
    assert tables[0] == {"where": ("구역 1", "문단 2", "표 1"), "caption": "요금표", "parent": None}
    [partial_first] = _by_text(records, "항목")
    assert partial_first["headers"] == [()]  # header_rows is 0, nothing is guessed


def test_every_cell_is_read_once_and_traces_back(records: list[dict], tmp_path: Path) -> None:
    document = HwpxDocument.open(tmp_path / "input.hwpx")
    seen_anchors: dict[tuple, int] = {}
    for record in _values(records):
        where = record["where"]
        section = document.sections[int(where[0].split()[1]) - 1]
        paragraph = section.paragraphs[int(where[1].split()[1]) - 1]
        table = paragraph.tables[int(where[2].split()[1]) - 1]
        rest = where[3:]
        while True:
            row, col = (int(part.split()[1]) - 1 for part in rest[:2])
            cell = table.cell(row, col)
            if len(rest) == 2:
                break
            table = cell.tables[int(rest[2].split()[1]) - 1]
            rest = rest[3:]
        assert cell.text.strip() == record["text"]
        key = (where[:-2], record["anchor"])
        seen_anchors[key] = seen_anchors.get(key, 0) + 1
    # Only the vertically merged condition is reported for more than one row.
    assert {key: n for key, n in seen_anchors.items() if n > 1} == {
        (("구역 1", "문단 2", "표 1"), (2, 3)): 2,
    }
    texts = {record["text"] for record in _values(records)}
    assert {"회원", "8일", "500원", "비회원", "10일", "1,000원", "법인", "없음",
            "일반", "300원", "할인", "200원", "단서", "첫 달만", "가", "1"} <= texts
