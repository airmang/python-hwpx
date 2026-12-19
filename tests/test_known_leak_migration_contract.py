# SPDX-License-Identifier: Apache-2.0
"""The known-leak migration contract covers exactly the allowlisted leaks.

docs/architecture/known-leak-migration.json says, for each group of genre or
policy logic still in core, who owns it after the move, what core keeps and
what replaces it. These checks keep it in step with the layer leak allowlist:
every known leak belongs to exactly one group, every group names only real
leaks, and the owner's compatibility decision (option A) is recorded as a
schedule relative to the next majors, with no version number or date.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONTRACT = json.loads(
    (ROOT / "docs" / "architecture" / "known-leak-migration.json").read_text(encoding="utf-8")
)
CONTRACT_DOC = (ROOT / "docs" / "architecture" / "known-leak-migration.md").read_text(encoding="utf-8")
ALLOWLIST = json.loads((ROOT / "tests" / "data" / "layer_leak_allowlist.json").read_text(encoding="utf-8"))

_REQUIRED = {
    "id",
    "title",
    "allowlist",
    "undetected",
    "canonicalOwner",
    "coreKeeps",
    "publicReplacement",
    "coreSurfaceAffected",
    "automationConsumers",
}


def _names(groups: list[dict], key: str) -> list[tuple[str, str]]:
    return [(item["file"], item["qualname"]) for group in groups for item in group[key]]


def test_every_known_leak_belongs_to_exactly_one_group() -> None:
    groups = CONTRACT["groups"]
    known = sorted(
        (entry["file"], entry["qualname"])
        for entry in ALLOWLIST["entries"]
        if entry["classification"] == "known-leak"
    )
    undetected = sorted((entry["file"], entry["qualname"]) for entry in ALLOWLIST["undetected"])

    assert sorted(_names(groups, "allowlist")) == known
    assert sorted(_names(groups, "undetected")) == undetected
    # Eight names in four groups; two groups (six names) moved with the conversion move.
    assert len(known) + len(undetected) == 2


def test_format_vocabulary_is_not_scheduled_to_move() -> None:
    vocabulary = {
        (entry["file"], entry["qualname"])
        for entry in ALLOWLIST["entries"]
        if entry["classification"] == "format-vocabulary"
    }
    # _SAFE_FILENAME_RE (mail merge) and _OWN_NUMBER (Markdown import) left with their modules.
    # 7.0 native: Hancom's TOC entry style names (차례 N / TOC N), read and written by toc rebuild.
    # keep_together: the Korean number words (만, 천, 억, 조) between a figure and its unit.
    assert vocabulary == {
        ("layout/keep_together.py", "_NUMBER_BEFORE"),
        ("oxml/paragraph_heading.py", "_OUTLINE_STYLE_NAME"),
        ("tools/toc_author.py", "_TOC_ENTRY_STYLE"),
    }
    assert not vocabulary & set(_names(CONTRACT["groups"], "allowlist"))


def test_the_moved_groups_name_their_owner_and_left_no_core_name() -> None:
    assert [group["id"] for group in CONTRACT["moved"]] == [
        "official-reference-policy",
        "report-heading-guess",
    ]
    allowlisted = {entry["file"] for entry in ALLOWLIST["entries"]} | {
        entry["file"] for entry in ALLOWLIST["undetected"]
    }
    assert "tools/markdown_export.py" not in allowlisted
    for group in CONTRACT["moved"]:
        assert group["canonicalOwner"].startswith("hwpx_automation."), group["id"]
        assert group["removedCoreSurface"] and group["replacement"], group["id"]
        assert f"### {group['id']}" in CONTRACT_DOC, group["id"]
    source = (ROOT / "src" / "hwpx" / "tools" / "doc_diff.py").read_text(encoding="utf-8")
    assert "_ATTACHMENT_LINE_RE" not in source and "def inspect_reference_consistency" not in source


def test_each_group_names_an_automation_owner_core_primitive_and_replacement() -> None:
    ids = [group["id"] for group in CONTRACT["groups"]]
    assert ids == [
        "document-plan-input",
        "evalplan-caption-cleanup",
    ]
    for group in CONTRACT["groups"]:
        assert _REQUIRED <= set(group), group["id"]
        assert group["canonicalOwner"].startswith("hwpx_automation."), group["id"]
        for key in ("coreKeeps", "publicReplacement", "coreSurfaceAffected", "automationConsumers"):
            assert group[key] and all(str(item).strip() for item in group[key]), (group["id"], key)
        assert f"### {group['id']}" in CONTRACT_DOC, group["id"]


def test_the_owner_decision_is_recorded_as_a_relative_schedule() -> None:
    compatibility = CONTRACT["compatibility"]
    assert compatibility["decision"] == "A"
    assert compatibility["decidedBy"] == "owner"
    assert [option["id"] for option in compatibility["options"]] == ["A", "B", "C"]
    assert list(compatibility["schedule"]) == ["6.x", "nextMajor", "majorAfterNext"]
    assert all(str(step).strip() for step in compatibility["schedule"].values())
    assert "| next major |" in CONTRACT_DOC and "| the major after it |" in CONTRACT_DOC
    text = json.dumps(CONTRACT, ensure_ascii=False)
    # Releases stay relative: 6.x / "next major" wording only, no release
    # number or date.
    assert not re.search(r"\b\d+\.\d+(\.\d+)?\b", text.replace("6.x", ""))
    assert not re.search(r"\b20\d\d-\d\d-\d\d\b", text)
