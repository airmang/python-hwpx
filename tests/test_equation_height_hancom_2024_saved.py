# SPDX-License-Identifier: Apache-2.0
"""Equation heights and baselines against the boxes Hangul 2024 (Windows) saved, for issue 973.

The two data files hold what Hangul 2024 wrote for each script put alone in an
equation: the ``<hp:sz>`` width and height and the ``baseLine`` (see each file's
description). Wherever the measurer has Hangul's width for a script it now works
out the height and the baseline from the same boxes: a glyph's line, scripts,
fractions, roots, accents, ``lim``, ``sum`` and integrals with their limits.

Almost every height is the one Hangul saved. The rest are named below with how
far off they may be: a root over something with a script, scripts of scripts,
and rounding where two scripts meet. A baseline is Hangul's or one below it.
"""
from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

import pytest

from hwpx.equation.measure import _measure, _stored_box, measure_equation

DATA = Path(__file__).parent / "data"
SAVED = json.loads((DATA / "equation_hancom_2024_saved_widths.json").read_text(encoding="utf-8"))
FOLLOWUP = json.loads((DATA / "equation_hancom_2024_followup_boxes.json").read_text(encoding="utf-8"))["equations"]
BASE_UNITS = (1000, 1100, 1200)
FONTS = ("HancomEQN", "HYhwpEQ")


def _rows():
    """Every (script, font, base unit, [width, height, baseLine]) measured at the three sizes."""
    for item in SAVED["equations"]:
        for font in FONTS:
            for base_unit, box in zip(SAVED["base_units"], item.get(font, ())):
                if box:
                    yield item["script"], font, base_unit, box
    for item in FOLLOWUP:
        for font in FONTS:
            for base_unit, box in item.get(font, {}).items():
                if int(base_unit) in BASE_UNITS:
                    yield item["script"], font, int(base_unit), box


def _worked_out():
    for script, font, base_unit, box in _rows():
        saved = _stored_box(script, base_unit, font)
        if saved is not None and saved[2] is not None:
            yield script, font, base_unit, box, _measure(script, base_unit, font)


def test_heights_are_the_ones_hangul_saved() -> None:
    off = Counter()
    checked = 0
    for script, _font, _base_unit, box, measured in _worked_out():
        checked += 1
        if measured.height != box[1]:
            off[measured.height - box[1]] += 1
            # A root sign over something with a script is drawn a little lower than its parts add up to.
            assert abs(measured.height - box[1]) <= (9 if "sqrt" in script else 2), (script, box, measured)
    assert checked >= 8400
    # 28 are a root over a script; the rest are 1 or 2 HWPUNIT, 10 of them scripts three deep (issue 1014).
    assert sum(off.values()) <= 86


def test_baselines_are_the_ones_hangul_saved_or_one_below() -> None:
    off = Counter(measured.base_line - box[2] for _s, _f, _b, box, measured in _worked_out())
    assert set(off) <= {0, -1}
    assert off[-1] <= 52


@pytest.mark.parametrize(
    ("script", "boxes"),
    [
        ("x ^{2}", ((1163, 89), (1313, 87), (1425, 88))),
        ("x _{n}", ((1177, 72), (1350, 71), (1450, 71))),
        ("left ( x _{1} right )", ((1177, 72), (1350, 71), (1450, 71))),
        ("{a} over {b}", ((2250, 66), (2580, 65), (2760, 66))),
        ("{a} over {{b} over {c}}", ((3525, 42), (4035, 42), (4320, 42))),
        ("{x ^{2}} over {y}", ((2438, 69), (2768, 68), (2985, 68))),
        ("sqrt {a b c}", ((1123, 88), (1281, 87), (1380, 87))),
        ("2 sqrt {x}", ((1125, 88), (1290, 87), (1380, 87))),
        ("overline {x y}", ((1170, 89), (1350, 87), (1440, 88))),
        ("underline {x}", ((1170, 72), (1350, 71), (1440, 71))),
        ("arch {A B}", ((1235, 84), (1425, 83), (1520, 83))),
        ("lim x", ((1200, 80), (1350, 79), (1424, 80))),
        ("lim _{x} y", ((1875, 51), (2100, 51), (2249, 51))),
        ("lim _{t} {a} over {b}", ((2400, 62), (2715, 62), (2917, 62))),
        ("sum + x", ((1350, 76), (1463, 77), (1631, 76))),
        ("sum _{k=1} ^{n}", ((2700, 63), (2963, 63), (3281, 63))),
        ("int x", ((1911, 66), (2050, 66), (2264, 66))),
        ("int ^{2} x", ((2248, 71), (2425, 72), (2676, 71))),
        ("int _{0} x", ((2249, 56), (2425, 56), (2677, 56))),
        ("int _{0} ^{2} x", ((2586, 62), (2800, 62), (3089, 62))),
        ("left ( {a} over {b} right ) = 1", ((2250, 66), (2580, 65), (2760, 66))),
        ("x ^{rm n}", ((1168, 89), (1313, 87), (1425, 88))),  # a font switch in a script: as high as its size
        ("rm A ^{2}", ((1175, 88), (1313, 87), (1425, 88))),
    ],
)
def test_measured_examples(script: str, boxes: tuple[tuple[int, int], ...]) -> None:
    got = tuple((size.height, size.base_line) for size in (measure_equation(script, base_unit=b) for b in BASE_UNITS))
    assert got == boxes


def test_the_scripts_of_issue_973() -> None:
    # Reported 136 and 121 too low at 1100; Hangul 2024 saved 1523 and 1559 as well.
    assert measure_equation("x ^ {x ^ {0}}").height == 1523
    assert measure_equation("x _ {x _ {0}}").height == 1559
    assert measure_equation("x _{n} ^{2}").height == 1538


def test_one_line_baseline_at_every_size_measured() -> None:
    sweep = next(item for item in FOLLOWUP if item["script"] == "a")["HancomEQN"]
    assert len(sweep) == 93
    assert {int(base_unit): measure_equation("a", base_unit=int(base_unit)).base_line for base_unit in sweep} == {
        int(base_unit): box[2] for base_unit, box in sweep.items()
    }
    # Not 86 everywhere: the glyph is centred in a box that is a whole number of pixels high.
    assert [measure_equation("a", base_unit=size).base_line for size in (325, 350, 1000, 1100, 1200)] == [
        88, 83, 86, 85, 86
    ]


def test_one_line_baselines_of_every_other_script_measured() -> None:
    different = []
    checked = 0
    for item in FOLLOWUP:
        for font in FONTS:
            for base_unit, box in item.get(font, {}).items():
                size = int(base_unit)
                measured = _measure(item["script"], size, font)
                if measured.height != box[1] or measured.height > 1.05 * size:
                    continue  # not one line, or one of the taller glyphs
                checked += 1
                if measured.base_line != box[2]:
                    different.append((item["script"], font, size, box[2], measured.base_line))
    assert different == []
    assert checked > 700


def test_a_space_alone_is_as_high_as_the_size() -> None:
    # Hangul saved ````` and ``~`` alone 1100 high at 1100, not the 1125 of a letter.
    assert [measure_equation("`", base_unit=size).height for size in BASE_UNITS] == [1000, 1100, 1200]
    assert measure_equation("( a ` )").height == 1125


def test_what_was_not_measured_keeps_the_estimate() -> None:
    # Hangul 2024 on Windows draws HYhwpEQ's prime in a higher box; a document saved elsewhere has it one line high.
    assert _stored_box("g '", 1100, "HYhwpEQ")[2] is None
    assert _stored_box("g '", 1100, "HancomEQN")[2] is not None
    for script in ("{} ^{2}", "liminf _{n} x", "x ^{2} ^{3}"):
        assert _stored_box(script, 1100, "HancomEQN")[2] is None, script
    assert _stored_box("x ^{2}", 1300, "HancomEQN") is None  # another size
