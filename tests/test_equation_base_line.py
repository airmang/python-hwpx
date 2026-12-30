# SPDX-License-Identifier: Apache-2.0
"""Creation-time baseline from the stored Hancom EquationType box (#1076)."""

from __future__ import annotations

from datetime import datetime, timezone
from functools import partial
from io import BytesIO
from zipfile import ZipFile

import pytest
from lxml import etree

from hwpx import HwpxDocument
from hwpx.equation.measure import measure_equation
from hwpx.errors import HwpxValueError
from hwpx.oxml.namespaces import HP

NOW = datetime(2026, 1, 1, tzinfo=timezone.utc)
SCRIPT = "{a} over {b}"


@pytest.mark.parametrize("entry_point", ["paragraph", "shapes"])
def test_explicit_box_and_baseline_round_trip(entry_point):
    doc = HwpxDocument.new(now=NOW)
    paragraph = doc.add_paragraph("수식 앞 ")
    cache = etree.SubElement(paragraph.element, f"{HP}linesegarray")
    add_equation = paragraph.add_equation
    if entry_point == "shapes":
        add_equation = partial(doc.shapes.add_equation, paragraph=paragraph)

    add_equation(SCRIPT, width=5700, height=3180, base_line=72, font_size=11.0, font="HYhwpEQ")
    assert cache.getparent() is None
    paragraph.add_run(" 수식 사이 ")
    add_equation("x")
    paragraph.add_run(" 수식 뒤")

    measured = measure_equation("x")
    expected = [(5700, 3180, 72), (measured.width, measured.height, measured.base_line)]
    output = BytesIO()
    doc.save(output)
    with ZipFile(output) as package:
        section = etree.fromstring(package.read("Contents/section0.xml"))
    equations = list(section.iter(f"{HP}equation"))
    assert [
        (eq.find(f"{HP}sz").get("width"), eq.find(f"{HP}sz").get("height"), eq.get("baseLine"))
        for eq in equations
    ] == [tuple(map(str, size)) for size in expected]
    assert (equations[0].get("font"), equations[0].get("baseUnit")) == ("HYhwpEQ", "1100")
    body = equations[0].getparent().getparent().iter(f"{HP}t", f"{HP}script")
    assert [node.text for node in body] == ["수식 앞 ", SCRIPT, " 수식 사이 ", "x", " 수식 뒤"]

    output.seek(0)
    with HwpxDocument.open(output) as reopened:
        assert [(eq.width, eq.height, eq.base_line) for eq in reopened.shapes.equations] == expected
        assert [eq.script for eq in reopened.shapes.equations] == [SCRIPT, "x"]
        assert reopened.shapes.equations[0].font_size == 11.0
        assert reopened.shapes.equations[0].font == "HYhwpEQ"
        assert reopened.shapes.equations[0].paragraph.text == "수식 앞  수식 사이  수식 뒤"


@pytest.mark.parametrize("entry_point", ["paragraph", "shapes"])
@pytest.mark.parametrize("value", [-1, 101, 2**32, False, True, 72.0, "72"])
def test_invalid_baseline_leaves_document_unchanged(entry_point, value):
    doc = HwpxDocument.new(now=NOW)
    paragraph = doc.add_paragraph("본문")
    section = paragraph.section
    cache = etree.SubElement(paragraph.element, f"{HP}linesegarray")
    before = doc.to_bytes()
    xml = etree.tostring(section.element)
    dirty = section.dirty
    add_equation = paragraph.add_equation if entry_point == "paragraph" else doc.shapes.add_equation

    with pytest.raises(HwpxValueError) as caught:
        add_equation(SCRIPT, base_line=value)

    assert caught.value.code == "shape-equation-base-line-value"
    assert etree.tostring(section.element) == xml
    assert section.dirty == dirty
    assert cache.getparent() is paragraph.element
    assert doc.to_bytes() == before


@pytest.mark.parametrize(
    ("size", "base_line"), [({}, 0), ({}, 100), ({"width": 5700}, 72), ({"height": 3180}, 72)],
)
def test_baseline_is_independent_of_partial_or_measured_size(size, base_line):
    doc = HwpxDocument.new(now=NOW)
    measured = measure_equation(SCRIPT)
    eq = doc.shapes.add_equation(SCRIPT, base_line=base_line, **size)
    assert (eq.width, eq.height) == (size.get("width", measured.width), size.get("height", measured.height))
    assert eq.base_line == base_line
    assert eq.element.get("baseLine") == str(base_line)


@pytest.mark.parametrize("entry_point", ["paragraph", "shapes"])
def test_int_subclass_is_stored_as_its_number(entry_point):
    class Percent(int):
        def __str__(self) -> str:
            return f"{int(self)}%"

    doc = HwpxDocument.new(now=NOW)
    add_equation = doc.add_paragraph("").add_equation if entry_point == "paragraph" else doc.shapes.add_equation
    eq = add_equation(SCRIPT, base_line=Percent(72))
    assert eq.element.get("baseLine") == "72"
    assert eq.base_line == 72


@pytest.mark.parametrize("size", [{}, {"width": 5700}, {"width": 5700, "height": 3180}])
def test_omitted_baseline_uses_measurement_and_matches_explicit_none(size):
    with HwpxDocument.new(now=NOW, seed=7) as omitted, HwpxDocument.new(now=NOW, seed=7) as explicit:
        default_eq = omitted.shapes.add_equation(SCRIPT, **size)
        explicit.shapes.add_equation(SCRIPT, base_line=None, **size)
        assert default_eq.base_line == measure_equation(SCRIPT).base_line
        assert omitted.to_bytes() == explicit.to_bytes()


@pytest.mark.parametrize("attribute", ["script", "font_size", "font"])
def test_later_equation_edits(attribute):
    doc = HwpxDocument.new(now=NOW)
    eq = doc.shapes.add_equation(SCRIPT, width=5700, height=3180, base_line=72)
    cache = etree.SubElement(eq.paragraph.element, f"{HP}linesegarray")

    if attribute == "font":
        eq.font = "HYhwpEQ"
        assert (eq.width, eq.height, eq.base_line) == (5700, 3180, 72)
    else:
        if attribute == "script":
            eq.script = "x"
        else:
            eq.font_size = 12.0
        measured = measure_equation(eq.script, base_unit=round(eq.font_size * 100))
        assert measured.base_line != 72
        assert (eq.width, eq.height, eq.base_line) == (measured.width, measured.height, measured.base_line)
    assert cache.getparent() is None
