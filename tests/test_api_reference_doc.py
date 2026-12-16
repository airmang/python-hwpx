# SPDX-License-Identifier: Apache-2.0
"""``docs/api_reference.md`` is generated from the public surface lock and lists nothing else."""

from __future__ import annotations

import pathlib
import re
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
DOC = ROOT / "docs" / "api_reference.md"


def test_the_reference_matches_the_public_surface_lock() -> None:
    result = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "generate_api_reference.py"), "--check"],
        capture_output=True, text=True, cwd=ROOT, encoding="utf-8",
    )
    assert result.returncode == 0, result.stderr or result.stdout


def test_the_reference_lists_no_private_member() -> None:
    text = DOC.read_text(encoding="utf-8")
    listed = [name.strip() for line in re.findall(r"^   :members: (.+)$", text, flags=re.M) for name in line.split(",")]
    assert listed and [name for name in listed if name.startswith("_")] == []
    # names 7.0 removed from HwpxDocument, which the handwritten reference kept listing
    root = text[text.index("## `HwpxDocument`"):text.index("## 이름공간")]
    for gone in ("get_table_map", "add_line", "add_rectangle", "add_ellipse", "add_shape", "add_control",
                 "remove_paragraph"):
        assert not re.search(rf"\b{gone}\b", root), gone


def test_the_contract_documents_are_in_the_site_s_contents() -> None:
    index = (ROOT / "docs" / "index.md").read_text(encoding="utf-8")
    for page in ("api_reference", "stable-api", "golden-api", "error-codes", "known-traps", "comparison-python-docx"):
        assert re.search(rf"^{re.escape(page)}$", index, flags=re.M), page
