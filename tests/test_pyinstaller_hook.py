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


def _hook_datas() -> list[tuple[str, str]]:
    (hook_dir,) = get_hook_dirs()
    return runpy.run_path(str(Path(hook_dir) / "hook-hwpx.py"))["datas"]


def test_the_hook_bundles_the_blank_template_and_the_other_data() -> None:
    datas = _hook_datas()
    placed = {Path(source).name: destination for source, destination in datas}
    assert placed["Skeleton.hwpx"] == str(Path("hwpx", "data"))
    assert placed["_glyph_table.json.gz"] == str(Path("hwpx", "form_fit"))
    assert any(name.endswith(".xsd") for name in placed)
    assert not any(Path(source).suffix in {".py", ".pyc"} for source, _ in datas)


def test_the_hook_lists_what_pyinstallers_own_helper_lists() -> None:
    hooks = pytest.importorskip("PyInstaller.utils.hooks")

    def resolved(datas):
        return sorted((str(Path(source).resolve()), destination) for source, destination in datas)

    assert resolved(_hook_datas()) == resolved(hooks.collect_data_files("hwpx"))
