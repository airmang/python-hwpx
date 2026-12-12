# SPDX-License-Identifier: Apache-2.0
"""Guard the fast PR check and the independent weekly jobs."""

from __future__ import annotations

import subprocess

import yaml
from fuzz import ci


def test_scope_only_grows_across_changed_paths():
    tables = ci.select(["src/hwpx/oxml/table.py"])
    assert tables["groups"] == ["references", "tables"]
    combined = ci.select(["src/hwpx/oxml/table.py", "src/hwpx/opc/package.py"])
    assert set(combined["groups"]) == set(ci.SUITES)
    assert ci.select(["tests/test_table_edit_invariants.py"])["groups"] == ["tables"]
    docs = ci.select(["docs/index.md", "README.md"])
    assert docs["groups"] == []
    assert (
        {
            f"tests/test_{name}.py"
            for name in ("edit_mutations", "edit_ci", "fuzz_edits", "public_documents")
        }
        <= set(docs["tests"])
        <= set(tables["tests"])
        <= set(combined["tests"])
    )
    assert all((ci.ROOT / path).is_file() for path in combined["tests"])


def test_unknown_or_missing_diff_never_skips_a_group(monkeypatch):
    for paths in ([], ["src/hwpx/new.py"], ["docs/index.md", "pyproject.toml"]):
        assert set(ci.select(paths)["groups"]) == set(ci.SUITES)

    def missing(cmd, **kwargs):
        assert "--no-renames" in cmd and "-z" in cmd
        return subprocess.CompletedProcess(cmd, 128)

    monkeypatch.setattr(ci.subprocess, "run", missing)
    assert ci.changed_paths("absent") == []


def test_ci_always_retains_evidence_without_uploading_documents():
    workflow = yaml.load(
        (ci.ROOT / ".github/workflows/edit-regressions.yml").read_text(
            encoding="utf-8"
        ),
        Loader=yaml.BaseLoader,
    )
    assert {"pull_request", "merge_group", "schedule", "workflow_dispatch"} <= workflow[
        "on"
    ].keys()
    assert workflow["permissions"] == {"contents": "read"}
    weekly = workflow["jobs"]["weekly"]
    assert weekly["strategy"]["fail-fast"] == "false"
    assert set(weekly["strategy"]["matrix"]["suite"]) == {
        "histories",
        "mutations",
        "public-documents",
    }
    for job in workflow["jobs"].values():
        (upload,) = [
            s
            for s in job["steps"]
            if s.get("uses", "").startswith("actions/upload-artifact@")
        ]
        assert upload["if"] == "always()"
        assert all(
            path.endswith((".json", ".log", ".xml"))
            for path in upload["with"]["path"].splitlines()
        )
