"""``check_id_integrity`` on references Hancom 2024 itself writes or ignores (measured 2026-12-11).

A character style has no next style, a bullet or number heading of ``0`` names no list, and a page
border of ``0`` names no border: Hancom opens and saves these as they are, so they are not dangling.
The same attributes naming a missing definition any other way still are.
"""

from __future__ import annotations

from hwpx import HwpxDocument
from hwpx.tools.id_integrity import check_id_integrity

HH = "{http://www.hancom.co.kr/hwpml/2011/head}"
HP = "{http://www.hancom.co.kr/hwpml/2011/paragraph}"


def _header(document: HwpxDocument):
    return document.oxml.headers[0].element


def _style(document: HwpxDocument, kind: str):
    styles = [style for style in _header(document).iter(f"{HH}style") if style.get("type") == kind]
    assert styles, f"the new document has no {kind} style"
    return styles[0]


def _dangling(document: HwpxDocument) -> list[tuple[str, str, str]]:
    return [(item.element, item.attr, item.value) for item in check_id_integrity(document).dangling]


def test_a_character_style_naming_a_next_style_past_the_list_is_not_dangling() -> None:
    document = HwpxDocument.new()
    _style(document, "CHAR").set("nextStyleIDRef", "999")

    assert _dangling(document) == []


def test_a_paragraph_style_naming_a_next_style_past_the_list_is_dangling() -> None:
    document = HwpxDocument.new()
    _style(document, "PARA").set("nextStyleIDRef", "999")

    assert _dangling(document) == [("style", "nextStyleIDRef", "999")]


def test_a_bullet_or_number_heading_of_zero_names_no_list() -> None:
    document = HwpxDocument.new()
    headings = list(_header(document).iter(f"{HH}heading"))
    assert len(headings) >= 2
    headings[0].set("type", "BULLET")
    headings[0].set("idRef", "0")
    headings[1].set("type", "NUMBER")
    headings[1].set("idRef", "0")

    report = check_id_integrity(document)

    assert report.ok, report.dangling
    assert sum(item.reason == "zero_names_nothing" for item in report.ignored) >= 1


def test_a_bullet_heading_naming_a_missing_bullet_is_dangling() -> None:
    document = HwpxDocument.new()
    heading = next(_header(document).iter(f"{HH}heading"))
    heading.set("type", "BULLET")
    heading.set("idRef", "77")

    assert _dangling(document) == [("heading", "idRef", "77")]


def test_a_page_border_of_zero_names_no_border() -> None:
    document = HwpxDocument.new()
    borders = list(document.oxml.sections[0].element.iter(f"{HP}pageBorderFill"))
    assert borders
    borders[0].set("borderFillIDRef", "0")
    borders[-1].set("borderFillIDRef", "999")

    assert _dangling(document) == [("pageBorderFill", "borderFillIDRef", "999")]
