# SPDX-License-Identifier: Apache-2.0
"""Regression tests for integral fraction/asymmetric limits and literal `left { ... right }` delimiters.

Ground truth verified directly via Hancom Office 2022 (Hwp.exe 12.0.0.4426) COM
`EquationCreate -> SaveAs("HWPX")` across all 7 saved base sizes (700..1600) in
both `HancomEQN` (default) and `HYhwpEQ`.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from hwpx.equation.measure import _measure, _stored_box, measure_equation

FONTS = ("HancomEQN", "HYhwpEQ")


@pytest.mark.parametrize("font", FONTS)
@pytest.mark.parametrize(
    ("base_unit", "script", "expected_h", "expected_bl", "tol_h"),
    [
        # Plain 1-line limits remain 0-HU exact across all sizes
        (700, "int _{1} ^{2} x", 1795, 62, 0),
        (1000, "int _{1} ^{2} x", 2586, 62, 0),
        (1100, "int _{1} ^{2} x", 2800, 62, 0),
        (1200, "int _{1} ^{2} x", 3089, 62, 0),
        (1600, "int _{1} ^{2} x", 4168, 62, 0),
        # Double-fraction limits: previously +593..+1452 HU, now 0-HU exact
        (700, "int _{{pi} over {2}} ^{{3 pi} over {2}} x", 2388, 59, 0),
        (1000, "int _{{pi} over {2}} ^{{3 pi} over {2}} x", 3465, 59, 0),
        (1100, "int _{{pi} over {2}} ^{{3 pi} over {2}} x", 3774, 59, 0),
        (1200, "int _{{pi} over {2}} ^{{3 pi} over {2}} x", 4159, 59, 0),
        (1600, "int _{{pi} over {2}} ^{{3 pi} over {2}} x", 5619, 59, 0),
        # Single-fraction limits: previously +296..+726 HU & -7% baseline, now <= 6 HU & exact baseline
        (700, "int _{{1} over {2}} ^{4} x", 2092, 53, 5),
        (1000, "int _{{1} over {2}} ^{4} x", 3025, 53, 5),
        (1100, "int _{{1} over {2}} ^{4} x", 3287, 53, 5),
        (1100, "int _{1} ^{{3} over {2}} x", 3287, 68, 5),
        (1100, "int _{{1} over {2}} x", 2912, 47, 5),
        (1100, "int ^{{3} over {2}} x", 2912, 76, 5),
        (1200, "int _{{1} over {2}} ^{4} x", 3624, 53, 6),
        (1600, "int _{{1} over {2}} ^{4} x", 4893, 53, 7),
        # Asymmetric limits: inward growth (lower sup / upper sub) must NOT inflate height
        (1100, "int _{x^{2}} ^{y_{1}} x", 2800, 62, 0),
        (1100, "int _{{1} over {x^{2}}} ^{4} x", 3437, 51, 5),
        (1100, "int _{{x^{2}} over {2}} ^{4} x", 3287, 53, 5),
    ],
)
def test_integral_limits_measure_outward_from_script_axis(
    font: str,
    base_unit: int,
    script: str,
    expected_h: int,
    expected_bl: int,
    tol_h: int,
) -> None:
    assert _stored_box(script, base_unit, font) is not None
    got = _measure(script, base_unit, font)
    assert abs(got.height - expected_h) <= tol_h, (font, base_unit, script, got)
    assert abs(got.base_line - expected_bl) <= 1, (font, base_unit, script, got)


@pytest.mark.parametrize(
    ("font", "base_unit", "script", "expected"),
    [
        # Literal `left { ... right }` keeps constant `left_bar` width on both 1-line and fraction rows
        ("HancomEQN", 700, "left { x right }", (1200, 675, 87)),
        ("HancomEQN", 800, "left { x right }", (1200, 825, 84)),
        ("HancomEQN", 900, "left { x right }", (1425, 900, 86)),
        ("HancomEQN", 1000, "left { x right }", (1650, 975, 86)),
        ("HancomEQN", 1100, "left { x right }", (1650, 1125, 85)),
        ("HancomEQN", 1200, "left { x right }", (1875, 1200, 86)),
        ("HancomEQN", 1600, "left { x right }", (2550, 1575, 86)),
        ("HYhwpEQ", 700, "left { x right }", (1200, 675, 87)),
        ("HYhwpEQ", 800, "left { x right }", (1200, 825, 84)),
        ("HYhwpEQ", 900, "left { x right }", (1425, 900, 86)),
        ("HYhwpEQ", 1000, "left { x right }", (1650, 975, 86)),
        ("HYhwpEQ", 1100, "left { x right }", (1650, 1125, 85)),
        ("HYhwpEQ", 1200, "left { x right }", (1875, 1200, 86)),
        ("HYhwpEQ", 1600, "left { x right }", (2625, 1575, 86)),
        ("HancomEQN", 700, "left { {1} over {2} right }", (1475, 1560, 66)),
        ("HancomEQN", 800, "left { {1} over {2} right }", (1550, 1890, 65)),
        ("HancomEQN", 900, "left { {1} over {2} right }", (1800, 2070, 66)),
        ("HancomEQN", 1000, "left { {1} over {2} right }", (2075, 2250, 66)),
        ("HancomEQN", 1100, "left { {1} over {2} right }", (2150, 2580, 65)),
        ("HancomEQN", 1200, "left { {1} over {2} right }", (2400, 2760, 66)),
        ("HancomEQN", 1600, "left { {1} over {2} right }", (3275, 3630, 66)),
        ("HYhwpEQ", 700, "left { {1} over {2} right }", (1475, 1560, 66)),
        ("HYhwpEQ", 800, "left { {1} over {2} right }", (1550, 1890, 65)),
        ("HYhwpEQ", 900, "left { {1} over {2} right }", (1800, 2070, 66)),
        ("HYhwpEQ", 1000, "left { {1} over {2} right }", (2075, 2250, 66)),
        ("HYhwpEQ", 1100, "left { {1} over {2} right }", (2150, 2580, 65)),
        ("HYhwpEQ", 1200, "left { {1} over {2} right }", (2400, 2760, 66)),
        ("HYhwpEQ", 1600, "left { {1} over {2} right }", (3275, 3630, 66)),
    ],
)
def test_literal_curly_braces_use_saved_box_not_fallback(
    font: str,
    base_unit: int,
    script: str,
    expected: tuple[int, int, int],
) -> None:
    assert _stored_box(script, base_unit, font) is not None
    got = _measure(script, base_unit, font)
    assert (got.width, got.height, got.base_line) == expected


def test_public_measure_equation_covers_both_fixes() -> None:
    assert tuple(measure_equation("left { {1} over {2} right }", base_unit=1100)) == (2150, 2580, 65)
    got_int = measure_equation("int _{{pi} over {2}} ^{{3 pi} over {2}} x", base_unit=1100)
    assert (got_int.width, got_int.height, got_int.base_line) == (3065, 3774, 59)


_HANCOM_2024 = json.loads(
    (Path(__file__).parent / "data" / "equation_hancom_2024_issue_1072.json").read_text(encoding="utf-8")
)["equations"]


@pytest.mark.parametrize("font", FONTS)
@pytest.mark.parametrize("row", _HANCOM_2024, ids=lambda row: row["script"])
def test_heights_match_hangul_2024(row: dict, font: str) -> None:
    """Also a fraction in a fraction as a limit, which does not go past the height of the fraction rule."""
    for base_unit, (_width, height, base_line) in row[font].items():
        got = _measure(row["script"], int(base_unit), font)
        assert abs(got.height - height) <= 7, (base_unit, got)
        assert abs(got.base_line - base_line) <= 1, (base_unit, got)


@pytest.mark.parametrize("font", FONTS)
@pytest.mark.parametrize(
    ("script", "base_unit"),
    [
        ("x ^{sum _{1} ^{2} y}", 1100),
        ("sum _{sum _{1} ^{2} x} ^{3} x", 1100),
        ("int _{x ^{sum _{1} ^{2} y}} x", 1100),
        ("int _{1} ^{2} x ^{sum _{1} ^{2} y}", 1100),
    ],
)
def test_unmeasured_script_sums_keep_estimate(font: str, script: str, base_unit: int) -> None:
    """Only a ``sum``/``prod`` at level 1 in an integral's limit uses ``_SCRIPT_SUMS``."""
    saved = _stored_box(script, base_unit, font)
    assert saved is not None
    assert saved[2] is None


_SUMS_IN_LIMITS = json.loads(
    (Path(__file__).parent / "data" / "equation_hancom_2024_issue_1077.json").read_text(encoding="utf-8")
)["equations"]


@pytest.mark.parametrize("font", FONTS)
@pytest.mark.parametrize("row", _SUMS_IN_LIMITS, ids=lambda row: row["script"])
def test_sums_in_integral_limits_match_hangul_2024(row: dict, font: str) -> None:
    """Either limit or both, ``prod``, with or without limits of its own, in a fraction, root or bracket."""
    for base_unit, (height, base_line) in row["boxes"].items():
        saved = _stored_box(row["script"], int(base_unit), font)
        assert saved is not None and saved[2] is not None, base_unit
        got = _measure(row["script"], int(base_unit), font)
        assert abs(got.height - height) <= 7, (base_unit, got)
        assert abs(got.base_line - base_line) <= 1, (base_unit, got)
