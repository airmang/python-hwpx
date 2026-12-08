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


# ``<hp:sz>`` widths Hancom Office 2022 (12.0.0.4426) on Windows wrote at baseUnit 1100, the same with
# HYhwpEQ and HancomEQN (#937, the reporter's second measurement: the first table there was 71 to 77 HU
# wide of these, from an outMargin and glyph boxes). The estimate is fitted a little wide of the box Hancom
# saves, so the absolute widths are a floor here and the steps between them are what is checked.
HANCOM_2022_WIDTHS = {
    "a + b": 2108,
    "a ` + ` b": 2382,
    "a ~ + ~ b": 3208,
    "32 times 4": 2708,
    "32 ` times 4": 2845,
    "32 ~ times 4": 3258,
    "- x": 1579,
    "` - x": 1870,
    "~ - x": 2283,
    "a = ` - x": 3682,
    "a = ~ - x": 4095,
    "(- x)": 2406,
    "(` - x)": 2697,
    "(~ - x)": 3110,
    "` (x)": 1641,
    "~ (x)": 2054,
}
#: Scripts the estimate is known to come out narrow for, apart from their spaces.
NARROW_WITHOUT_SPACES = {"(- x)"}


def _width(script: str) -> int:
    return measure_equation(script, base_unit=1100).width


@pytest.mark.parametrize("script", sorted(set(HANCOM_2022_WIDTHS) - NARROW_WITHOUT_SPACES))
def test_a_script_with_spaces_is_not_narrower_than_hangul_laid_it_out(script: str) -> None:
    assert 0 <= _width(script) - HANCOM_2022_WIDTHS[script] <= 100


@pytest.mark.parametrize(
    ("spaced", "plain", "count"),
    [("a ` + ` b", "a + b", 2), ("32 ` times 4", "32 times 4", 1), ("a ` b", "a b", 1)],
)
def test_a_back_quote_is_an_eighth_of_an_em(spaced: str, plain: str, count: int) -> None:
    assert HANCOM_2022_WIDTHS.get(spaced, 0) - HANCOM_2022_WIDTHS.get(plain, 0) in (0, 137, 274)
    assert abs(_width(spaced) - _width(plain) - count * 137.5) <= 1


@pytest.mark.parametrize(
    ("spaced", "plain", "count"),
    [("a ~ + ~ b", "a + b", 2), ("32 ~ times 4", "32 times 4", 1), ("a ~ b", "a b", 1)],
)
def test_a_tilde_is_half_an_em(spaced: str, plain: str, count: int) -> None:
    assert HANCOM_2022_WIDTHS.get(spaced, 0) - HANCOM_2022_WIDTHS.get(plain, 0) in (0, 550, 1100)
    assert _width(spaced) - _width(plain) == count * 550


@pytest.mark.parametrize("script", ["{} - x", "a = {} - x", "({} - x)", "{} (x)", "f {} (x)", "a {} + b"])
def test_a_back_quote_is_read_as_a_tilde_is(script: str) -> None:
    """Hancom's two widths differ by 413 (550 - 137.5): what follows the space is set the same after either."""
    thin, wide = script.format("`"), script.format("~")
    if thin in HANCOM_2022_WIDTHS:
        assert HANCOM_2022_WIDTHS[wide] - HANCOM_2022_WIDTHS[thin] == 413
    assert abs(_width(wide) - _width(thin) - 412.5) <= 1


def test_the_sign_after_a_space_is_set_as_a_binary_operator() -> None:
    # Hancom: ` - x is 291 wider than - x, more than the 137.5 of the back quote alone.
    assert HANCOM_2022_WIDTHS["` - x"] - HANCOM_2022_WIDTHS["- x"] == 291
    assert _width("` - x") - _width("- x") > 200
    assert _width("(` - x)") - _width("(- x)") > 200
