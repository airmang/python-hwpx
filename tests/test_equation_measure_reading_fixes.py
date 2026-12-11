# SPDX-License-Identifier: Apache-2.0
"""The size estimate reads scripts as the converter does, and ``%`` is wide.

A box narrower than Hangul needs lets the next characters overlap the equation.
Hangul saved ``95%`` 1650 wide at baseUnit 900 (36 public equations) where it
saved ``95`` 900 wide; the estimate used to give 1307.
"""
from __future__ import annotations

import pytest

from hwpx.equation import eqedit_to_latex, estimate_equation_size
from hwpx.equation.measure import _measure, measure_equation
from hwpx.errors import HwpxValueError


def test_percent_is_as_wide_as_hangul_saved_it() -> None:
    # 1650 at 900 is the HYhwpEQ box, the font of those documents; HancomEQN's is 1575 (Hangul 2024, issue 973).
    assert _measure("95%", 900, "HYhwpEQ").width == 1650
    assert measure_equation("95%", base_unit=900).width == 1575
    # 2361 is the HYhwpEQ box; in HancomEQN the percent sign is 75 narrower (Hangul 2024 saved 2286).
    assert _measure("95``%`", 1100, "HYhwpEQ").width == 2361
    assert measure_equation("95``%`", base_unit=1100).width == 2286
    assert measure_equation('"80%"', base_unit=1000).width > measure_equation('"80"', base_unit=1000).width + 700


def test_root_without_of_is_measured_as_a_square_root() -> None:
    assert _measure("root5", 900, "HYhwpEQ").width == 1503  # Hangul 2024 saved ``sqrt 5`` so; 1203 in HancomEQN
    assert measure_equation("root5", base_unit=900).width == 1203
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


# --- #944: Hancom 2022 (Windows, 12.0.0.4426) saved widths and drew glyphs for these ---------------------------


def test_rm_stays_on_past_a_closing_brace_as_the_converter_reads_it() -> None:
    # Hancom saved ``{rm A} B`` as wide as ``rm A B`` (1500) and drew the B upright; ``it`` ends it (1575).
    # Those are HYhwpEQ boxes. In HancomEQN an italic B is as wide as an upright one, so ``it`` adds nothing there.
    def width(script: str) -> int:
        return _measure(script, 1100, "HYhwpEQ").width

    upright = width("rm A B")
    assert upright == 1500
    assert width("{rm A} B") == upright
    assert width("rm {A} B") == upright
    assert width("{{rm A}} B") == upright
    assert width("{rm A} it B") == width("rm {A} it B") == 1575
    assert measure_equation("{rm A} it B").width == measure_equation("rm {A} it B").width == measure_equation("rm A B").width
    assert eqedit_to_latex("{rm A} B") == r"{\mathrm{A}} \mathrm{B}"
    for script, hancom in (("rm A B", 1500), ("rm {A} B", 1500), ("{rm A} B", 1500), ("rm {A} it B", 1575)):
        assert measure_equation(script, base_unit=1100).width >= hancom, script


@pytest.mark.parametrize("reason, script", [("too-deep", "{" * 200 + "a" + "}" * 200), ("too-long", "a " * 40000)])
def test_a_copied_or_pickled_estimate_keeps_why_it_is_one(reason: str, script: str) -> None:
    import copy
    import pickle

    size = measure_equation(script)
    assert size.fallback == reason
    for same in (pickle.loads(pickle.dumps(size)), copy.copy(size), copy.deepcopy(size)):
        assert (same, same.fallback, same.estimated) == (size, reason, True)
        assert repr(same) == repr(size)
    measured = pickle.loads(pickle.dumps(measure_equation("a+b")))
    assert (measured.fallback, measured.estimated) == (None, False)


def test_rm_stays_on_past_a_matrix_a_fraction_and_a_root() -> None:
    # Hangul 2024 (13.0.0.653, HancomEQN, baseUnit 1100): an upright x is 75 wider than an italic one, and
    # each x after the ``rm`` was, wherever the ``rm`` sat.
    for script, plain, hancom in (
        ("{rm x} x", "{x} x", 1350),
        ("{{rm x}} x", "{{x}} x", 1350),
        ("matrix{rm x & x} x", "matrix{x & x} x", 2245),
        ("{x} over {rm x} x", "{x} over {x} x", 1900),
        ("sqrt {rm x} x", "sqrt {x} x", 2212),
        ("{rm x} _{2} x", "{x} _{2} x", 1800),
    ):
        width = measure_equation(script, base_unit=1100).width
        assert width >= hancom, script
        assert width > measure_equation(plain, base_unit=1100).width, script
    assert measure_equation("matrix{rm x & x} x").width == measure_equation("rm matrix{x & x} x").width
    assert measure_equation("sqrt {rm x} x").width == measure_equation("rm sqrt {x} x").width
    assert measure_equation("{rm x} it x").width < measure_equation("{rm x} x").width


FUNCTION_NAMES = sorted(
    "sin cos tan cot sec csc sinh cosh tanh arcsin arccos arctan log ln lg exp det dim gcd max min mod".split()
)


@pytest.mark.parametrize("name", FUNCTION_NAMES)
def test_a_function_name_is_one_in_lower_case_only(name: str) -> None:
    # Hangul 2022 and 2024 saved ``Sin x`` and ``SIN x`` as wide as ``S i n x`` and ``S I N x`` (italic
    # letters in the PDF), for every one of these names.
    from hwpx.equation.tokens import FUNCTIONS

    assert eqedit_to_latex(f"{name} x") == f"{FUNCTIONS[name]} x"
    for cased in (name.title(), name.upper()):
        assert eqedit_to_latex(f"{cased} x") == f"{cased} x"
        assert eqedit_to_latex(f"{cased}x") == f"{cased}x"
        spaced = " ".join(cased)
        assert measure_equation(f"{cased} x").width == measure_equation(f"{spaced} x").width


def test_other_keywords_still_ignore_case_and_rm_too() -> None:
    assert measure_equation("SIN x", base_unit=1100).width >= 2400  # was 2222, the width of ``sin x``
    assert measure_equation("Sin x", base_unit=1100).width >= 2175
    for cased, name in (("Times", "times"), ("ANGLE", "angle"), ("In", "in"), ("SUM", "sum"), ("Sqrt", "sqrt")):
        assert eqedit_to_latex(f"a {cased} b") == eqedit_to_latex(f"a {name} b")
        assert measure_equation(f"a {cased} b") == measure_equation(f"a {name} b")
    assert eqedit_to_latex("a OVER b") == eqedit_to_latex("a over b")
    assert eqedit_to_latex("RM A") == eqedit_to_latex("Rm A") == r"\mathrm{A}"
    # ``Lim`` is the limit; ``LIM`` was saved as wide as ``L I M``.
    assert eqedit_to_latex("Lim _{x} y") == eqedit_to_latex("lim _{x} y")
    for capitals in ("LIM", "LIMSUP", "LIMINF"):
        assert eqedit_to_latex(f"{capitals} x") == f"{capitals} x"
        assert measure_equation(f"{capitals} x").width == measure_equation(" ".join(capitals) + " x").width


# --- #957: widths Hangul 2024 (13.0.0.653, HancomEQN) saved at baseUnit 1100 -----------------------------------

# letter: (italic, upright) -- each letter alone; ``c c`` was saved twice as wide and ``c x`` 600 wider.
LETTERS = {
    "A": (825, 825), "B": (750, 750), "C": (675, 675), "D": (750, 750), "E": (675, 750), "F": (675, 675),
    "G": (750, 750), "H": (825, 825), "I": (375, 375), "J": (450, 450), "K": (825, 825), "L": (675, 675),
    "M": (975, 975), "N": (825, 825), "O": (750, 750), "P": (675, 675), "Q": (750, 750), "R": (750, 750),
    "S": (600, 600), "T": (825, 825), "U": (750, 825), "V": (825, 825), "W": (1050, 1050), "X": (750, 825),
    "Y": (750, 825), "Z": (600, 675), "a": (525, 525), "b": (450, 600), "c": (450, 525), "d": (600, 600),
    "e": (450, 525), "f": (600, 450), "g": (450, 600), "h": (525, 600), "i": (375, 300), "j": (450, 225),
    "k": (525, 600), "l": (300, 300), "m": (825, 900), "n": (600, 600), "o": (450, 525), "p": (525, 600),
    "q": (450, 600), "r": (450, 450), "s": (450, 450), "t": (375, 375), "u": (600, 600), "v": (450, 600),
    "w": (750, 825), "x": (600, 675), "y": (525, 600), "z": (450, 525),
}


@pytest.mark.parametrize("letter", LETTERS)
def test_no_run_of_a_letter_is_narrower_than_hangul_saved_it(letter: str) -> None:
    italic, upright = LETTERS[letter]
    for count in (1, 2, 40):
        run = " ".join([letter] * count)
        assert measure_equation(run, base_unit=1100).width >= italic * count, run
        assert measure_equation("rm " + run, base_unit=1100).width >= upright * count, run


@pytest.mark.parametrize(("script", "hangul"), [
    ("L G x", 2025), ("L O G x", 2775), ("L N x", 2100), ("E X P x", 2850), ("G C D x", 2775), ("L I M x", 2625),
    ("A B C x", 2850), ("LG x", 2025), ("LOG x", 2775), ("LN x", 2100), ("Lg x", 1725), ("Ln x", 1875),
    ("Log x", 2175), ("Gcd x", 2400), ("LIM", 2025), ("LIMSUP x", 4650), ("LIMINF x", 4500),
    ("lim", 1950), ("lim x", 2550), ("lim _{x} y", 2475), ("lim _{x -> 0} f(x)", 4054),
    ("lim from{x -> 0} f(x)", 4054), ("liminf x", 3600), ("limsup x", 1950),
    ("Lim", 2475), ("Lim x", 3075), ("rm Lim x", 3150), ("Lim _{x} y", 3000), ("Lim _{x -> 0} f(x)", 4579),
    ("Lim from{x -> 0} f(x)", 4579), ("Limsup x", 2475),
    ("max _{x} y", 3075), ("Max _{x} y", 3075), ("min _{x} y", 2775),
    ("log x", 2025), ("ln x", 1500), ("lg x", 1500), ("exp x", 2400), ("gcd x", 2325),
])
def test_words_are_not_narrower_than_hangul_saved_them(script: str, hangul: int) -> None:
    assert measure_equation(script, base_unit=1100).width >= hangul


def test_exp_with_a_capital_is_not_narrower_than_hangul_saved_it() -> None:
    # Hangul reads ``Exp``, ``EXP`` and the letters set apart as the function and draws them upright as spelled:
    # an upright E, x and p are 10, 9 and 8 pixels of 75 where the italic ones are 9, 8 and 7 (#957).
    assert measure_equation("Exp x", base_unit=1100).width == 2625
    assert measure_equation("E x p x", base_unit=1100).width == 2625
    assert measure_equation("EXP x", base_unit=1100).width == 2850


def test_lim_with_a_capital_is_wider_and_reads_as_the_same_limit() -> None:
    assert measure_equation("Lim x").width > measure_equation("lim x").width
    assert measure_equation("Limx").width == measure_equation("Lim x").width
    assert measure_equation("Lim _{x} y").height == measure_equation("lim _{x} y").height
    assert eqedit_to_latex("Lim _{x -> 0} f(x)") == eqedit_to_latex("lim _{x -> 0} f(x)")
