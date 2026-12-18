"""설치된 버전이 뒤처졌을 때의 한 줄 안내 (``hwpx._update_check``)."""
from __future__ import annotations

import io
import json
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

from hwpx import _update_check as uc


@pytest.fixture()
def cache(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv(uc.CACHE_DIR_ENV, str(tmp_path))
    monkeypatch.delenv(uc.DISABLE_ENV, raising=False)
    monkeypatch.delenv("CI", raising=False)
    monkeypatch.setattr(uc, "_notified", set())
    return tmp_path / "update-check.json"


def _write(cache: Path, latest: str | None, *, age: float = 0.0, dist: str = "python-hwpx") -> None:
    entry: dict[str, object] = {"checked_at": time.time() - age}
    if latest is not None:
        entry["latest"] = latest
    cache.write_text(json.dumps({dist: entry}), encoding="utf-8")


def _join_workers() -> None:
    for thread in threading.enumerate():
        if thread.name.startswith("hwpx-update-check-"):
            thread.join(5)


def _notify(*args, **kwargs) -> None:
    worker = uc.notify_if_outdated(*args, **kwargs)
    if worker is not None:
        worker.join(5)


def _no_fetch(distribution: str) -> str:
    raise AssertionError("PyPI must not be asked")


def test_says_one_line_when_a_newer_version_is_cached(cache, monkeypatch):
    monkeypatch.setattr(uc, "_fetch_latest", _no_fetch)
    _write(cache, "7.4.0")
    out = io.StringIO()
    _notify("python-hwpx", "7.3.2", stream=out)
    _join_workers()
    text = out.getvalue()
    assert text.count("\n") == 1
    assert "7.4.0" in text and "7.3.2" in text
    assert "pip install -U python-hwpx" in text
    assert "HWPX_NO_UPDATE_CHECK=1" in text
    assert "주 버전" not in text


def test_major_jump_points_at_the_migration_notes(cache, monkeypatch):
    monkeypatch.setattr(uc, "_fetch_latest", _no_fetch)
    _write(cache, "7.4.0")
    out = io.StringIO()
    _notify("python-hwpx", lambda: "6.6.0", stream=out)
    assert "주 버전" in out.getvalue()


@pytest.mark.parametrize("installed", ["7.4.0", "7.5.0", "8.0.0"])
def test_silent_when_current_or_ahead(cache, monkeypatch, installed):
    monkeypatch.setattr(uc, "_fetch_latest", _no_fetch)
    _write(cache, "7.4.0")
    out = io.StringIO()
    _notify("python-hwpx", installed, stream=out)
    assert out.getvalue() == ""


@pytest.mark.parametrize("installed", ["0+unknown", "7.4.0.dev3", "7.3.2+local", "7.4.0rc1"])
def test_development_installs_never_check(cache, monkeypatch, installed):
    monkeypatch.setattr(uc, "_fetch_latest", _no_fetch)
    out = io.StringIO()
    _notify("python-hwpx", installed, stream=out)
    _join_workers()
    assert out.getvalue() == ""
    assert not cache.exists()


@pytest.mark.parametrize("name, value", [(uc.DISABLE_ENV, "1"), (uc.DISABLE_ENV, "true"), ("CI", "true")])
def test_switched_off_by_environment(cache, monkeypatch, name, value):
    monkeypatch.setattr(uc, "_fetch_latest", _no_fetch)
    monkeypatch.setenv(name, value)
    _write(cache, "9.0.0", age=10 * 24 * 3600)
    out = io.StringIO()
    _notify("python-hwpx", "7.3.2", stream=out)
    _join_workers()
    assert out.getvalue() == ""


def test_asks_pypi_when_the_cache_is_missing_and_uses_it_next_time(cache, monkeypatch):
    calls: list[str] = []

    def fetch(distribution: str) -> str:
        calls.append(distribution)
        return "7.4.0"

    monkeypatch.setattr(uc, "_fetch_latest", fetch)
    out = io.StringIO()
    _notify("python-hwpx", "7.3.2", stream=out)
    _join_workers()
    assert out.getvalue() == ""  # 이번 실행은 아직 모른다
    assert calls == ["python-hwpx"]

    monkeypatch.setattr(uc, "_notified", set())
    _notify("python-hwpx", "7.3.2", stream=out)
    _join_workers()
    assert "7.4.0" in out.getvalue()
    assert calls == ["python-hwpx"]  # 하루 안에는 다시 묻지 않는다


def test_asks_again_after_a_day_and_keeps_the_old_answer_on_failure(cache, monkeypatch):
    def fetch(distribution: str) -> str:
        raise OSError("offline")

    monkeypatch.setattr(uc, "_fetch_latest", fetch)
    _write(cache, "7.4.0", age=uc.CHECK_INTERVAL_SECONDS + 60)
    out = io.StringIO()
    _notify("python-hwpx", "7.3.2", stream=out)
    _join_workers()
    assert "7.4.0" in out.getvalue()
    entry = json.loads(cache.read_text(encoding="utf-8"))["python-hwpx"]
    assert entry["latest"] == "7.4.0"
    assert time.time() - entry["checked_at"] < 60  # 실패도 하루에 한 번만 시도한다


def test_once_per_process_and_distributions_do_not_overwrite_each_other(cache, monkeypatch):
    monkeypatch.setattr(uc, "_fetch_latest", lambda distribution: "9.9.9")
    _write(cache, "7.4.0")
    out = io.StringIO()
    _notify("python-hwpx", "7.3.2", stream=out)
    _notify("python-hwpx", "7.3.2", stream=out)
    assert out.getvalue().count("\n") == 1
    _notify("python-hwpx-automation", "8.3.1", stream=out, upgrade="uv tool upgrade x")
    _join_workers()
    data = json.loads(cache.read_text(encoding="utf-8"))
    assert data["python-hwpx"]["latest"] == "7.4.0"
    assert data["python-hwpx-automation"]["latest"] == "9.9.9"


def test_broken_cache_and_unwritable_directory_are_harmless(cache, monkeypatch, tmp_path):
    monkeypatch.setattr(uc, "_fetch_latest", lambda distribution: "7.4.0")
    cache.write_text("{not json", encoding="utf-8")
    _notify("python-hwpx", "7.3.2", stream=io.StringIO())
    _join_workers()
    blocker = tmp_path / "file"
    blocker.write_text("x", encoding="utf-8")
    monkeypatch.setenv(uc.CACHE_DIR_ENV, str(blocker / "below-a-file"))
    monkeypatch.setattr(uc, "_notified", set())
    _notify("python-hwpx", "7.3.2", stream=io.StringIO())
    _join_workers()


def test_import_prints_the_line_on_stderr_and_does_not_warn(tmp_path):
    """``-W error`` 아래에서도 import가 되고, 안내는 표준 오류로만 간다."""
    from importlib.metadata import version

    installed = version("python-hwpx")
    parts = uc._parse(installed)
    if parts is None:
        pytest.skip("development install: the check is off")
    newer = f"{parts[0]}.{parts[1] + 1}.0" if len(parts) > 1 else f"{parts[0] + 1}"
    (tmp_path / "update-check.json").write_text(
        json.dumps({"python-hwpx": {"checked_at": time.time(), "latest": newer}}), encoding="utf-8"
    )
    import os

    env = {k: v for k, v in os.environ.items() if k not in {uc.DISABLE_ENV, "CI"}}
    env[uc.CACHE_DIR_ENV] = str(tmp_path)
    result = subprocess.run(
        [sys.executable, "-W", "error", "-c", "import hwpx; print('ok')"],
        capture_output=True, encoding="utf-8", env=env, check=False,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "ok"
    assert newer in result.stderr and "pip install -U python-hwpx" in result.stderr
