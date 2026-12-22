# SPDX-License-Identifier: Apache-2.0
"""The save checks read a table-heavy part with less work and say what they said before (#1048)."""

from __future__ import annotations

import gc
import weakref

import pytest
from lxml import etree

from hwpx.document import HwpxDocument
from hwpx.errors import HwpxValueError
from hwpx.opc import package as package_module
from hwpx.opc import security
from hwpx.opc.security import HwpxSecurityError, guard_xml_depth
from hwpx.opc.xml_utils import parse_xml
from hwpx.oxml import body
from hwpx.oxml.common import GenericElement
from hwpx.oxml.parser import check_section_xml, parse_section_xml
from hwpx.oxml.section import HwpxOxmlSection
from hwpx.oxml.table_sizes import _cells, _lxml_cells, guard_table_grids
from hwpx.tools.package_validator import validate_editor_open_safety

_NAMESPACES = (
    'xmlns:hs="http://www.hancom.co.kr/hwpml/2011/section" xmlns:hp="http://www.hancom.co.kr/hwpml/2011/paragraph"'
)


def _section(content: str) -> bytes:
    return f"<hs:sec {_NAMESPACES}>{content}</hs:sec>".encode()


def _in_cell(content: str) -> str:
    return (
        "<hp:p><hp:run><hp:tbl><hp:tr><hp:tc><hp:subList><hp:p><hp:run>"
        f"{content}</hp:run></hp:p></hp:subList></hp:tc></hp:tr></hp:tbl></hp:run></hp:p>"
    )


@pytest.mark.parametrize(
    "content",
    [
        '<hp:p id="x"/>',
        '<hp:p pageBreak="maybe"/>',
        '<hp:p><hp:run charPrIDRef="x"/></hp:p>',
        '<hp:p><hp:linesegarray><hp:lineseg textpos="x"/></hp:linesegarray></hp:p>',
        _in_cell('<hp:label topmargin="x"/>'),
        _in_cell('<hp:rect><hp:linesegarray><hp:lineseg textpos="x"/></hp:linesegarray></hp:rect>'),
        '<hp:p id="1"/><hp:p id="first"/><hp:p id="second"/>',
    ],
)
def test_the_check_raises_what_building_the_model_raises(content: str) -> None:
    with pytest.raises(ValueError) as built:
        parse_section_xml(_section(content))
    with pytest.raises(ValueError) as checked:
        check_section_xml(_section(content))
    assert (type(checked.value), str(checked.value)) == (type(built.value), str(built.value))


def test_the_check_passes_what_the_model_reads_and_refuses_another_root() -> None:
    check_section_xml(_section(_in_cell("<hp:t>글</hp:t><!-- 주석 --><hp:rect/>") + "<hp:other/>"))
    with pytest.raises(ValueError, match="Expected <sec> root element"):
        check_section_xml(b"<other/>")


def test_every_name_with_a_model_is_listed_and_the_rest_stay_generic() -> None:
    for name in body._PRESERVED_WITH_A_MODEL:
        assert not isinstance(body.parse_preserved_element(etree.Element(name)), GenericElement), name
    node = etree.fromstring('<a k="v">글<b/><!-- c --></a>')
    model = body.parse_preserved_element(node)
    assert model == GenericElement(
        name="a", tag="a", attributes={"k": "v"},
        children=[GenericElement(name="b", tag="b"), body.CommentElement(kind="comment", text=" c ")], text="글",
    )


@pytest.mark.parametrize("leaf", ["<x/>", "<!-- c -->", "<?pi x?>"])
def test_the_depth_limit_counts_comments_and_instructions_but_not_text(leaf: str) -> None:
    root = etree.fromstring(f"<r><a>글{leaf}</a></r>")
    guard_xml_depth(root, max_depth=3)
    with pytest.raises(HwpxSecurityError, match="3 > 2"):
        guard_xml_depth(root, max_depth=2)
    guard_xml_depth(etree.fromstring("<r><a>글</a></r>"), max_depth=2)
    guard_xml_depth(root[0], max_depth=2)  # counted from the element given, not from its document


def test_the_depth_limit_holds_when_libxml2_will_not_answer(monkeypatch) -> None:
    def refuse(_root: object) -> bool:
        raise etree.XPathEvalError("node set limit")

    monkeypatch.setattr(security, "_deeper_than", lambda _depth: refuse)
    root = etree.fromstring("<r><a><b/></a></r>")
    guard_xml_depth(root, max_depth=3)
    with pytest.raises(HwpxSecurityError, match="3 > 2"):
        guard_xml_depth(root, max_depth=2)


def test_both_cell_walks_read_the_same_cells() -> None:
    xml = (
        '<t xmlns:p="urn:p"><p:tr><p:tc><p:cellAddr n="1"/><!-- c --><p:cellAddr n="2"/><cellSpan n="3"/>'
        '<p:subList><p:cellAddr n="9"/></p:subList></p:tc><p:other/><tc/></p:tr><p:tc><p:cellSpan n="8"/></p:tc></t>'
    )
    table = etree.fromstring(xml)

    def numbers(cells):
        return [tuple(None if part is None else part.get("n") for part in cell) for cell in cells]

    assert numbers(_lxml_cells(table)) == numbers(_cells(table)) == [("2", "3"), (None, None)]


@pytest.mark.parametrize("value", ["65536", "0070000", " 70000 ", "+70000"])
def test_a_span_past_the_limit_is_still_refused(value: str) -> None:
    root = etree.fromstring(f'<r><tbl><tr><tc><cellSpan rowSpan="{value}" colSpan="1"/></tc></tr></tbl></r>')
    with pytest.raises(HwpxValueError) as caught:
        guard_table_grids(root)
    assert caught.value.code == "table-grid-too-large"


def test_writing_a_section_parses_it_once(monkeypatch) -> None:
    doc = HwpxDocument.new()
    part = doc.sections[0].part_name
    payload = doc.package.read(part)
    calls: list[int] = []

    def counted(data: bytes):
        calls.append(len(data))
        return parse_xml(data)

    monkeypatch.setattr(package_module, "parse_xml", counted)
    package_module._sanitize_part_for_write(part, payload)
    assert len(calls) == 1


def test_the_reopened_sections_are_let_go_without_the_garbage_collector(monkeypatch) -> None:
    payload = HwpxDocument.new().to_bytes()
    made: list[weakref.ref] = []
    original = HwpxOxmlSection.__init__

    def recorded(self, *args, **kwargs) -> None:
        original(self, *args, **kwargs)
        made.append(weakref.ref(self))

    monkeypatch.setattr(HwpxOxmlSection, "__init__", recorded)
    gc.collect()
    gc.disable()
    try:
        assert validate_editor_open_safety(payload).ok
        assert made and all(section() is None for section in made)
    finally:
        gc.enable()
