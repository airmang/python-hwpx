# SPDX-License-Identifier: Apache-2.0
"""Equation boxes against a second set Hangul 2024 (Windows) saved, for issues 967 and 973.

``tests/data/equation_hancom_2024_followup_boxes.json`` holds 222 scripts put
alone in an equation through Hangul 2024's automation interface and saved (see
the file's description): the ``<hp:sz>`` width and height and the ``baseLine``
Hangul wrote, at base sizes 1000, 1100 and 1200 in both equation fonts, and for
a few scripts at more sizes.

Widths: at the three sizes the measurer has the rules for, it must give exactly
the width Hangul saved, or leave the script to the estimate; which scripts are
left is pinned. The HYhwpEQ size sweep also checks plain rows at ten further sizes.
Heights: an equation of one line must get the height Hangul
saves for one line at every size measured. Taller equations and baselines are
checked in ``test_equation_height_hancom_2024_saved.py``.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from hwpx.document import HwpxDocument
from hwpx.equation.measure import _measure, _SavedBox, _stored_width, measure_equation

DATA = Path(__file__).parent / "data" / "equation_hancom_2024_followup_boxes.json"
EQUATIONS = json.loads(DATA.read_text(encoding="utf-8"))["equations"]
BASE_UNITS = (1000, 1100, 1200)
FONTS = ("HancomEQN", "HYhwpEQ")

#: Scripts with something Hangul was not asked enough about: the estimate stands for them.
LEFT_TO_THE_ESTIMATE = {
    "limsup abc def",  # the second word was saved 75 narrower than its letters at two sizes
    "limsup a1",  # one word to Hangul, a letter and a digit to the reader
}  # a script three deep (``x ^ {x ^ {x ^ {0}}}``) was here until issue 1014
#: One line in the measurer's eyes, but Hangul saved a higher box: ``lim`` and its kin, a prime, and ``in``
#: in HYhwpEQ are drawn taller than a line.
ONE_LINE_BUT_HIGHER = ("lim", "Lim", "'", " in ", "in (")


def _rows(sizes: tuple[int, ...] | None = None):
    for item in EQUATIONS:
        for font in FONTS:
            for base_unit, box in item.get(font, {}).items():
                if sizes is None or int(base_unit) in sizes:
                    yield item["script"], font, int(base_unit), box


def test_the_data_is_what_its_description_says() -> None:
    assert len(EQUATIONS) == 222
    assert len({item["script"] for item in EQUATIONS}) == len(EQUATIONS)
    assert sum(1 for _ in _rows()) == 1740
    sweep = next(item for item in EQUATIONS if item["script"] == "a")
    assert len(sweep["HancomEQN"]) == 93 and min(map(int, sweep["HancomEQN"])) == 300


@pytest.mark.parametrize("font", FONTS)
def test_a_measured_width_is_the_one_hangul_saved(font: str) -> None:
    different = [
        (script, base_unit, box[0], _stored_width(script, base_unit, font))
        for script, row_font, base_unit, box in _rows(BASE_UNITS)
        if row_font == font and _stored_width(script, base_unit, font) not in (None, box[0])
    ]
    assert different == []


def test_only_the_listed_scripts_are_left_to_the_estimate() -> None:
    left = {
        script for script, font, base_unit, _box in _rows(BASE_UNITS) if _stored_width(script, base_unit, font) is None
    }
    assert left == LEFT_TO_THE_ESTIMATE


@pytest.mark.parametrize("script", ["a", "W", "omega", "f circ f", "12345"])
def test_hyhwpeq_advances_across_the_size_sweep(script: str) -> None:
    boxes = next(item["HYhwpEQ"] for item in EQUATIONS if item["script"] == script)
    for unit, box in boxes.items():
        size = int(unit)
        assert _stored_width(script, size, "HYhwpEQ") == box[0], (script, unit)
        assert _measure(script, size, "HYhwpEQ") == tuple(box), (script, unit)


def test_extra_sizes_compose_measured_glyphs_only() -> None:
    """Hangul measured ``a``, ``W``, ``omega``, ``f circ f`` and ``12345`` directly.

    The widths of ``W {a} omega`` and ``54 {} 321`` are inferred by adding glyph advances from those measurements.
    """
    boxes = {item["script"]: item["HYhwpEQ"]["2400"][0] for item in EQUATIONS if "2400" in item["HYhwpEQ"]}
    assert _stored_width("W {a} omega", 2400, "HYhwpEQ") == boxes["W"] + boxes["a"] + boxes["omega"]
    assert _stored_width("54 {} 321", 2400, "HYhwpEQ") == boxes["12345"]
    for script in ("a x", "a ^ {a}", "{a} over {a}", "rm a", "{}"):
        assert _stored_width(script, 2400, "HYhwpEQ") is None
    assert _stored_width("a", 2300, "HYhwpEQ") is None
    assert _stored_width("a", 2400, "HancomEQN") == 1200  # measured later, for the same issue
    assert _stored_width("a x", 2400, "HancomEQN") is None
    assert _stored_width("a", 2400, "Batang") is None


def test_issue_973_script_sizes_and_boxes() -> None:
    # The reporter's truncated script sizes and 96 dpi COM boxes are separate checks.
    box = _SavedBox("HYhwpEQ", 1100, [])
    assert [box._size(level) for level in range(4)] == [1100, 748, 508, 345]
    assert [_SavedBox("HYhwpEQ", size, [])._logical(0) for size in (375, 525, 825, 1125)] == [4, 6, 10, 14]
    assert _measure("x ^ {x ^ {0}}", 1100, "HYhwpEQ")[:2] == (1275, 1523)
    assert _measure("x _ {x _ {0}}", 1100, "HYhwpEQ")[:2] == (1275, 1559)


def test_one_line_is_as_high_as_hangul_saves_it_at_every_size() -> None:
    sweep = next(item for item in EQUATIONS if item["script"] == "a")["HancomEQN"]
    assert {int(base_unit): measure_equation("a", base_unit=int(base_unit)).height for base_unit in sweep} == {
        int(base_unit): box[1] for base_unit, box in sweep.items()
    }
    # Halves go down, not to the even pixel: 1125 is 15 pixels, 1126 still 15, 1163 is 16.
    assert [measure_equation("a", base_unit=size).height for size in (375, 525, 825, 1125, 1163)] == [
        375, 525, 825, 1125, 1200
    ]


def test_one_line_heights_in_both_fonts_and_with_upright_letters() -> None:
    one_line = ("a", "W", "g", "omega", "f circ f", "12345", "a + b", "a = b", "( a )", "sin x", "rm A")
    different = [
        (script, font, base_unit, box[1], _measure(script, base_unit, font).height)
        for script, font, base_unit, box in _rows()
        if script in one_line and _measure(script, base_unit, font).height != box[1]
    ]
    assert different == []
    # ``rm A`` at 1000, 1300 and 1600 is as high as the size, above the pixel step below it.
    assert [_measure("rm A", size, "HancomEQN").height for size in (700, 1000, 1300, 1600, 2000)] == [
        700, 1000, 1300, 1600, 2025
    ]


def test_one_line_heights_of_the_other_scripts() -> None:
    """Every script the measurer holds for one line has Hangul's height, but for the taller glyphs."""

    wrong = []
    checked = 0
    for script, font, base_unit, box in _rows(BASE_UNITS):
        height = _measure(script, base_unit, font).height
        if height > 1.05 * base_unit or any(part in script for part in ONE_LINE_BUT_HIGHER):
            continue
        checked += 1
        if height != box[1]:
            wrong.append((script, font, base_unit, box[1], height))
    assert wrong == []
    assert checked > 500


# ---- the examples of the two issues -----------------------------------------------------------------------


@pytest.mark.parametrize(
    ("script", "hancom_eqn", "hy_hwp_eq"),
    [
        ("( a ` )", 1489, 1489),  # 967-1: a bracket after a space or a sign
        ("x ~ )", 1602, 1602),
        ("( infty )", 1877, 1877),
        ("a in ( 0 , 1 )", 3906, 3381),
        (") ^ {2} (", 1310, 1235),  # a bracket after a bracket with a script
        ("( x ) ^ {2} ( y )", 3339, 3264),
        ("sum _{k = 1} ^{n} + x", 3237, 3237),  # 967-2: no room left of an operator after sum, int, lim
        ("sum _{k = 1} ^{n} = x", 3314, 3314),
        ("int _{0} ^{1} + x", 3220, 3370),
        ("lim _{x -> 0} + x", 3529, 3454),
        ("lim _{x -> 0} = x", 3606, 3531),
        ("limsup x + y", 3454, 3379),
        ("limsup WWWW", 1950, 1875),  # 967-3: limsup takes the whole word
        ("limsup 12", 1950, 1875),
        ("limsup a b", 2400, 2325),
        ("a le b", 2487, 2487),  # 967-4
        ("a ge b", 2487, 2487),
        ("a ne b", 2333, 2333),
        ("a = {} - b", 3010, 3010),  # 973-1: braces alone change nothing
        ("a + {} - b", 2933, 2933),
        ("a {+} b", 2108, 2108),
        ("{a} ( b )", 1879, 1879),
        ("x {} sin x", 2687, 2762),
    ],
)
def test_the_reported_scripts(script: str, hancom_eqn: int, hy_hwp_eq: int) -> None:
    assert _stored_width(script, 1100, "HancomEQN") == hancom_eqn
    assert _stored_width(script, 1100, "HYhwpEQ") == hy_hwp_eq
    assert measure_equation(script).width == hancom_eqn


def test_braces_still_hold_a_fraction_together() -> None:
    assert _stored_width("{a + b} over {c}", 1100, "HancomEQN") != _stored_width("a + {b} over {c}", 1100, "HancomEQN")
    assert _stored_width("{a} = {b}", 1100, "HancomEQN") == _stored_width("a = b", 1100, "HancomEQN")


@pytest.mark.parametrize("script", ["{}", "{ }", "{{}}", "{} {}", "rm", "it", "rm {}"])
def test_a_script_that_draws_nothing_keeps_a_box_with_a_width(script: str) -> None:
    """Braces alone add up to no width: the estimate's box stands, as before, and the equation can be added."""

    assert _stored_width(script, 1100, "HancomEQN") is None
    size = measure_equation(script)
    assert size.width > 0 and size.height > 0
    document = HwpxDocument.new()
    equation = document.shapes.add_equation(script)
    assert equation is not None
