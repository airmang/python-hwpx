# SPDX-License-Identifier: Apache-2.0
"""The size estimate reads scripts as the converter does, and ``%`` is wide.

A box narrower than Hangul needs lets the next characters overlap the equation.
Hangul saved ``95%`` 1650 wide at baseUnit 900 (36 public equations) where it
saved ``95`` 900 wide; the estimate used to give 1307.
"""
from __future__ import annotations

import pytest

from hwpx.equation import estimate_equation_size
from hwpx.equation.measure import measure_equation
from hwpx.errors import HwpxValueError


def test_percent_is_as_wide_as_hangul_saved_it() -> None:
    assert measure_equation("95%", base_unit=900).width >= 1650
    assert measure_equation("95``%`", base_unit=1100).width >= 2361
    assert measure_equation('"80%"', base_unit=1000).width > measure_equation('"80"', base_unit=1000).width + 700


def test_root_without_of_is_measured_as_a_square_root() -> None:
    assert measure_equation("root5", base_unit=900).width >= 1503
    assert measure_equation("root5").width == measure_equation("sqrt 5").width
    # With ``of`` the first atom is the index: a long one overhangs the sign, a short one sits in its notch.
    assert measure_equation("root {123} of {x}").width > measure_equation("sqrt {x}").width
    assert measure_equation("root {123} of {x}").width < measure_equation("sqrt {123 x}").width


def test_a_script_after_the_denominator_is_measured_on_it() -> None:
    # x²/a² is one fraction, as wide as its numerator or denominator, not a fraction and a script.
    assert measure_equation("x^2 over a^2").width == measure_equation("{x^2} over {a^2}").width


def test_glued_keywords_are_measured_as_symbols() -> None:
    assert measure_equation("1 overa").height == measure_equation("1 over a").height
    assert measure_equation("tantheta").width == measure_equation("tan theta").width


@pytest.mark.parametrize("font_size", [0, -1.0, True, 0.001, "11", float("nan")])
def test_a_font_size_that_is_not_a_positive_number_of_points_is_refused(font_size: object) -> None:
    with pytest.raises(HwpxValueError) as caught:
        estimate_equation_size("x", font_size=font_size)  # type: ignore[arg-type]
    assert caught.value.code == "shape-equation-base-unit-value"
    assert isinstance(caught.value, ValueError)


# Widths Hancom Office 2022 on Windows laid out at baseUnit 1100 with HYhwpEQ (#937).
BACK_QUOTE_WIDTHS = {
    "a + b": 2179,
    "a ` + ` b": 2455,
    "a ~ + ~ b": 3282,
    "32 times 4": 2779,
    "32 ` times 4": 2922,
    "32 ~ times 4": 3330,
}


@pytest.mark.parametrize("script", BACK_QUOTE_WIDTHS)
def test_spaces_around_an_operator_are_as_wide_as_hangul_laid_them_out(script: str) -> None:
    assert abs(measure_equation(script, base_unit=1100).width - BACK_QUOTE_WIDTHS[script]) <= 5


def test_a_back_quote_is_a_space_and_not_an_operator() -> None:
    def width(script: str) -> int:
        return measure_equation(script, base_unit=1100).width

    thin = width("a ` b") - width("a b")
    assert thin == round(0.125 * 1100)
    assert width("a ~ b") - width("a b") == round(0.5 * 1100)  # four back quotes
    # The sign after a back quote is still binary, and the ( after one still follows its function.
    assert abs(width("a ` + ` b") - width("a + b") - 2 * thin) <= 1
    assert abs(width("f ` (x)") - width("f(x)") - thin) <= 1
    # With no operand before it the sign stays a sign.
    assert abs(width("- ` x") - width("- x") - thin) <= 1
    assert abs(width("a = ` - x") - width("a = - x") - thin) <= 1
