# SPDX-License-Identifier: Apache-2.0
"""Run a fast PR check in addition to the existing full test matrix."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
REQUIRED = ("edit_ci", "edit_mutations", "fuzz_edits", "public_documents")
SUITES = {
    "tables": ("table_edit_invariants", "table_page_overflow", "table_structure_edits"),
    "references": (
        "reference_edit_invariants",
        "structure_references",
        "reference_lifecycle",
        "native_cross_references",
    ),
    "transfer": ("cross_document_invariants", "document_merge", "merge_references"),
    "save": (
        "document_save_api",
        "zip_records",
        "tools_check",
        "package_validator_hancom_verdicts",
    ),
}
# Only narrow the scope for known paths. Shared code and new modules get all four groups.
RULES = (
    ("src/hwpx/oxml/table", ("tables", "references")),
    ("src/hwpx/table_patch", ("tables", "references", "save")),
    ("src/hwpx/layout/", ("tables", "save")),
    ("src/hwpx/oxml/memo", ("references", "tables", "transfer")),
    ("src/hwpx/oxml/hyperlink", ("references", "transfer", "save")),
    ("src/hwpx/objects/form_field", ("references", "transfer", "save")),
    ("src/hwpx/tools/document_merge", ("transfer", "references", "tables")),
    ("src/hwpx/opc/", ("save", "transfer")),
    ("src/hwpx/tools/package_validator", ("save", "transfer")),
)


def changed_paths(base):
    if not base:
        return []
    diff = subprocess.run(
        [
            "git",
            "diff",
            "--name-only",
            "--no-renames",
            "-z",
            "--end-of-options",
            base,
            "HEAD",
            "--",
        ],
        cwd=ROOT,
        capture_output=True,
        check=False,
    )
    if diff.returncode:
        print("Could not resolve base. Running all edit groups.", file=sys.stderr)
        return []
    return [os.fsdecode(p) for p in diff.stdout.split(b"\0") if p]


def select(paths):
    groups = set()
    test_groups = {
        f"tests/test_{name}.py": group
        for group, names in SUITES.items()
        for name in names
    }
    for path in paths:
        if path.startswith("docs/") or ("/" not in path and path.endswith(".md")):
            continue
        if path in test_groups:
            groups.add(test_groups[path])
            continue
        for prefix, related in RULES:
            if path.startswith(prefix):
                groups.update(related)
                break
        else:
            groups.update(SUITES)
    if not paths:
        groups.update(SUITES)
    names = list(REQUIRED)
    for group in sorted(groups):
        names.extend(SUITES[group])
    return {
        "groups": sorted(groups),
        "tests": [f"tests/test_{name}.py" for name in names],
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", help="PR base commit. Omit to run all groups.")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    paths = changed_paths(args.base)
    plan = select(paths)
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    (out / "selection.json").write_text(
        json.dumps({"base": args.base, "paths": paths, **plan}, indent=2) + "\n",
        encoding="utf-8",
    )
    print("Required tests plus groups:", plan["groups"], flush=True)
    return subprocess.run(
        [
            sys.executable,
            "-m",
            "pytest",
            "-q",
            "--tb=short",
            f"--junitxml={out / 'tests.xml'}",
            *plan["tests"],
        ],
        cwd=ROOT,
        env={**os.environ, "HWPX_EDIT_EVIDENCE": str(out / "histories")},
        check=False,
    ).returncode


if __name__ == "__main__":
    sys.exit(main())
