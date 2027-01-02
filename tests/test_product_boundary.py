# SPDX-License-Identifier: Apache-2.0
"""Positive and negative fixtures for the product-boundary ratchet."""
from __future__ import annotations

import ast
import copy
import fnmatch
import hashlib
import importlib.util
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

try:
    import tomllib
except ModuleNotFoundError:  # pragma: no cover - Python 3.10 CI lane
    import tomli as tomllib

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "check_product_boundary.py"
SPEC = importlib.util.spec_from_file_location("check_product_boundary", SCRIPT)
assert SPEC is not None and SPEC.loader is not None
boundary = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(boundary)

BASELINE_FIXTURE = (
    ROOT / "docs" / "architecture" / "module-ownership-baseline-4.2.json"
)
REMOVED_FIXTURE = (
    ROOT / "docs" / "architecture" / "module-ownership-removed-5.0.json"
)
EXPECTED_BASELINE_PATH_COUNT = 176
EXPECTED_BASELINE_PATH_SHA256 = (
    "0ef0006565f776b43fe978489db1eb5ca2e72b2e027d11ad9206ca9c0eb7131d"
)
EXPECTED_REMOVED_PATH_COUNT = 77
EXPECTED_REMOVED_PATH_SHA256 = (
    "4b8b4da35b3cf44503eb0dba05e335de1894ca5dd0b2fb668692a69e21ae6172"
)
EXPECTED_FORBIDDEN_LAYER_IMPORTS = ("hwpx_automation", "hwpx_mcp_server", "mcp")
EXPECTED_FORBIDDEN_RUNTIME_IMPORTS = (
    "fitz",
    "PIL",
    "numpy",
    "win32com",
    "comtypes",
    "appscript",
    "Quartz",
    "objc",
    "pythoncom",
    "pymupdf",
    "pypdf",
    "pdfplumber",
    "pdf2image",
    "pikepdf",
    "AppKit",
    "Foundation",
    "ScriptingBridge",
    "PyObjCTools",
)
# 7.0: the optional imports (openpyxl, latex2mathml, langchain_core, llama_index) left
# with mail merge, the preview and the framework loaders (python-hwpx-automation).
EXPECTED_ALLOWED_THIRD_PARTY_IMPORTS = ("lxml",)
#: Optional third-party imports: one file each, inside a function, behind its own extra.
EXPECTED_OPTIONAL_THIRD_PARTY_IMPORTS = {"src/hwpx/opc/_decrypt.py": ("cryptography",)}
EXPECTED_OPTIONAL_IMPORT_EXTRAS = {"cryptography": "crypto"}


def _ledger() -> dict:
    return json.loads(
        (ROOT / "docs" / "architecture" / "module-ownership.json").read_text(
            encoding="utf-8"
        )
    )


def _baseline_fixture() -> dict:
    return json.loads(BASELINE_FIXTURE.read_text(encoding="utf-8"))


def _removed_fixture() -> dict:
    return json.loads(REMOVED_FIXTURE.read_text(encoding="utf-8"))


def _copy_real_tree_for_cli(destination: Path) -> None:
    shutil.copytree(ROOT / "src" / "hwpx", destination / "src" / "hwpx")
    (destination / "scripts").mkdir()
    shutil.copy2(SCRIPT, destination / "scripts" / SCRIPT.name)
    architecture = destination / "docs" / "architecture"
    architecture.mkdir(parents=True)
    shutil.copy2(
        ROOT / "docs" / "architecture" / "module-ownership.json",
        architecture / "module-ownership.json",
    )
    shutil.copy2(
        BASELINE_FIXTURE,
        architecture / BASELINE_FIXTURE.name,
    )
    shutil.copy2(
        REMOVED_FIXTURE,
        architecture / REMOVED_FIXTURE.name,
    )


def test_baseline_path_fixture_is_exactly_code_and_ledger_pinned() -> None:
    ledger = _ledger()
    fixture = _baseline_fixture()
    paths = fixture["paths"]

    assert boundary.BASELINE_PATH_COUNT == EXPECTED_BASELINE_PATH_COUNT
    assert boundary.BASELINE_PATH_SHA256 == EXPECTED_BASELINE_PATH_SHA256
    assert ledger["baseline"]["sourceFileCount"] == EXPECTED_BASELINE_PATH_COUNT
    assert (
        ledger["baseline"]["sourcePathListSha256"]
        == EXPECTED_BASELINE_PATH_SHA256
    )
    assert fixture["canonicalization"]["pathCount"] == EXPECTED_BASELINE_PATH_COUNT
    assert (
        fixture["canonicalization"]["pathListSha256"]
        == EXPECTED_BASELINE_PATH_SHA256
    )
    assert len(paths) == EXPECTED_BASELINE_PATH_COUNT
    assert len(set(paths)) == EXPECTED_BASELINE_PATH_COUNT
    assert paths == sorted(paths)
    assert (
        hashlib.sha256(("\n".join(paths) + "\n").encode("utf-8")).hexdigest()
        == EXPECTED_BASELINE_PATH_SHA256
    )


def test_removed_path_fixture_is_exactly_code_and_ledger_pinned() -> None:
    ledger = _ledger()
    fixture = _removed_fixture()
    paths = fixture["paths"]
    inventory = ledger["removedPathInventory"]

    assert boundary.REMOVED_PATH_COUNT == EXPECTED_REMOVED_PATH_COUNT
    assert boundary.REMOVED_PATH_SHA256 == EXPECTED_REMOVED_PATH_SHA256
    assert inventory["pathCount"] == EXPECTED_REMOVED_PATH_COUNT
    assert inventory["pathListSha256"] == EXPECTED_REMOVED_PATH_SHA256
    assert inventory["pathFixture"] == boundary.REMOVED_PATH_FIXTURE
    assert fixture["canonicalization"]["pathCount"] == EXPECTED_REMOVED_PATH_COUNT
    assert (
        fixture["canonicalization"]["pathListSha256"]
        == EXPECTED_REMOVED_PATH_SHA256
    )
    assert len(paths) == EXPECTED_REMOVED_PATH_COUNT
    assert len(set(paths)) == EXPECTED_REMOVED_PATH_COUNT
    assert paths == sorted(paths)
    assert (
        hashlib.sha256(("\n".join(paths) + "\n").encode("utf-8")).hexdigest()
        == EXPECTED_REMOVED_PATH_SHA256
    )
    assert boundary._removed_files(ROOT, inventory) == set(paths)


def test_removed_inventory_is_the_exact_baseline_minus_current_tree() -> None:
    baseline = set(_baseline_fixture()["paths"])
    removed = set(_removed_fixture()["paths"])
    current = {
        path.relative_to(ROOT).as_posix()
        for path in (ROOT / "src" / "hwpx").rglob("*.py")
    }

    # 7.0 moved the conversion and guessing modules to python-hwpx-automation; the
    # ledger's ``removed`` rows with removedIn 7.0.0 name them. The 5.0 inventory stays
    # exactly what 5.0 removed.
    moved_in_7_0_globs = [
        entry["glob"] for entry in _ledger()["removed"] if entry["removedIn"] == "7.0.0"
    ]
    moved_in_7_0 = {
        path
        for path in baseline
        if any(fnmatch.fnmatchcase(path, glob) for glob in moved_in_7_0_globs)
    }
    assert moved_in_7_0
    assert removed == baseline - current - moved_in_7_0
    assert not removed & current
    assert not moved_in_7_0 & current


def test_real_tree_satisfies_ownership_ratchet() -> None:
    report = boundary.evaluate(ROOT, _ledger())
    assert report["ok"], report["violations"]
    assert boundary.FORBIDDEN_LAYER_IMPORTS == EXPECTED_FORBIDDEN_LAYER_IMPORTS
    assert boundary.FORBIDDEN_RUNTIME_IMPORTS == EXPECTED_FORBIDDEN_RUNTIME_IMPORTS
    assert (
        boundary.ALLOWED_THIRD_PARTY_IMPORTS
        == EXPECTED_ALLOWED_THIRD_PARTY_IMPORTS
    )

    # Every module is classified, rather than at least N are. The old floor was a
    # literal that had to be edited downward on every removal — a check whose
    # failure mode is "update the number" is not a check. Coverage is the property
    # worth holding: an unclassified module already becomes a violation above, and
    # this states the same invariant in a form that removal cannot erode.
    source_files = {
        str(path.relative_to(ROOT))
        for path in (ROOT / "src" / "hwpx").rglob("*.py")
        if "__pycache__" not in path.parts
    }
    assert report["classifiedFiles"] == len(source_files), (
        f"{len(source_files) - report['classifiedFiles']} module(s) went unclassified"
    )
    for disposition in boundary.NON_CORE_DISPOSITIONS:
        assert report["totals"][disposition] == {"files": 0, "loc": 0}
    reverse_imports = {
        str(path.relative_to(ROOT)): imported
        for path in (ROOT / "src" / "hwpx").rglob("*.py")
        if (imported := boundary._reverse_imports(path))
    }
    assert reverse_imports == {}

    absolute_roots: set[str] = set()
    for path in (ROOT / "src" / "hwpx").rglob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                absolute_roots.update(alias.name.partition(".")[0] for alias in node.names)
            elif (
                isinstance(node, ast.ImportFrom)
                and node.level == 0
                and node.module
            ):
                absolute_roots.add(node.module.partition(".")[0])
    third_party_roots = (
        absolute_roots - set(sys.stdlib_module_names) - {"hwpx"}
    )
    optional_roots = {
        root for roots in EXPECTED_OPTIONAL_THIRD_PARTY_IMPORTS.values() for root in roots
    }
    assert third_party_roots == set(EXPECTED_ALLOWED_THIRD_PARTY_IMPORTS) | optional_roots
    assert boundary.OPTIONAL_THIRD_PARTY_IMPORTS == EXPECTED_OPTIONAL_THIRD_PARTY_IMPORTS


def test_an_optional_import_is_one_file_inside_a_function_behind_its_extra(tmp_path: Path) -> None:
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    core = " ".join(project["project"]["dependencies"])
    for root, extra in EXPECTED_OPTIONAL_IMPORT_EXTRAS.items():
        assert root not in core  # never a core dependency
        assert any(
            requirement.startswith(root)
            for requirement in project["project"]["optional-dependencies"][extra]
        )

    # The listed file may import it only where it is used; any other file may not at all.
    listed = tmp_path / "src" / "hwpx" / "opc" / "_decrypt.py"
    listed.parent.mkdir(parents=True)
    listed.write_text("def f():\n    from cryptography.hazmat import x\n", encoding="utf-8")
    assert boundary._reverse_imports(listed) == []
    listed.write_text("import cryptography\n", encoding="utf-8")
    assert boundary._reverse_imports(listed) == ["cryptography"]
    other = listed.with_name("package.py")
    other.write_text("def f():\n    import cryptography\n", encoding="utf-8")
    assert boundary._reverse_imports(other) == ["cryptography"]


def test_runtime_import_allowlist_matches_declared_runtime_extras() -> None:
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    dependencies = list(project["project"]["dependencies"])
    optional = project["project"]["optional-dependencies"]
    dependencies.extend(optional["xlsx"])
    dependencies.extend(optional["preview"])
    dependencies.extend(optional["langchain"])
    dependencies.extend(optional["llamaindex"])
    # A distribution whose import root is not its own name with "-" turned into "_".
    import_roots = {"llama_index_core": "llama_index"}
    declared_roots = {
        re.split(r"[\[<>=!~;\s]", requirement, maxsplit=1)[0].replace("-", "_")
        for requirement in dependencies
    }
    declared_roots = {import_roots.get(root, root) for root in declared_roots}
    assert declared_roots == set(EXPECTED_ALLOWED_THIRD_PARTY_IMPORTS)


def test_real_tree_gate_runs_from_a_gitless_source_copy(tmp_path: Path) -> None:
    _copy_real_tree_for_cli(tmp_path)
    assert not (tmp_path / ".git").exists()

    result = subprocess.run(
        [
            sys.executable,
            str(tmp_path / "scripts" / SCRIPT.name),
            "--root",
            str(tmp_path),
        ],
        cwd=tmp_path,
        check=False,
        capture_output=True,
        text=True, encoding="utf-8",
    )

    assert result.returncode == 0, result.stderr or result.stdout
    report = json.loads(result.stdout)
    assert report["ok"]
    # 5.6: +6 — hwpx.plan 패키지 5 + hwpx.capabilities (ownership exceptions 등재).
    # 6.0: +18 — 062-engine-surface WP-A. model.py 1 + objects 1 + _document
    # 3(_legacy·_resolve·headings) + _document/ns 13(__init__·_base·11 네임스페이스).
    # 6.0: +5 — 062-engine-surface WP-C. objects/ 반환 규약 소유 모듈
    # 5종(checkbox·form_field·tracked·binary_item·results).
    # 6.1: +1 — settings.xml(ha:HWPApplicationSetting) read model, a brand new
    # module (oxml/settings.py) alongside header.py/simple_parts.py.
    # 6.2: +2 — highlight authoring (markpenBegin/markpenEnd). Owner module
    # (_document/highlight.py) + return-contract payload (objects/highlight.py).
    # 6.4: +3 — part-hierarchy read models (gap #15), same settings.py idiom:
    # oxml/version_part.py + oxml/master_page.py + oxml/history_part.py.
    # 6.6: +1 — document options/compatibility authoring (train 23), a brand
    # new module (oxml/header_compat.py) — the write counterpart to 6.1's
    # settings.py, living outside header_part.py because that owner file
    # sits at its 1600-line modularization cap.
    # 6.9: +1 — document insertion/merge (train 33), a brand new module
    # (tools/document_merge.py) — header-owned shared-resource id remapping
    # for copying another HWPX document's body into an open document.
    # 6.9: +1 — dutmal/compose authoring (train 34), a brand new module
    # (oxml/dutmal_compose.py) — paragraph.py's shape-authoring overflow
    # destination (objects.py) itself ran out of headroom, so this is a
    # second overflow module for the same 1600-line cap.
    # 6.11: +1 — add_section()'s renderable-layout carrier lookup (train
    # 44), a brand new module (oxml/section_layout.py) — extracted from
    # document_parts.py (2 lines of headroom left under the 1600-line cap)
    # while fixing the first-run assumption bug found in train 38/㊱.
    # 6.12: +1 — opf:metadata (content.hpf document properties) read model
    # (train 48), a brand new module (oxml/document_metadata.py) — same
    # schema-undeclared-part idiom as settings.py/version_part.py.
    # 6.12: +1 — drop cap (hp:rect dropcapstyle) shape authoring (train 48,
    # gap #2), a brand new module (oxml/drop_cap.py) — paragraph.py's
    # existing shape-authoring overflow destinations (objects.py,
    # dutmal_compose.py) have no headroom left, so this is a third overflow
    # module for the same 1600-line cap.
    # 6.13: +1 — ensure_numbering's full body (bullet/number/outline kinds,
    # train 48/㊻ gap #3-5: 개요 번호 모양·적용/해제·수준 증감), moved out
    # of header_part.py (oxml/numbering_kinds.py) — no headroom left once
    # the new "outline" kind pushed the owner file over 1600 lines.
    # 6.13: +1 — master page (바탕쪽) part creation + manifest registration
    # (train 48/㊻ gap #8: 바탕쪽 쓰기), a brand new module
    # (oxml/master_page_authoring.py) — opens the write side the read-only
    # HwpxOxmlMasterPage explicitly deferred (cycle 6.4 train 15).
    # 6.13: +1 — date field + proofreading mark field authoring (train 48,
    # GUI probe 1/3 gold), a brand new module (oxml/field_marks.py) —
    # paragraph.py hit exactly 1600 lines with just the two delegators.
    # 6.14: +1 — footnote/endnote authoring moved out of paragraph.py
    # verbatim (train 48/debt3), a brand new module
    # (oxml/note_authoring.py) — restores real headroom (1452/1600)
    # instead of the 5 lines left after train 48/㊽b's PATH delegator.
    # 전부 module-ownership.json 에 개별 rationale 과 함께 등재돼 있다.
    # +1: format-level plain-text edit helpers extracted from paragraph.py.
    # +1: hyperlink field target form (oxml/hyperlink_form.py) -- Hancom's
    # Command/Path parameters, written and read in one place.
    # +21: the HWP 5.0 (.hwp) reader, writer and their HWPX conversion (src/hwpx/hwp5/).
    # +1: table width/height distribution (oxml/table_sizes.py), moved out of the
    # table.py owner file.
    # +1: the equation box and baseline measure (equation/measure.py).
    # +1: grid clean-up after a cell merge (oxml/table_merge.py), moved out of the
    # table.py owner file.
    # +1: floating-shape reference frames (oxml/shape_position.py) -- objects.py's
    # overflow module under the 1600-line cap.
    # +1: font table and border-fill reads plus replace_font (oxml/header_fonts.py),
    # outside header_part.py because that owner file sits at its 1600-line cap.
    # +1: import-time guidance for the module names removed in 5.0
    # (_moved_modules.py); it restores none of them.
    # +1: a paragraph shape's heading (oxml/paragraph_heading.py), written and read in
    # one place, outside header_part.py because that owner file sits at its 1600-line cap.
    # +1: the experimental page estimate (layout/pages.py), re-exported from hwpx.experimental.
    # +1: curves and connectors (oxml/curves.py) -- objects.py's overflow module under the
    # 1600-line cap.
    # +1: FormFit's glyph width table (form_fit/_glyph_table.py), read from the font files.
    # +1: row and column insertion and deletion and cell splits on the table object model
    # (oxml/table_structure.py), outside table.py because that owner file sits at its 1600-line cap.
    # +1: the experimental line layout cache writer (layout/line_cache.py).
    # +1: QName-aware trailing-table-text byte spans; caller owns selection policy.
    # +1: Markdown subset import (tools/markdown_import.py); genre presets stay in automation.
    # +1: id-addressed text blocks, budgeted outline and batch text changes
    # (_document/text_blocks.py), the owner behind doc.text.blocks/outline/apply_changes.
    # +1: the lower half of the page estimate (layout/_page_measure.py), out of layout/pages.py so that no
    # shipped file passes 256 KiB (tests/test_distribution_file_sizes.py).
    # +1: format rule check (tools/format_rules.py); an organisation's rule set stays with the caller.
    # +2: framework adapters (integrations/__init__.py, integrations/langchain.py); the LangChain
    # loader is a thin layer over hwpx.ingest and imports langchain_core only there.
    # +1: the LlamaIndex reader (integrations/llama_index.py), the same layer for llama_index.
    # +1: choices typed as check marks (tools/form_choices.py).
    # +1: how a table and its cells look and flow (oxml/table_format.py), outside table.py because
    # that owner file sits near its code-line review line.
    # +1: run and paragraph formats, run splitting and range formatting (oxml/formatting.py).
    # 7.0: -17 — the conversion and guessing modules moved to python-hwpx-automation:
    # ingest/ (3), integrations/ (3), tools/markdown_import.py, tools/markdown_export.py,
    # tools/form_choices.py, tools/mail_merge.py, tools/layout_preview.py,
    # tools/document_viewer.py, tools/format_rules.py, tools/table_cleanup.py,
    # tools/report_utils.py, equation/render.py, equation/mathml.py.
    # +1 after the cut: oxml/table_format.py (tables lane).
    # +1: the guide table for the 6.x names 7.0 renamed or removed (_removed_names.py).
    # +1: where a thing stands in its paragraph's text, the offset reads (oxml/text_offsets.py, asks10a).
    # +1: text put in, ranges taken out, moved and copied (oxml/text_ranges.py, asks10b).
    # +1: where Hangul opens a document, settings.xml's caret (oxml/caret.py, asks10h).
    # +1: a table's rows moved and copied (oxml/table_rows.py, asks10d).
    # +1: a save's ZIP records, so untouched parts keep their compressed bytes (opc/zip_records.py).
    # +1: line caches that outlived their paragraph's content, moved out of section.py (oxml/_line_caches.py).
    # +1: what the page estimate's trace says (layout/_placement.py), out of layout/pages.py so that no shipped
    # file passes four fifths of 256 KiB (tests/test_distribution_file_sizes.py).
    # +2: what the file says that Hancom reads differently from the engine, checked at a save
    # (oxml/definition_order.py, _document/save_checks.py, 087).
    # +2: the PyInstaller hook, so app bundles carry the package data (_pyinstaller/__init__.py,
    # _pyinstaller/hook-hwpx.py, #889).
    # +1: the one layer the byte-preserving editors read and edit XML text through (_xml_text.py, 088 S3).
    # +1: the one table of what each *IDRef names (oxml/id_references.py, 088 S4).
    # +1: the one checkpoint a refused change puts back (_checkpoint.py, #926).
    # +1: the guard every public call that writes goes through (_write_guard.py).
    # +1: the unified check over the existing checks, graded by what Hancom does (tools/check.py).
    # +1: reading a password-protected package (opc/_decrypt.py).
    # +1: reference mapping shared by object and byte edits (oxml/_reference_text.py).
    # +1: paragraph breaks shared by paragraph and cell edits (oxml/_paragraph_breaks.py).
    # +1: the one-line notice that PyPI has a newer release (_update_check.py).
    # +1: `python -m hwpx help` (__main__.py, #1095).
    assert report["classifiedFiles"] == 201


def test_gitless_cli_reproduces_literal_dynamic_import_failure_without_mutating_source(
    tmp_path: Path,
) -> None:
    original_path = ROOT / "src" / "hwpx" / "document.py"
    original_bytes = original_path.read_bytes()
    _copy_real_tree_for_cli(tmp_path)
    mutated_path = tmp_path / "src" / "hwpx" / "document.py"
    mutated_path.write_text(
        mutated_path.read_text(encoding="utf-8")
        + "\nfrom importlib.util import find_spec as locate_runtime\n"
        + 'locate_runtime("Quartz")\n',
        encoding="utf-8",
    )

    result = subprocess.run(
        [
            sys.executable,
            str(tmp_path / "scripts" / SCRIPT.name),
            "--root",
            str(tmp_path),
        ],
        cwd=tmp_path,
        check=False,
        capture_output=True,
        text=True, encoding="utf-8",
    )

    assert result.returncode == 1, result.stderr or result.stdout
    report = json.loads(result.stdout)
    assert not report["ok"]
    assert any(
        "importlib loader capability is forbidden" in violation
        for violation in report["violations"]
    )
    assert mutated_path.read_bytes() != original_bytes
    assert original_path.read_bytes() == original_bytes


def test_reduced_baseline_fixture_fails_if_fixture_and_ledger_metadata_are_forged(
    tmp_path: Path,
) -> None:
    ledger = copy.deepcopy(_ledger())
    fixture = copy.deepcopy(_baseline_fixture())
    fixture["paths"].pop()
    forged_count = len(fixture["paths"])
    forged_digest = boundary._canonical_path_digest(fixture["paths"])
    fixture["canonicalization"]["pathCount"] = forged_count
    fixture["canonicalization"]["pathListSha256"] = forged_digest
    ledger["baseline"]["sourceFileCount"] = forged_count
    ledger["baseline"]["sourcePathListSha256"] = forged_digest

    fixture_path = tmp_path / boundary.BASELINE_PATH_FIXTURE
    fixture_path.parent.mkdir(parents=True)
    fixture_path.write_text(
        json.dumps(fixture, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="must remain"):
        boundary._baseline_files(tmp_path, ledger["baseline"])


def test_reduced_removed_fixture_fails_if_fixture_and_ledger_metadata_are_forged(
    tmp_path: Path,
) -> None:
    ledger = copy.deepcopy(_ledger())
    fixture = copy.deepcopy(_removed_fixture())
    fixture["paths"].pop()
    forged_count = len(fixture["paths"])
    forged_digest = boundary._canonical_path_digest(fixture["paths"])
    fixture["canonicalization"]["pathCount"] = forged_count
    fixture["canonicalization"]["pathListSha256"] = forged_digest
    inventory = ledger["removedPathInventory"]
    inventory["pathCount"] = forged_count
    inventory["pathListSha256"] = forged_digest

    fixture_path = tmp_path / boundary.REMOVED_PATH_FIXTURE
    fixture_path.parent.mkdir(parents=True)
    fixture_path.write_text(
        json.dumps(fixture, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="must remain"):
        boundary._removed_files(tmp_path, inventory)


@pytest.mark.parametrize("removed_path", _removed_fixture()["paths"])
def test_every_removed_module_path_fails_on_empty_resurrection(
    tmp_path: Path,
    removed_path: str,
) -> None:
    path = tmp_path / removed_path
    path.parent.mkdir(parents=True)
    path.write_text("VALUE = 1\n", encoding="utf-8")

    report = boundary.evaluate(
        tmp_path,
        _ledger(),
        baseline_files=set(_baseline_fixture()["paths"]),
        removed_files=set(_removed_fixture()["paths"]),
    )

    assert not report["ok"]
    assert f"removed core module resurrected: {removed_path}" in report["violations"]


def test_removed_module_fails_even_as_a_new_core_implementation(tmp_path: Path) -> None:
    removed_path = "src/hwpx/form_fit/seal.py"
    path = tmp_path / removed_path
    path.parent.mkdir(parents=True)
    path.write_text(
        "def seal_document(document):\n"
        '    """A fresh implementation must still live in automation."""\n'
        "    return document\n",
        encoding="utf-8",
    )

    report = boundary.evaluate(
        tmp_path,
        _ledger(),
        baseline_files=set(_baseline_fixture()["paths"]),
        removed_files=set(_removed_fixture()["paths"]),
    )

    assert f"removed core module resurrected: {removed_path}" in report["violations"]


def test_gitless_cli_rejects_a_removed_module_resurrection(tmp_path: Path) -> None:
    _copy_real_tree_for_cli(tmp_path)
    removed_path = "src/hwpx/form_fit/seal.py"
    path = tmp_path / removed_path
    path.write_text("VALUE = 1\n", encoding="utf-8")

    result = subprocess.run(
        [
            sys.executable,
            str(tmp_path / "scripts" / SCRIPT.name),
            "--root",
            str(tmp_path),
        ],
        cwd=tmp_path,
        check=False,
        capture_output=True,
        text=True, encoding="utf-8",
    )

    assert result.returncode == 1, result.stderr or result.stdout
    assert (
        f"removed core module resurrected: {removed_path}"
        in json.loads(result.stdout)["violations"]
    )


def test_new_application_module_fails_closed(tmp_path) -> None:
    source = tmp_path / "src" / "hwpx" / "agent"
    source.mkdir(parents=True)
    (source / "new_workflow.py").write_text("VALUE = 1\n", encoding="utf-8")

    report = boundary.evaluate(
        tmp_path,
        _ledger(),
        baseline_files=set(),
        removed_files=set(),
    )

    assert not report["ok"]
    assert any("new module lacks explicit ownership" in item for item in report["violations"])


@pytest.mark.parametrize("module_name", EXPECTED_FORBIDDEN_LAYER_IMPORTS)
def test_core_reverse_layer_dependency_fails_closed(
    tmp_path: Path,
    module_name: str,
) -> None:
    source = tmp_path / "src" / "hwpx"
    source.mkdir(parents=True)
    path = source / "document.py"
    path.write_text(f"import {module_name}.sentinel\n", encoding="utf-8")

    report = boundary.evaluate(
        tmp_path,
        _ledger(),
        baseline_files={"src/hwpx/document.py"},
        removed_files=set(),
    )

    assert not report["ok"]
    assert any(
        f"core reverse dependency: src/hwpx/document.py imports {module_name}.sentinel"
        in item
        for item in report["violations"]
    )


@pytest.mark.parametrize("module_name", ("fitz", "win32com.client"))
def test_core_forbidden_runtime_dependency_fails_closed(
    tmp_path: Path,
    module_name: str,
) -> None:
    source = tmp_path / "src" / "hwpx"
    source.mkdir(parents=True)
    path = source / "document.py"
    path.write_text(f"import {module_name}\n", encoding="utf-8")

    report = boundary.evaluate(
        tmp_path,
        _ledger(),
        baseline_files={"src/hwpx/document.py"},
        removed_files=set(),
    )

    assert not report["ok"]
    assert any(
        f"core reverse dependency: src/hwpx/document.py imports {module_name}" in item
        for item in report["violations"]
    )


@pytest.mark.parametrize(
    ("source_text", "expected_fragment"),
    (
        (
            'import importlib\nimportlib.import_module("mcp")\n',
            "importlib base capability",
        ),
        (
            'import importlib as loader\nloader.import_module("mcp")\n',
            "importlib base capability",
        ),
        (
            "from importlib import import_module as load_module\n"
            'load_module("mcp")\n',
            "only exact 'from importlib import resources'",
        ),
        (
            'import importlib.util\nimportlib.util.find_spec("mcp")\n',
            "importlib loader capability",
        ),
        (
            "from importlib.util import find_spec as locate\nlocate('mcp')\n",
            "importlib loader capability",
        ),
        (
            "from importlib.machinery import SourceFileLoader\n",
            "importlib loader capability",
        ),
        (
            "from importlib.metadata import import_module\n"
            "import_module('mcp')\n",
            "only PackageNotFoundError/version",
        ),
        (
            "import importlib.metadata as md\nmd.import_module('mcp')\n",
            "importlib loader capability",
        ),
        (
            "from importlib import metadata as md\nmd.import_module('mcp')\n",
            "only exact 'from importlib import resources'",
        ),
        (
            "import importlib.metadata\n"
            "importlib.metadata.import_module('mcp')\n",
            "importlib loader capability",
        ),
        (
            "import importlib.metadata as md\n"
            "vars(md)['import_module']('mcp')\n",
            "importlib loader capability",
        ),
        (
            "from importlib import resources\nresources.import_module('mcp')\n",
            "importlib.resources loader/reflection",
        ),
        ('__import__("mcp")\n', "dynamic execution capability"),
        (
            "from builtins import __import__ as load_builtin\nload_builtin('mcp')\n",
            "dynamic execution builtin import",
        ),
        (
            "import builtins as runtime\nruntime.__import__('mcp')\n",
            "dynamic execution builtin capability",
        ),
        (
            "import builtins\ngetattr(builtins, '__import__')('mcp')\n",
            "dynamic execution builtin capability",
        ),
        (
            "getattr(__builtins__, '__import__')('mcp')\n",
            "dynamic execution capability",
        ),
        ("eval(\"__import__('mcp')\")\n", "dynamic execution capability"),
        ("exec(\"import mcp\")\n", "dynamic execution capability"),
        ("import subprocess\n", "execution runtime import"),
        ("from ctypes import CDLL\n", "execution runtime import"),
        ("import os\nos.system('true')\n", "os.system/os.popen"),
        ("import os as platform\nplatform.popen('true')\n", "os.system/os.popen"),
        ("from os import system\nsystem('true')\n", "os.system/os.popen"),
        (
            "import os\ngetattr(os, 'system')('true')\n",
            "reflective os capability",
        ),
        (
            "import os\nos.__dict__['system']('true')\n",
            "reflective os capability",
        ),
        (
            "import os as operating\n"
            "operating.__dict__['popen']('true')\n",
            "reflective os capability",
        ),
        (
            "import os\nvars(os)['system']('true')\n",
            "reflective os capability",
        ),
        (
            "import os\nos.__getattribute__('popen')('true')\n",
            "reflective os capability",
        ),
        (
            "import os\noperating = os\noperating.system('true')\n",
            "os.system/os.popen",
        ),
    ),
)
def test_loader_and_execution_capabilities_fail_closed(
    tmp_path: Path,
    source_text: str,
    expected_fragment: str,
) -> None:
    path = tmp_path / "src" / "hwpx" / "document.py"
    path.parent.mkdir(parents=True)
    path.write_text(source_text, encoding="utf-8")

    failures = boundary._reverse_imports(path)

    assert any(expected_fragment in failure for failure in failures), failures


@pytest.mark.parametrize(
    "module_name",
    (
        *EXPECTED_FORBIDDEN_LAYER_IMPORTS,
        *EXPECTED_FORBIDDEN_RUNTIME_IMPORTS,
        "requests",
    ),
)
def test_unknown_absolute_import_roots_fail_closed(
    tmp_path: Path,
    module_name: str,
) -> None:
    path = tmp_path / "src" / "hwpx" / "document.py"
    path.parent.mkdir(parents=True)
    path.write_text(f"import {module_name}.sentinel\n", encoding="utf-8")

    assert module_name + ".sentinel" in boundary._reverse_imports(path)


def test_closed_gate_allows_only_declared_imports_and_local_loader_methods(
    tmp_path: Path,
) -> None:
    path = tmp_path / "src" / "hwpx" / "document.py"
    path.parent.mkdir(parents=True)
    path.write_text(
        '''"""Strings may mention importlib.import_module("mcp") and eval()."""
import json
from importlib import resources
from importlib.metadata import version
from lxml import etree
from . import package
import hwpx.package

class LocalLoader:
    def import_module(self, name):
        return name

    def __import__(self, name):
        return name

    def system(self, command):
        return command

local_loader = LocalLoader()
local_loader.import_module("mcp")
local_loader.__import__("mcp")
local_loader.system("true")
local_loader.__dict__["system"]
module_name = "hwpx_automation"
example = 'importlib.util.find_spec("hwpx_automation")'
''',
        encoding="utf-8",
    )

    assert boundary._reverse_imports(path) == []


def test_real_lazy_loader_is_exactly_pinned_and_internally_guarded() -> None:
    path = ROOT / boundary.LAZY_IMPORT_FILE
    tree = ast.parse(path.read_text(encoding="utf-8"))
    calls = boundary._lazy_import_calls(tree)

    assert boundary._lazy_call_fingerprint(calls) == (
        boundary.LAZY_IMPORT_CALL_SITES,
        boundary.LAZY_IMPORT_CALL_SHA256,
    )
    assert (
        boundary._function_fingerprint(tree, "__getattr__")
        == boundary.LAZY_GETATTR_SHA256
    )
    assert boundary._reverse_imports(path) == []


def test_ast_fingerprint_normalizes_only_empty_parser_version_fields() -> None:
    path = ROOT / boundary.LAZY_IMPORT_FILE
    tree = ast.parse(path.read_text(encoding="utf-8"))
    function = next(
        node
        for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name == "__getattr__"
    )
    baseline = boundary._stable_ast_dump(function)

    simulated_new_parser = copy.deepcopy(function)
    if "type_params" not in simulated_new_parser._fields:
        simulated_new_parser._fields = (
            *simulated_new_parser._fields,
            "type_params",
        )
    simulated_new_parser.type_params = []
    assert boundary._stable_ast_dump(simulated_new_parser) == baseline

    simulated_new_parser.type_params = [
        ast.Name(id="UnsafeGenericParameter", ctx=ast.Load())
    ]
    assert boundary._stable_ast_dump(simulated_new_parser) != baseline


@pytest.mark.parametrize(
    ("old", "new"),
    (
        (
            "import importlib\n",
            "import importlib as loader\n",
        ),
        (
            "return getattr(importlib.import_module(module_name), name)",
            "return getattr(importlib.import_module('hwpx.package'), name)",
        ),
        (
            '"EstimatedLine": "hwpx.layout.pages",\n',
            '"EstimatedLine": "os",\n',
        ),
        (
            '"EstimatedLine": "hwpx.layout.pages",\n',
            "",
        ),
        (
            "        raise MovedToExperimental(_experimental_message(name))",
            "\n        raise MovedToExperimental(_experimental_message(name))",
        ),
        (
            '        if module_name != "hwpx" and not module_name.startswith("hwpx."):\n'
            "            raise AttributeError(\n"
            '                "hwpx lazy-export targets must remain inside the '
            "'hwpx' package\"\n"
            "            )\n",
            "\n\n\n\n",
        ),
    ),
)
def test_any_pinned_lazy_loader_drift_fails_closed(
    tmp_path: Path,
    old: str,
    new: str,
) -> None:
    source = (ROOT / boundary.LAZY_IMPORT_FILE).read_text(encoding="utf-8")
    assert old in source
    path = tmp_path / boundary.LAZY_IMPORT_FILE
    path.parent.mkdir(parents=True)
    path.write_text(source.replace(old, new, 1), encoding="utf-8")

    assert boundary._reverse_imports(path)


def test_extra_lazy_loader_call_fails_closed(tmp_path: Path) -> None:
    source = (ROOT / boundary.LAZY_IMPORT_FILE).read_text(encoding="utf-8")
    path = tmp_path / boundary.LAZY_IMPORT_FILE
    path.parent.mkdir(parents=True)
    path.write_text(
        source + "\n_EXTRA = importlib.import_module('hwpx.package')\n",
        encoding="utf-8",
    )

    assert boundary._reverse_imports(path)


@pytest.mark.parametrize(
    "leak",
    (
        "_LEAK = vars(importlib)['import_module']\n",
        "_LEAK = [importlib]\n",
        "def _leak_importlib():\n    return importlib\n",
        "_LEAK = importlib.__dict__['import_module']\n",
        "_LEAK = importlib.__getattribute__('import_module')\n",
    ),
)
def test_pinned_lazy_importlib_object_cannot_escape(
    tmp_path: Path,
    leak: str,
) -> None:
    source = (ROOT / boundary.LAZY_IMPORT_FILE).read_text(encoding="utf-8")
    path = tmp_path / boundary.LAZY_IMPORT_FILE
    path.parent.mkdir(parents=True)
    path.write_text(source + "\n" + leak, encoding="utf-8")

    failures = boundary._reverse_imports(path)
    assert any("importlib" in failure for failure in failures), failures


@pytest.mark.parametrize(
    ("map_name", "probe_name"),
    (
        ("_EXPERIMENTAL_EXPORTS", "_unsafe_experimental_probe"),
        ("_DEPRECATED_EXPORTS", "_unsafe_deprecated_probe"),
    ),
)
def test_mutated_lazy_map_cannot_import_outside_hwpx_at_runtime(
    monkeypatch: pytest.MonkeyPatch,
    map_name: str,
    probe_name: str,
) -> None:
    import hwpx

    export_map = getattr(hwpx, map_name)
    monkeypatch.setitem(export_map, probe_name, "os")
    attempted: list[str] = []

    def record_import(module_name: str) -> object:
        attempted.append(module_name)
        raise AssertionError("external import must not be attempted")

    monkeypatch.setattr(hwpx.importlib, "import_module", record_import)

    with pytest.raises(AttributeError, match="targets must remain inside"):
        getattr(hwpx, probe_name)
    assert attempted == []


@pytest.mark.parametrize("disposition", boundary.NON_CORE_DISPOSITIONS)
def test_any_non_core_disposition_fails_even_with_self_consistent_ownership(
    tmp_path,
    disposition: str,
) -> None:
    relative = f"src/hwpx/synthetic_{disposition.replace('-', '_')}.py"
    source = tmp_path / Path(relative).parent
    source.mkdir(parents=True)
    path = tmp_path / relative
    path.write_text("VALUE = 1\n", encoding="utf-8")
    ledger = copy.deepcopy(_ledger())
    ledger["exceptions"].insert(
        0,
        {
            "path": relative,
            "disposition": disposition,
            "approvedBy": "mutation-test",
            "rationale": "prove every non-core disposition fails closed",
        },
    )

    report = boundary.evaluate(
        tmp_path,
        ledger,
        baseline_files={relative},
        removed_files=set(),
    )

    assert not report["ok"]
    assert report["totals"][disposition]["files"] == 1
    assert any("must be exactly zero" in item for item in report["violations"])


def test_unpublished_house_style_surface_is_absent_from_core() -> None:
    import hwpx

    assert importlib.util.find_spec("hwpx.house_style") is None
    assert "build_section_chip" not in hwpx.__all__
    assert not hasattr(hwpx, "build_section_chip")
