# SPDX-License-Identifier: Apache-2.0
"""The PyInstaller hook ships and bundles the package data an app needs (#889)."""

from __future__ import annotations

import runpy
from pathlib import Path

try:
    import tomllib
except ModuleNotFoundError:  # Python 3.10
    import tomli as tomllib

import pytest

from hwpx._pyinstaller import get_hook_dirs

ROOT = Path(__file__).resolve().parents[1]


def test_pyinstaller_finds_the_hook_through_the_entry_point() -> None:
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    assert project["project"]["entry-points"]["pyinstaller40"] == {
        "hook-dirs": "hwpx._pyinstaller:get_hook_dirs"
    }
    assert "hwpx._pyinstaller" in project["tool"]["setuptools"]["packages"]
    (hook_dir,) = get_hook_dirs()
    assert (Path(hook_dir) / "hook-hwpx.py").is_file()


def test_the_hook_bundles_the_blank_template_and_the_other_data() -> None:
    pytest.importorskip("PyInstaller.utils.hooks")
    (hook_dir,) = get_hook_dirs()
    datas = runpy.run_path(str(Path(hook_dir) / "hook-hwpx.py"))["datas"]
    bundled = {Path(source).name for source, _ in datas}
    assert {"Skeleton.hwpx", "_glyph_table.json.gz"} <= bundled
    assert any(name.endswith(".xsd") for name in bundled)
    assert not any(name.endswith(".py") for name in bundled)
