# SPDX-License-Identifier: Apache-2.0
"""Exercise the real-document edit model without the optional automation builder."""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import pytest
from fuzz import edits
from fuzz.edit_model import MAX_STEPS, Inputs, Step, generate
from fuzz.minimize import shortest_subsequence

CASES = Path(__file__).parent / "fixtures" / "edit_histories"


@pytest.fixture(scope="module")
def inputs():
    return Inputs()


@pytest.mark.parametrize("seed", [0, 1, 2, 3, 4, 57, 58])
def test_generated_sequences_are_deterministic_and_replay_cleanly(
    inputs, seed, tmp_path
):
    steps = generate(seed)
    assert steps == generate(seed) and len(steps) <= MAX_STEPS
    assert {"copy", "move", "delete", "save", "reopen"} <= {s.op for s in steps}
    record = edits.run_case(inputs, edits.scenario(inputs, seed, steps), tmp_path)
    if record["status"] != "pass":
        directory = tmp_path / f"seed-{seed}"
        path = directory / "minimal.json"
        if not path.exists():
            path = directory / "original.json"
        pytest.fail(f"{record}\nReplay {path}:\n{path.read_text(encoding='utf-8')}")
    repeated = edits.replay(inputs, seed, steps)
    assert (
        repeated.status == "pass" and repeated.summary()["sha256"] == record["sha256"]
    )


@pytest.mark.parametrize("name", ["renamed-bookmark", "partial-form", "shared-picture"])
def test_regressions_extracted_from_old_engines(inputs, name):
    seed, steps = edits.load_plan(inputs, CASES / f"{name}.json")
    result = edits.replay(inputs, seed, steps)
    assert result.status == "pass", result.summary()


def test_shortest_witness_even_when_no_single_deletion_preserves_the_failure():
    steps = ("a", "b", "c", "d")
    assert shortest_subsequence(steps, lambda s: s in (steps, ("b", "d"))) == ("b", "d")
    assert shortest_subsequence(steps, lambda _: True) == ()


def test_invalid_sequence_does_not_edit_whatever_has_the_old_index(inputs):
    result = edits.replay(inputs, 7, (Step("delete", "a", "batch"),))
    assert result.status == "invalid" and result.snapshot is None


def test_failure_extraction_replays_the_same_bug_and_ignores_other_errors(
    inputs, tmp_path, monkeypatch
):
    # Simulate the old lost cross reference. A shorter candidate also fails
    # when it attempts a rename alone, but for an unrelated reason.
    from hwpx.oxml import hyperlink_form

    retarget = hyperlink_form.retarget_bookmark_link

    def lose_reference(field, old, new):
        if field.get("type") != "CROSSREF":
            retarget(field, old, new)

    apply = edits._apply

    def noisy_apply(doc, rows, step, inputs, seed):
        if step.op == "rename" and not rows["cross"].cross:
            raise RuntimeError("unrelated")
        return apply(doc, rows, step, inputs, seed)

    monkeypatch.setattr(hyperlink_form, "retarget_bookmark_link", lose_reference)
    monkeypatch.setattr(edits, "_apply", noisy_apply)
    directory = tmp_path / "cases"
    assert edits.main(["run", "--count", "2", "--out", str(directory)]) == 1
    report = json.loads((directory / "report.json").read_text(encoding="utf-8"))
    assert (report["planned"], report["passed"]) == (2, 1)
    failed, passed = report["results"]
    assert passed["status"] == "pass"
    assert failed["signature"] == ["xml", "cross", "cross"]
    assert failed["reduction"]["attempts"]["error"] > 0
    assert failed["reduction"]["attempts"]["invalid"] > 0
    path = directory / "seed-0" / "minimal.json"
    seed, steps = edits.load_plan(inputs, path)
    assert steps == (Step("cross", "cross"), Step("rename", "mark", "위치0"))
    assert list(edits.replay(inputs, seed, steps).signature) == failed["signature"]
    assert edits.main(["replay", str(path)]) == 1
    monkeypatch.undo()
    assert edits.main(["replay", str(path)]) == 0


def test_incomplete_checks_cannot_pass_and_intermittent_failures_are_not_promoted(
    inputs, tmp_path, monkeypatch
):
    steps = generate(3)
    with monkeypatch.context() as m:
        m.setattr(edits, "check", lambda data: SimpleNamespace(complete=False, ok=True))
        failed = edits.replay(inputs, 3, steps)
    assert failed.signature == ("check", "complete", "checks")
    result = edits.reduce_failure(inputs, 3, steps, failed, tmp_path)
    assert result["status"] == "unstable" and not (tmp_path / "minimal.json").exists()


def test_replay_checks_input_hashes_and_operations(inputs, tmp_path):
    path = tmp_path / "plan.json"
    plan = edits.scenario(inputs, 5, generate(5))
    path.write_text(json.dumps(plan), encoding="utf-8")
    changed = Inputs()
    changed.hashes["mid_text_bookmark.hwpx"] = "changed"
    with pytest.raises(ValueError, match="hashes"):
        edits.load_plan(changed, path)
    plan["operations"].pop()
    path.write_text(json.dumps(plan), encoding="utf-8")
    with pytest.raises(ValueError, match="digest"):
        edits.load_plan(inputs, path)


def test_builder_minimization_distinguishes_an_unrelated_failure(tmp_path):
    from fuzz.runner import FuzzRunResult, _failure_signature

    result = FuzzRunResult(
        1, "digest", tmp_path, False, "F3", {"o2": {"intent": {"ok": False}}}, {}
    )
    other = replace(result, oracle_report={"o2": {"roundtrip": {"ok": False}}})
    assert _failure_signature(result) != _failure_signature(other)
    assert _failure_signature(result) != _failure_signature(
        replace(result, classification="F0", error="invalid")
    )
