# SPDX-License-Identifier: Apache-2.0
"""The bundled task examples run as written and are reachable from an install (#1093, #1095, #1097)."""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

import pytest

from downstream_smoke import _png  # scripts/ is on the pytest pythonpath
from hwpx import HwpxDocument
from hwpx import capabilities
from hwpx.capabilities import find_names, task_example, task_examples
from hwpx.errors import HwpxError

ROOT = Path(__file__).resolve().parents[1]
TASKS = ["create-document", "edit-table-cell", "replace-text", "insert-image", "validate-document", "fill-form"]
WITH_CODE = [task for task in TASKS if task_example(task)["code"]]


def _form(folder: Path, *, tokens: int = 1, interrupted: int = 0) -> Path:
    """A form with the token in a cell (split by formatting), *interrupted* ones split by a control."""

    document = HwpxDocument.new()
    table = document.add_table(2, 2)
    table.cell(0, 0).text = "성명"
    for _ in range(tokens):
        paragraph = table.cell(1, 1).paragraphs[0]
        paragraph.add_run("{{담")
        paragraph.add_run("당자}}", char_pr_id_ref=document.styles.ensure_run(bold=True))
    for number in range(interrupted):
        paragraph = document.add_paragraph("{{담")
        paragraph.add_bookmark(f"b{number}")
        paragraph.add_run("당자}}")
    path = folder / "form.hwpx"
    document.save(path)
    (folder / "photo.png").write_bytes(_png())
    return path


def _run(task: str, folder: Path, **changes: str) -> subprocess.CompletedProcess[str]:
    code = task_example(task)["code"]
    for old, new in changes.items():
        assert code.count(old) >= 1
        code = code.replace(old, new)
    return subprocess.run(
        [sys.executable, "-X", "utf8", "-c", code], cwd=folder, capture_output=True, text=True, encoding="utf-8",
        env=_environment(),
    )


def _environment() -> dict[str, str]:
    import os

    return {**os.environ, "PYTHONPATH": str(ROOT / "src"), "HWPX_NO_UPDATE_CHECK": "1"}


def test_the_bundled_tasks_are_the_listed_ones_and_complete() -> None:
    assert task_examples() == TASKS
    for task in TASKS:
        entry = task_example(task)
        assert all(entry[key] for key in ("summary", "keywords", "inputs", "names", "limits")), task
    assert [task for task in TASKS if task not in WITH_CODE] == ["fill-form"]
    assert "python-hwpx-automation" in task_example("fill-form")["names"]


@pytest.mark.parametrize("task", WITH_CODE)
def test_each_example_runs_as_written_and_leaves_the_source(tmp_path: Path, task: str) -> None:
    source = _form(tmp_path)
    before = source.read_bytes()
    done = _run(task, tmp_path)
    assert done.returncode == 0, done.stderr
    assert source.read_bytes() == before


@pytest.mark.parametrize("task", TASKS)
def test_the_names_an_example_lists_are_in_the_api_index(task: str) -> None:
    for name in task_example(task)["names"].split(", "):
        if "automation" in name or name == "apply_form_fill":
            continue
        last = name.rsplit(".", 1)[1]
        assert any(re.search(rf"\b{last}\b", line) for line in find_names(last, limit=200)), name
        code = task_example(task)["code"]
        assert last in code, f"{task} lists {name} and does not use it"


@pytest.mark.parametrize("tokens, interrupted, said", [
    (0, 0, "찾음 0건, 바꿈 0건"),
    (1, 1, "찾음 2건, 바꿈 1건"),
    (2, 0, "찾음 2건, 바꿈 2건"),
])
def test_replace_text_saves_nothing_unless_all_expected_were_replaced(
    tmp_path: Path, tokens: int, interrupted: int, said: str
) -> None:
    source = _form(tmp_path, tokens=tokens, interrupted=interrupted)
    before = source.read_bytes()
    done = _run("replace-text", tmp_path)
    assert done.returncode != 0 and said in done.stderr
    assert not (tmp_path / "form-filled.hwpx").exists() and source.read_bytes() == before


@pytest.mark.parametrize("query, task", [
    ("표 셀", "edit-table-cell"), ("table cell", "edit-table-cell"), ("본문 교체", "replace-text"),
    ("replace placeholder", "replace-text"), ("그림", "insert-image"), ("insert image", "insert-image"),
    ("양식 채우기", "fill-form"),
])
def test_tasks_are_found_by_korean_and_english_words(query: str, task: str) -> None:
    assert task_examples(query)[0] == task


def test_other_names_and_unknown_tasks() -> None:
    assert task_example("edit-table") == task_example("preserve-template") == task_example("edit-table-cell")
    assert task_examples("qqqzzz") == []
    for unknown in ("", "qqqzzz"):
        with pytest.raises(HwpxError) as refused:
            task_example(unknown)
        assert refused.value.code == "contract-task-example-unknown"
        assert "edit-table-cell" in str(refused.value.suggestion)


def _command(*arguments: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-X", "utf8", "-m", *arguments], capture_output=True, text=True, encoding="utf-8",
        env=_environment(),
    )


def test_the_help_command_lists_tasks_and_prints_one() -> None:
    listed = _command("hwpx", "help")
    assert listed.returncode == 0 and all(task in listed.stdout for task in TASKS)
    assert str(capabilities._package_version()) in listed.stdout
    assert _command("hwpx").stdout == listed.stdout == _command("hwpx.capabilities", "--tasks").stdout

    one = _command("hwpx", "help", "edit-table-cell")
    assert one.returncode == 0 and task_example("edit-table-cell")["code"] in one.stdout
    assert one.stdout == _command("hwpx.capabilities", "--example", "edit-table-cell").stdout
    assert len(one.stdout.splitlines()) < 40  # one example, not the index
    compile(one.stdout, "example", "exec")  # the notes are comments, so the output runs as a script

    unknown = _command("hwpx", "help", "그림 추가")
    assert unknown.returncode == 1 and "insert-image" in unknown.stderr and not unknown.stdout
    assert _command("hwpx", "qqq").returncode == 2


def test_the_help_survives_a_console_that_cannot_print_korean() -> None:
    done = subprocess.run(
        [sys.executable, "-m", "hwpx", "help"], capture_output=True,
        env={**_environment(), "PYTHONIOENCODING": "ascii", "PYTHONUTF8": "0"},
    )
    assert done.returncode == 0 and b"edit-table-cell" in done.stdout


def test_the_ai_guide_shows_the_same_replace_example() -> None:
    guide = (ROOT / "docs/ai-assistants.md").read_text(encoding="utf-8")
    assert f"```python\n{task_example('replace-text')['code']}```" in guide
