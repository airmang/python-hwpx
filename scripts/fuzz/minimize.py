# SPDX-License-Identifier: Apache-2.0
"""Failure minimization for seeded HWPX fuzz scenarios."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from copy import deepcopy
from itertools import combinations
from typing import Any, TypeVar

from .catalog import normalize_scenario, scenario_digest

_T = TypeVar("_T")


def shortest_subsequence(
    steps: tuple[_T, ...], matches: Callable[[tuple[_T, ...]], bool]
) -> tuple[_T, ...]:
    """Find a shortest order-preserving witness, even for non-monotone failures.

    The edit generator bounds the search. Including the empty sequence detects
    failures in the input or the mandatory final save alone.
    """
    for size in range(len(steps) + 1):
        for subset in combinations(steps, size):
            if matches(subset):
                return subset
    raise ValueError("The original failure did not reproduce")


def minimize_scenario(
    scenario: Mapping[str, Any],
    fails: Callable[[dict[str, Any]], bool],
) -> dict[str, Any]:
    """Greedily remove operations while *fails(candidate)* remains true."""

    current = normalize_scenario(scenario)
    changed = True
    while changed:
        changed = False
        operations = list(current.get("operations") or ())
        if len(operations) <= 1:
            break
        for index in range(len(operations) - 1, 0, -1):
            candidate = deepcopy(current)
            candidate["operations"] = operations[:index] + operations[index + 1 :]
            candidate = normalize_scenario(candidate)
            if fails(candidate):
                current = candidate
                changed = True
                break
    current["scenarioDigest"] = scenario_digest(current)
    return current
