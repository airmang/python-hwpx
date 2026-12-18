# SPDX-License-Identifier: Apache-2.0
"""Equation boxes against what Hangul 2024 (Windows) saved, for issues 1014 and 973.

``tests/data/equation_hancom_2024_issue_1014_973.json`` holds 14,696 boxes
measured on 2026-12-18 (see its description): every script of the earlier data
files at base sizes 700 and 1600, every glyph of the width table alone at the
sizes scripts are drawn at, two primes written together, scripts three and four
deep, and a few scripts at ten more sizes.

What they pin:

* two primes written together are one double prime, narrower than two primes;
* a script of a script of a script gets Hangul's width, and its height within 2 HWPUNIT;
* base sizes 700 and 1600 are covered like 800 to 1200;
* whatever the rules do not follow keeps the estimate instead of a wrong "saved" box.
"""
from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

import pytest

from hwpx.equation.measure import (
    _DOUBLE_PRIME_WIDTHS,
    _SAVED_KEYS,
    _SAVED_SIZES,
    _SAVED_WIDTHS,
    _measure,
    _stored_box,
    _stored_width,
    _with_double_primes,
    measure_equation,
)

DATA = json.loads(
    (Path(__file__).parent / "data" / "equation_hancom_2024_issue_1014_973.json").read_text(encoding="utf-8")
)
RESULTS = DATA["results"]
FONTS = ("HancomEQN", "HYhwpEQ")
#: The sizes whose rows of the width table came from this data: the two base sizes, their scripts, and the
#: third level of every base size.
NEW_SIZES = (700, 476, 324, 220, 1600, 1088, 740, 503, 252, 283, 314, 346, 377)
#: Columns of the table that are differences of two measurements, not a script measured alone.
DERIVED = ("sqrt_sign", "left_bar", "left_open", "right_close", "accent_min", "int_lower_at")


def _rows(font: str):
    for item in RESULTS:
        for base_unit, box in item[font].items():
            yield item["script"], item["group"], int(base_unit), box


def _saved(script: str, font: str = "HancomEQN") -> dict[int, list[int]]:
    """Every box Hangul saved for *script* in *font*, by base size."""
    boxes: dict[int, list[int]] = {}
    for item in RESULTS:
        if item["script"] == script:
            boxes.update({int(base_unit): box for base_unit, box in item[font].items()})
    return boxes


def test_the_data_is_what_its_description_says() -> None:
    assert len(RESULTS) == 1839
    assert sum(len(item[font]) for item in RESULTS for font in FONTS) == 14696
    assert Counter(item["group"] for item in RESULTS) == {
        "all-scripts-700-1600": 1465, "glyph-rows": 275, "deep-scripts": 47, "primes": 37, "other-sizes": 15,
    }
    assert not any("errors" in item for item in RESULTS)


@pytest.mark.parametrize(("font", "covered"), [("HancomEQN", 3986), ("HYhwpEQ", 3990)])
def test_every_width_the_rules_cover_is_the_one_hangul_saved(font: str, covered: int) -> None:
    different = []
    count = 0
    for script, _group, base_unit, box in _rows(font):
        width = _stored_width(script, base_unit, font)
        if width is None:
            continue
        count += 1
        if width != box[0]:
            different.append((script, base_unit, box[0], width))
    assert different == []
    # Of 7,348. ``dot {x}`` and its kin at 1600 are the four HancomEQN leaves to the estimate.
    assert count == covered


@pytest.mark.parametrize("font", FONTS)
def test_heights_and_baselines(font: str) -> None:
    heights, baselines = Counter(), Counter()
    for script, _group, base_unit, box in _rows(font):
        saved = _stored_box(script, base_unit, font)
        if saved is None or saved[2] is None:
            continue
        measured = _measure(script, base_unit, font)
        heights[measured.height - box[1]] += 1
        baselines[measured.base_line - box[2]] += 1
        # A root sign over something with a script is drawn a little lower than its parts add up to: 10
        # at 1600, where the sign was saved 230 above what it covers, not 0.15 of the size.
        assert abs(measured.height - box[1]) <= (10 if "sqrt" in script else 2), (script, base_unit, box, measured)
    assert heights[0] >= 3480 and sum(heights.values()) - heights[0] <= 224
    assert set(baselines) <= {-1, 0, 1}
    assert baselines[0] >= 3440


@pytest.mark.parametrize("font", FONTS)
def test_the_new_rows_of_the_table_are_the_measured_glyphs(font: str) -> None:
    for size in NEW_SIZES:
        row = dict(zip(_SAVED_KEYS, _SAVED_WIDTHS[(font, size)]))
        for key, width in row.items():
            if key in DERIVED or (size in (700, 1600) and key in ("Lim", "sum", "oint", "dint")):
                continue
            assert width == _saved(key, font)[size][0], (font, size, key)
    for size in (700, 1600):
        row = dict(zip(_SAVED_KEYS, _SAVED_WIDTHS[(font, size)]))
        x = _saved("x", font)[size][0]
        assert row["sqrt_sign"] == _saved("sqrt {x}", font)[size][0] - x
        assert row["left_open"] == _saved("left ( x right .", font)[size][0] - x
        assert row["right_close"] == _saved("left . x right )", font)[size][0] - x
        assert 2 * row["left_bar"] == _saved("left | x right |", font)[size][0] - x
        assert 2 * row["lbrace"] == _saved("left lbrace x right rbrace", font)[size][0] - x
        assert row["accent_min"] == _saved("hat {x}", font)[size][0]
        for key in ("Lim", "sum", "oint", "dint"):
            assert row[key] == _saved(f"{key} x", font)[size][0] - x


def test_base_sizes_700_and_1600_are_followed() -> None:
    assert set(_SAVED_SIZES) == {700, 800, 900, 1000, 1100, 1200, 1600}
    for script in ("a + b", "{a} over {b}", "sum _{k = 1} ^{n} k", "int _{0} ^{1} x", "sqrt {x}"):
        for base_unit in (700, 1600):
            assert tuple(measure_equation(script, base_unit=base_unit))[:2] == tuple(
                _saved(script)[base_unit][:2]
            ), (script, base_unit)
    # A relation inside a script: 231 on each side at 1600, where 0.14 of the size is 224.
    assert _stored_width("x _{n = n}", 1600, "HancomEQN") == _saved("x _{n = n}")[1600][0] == 3387
    # ``dot {x}`` is as wide as ``x`` at 1600 although ``hat {x}`` is wider: not followed there.
    assert _saved("dot {x}")[1600][0] == _saved("x")[1600][0] == 900 < _saved("hat {x}")[1600][0]
    assert _stored_width("dot {x}", 1600, "HancomEQN") is None
    assert _stored_width("hat {x}", 1600, "HancomEQN") == 975


# --- issue 1014: two primes written together -------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("script", "box"),
    [
        ("f ' ( x )", (2404, 1125, 85)),
        ("f ' ' ( x )", (2704, 1125, 85)),  # set apart: two primes
        ("f '' ( x )", (2554, 1125, 85)),  # together: one double prime, 150 narrower
        ("f''(x)", (2554, 1125, 85)),
        ("f ″ ( x )", (2554, 1125, 85)),
        ("f ''' ( x )", (2854, 1125, 85)),  # a double prime and a prime
        ("f '''' ( x )", (3004, 1125, 85)),  # two double primes
        ("f '' '' ( x )", (3004, 1125, 85)),
        ("y''+y'=0", (4745, 1125, 85)),
        ("''", (450, 1125, 85)),
        ("x ^ {''}", (900, 1313, 87)),
    ],
)
def test_two_primes_together_are_one_double_prime(script: str, box: tuple[int, int, int]) -> None:
    assert tuple(_saved(script)[1100]) == box
    assert tuple(measure_equation(script, base_unit=1100)) == box


def test_double_primes_are_paired_from_the_left_outside_quoted_text() -> None:
    assert _with_double_primes("f''") == "f″"
    assert _with_double_primes("f'''") == "f″'"
    assert _with_double_primes("f''''") == "f″″"
    assert _with_double_primes("f ' '") == "f ' '"
    assert _with_double_primes("\"a''b\" ''") == "\"a''b\" ″"
    for font in FONTS:
        assert _DOUBLE_PRIME_WIDTHS[font] == {size: box[0] for size, box in _saved("''", font).items()}
        assert _saved("″", font) == _saved("''", font)
    # What was not checked keeps the estimate: a prime in quoted text, and a script on a prime.
    assert _stored_width("\"''\"", 1100, "HancomEQN") is None
    assert _stored_width("f '' ^ {2}", 1100, "HancomEQN") is None


# --- issue 1014: scripts three deep ----------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "script",
    [
        "a ^ {2 ^ {2 ^ {2}}}", "a _ {n _ {1 _ {2}}}", "x ^ {x ^ {x ^ {x}}}", "x _ {x _ {x _ {x}}}",
        "e ^ {x ^ {2 ^ {n}}}", "a ^ {b _ {c ^ {d}}}", "a _ {b ^ {c _ {d}}}", "a ^ {2 ^ {2 ^ {2}}} + b",
        "x ^ {y ^ {z ^ {w + 1}}}", "x ^ {y ^ {z ^ {alpha}}}", "2 ^ {2 ^ {2 ^ {x + y}}}",
        "a ^ {1 ^ {2 ^ {3}}} _ {4}", "a _ {i _ {j _ {k}}} ^ {2}",  # both scripts: the superscript decides
        "a ^ {` ^ {`}}", "a _ {` _ {`}}", "a ^ {` ^ {` ^ {`}}}", "left ( a _ {` n} right ) _ {` _ {`}}",
        "~ ^ {2}", "{x ^ {2 ^ {2 ^ {2}}}} over {y}",
    ],
)
def test_a_script_three_deep_gets_hanguls_box(script: str) -> None:
    for font in FONTS:
        for base_unit, box in _saved(script, font).items():
            measured = _measure(script, base_unit, font)
            assert _stored_width(script, base_unit, font) == box[0], (font, base_unit)
            assert measured.width == box[0]
            assert abs(measured.height - box[1]) <= 2, (font, base_unit, box, measured)
            assert abs(measured.base_line - box[2]) <= 1, (font, base_unit, box, measured)


@pytest.mark.parametrize(
    "script",
    [
        "a ^ {2 ^ {2 ^ {2 ^ {2}}}}",  # four deep: no glyph was measured that small
        "A ^ {B ^ {C ^ {D}}}",  # a capital's lean two scripts in was saved a few units off the rule
        "a ^ {( b ^ {( c ^ {( d )})})}",  # so was the gap beside a bracket three scripts in
    ],
)
def test_what_was_saved_by_no_rule_found_keeps_the_estimate(script: str) -> None:
    assert _saved(script)
    for base_unit in _saved(script):
        assert _stored_width(script, base_unit, "HancomEQN") is None
        assert measure_equation(script, base_unit=base_unit).width > 0


def test_a_script_followed_by_more_in_its_row_is_a_plain_one() -> None:
    # ``a ^{( b ^{2} )}``: the row does not end with the inner script, and was saved like ``a ^{b _{c}}``.
    assert _saved("a ^ {( b ^ {( c ^ {( d )})})}")[1100][1] == _saved("a ^ {b _ {c ^ {d}}}")[1100][1] == 1576
    assert measure_equation("a ^ {( b ^ {2} )}", base_unit=1100).height < measure_equation(
        "a ^ {b ^ {2}}", base_unit=1100
    ).height


# --- issue 973 -----------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("script", ["a", "W", "omega", "alpha", "f circ f", "12345"])
def test_hancomeqn_advances_across_the_size_sweep(script: str) -> None:
    for font in FONTS:
        boxes = next(item[font] for item in RESULTS if item["group"] == "other-sizes" and item["script"] == script)
        assert {int(size) for size in boxes} == {500, 600, 700, 1300, 1400, 1500, 1600, 1800, 2000, 2400}
        for size, box in boxes.items():
            assert tuple(_measure(script, int(size), font)) == tuple(box), (font, size)
    # Only the glyphs measured there: anything else at such a size keeps the estimate.
    assert _stored_width("a + b", 2400, "HancomEQN") is None


def test_a_word_right_after_a_script_sign_is_the_whole_script() -> None:
    # The key ``int_lower_at`` of the width table was measured as a script too.
    for font in FONTS:
        for base_unit in (700, 1600):
            assert _stored_width("int_lower_at", base_unit, font) == _saved("int_lower_at", font)[base_unit][0]
    assert _stored_width("x_ab", 1100, "HancomEQN") == _stored_width("x _{a b}", 1100, "HancomEQN")


def test_signs_saved_in_a_higher_box_keep_the_estimated_height() -> None:
    assert _saved("parallel")[700][1] == 825 > _saved("a")[700][1]
    for script, font in (("parallel", "HancomEQN"), ("parallel", "HYhwpEQ"), ("dagger", "HYhwpEQ"), ("ni", "HYhwpEQ")):
        saved = _stored_box(script, 700, font)
        assert saved is not None and saved[0] == _saved(script, font)[700][0] and saved[2] is None
