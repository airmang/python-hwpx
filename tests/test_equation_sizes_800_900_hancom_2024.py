# SPDX-License-Identifier: Apache-2.0
"""Equation boxes at base sizes 800 and 900 against what Hangul 2024 (Windows) saved, for issue 973.

Documents use 8 and 9 pt equations besides 10 to 12 pt, so the glyph widths were
measured at those sizes too (and at the sizes their scripts are drawn at).
``tests/data/equation_hancom_2024_sizes_800_900.json`` holds every script of the
two earlier data files as Hangul 2024 saved it at 800 and 900 in both fonts. The
rules found at 1000 to 1200 were not changed for this: with the new widths they
give Hangul's width for every script they cover.
"""
from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

import pytest

from hwpx.equation.measure import _measure, _stored_box, _stored_width, measure_equation

DATA = json.loads(
    (Path(__file__).parent / "data" / "equation_hancom_2024_sizes_800_900.json").read_text(encoding="utf-8")
)
EQUATIONS = DATA["equations"]
FONTS = ("HancomEQN", "HYhwpEQ")


def _rows():
    for item in EQUATIONS:
        for font in FONTS:
            for base_unit, box in item[font].items():
                yield item["script"], font, int(base_unit), box


def test_the_data_is_what_its_description_says() -> None:
    assert len(EQUATIONS) == 1465
    assert sum(1 for _ in _rows()) == 5860
    assert {base_unit for _s, _f, base_unit, _b in _rows()} == {800, 900}
    assert len(DATA["probes"]["by_size"]["x _ {2}"]) == 85


@pytest.mark.parametrize("font", FONTS)
def test_every_width_the_rules_cover_is_the_one_hangul_saved(font: str) -> None:
    different = []
    covered = 0
    for script, row_font, base_unit, box in _rows():
        if row_font != font:
            continue
        width = _stored_width(script, base_unit, font)
        if width is None:
            continue
        covered += 1
        if width != box[0]:
            different.append((script, base_unit, box[0], width))
    assert different == []
    # Of 2,930; the rest keep the estimate, as at 1000 to 1200. 2,868 before a script three deep and a
    # space as a script's base were followed (issue 1014).
    assert covered == 2872


def test_heights_and_baselines() -> None:
    heights, baselines = Counter(), Counter()
    for script, font, base_unit, box in _rows():
        saved = _stored_box(script, base_unit, font)
        if saved is None or saved[2] is None:
            continue
        measured = _measure(script, base_unit, font)
        heights[measured.height - box[1]] += 1
        baselines[measured.base_line - box[2]] += 1
        assert abs(measured.height - box[1]) <= (9 if "sqrt" in script else 5), (script, font, base_unit, box, measured)
    assert heights[0] >= 5590 and sum(heights.values()) - heights[0] <= 66
    assert set(baselines) <= {-1, 0, 1}  # the middle of ``lim`` and of a fraction is not known to the unit here
    assert baselines[0] >= 5050


@pytest.mark.parametrize(
    ("script", "boxes"),
    [
        ("a", ((375, 825, 84), (450, 900, 86))),
        ("a + b", ((1499, 825, 84), (1752, 900, 86))),
        ("{a} over {b}", ((800, 1890, 65), (900, 2070, 66))),
        ("sum _{k=1} ^{n}", ((1274, 2119, 64), (1302, 2438, 63))),
        ("int x", ((1398, 1484, 66), (1554, 1698, 66))),
        ("2 sqrt {x}", ((1486, 945, 86), (1728, 1035, 87))),
    ],
)
def test_measured_examples(script: str, boxes: tuple[tuple[int, int, int], ...]) -> None:
    got = tuple(tuple(measure_equation(script, base_unit=base_unit)) for base_unit in (800, 900))
    by_script = {item["script"]: item for item in EQUATIONS}
    assert boxes == tuple(tuple(by_script[script]["HancomEQN"][size]) for size in ("800", "900"))
    assert [box[:2] for box in got] == [box[:2] for box in boxes]
    assert all(abs(mine[2] - saved[2]) <= 1 for mine, saved in zip(got, boxes))


def test_sizes_between_keep_the_estimate() -> None:
    # 700 and 1600 were measured later (tests/test_equation_issue_1014_973_hancom_2024.py).
    for base_unit in (750, 850, 950, 1300, 1500):
        assert _stored_width("x + 1", base_unit, "HancomEQN") is None
        assert measure_equation("x + 1", base_unit=base_unit).estimated is False  # still measured by structure
