# SPDX-License-Identifier: Apache-2.0
"""Bundle python-hwpx's package data: the blank document template, the schemas and the glyph tables.

PyInstaller runs this file when an app imports ``hwpx``; python-hwpx itself never imports it. It lists
the files itself rather than calling ``PyInstaller.utils.hooks.collect_data_files``, because the engine
imports nothing but the standard library and lxml (scripts/check_product_boundary.py). The list is what
that helper returns for ``hwpx``: every file of the package that is not Python source or bytecode, placed
at the same relative folder in the bundle.
"""

from pathlib import Path

_PACKAGE = Path(__file__).resolve().parents[1]
_NOT_DATA = {".py", ".pyc", ".pyo"}

datas = sorted(
    (str(path), str(path.parent.relative_to(_PACKAGE.parent)))
    for path in _PACKAGE.rglob("*")
    if path.is_file() and path.suffix not in _NOT_DATA and "__pycache__" not in path.parts
)
