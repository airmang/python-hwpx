# SPDX-License-Identifier: Apache-2.0
"""The bookkeeping of scripts/measure_first_use.py; the timing itself is run by hand (#1094)."""

from __future__ import annotations

import json
from pathlib import Path

import measure_first_use as measure  # scripts/ is on the pytest pythonpath
import pytest


def test_failed_runs_stay_in_the_count() -> None:
    done = {"seconds": dict.fromkeys(measure.PHASES, 2.0)}
    slow = {"seconds": dict.fromkeys(measure.PHASES, 4.0)}
    stopped = {"seconds": {"install": 9.0, "import": 1.0}, "failed": {"phase": "create", "error": "x"}}
    summary = measure.summarize([done, slow, stopped])
    assert summary["failedRuns"] == 1
    assert summary["phases"]["save"] == {"medianSeconds": 3.0, "finished": 2, "runs": 3}
    assert summary["phases"]["install"]["medianSeconds"] == 4.0 and summary["phases"]["install"]["finished"] == 3


def test_a_report_keeps_every_run_and_no_local_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    wheels = tmp_path / "wheels"
    wheels.mkdir()
    (wheels / "python_hwpx-9.9.9-py3-none-any.whl").write_bytes(b"12345")
    (wheels / "lxml-6.0.0-cp313.whl").write_bytes(b"123")
    broken = {"seconds": {}, "versions": {}, "failed": {"phase": "install", "error": "no lxml"}}
    monkeypatch.setattr(measure, "measure_once", lambda install: broken)
    out = tmp_path / "out.json"
    assert measure.main(["--wheels", f"new={wheels}", "--index", "old=python-hwpx==1", "--runs", "2", "--out", str(out)]) == 1
    text = out.read_text(encoding="utf-8")
    assert str(tmp_path) not in text
    new, old = json.loads(text)["candidates"]
    assert (new["wheelBytes"], new["folderWheelBytes"], new["installFrom"]) == (5, 8, "local-wheels")
    assert old["installFrom"] == "index" and len(old["runs"]) == 2 == old["summary"]["failedRuns"]
    assert "failed at install: no lxml" in capsys.readouterr().err
