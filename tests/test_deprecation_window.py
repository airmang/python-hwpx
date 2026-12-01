# SPDX-License-Identifier: Apache-2.0
"""최소 deprecation window — 8.0이 지우거나 바꾸는 공개 이름은 7.x의 한 판이 먼저 경고했다 (#832).

``docs/stable-api.md`` 의 약속: 7.x에서 이름·인자·반환 모양을 바꾸려면 한 부 버전 이상
``DeprecationWarning`` 을 낸다. 7.x 안의 깨짐은 공개 표면 잠금이 막고(``test_public_surface.py``),
다음 메이저의 깨짐은 ``tests/data/public_surface_deprecations.json`` 에 적힌 것만 받는다. 여기서는
그 판정과 기록 파일의 꼴을 본다.
"""

from __future__ import annotations

import json
import warnings
from pathlib import Path

import public_surface_lock as tool  # scripts/ is on the pytest pythonpath
import pytest

ROOT = Path(__file__).resolve().parents[1]
RECORD = ROOT / "tests" / "data" / "public_surface_deprecations.json"
LOCK = ROOT / "tests" / "data" / "public_surface.json"
DOC = ROOT / "docs" / "stable-api.md"


def test_the_promise_is_written_where_callers_read_it() -> None:
    text = DOC.read_text(encoding="utf-8")
    assert "7.x에서 이름·인자·반환 모양을 바꾸려면 한 부 버전 이상 먼저 경고합니다" in text
    assert "tests/data/public_surface_deprecations.json" in text


def test_a_break_nothing_warned_about_is_refused() -> None:
    breaking = ["doc.tables.add: 인자 없어짐 rows", "hwpx.open_document: __all__에서 없어짐"]

    assert tool.without_deprecation_window(breaking, [], lock_major=7) == breaking


def test_a_break_a_7x_release_warned_about_is_accepted() -> None:
    record = [{"path": "doc.tables.add", "since": "7.2.0", "replacement": "doc.add_table"}]

    assert tool.without_deprecation_window(["doc.tables.add: 인자 없어짐 rows"], record, lock_major=7) == []


def test_a_parent_entry_covers_its_members() -> None:
    record = [{"path": "Table", "since": "7.3.0", "replacement": "hwpx.model.Grid"}]

    assert tool.without_deprecation_window(["Table.cell_map: 없어짐"], record, lock_major=7) == []
    assert tool.without_deprecation_window(["Tables.cell_map: 없어짐"], record, lock_major=7) == [
        "Tables.cell_map: 없어짐"
    ]


def test_a_warning_from_another_major_does_not_count() -> None:
    # Warned during 6.x, then 7.0 kept it: the window must be in the major that is ending.
    record = [{"path": "doc.tables.add", "since": "6.12.0", "replacement": "doc.add_table"}]

    assert tool.without_deprecation_window(["doc.tables.add: 없어짐"], record, lock_major=7) == [
        "doc.tables.add: 없어짐"
    ]


def test_the_gate_refuses_unless_the_owner_skips_it(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    record = tmp_path / "deprecations.json"
    record.write_text(json.dumps({"schemaVersion": tool.DEPRECATIONS_SCHEMA, "deprecations": []}), encoding="utf-8")

    assert tool._deprecation_gate(["hwpx.x: __all__에서 없어짐"], lock_major=7, record=record, skip=False) is False
    assert "DeprecationWarning" in capsys.readouterr().out
    assert tool._deprecation_gate(["hwpx.x: __all__에서 없어짐"], lock_major=7, record=record, skip=True) is True


def test_the_record_is_well_formed_and_names_released_7x_warnings() -> None:
    data = json.loads(RECORD.read_text(encoding="utf-8"))
    assert data["schemaVersion"] == tool.DEPRECATIONS_SCHEMA
    lock_major = json.loads(LOCK.read_text(encoding="utf-8"))["major"]
    paths = set()
    for entry in data["deprecations"]:
        assert set(entry) == {"path", "since", "replacement"}, entry
        assert tool._version_tuple(entry["since"])[:1] == (lock_major,), entry
        assert entry["replacement"].strip(), entry
        assert entry["path"] not in paths, f"listed twice: {entry['path']}"
        paths.add(entry["path"])


def test_each_listed_top_level_name_really_warns() -> None:
    """A recorded ``hwpx.<name>`` must raise ``DeprecationWarning`` when used, or the record is not true."""

    import hwpx

    for entry in json.loads(RECORD.read_text(encoding="utf-8"))["deprecations"]:
        path = entry["path"]
        if not path.startswith("hwpx.") or path.count(".") != 1:
            continue
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            getattr(hwpx, path.split(".", 1)[1])
        assert any(issubclass(item.category, DeprecationWarning) for item in caught), path
