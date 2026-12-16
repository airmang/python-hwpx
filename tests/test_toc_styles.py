# SPDX-License-Identifier: Apache-2.0
"""차례를 스타일로 모으기 (``styles=``) 와 ``ContentsLevel`` 의 수준 세기.

The Commands below are the ones Hangul 2024 (13.0.0.653) saved from its own 차례 만들기 dialog for a
document laid out like :func:`_document` (docs/measurements/2026-12-04-toc-style-collection.json).
"""

from __future__ import annotations

import pytest

from hwpx import HwpxDocument
from hwpx.errors import HwpxError
from hwpx.tools.toc_author import _param_text, toc_command, toc_command_values

HANGUL_OUTLINE_AND_STYLES = (
    "TableOfContents:set:164:ContentsMake:uint:49 ContentsStyles:wstring:23:개요 1;개요 2;개요 3;모음갑;모음을; "
    "ContentsLevel:int:2 ContentsAutoTabRight:int:0 ContentsLeader:int:3 ContentsHyperlink:bool:0  "
)
HANGUL_STYLES_ONLY = (
    "TableOfContents:set:148:ContentsMake:uint:33 ContentsStyles:wstring:8:모음갑;모음을; "
    "ContentsLevel:int:2 ContentsAutoTabRight:int:0 ContentsLeader:int:3 ContentsHyperlink:bool:0  "
)
HANGUL_OUTLINE_ONLY = (
    "TableOfContents:set:140:ContentsMake:uint:17 ContentsStyles:wstring:0: "
    "ContentsLevel:int:2 ContentsAutoTabRight:int:0 ContentsLeader:int:3 ContentsHyperlink:bool:1  "
)


def _document() -> HwpxDocument:
    document = HwpxDocument.new()
    document.styles.ensure_style("모음갑")
    document.styles.ensure_style("모음을")
    document.add_heading("합성 장 하나", level=1)
    document.add_paragraph("본문 스타일 합성 문단", style="본문")
    document.add_paragraph("갑 스타일 합성 문단", style="모음갑")
    document.add_paragraph("을 스타일 합성 문단", style="모음을")
    document.add_paragraph("바탕글 합성 문단", style="바탕글")
    document.add_heading("합성 장 둘", level=1)
    document.add_paragraph("두 번째 갑 스타일 문단", style="모음갑")
    return document


def _reopen(document: HwpxDocument) -> HwpxDocument:
    reopened = HwpxDocument.open(document.to_bytes())
    assert not reopened.validate().issues
    return reopened


@pytest.mark.parametrize(
    ("lists", "command", "entries"),
    [
        (("headings",), HANGUL_OUTLINE_AND_STYLES,
         ["1. 합성 장 하나", "갑 스타일 합성 문단", "을 스타일 합성 문단", "2. 합성 장 둘", "두 번째 갑 스타일 문단"]),
        ((), HANGUL_STYLES_ONLY, ["갑 스타일 합성 문단", "을 스타일 합성 문단", "두 번째 갑 스타일 문단"]),
    ],
)
def test_a_style_toc_is_written_as_hangul_saves_it(lists, command, entries) -> None:
    document = _document()
    toc = document.refs.add_table_of_contents(lists=lists, styles=["모음갑", "모음을"])
    assert _param_text(toc.element, "Command") == command
    assert [entry.text for entry in toc.entries] == entries
    assert not toc.hyperlink and toc.refresh_on_open and toc.levels == 3
    reopened = _reopen(document).refs.tables_of_contents[0]
    assert reopened.styles == toc.styles and [entry.text for entry in reopened.entries] == entries


def test_the_default_toc_keeps_hangul_s_own_command() -> None:
    document = _document()
    toc = document.refs.add_table_of_contents()
    assert _param_text(toc.element, "Command") == HANGUL_OUTLINE_ONLY
    assert toc.styles == () and toc.hyperlink and toc.levels == 3


def test_contents_level_counts_from_zero() -> None:
    document = HwpxDocument.new()
    document.add_heading("첫째 수준 제목", level=1)
    document.add_heading("둘째 수준 제목", level=2)
    document.add_heading("셋째 수준 제목", level=3)
    toc = document.refs.add_table_of_contents(levels=2)
    assert toc_command_values(_param_text(toc.element, "Command"))["ContentsLevel"] == "1"
    assert toc.levels == 2
    assert [entry.text for entry in toc.entries] == ["1. 첫째 수준 제목", "가. 둘째 수준 제목"]
    # Hangul rebuilt a table saved with ContentsLevel 2 with levels 1 to 3.
    toc.element.find(".//{*}stringParam").text = HANGUL_OUTLINE_ONLY
    toc.rebuild()
    assert toc.levels == 3 and len(toc.entries) == 3


def test_rebuild_follows_the_styles_it_collects() -> None:
    document = _document()
    toc = document.refs.add_table_of_contents(lists=(), styles=["모음을"])
    assert [entry.text for entry in toc.entries] == ["을 스타일 합성 문단"]
    document.add_paragraph("새 을 스타일 문단", style="모음을")
    toc.rebuild()
    assert [entry.text for entry in toc.entries] == ["을 스타일 합성 문단", "새 을 스타일 문단"]


def test_the_command_length_counts_the_items() -> None:
    for make, styles, leader in ((17, "", 3), (33, "모음갑;", 10), (49, "개요 1;가;", 0)):
        command = toc_command(make=make, styles=styles, level=2, leader=leader, hyperlink=False)
        head, items = command.split(":", 3)[2:]
        assert int(head) == len(items) - 1
        assert toc_command_values(command)["ContentsStyles"] == styles


@pytest.mark.parametrize(
    ("kwargs", "code"),
    [
        ({"styles": ["없는 스타일"]}, "toc-styles-value"),
        ({"styles": ["모음갑", "모음갑"]}, "toc-styles-value"),
        ({"styles": ["모음;갑"]}, "toc-styles-value"),
        ({"styles": [" "]}, "toc-styles-value"),
        ({"styles": "모음갑"}, "toc-styles-value"),
        ({"styles": ["개요 1"]}, "toc-styles-value"),
        ({"styles": ["모음갑"], "hyperlink": True}, "toc-styles-hyperlink"),
        ({"styles": ["모음갑"], "lists": ("headings", "tables")}, "toc-lists-unmeasured"),
        ({"styles": ["모음갑"], "lists": ("tables",)}, "toc-lists-unmeasured"),
        ({"styles": ["모음갑"], "lists": ("pictures",)}, "toc-lists-unmeasured"),
        ({"styles": ["모음갑"], "lists": ("tables", "pictures")}, "toc-lists-unmeasured"),
        ({"lists": ()}, "toc-lists-unmeasured"),
    ],
)
def test_what_hangul_was_not_seen_to_take_is_refused_before_anything_is_written(kwargs, code) -> None:
    document = _document()
    before = document.to_bytes()
    with pytest.raises(HwpxError) as excinfo:
        document.refs.add_table_of_contents(**kwargs)
    assert excinfo.value.code == code and excinfo.value.suggestion
    assert document.to_bytes() == before


def test_an_outline_style_may_be_collected_on_its_own() -> None:
    document = _document()
    toc = document.refs.add_table_of_contents(lists=(), styles=["개요 1"])
    assert toc.styles == ("개요 1",)
    assert [entry.text for entry in toc.entries] == ["1. 합성 장 하나", "2. 합성 장 둘"]
