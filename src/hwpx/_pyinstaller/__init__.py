# SPDX-License-Identifier: Apache-2.0
"""PyInstaller hook for python-hwpx (#889).

PyInstaller follows imports, not package data, so an app bundle built without this hook has no
``Skeleton.hwpx`` and ``HwpxDocument.new()`` fails inside the app. The ``pyinstaller40`` entry point
in ``pyproject.toml`` points PyInstaller here; nothing in python-hwpx imports this package.
"""

from __future__ import annotations

from pathlib import Path

__all__ = ["get_hook_dirs"]


def get_hook_dirs() -> list[str]:
    """The folder holding ``hook-hwpx.py``, for PyInstaller's ``pyinstaller40.hook-dirs`` entry point."""

    return [str(Path(__file__).resolve().parent)]
