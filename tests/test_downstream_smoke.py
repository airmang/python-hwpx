# SPDX-License-Identifier: Apache-2.0
"""The downstream smoke the release runs on the built wheel also passes on the source tree (#832).

The release workflow installs the wheel in a clean environment, adds python-hwpx-automation and runs
``scripts/downstream_smoke.py --require-automation --expect-version <tag>``. Here the core calls run
in-process so a change that breaks them fails before a release does.
"""

from __future__ import annotations

from pathlib import Path

import downstream_smoke as smoke  # scripts/ is on the pytest pythonpath


def test_core_downstream_calls_pass(tmp_path: Path) -> None:
    failures = smoke.run(tmp_path, require_automation=False)

    assert failures == []


def test_every_core_check_names_the_calls_it_stands_for() -> None:
    names = [name for name, _function in smoke.CHECKS]

    assert len(names) == 5
    assert all(":" in name or "6.x" in name for name in names)


def test_a_missing_automation_fails_only_when_required(tmp_path: Path, monkeypatch) -> None:
    import builtins

    real_import = builtins.__import__

    def no_automation(name, *args, **kwargs):
        if name.startswith("hwpx_automation"):
            raise ImportError("not installed")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", no_automation)
    monkeypatch.setattr(smoke, "CHECKS", [])

    assert smoke.run(tmp_path, require_automation=False) == []
    assert smoke.run(tmp_path, require_automation=True)[0].startswith("python-hwpx-automation is required")


def test_the_version_check_refuses_another_core(monkeypatch) -> None:
    monkeypatch.setattr(smoke, "_installed_version", lambda: "7.0.3")

    assert smoke.version_problem("7.1.0") is not None
    assert smoke.version_problem("v7.0.3") is None
