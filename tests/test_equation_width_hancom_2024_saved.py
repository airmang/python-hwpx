# SPDX-License-Identifier: Apache-2.0
"""Equation box widths against the boxes Hangul 2024 (Windows) itself saved.

``tests/data/equation_hancom_2024_saved_widths.json`` holds 1,243 scripts, each
put alone in an equation through Hangul 2024's automation interface at base
sizes 1000, 1100 and 1200 in both equation fonts (``HancomEQN``, ``HYhwpEQ``)
and saved: the values are the ``<hp:sz>`` width and height and the ``baseLine``
Hangul wrote (see the file's description).

For a script it has the rules for, the measurer must give exactly the width
Hangul saved -- not close to it. A script it has no rules for keeps the
estimate, and which scripts those are is pinned below. Heights and baselines
are in the data for a later step; the measurer does not match them yet.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from hwpx.document import HwpxDocument
from hwpx.equation.measure import _measure, _stored_width, measure_equation

DATA = Path(__file__).parent / "data" / "equation_hancom_2024_saved_widths.json"
EQUATIONS = json.loads(DATA.read_text(encoding="utf-8"))["equations"]
BASE_UNITS = (1000, 1100, 1200)
FONTS = ("HancomEQN", "HYhwpEQ")
HP = "{http://www.hancom.co.kr/hwpml/2011/paragraph}"

#: Scripts with something Hangul was not asked enough about: the estimate stands for them.
LEFT_TO_THE_ESTIMATE = {
    "' sin", "x ' sin x", "x ' ' sin x", "x ' cos x", "x prime sin x",  # a prime right before a function name
    "sup", "sup x", "rm sup x", "Sup", "Sup x", "rm Sup x",  # ``sup`` is the superscript operator in Hangul
    "bold 1", "bold A", "bold x y",
    "left ( x right",  # no closing delimiter
    "left lbrace {a} over {b} right .", "left lbrace {a} over {b} right rbrace",  # a brace around a fraction
    "root {n} of {x}", "root {n n} of {x}", "root {n n n} of {x}", "root {n n n n} of {x}", "root {1 0} of {x}",
    "root {n + 1} of {x}", "x ^{root {3} of {2}}",  # an index longer than a digit, or a root with one in a script
    "x VERT x", "TRIANGLE ABC",
    "x^rmA",  # Hangul put the A on the line, upright
}


def _saved(item: dict, font: str, base_unit: int) -> int:
    return item[font][BASE_UNITS.index(base_unit)][0]


def test_the_data_covers_both_fonts_at_three_sizes() -> None:
    assert len(EQUATIONS) == 1243
    assert len({item["script"] for item in EQUATIONS}) == len(EQUATIONS)
    for item in EQUATIONS:
        for font in FONTS:
            assert len(item[font]) == 3 and all(len(box) == 3 and box[0] > 0 for box in item[font])
    assert {"glyphs", "words", "brackets", "issue-953", "issue-953-parts", "held-out-2", "held-out-3",
            "from-latex"} <= {item["set"] for item in EQUATIONS}


@pytest.mark.parametrize("font", FONTS)
@pytest.mark.parametrize("base_unit", BASE_UNITS)
def test_a_measured_width_is_the_one_hangul_saved(font: str, base_unit: int) -> None:
    different = [
        (item["script"], _saved(item, font, base_unit), _stored_width(item["script"], base_unit, font))
        for item in EQUATIONS
        if _stored_width(item["script"], base_unit, font) not in (None, _saved(item, font, base_unit))
    ]
    assert different == []


def test_only_the_listed_scripts_are_left_to_the_estimate() -> None:
    left = {
        item["script"]
        for item in EQUATIONS
        if any(_stored_width(item["script"], base_unit, font) is None for font in FONTS for base_unit in BASE_UNITS)
    }
    assert left == LEFT_TO_THE_ESTIMATE
    # ... and each of them at every size and in both fonts, not here and there.
    for script in LEFT_TO_THE_ESTIMATE:
        assert all(_stored_width(script, base_unit, font) is None for font in FONTS for base_unit in BASE_UNITS)


@pytest.mark.parametrize("name", ["held-out-1", "held-out-2", "held-out-3", "from-latex", "issue-953", "issue-953-parts",
                                  "glyphs", "brackets"])
def test_these_sets_are_matched_whole(name: str) -> None:
    items = [item for item in EQUATIONS if item["set"] == name]
    assert items
    for item in items:
        if item["script"] in LEFT_TO_THE_ESTIMATE:
            continue
        for font in FONTS:
            for base_unit in BASE_UNITS:
                assert _measure(item["script"], base_unit, font).width == _saved(item, font, base_unit), item["script"]


def test_measure_equation_gives_the_hancomeqn_box() -> None:
    # ``measure_equation`` takes no font: it gives the box of the font ``add_equation`` writes by default.
    for item in EQUATIONS:
        if item["script"] not in LEFT_TO_THE_ESTIMATE:
            for base_unit in BASE_UNITS:
                size = measure_equation(item["script"], base_unit=base_unit)
                assert size.width == _saved(item, "HancomEQN", base_unit), item["script"]
                assert size.fallback is None


def test_add_equation_writes_the_box_of_the_font_it_is_given() -> None:
    script = "sqrt {12} + sqrt {27} = 5 sqrt {3}"  # a root sign is 375 wider in HYhwpEQ at 1100
    widths = {}
    for font in FONTS:
        doc = HwpxDocument.new()
        doc.shapes.add_equation(script, font_size=11.0, font=font)
        (equation,) = [el for section in doc.sections for el in section.element.iter(f"{HP}equation")]
        widths[font] = int(equation.find(f"{HP}sz").get("width"))
    assert widths == {font: _stored_width(script, 1100, font) for font in FONTS}
    assert widths["HYhwpEQ"] - widths["HancomEQN"] == 3 * 375


def test_another_size_or_font_keeps_the_estimate() -> None:
    assert _stored_width("x + 1", 950, "HancomEQN") is None
    assert _stored_width("x + 1", 1100, "Batang") is None
    assert measure_equation("x + 1", base_unit=950).width > 0
    assert _measure("x + 1", 1100, "Batang").width > 0
    for script in ("matrix {a & b # c & d}", "cases {a # b}", "a # b", "x ^{y ^{z ^{w ^{v}}}}", "{n} choose {r}"):
        assert _stored_width(script, 1100, "HancomEQN") is None, script


# --- the examples of the issues, at baseUnit 1100 ----------------------------------------------------------------


@pytest.mark.parametrize("script,hancomeqn,hyhwpeq", [
    # 957: ``Exp`` is the function, drawn upright as spelled; ``Liminf`` is ``Lim`` and the infinity sign.
    ("lim x", 2550, 2475), ("Lim x", 3075, 2925), ("LIM x", 2625, 2625), ("Log x", 2175, 2325), ("LOG x", 2775, 2925),
    ("Lg x", 1725, 1800), ("Exp x", 2625, 2475), ("E x p x", 2625, 2475), ("Gcd x", 2400, 2400),
    ("liminf x", 3600, 3525), ("Liminf x", 4125, 3975), ("limsup x", 1950, 1875),
    # 952: with LEFT ... RIGHT the box is narrower, not wider -- no gap before the closing bracket and no room
    # before the relation after it.
    ("( x ) = 1", 3239, 3239), ("left ( x right ) = 1", 2931, 2931),
    ("f ( x - g ( x ) ) = x", 7001, 7076), ("f left ( x - g ( x ) right ) = x", 6693, 6768),
])
def test_issue_957_and_952_examples(script: str, hancomeqn: int, hyhwpeq: int) -> None:
    assert _measure(script, 1100, "HancomEQN").width == hancomeqn
    assert _measure(script, 1100, "HYhwpEQ").width == hyhwpeq


def test_issue_953_examples() -> None:
    # The four examples of the issue. Hangul 2022 saved 19395, 14066, 7410 and 10943 in HYhwpEQ; Hangul 2024
    # saves the third 75 narrower (its prime is 225 wide, not 300).
    saved = {
        "HancomEQN": [18945, 13916, 7260, 10868],
        "HYhwpEQ": [19395, 14066, 7335, 10943],
    }
    examples = [item for item in EQUATIONS if item["set"] == "issue-953"]
    assert len(examples) == 4
    for font, widths in saved.items():
        assert sorted(_measure(item["script"], 1100, font).width for item in examples) == sorted(widths)
        assert sorted(_saved(item, font, 1100) for item in examples) == sorted(widths)
