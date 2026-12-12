# SPDX-License-Identifier: Apache-2.0
"""Check the mutation catalogue on every run without starting nested test suites."""

from __future__ import annotations

import pytest
from fuzz.mutations import MUTATIONS, ROOT, SEEDS, Mutation, classify


def test_every_mutation_still_targets_one_engine_expression():
    assert len({m.name for m in MUTATIONS}) == len(MUTATIONS)
    for mutation in MUTATIONS:
        path = ROOT / "src/hwpx" / (mutation.module.replace(".", "/") + ".py")
        source = path.read_text(encoding="utf-8")
        assert mutation.apply(source) != source


@pytest.mark.parametrize("source", ["unchanged", "old + old"])
def test_no_guessing_when_a_mutation_site_is_missing_or_ambiguous(source):
    with pytest.raises(ValueError, match="unique"):
        Mutation("example", "module", "old", "new").apply(source)


def test_invalid_or_broken_runs_cannot_supply_evidence():
    histories = {str(seed): {"status": "pass"} for seed in SEEDS}
    baseline = {
        "nodes": ["test"],
        "inputs": {"source": "hash"},
        "histories": histories,
        "failures": {},
        "errors": {},
    }
    failure = {**baseline, "failures": {"test": "AssertionError"}}
    assert classify(baseline, baseline) == "survived"
    assert classify(failure, baseline) == "killed"
    assert classify({**failure, "nodes": []}, baseline) == "error"
    assert classify({**failure, "inputs": {}}, baseline) == "error"
    assert classify({**failure, "histories": {}}, baseline) == "error"
    assert classify({**baseline, "errors": {"test": "TypeError"}}, baseline) == "error"
    for status, expected in (
        ("invalid", "error"),
        ("error", "error"),
        ("fail", "killed"),
    ):
        edited = {**histories, "0": {"status": status}}
        assert classify({**baseline, "histories": edited}, baseline) == expected
