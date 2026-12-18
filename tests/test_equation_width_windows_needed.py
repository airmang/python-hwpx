# SPDX-License-Identifier: Apache-2.0
"""Equation box widths against the widths desktop Hangul (Windows) needed.

Hangul on Windows lays a line out with the stored ``<hp:sz>`` width but draws
the equation at its own size: a stored width below what the equation needs lets
the next characters run into it. ``tests/data/equation_windows_needed_widths.json``
holds 1,800 needed widths of synthetic scripts in the two equation fonts
(``HYhwpEQ``, which python-hwpx wrote before 7.0, and ``HancomEQN``, which Hangul's
own editor and python-hwpx since 7.0 write), read off pages drawn by Hangul 2024 (see the file's
description). The estimate must never be narrower in either font.

Since 2026-12 the width is the box Hangul 2024 itself saves wherever that was
checked (base sizes 1000, 1100 and 1200; ``test_equation_width_hancom_2024_saved.py``),
and that box is not always as wide as the ink: an italic capital or an ``l`` at
the end leans out of it. Hangul's own documents have the same boxes. So the
rows are measured in their own font, the "never narrower" rule holds for the
rows the estimate still covers, and for the others the number and the size of
the shortfalls are pinned.
"""
from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path
from statistics import mean, median

from hwpx.equation.measure import _measure, _stored_width, measure_equation

DATA = Path(__file__).parent / "data" / "equation_windows_needed_widths.json"
EQUATIONS = json.loads(DATA.read_text(encoding="utf-8"))["equations"]


def _width(item: dict) -> int:
    return _measure(item["script"], item["base_unit"], item["font"]).width


def _is_hangul_box(item: dict) -> bool:
    """Whether the width is the box Hangul itself saves, not the estimate."""
    return _stored_width(item["script"], item["base_unit"], item["font"]) is not None


def _ratios() -> dict[str, list[float]]:
    groups: dict[str, list[float]] = defaultdict(list)
    for item in EQUATIONS:
        groups[item["set"]].append(_width(item) / item["needed_width"])
    return groups


def test_the_data_covers_the_sets_and_sizes() -> None:
    assert len(EQUATIONS) == 1800
    assert {item["set"] for item in EQUATIONS} == {
        "glyphs", "pieces", "school", "mac-corpus", "held-out", "sizes", "school+held-out"
    }
    assert {item["font"] for item in EQUATIONS} == {"HYhwpEQ", "HancomEQN"}
    assert {item["base_unit"] for item in EQUATIONS} >= {800, 1000, 1100, 1300, 2000}


def test_no_estimated_box_is_narrower_than_hangul_needs() -> None:
    narrow = [
        (item["set"], item["base_unit"], item["script"])
        for item in EQUATIONS
        if not _is_hangul_box(item) and _width(item) < item["needed_width"]
    ]
    assert narrow == []


def test_hanguls_own_box_falls_short_of_the_ink_only_a_little() -> None:
    # 1,458 of the 1,800 rows get the box Hangul 2024 saves (24 more since base sizes 800 and 900 have it,
    # issue 973). 82 of those boxes are narrower than the ink
    # reached on the page, 50 by more than two pixels of the page image (48 units), none by more than 256
    # (0.9 mm): ``llll``, ``WWWW``, ``f : X -> Y``. These are Hangul's own boxes, so its own documents
    # have the same shortfall; whether to pad them is a product decision, pinned here so it stays visible.
    own = [item for item in EQUATIONS if _is_hangul_box(item)]
    short = [item["needed_width"] - _width(item) for item in own if _width(item) < item["needed_width"]]
    assert len(own) == 1458  # 15 more since base sizes 700 and 1600 have it and a thin space carries a script
    assert len(short) == 82
    assert sum(1 for gap in short if gap > 48) == 50
    assert max(short) == 256


def test_the_boxes_are_not_much_wider_than_needed() -> None:
    groups = _ratios()
    everything = [ratio for ratios in groups.values() for ratio in ratios]
    assert median(everything) < 1.11
    assert mean(everything) < 1.13
    # Equations as long as the ones in a document; single glyphs carry the fixed safety margin.
    # The widest are single signs Hangul itself gives a whole em (``uparrow`` 1050 where the ink is 616).
    for name in ("school", "held-out", "mac-corpus"):
        assert median(groups[name]) < 1.13, name
        assert max(groups[name]) < 1.71, name


def test_the_width_follows_the_stairs_of_the_base_size() -> None:
    # Hangul draws a 1100 equation only 2% wider than a 1000 one, and a 1150 one 13% wider.
    script = "x = {- b +- sqrt {b ^{2} - 4 ac}} over {2 a}"
    at = {unit: measure_equation(script, base_unit=unit).width for unit in (1000, 1100, 1150, 1300)}
    assert at[1000] < at[1100] < at[1000] * 1.05
    assert at[1150] > at[1100] * 1.1
    assert at[1300] > at[1000] * 1.25
