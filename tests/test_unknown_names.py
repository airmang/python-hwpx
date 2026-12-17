# SPDX-License-Identifier: Apache-2.0
"""A name a model object does not have: reading it names the public one, assigning to it warns (#1016).

Code written from the XML (``table.numberingType = "NONE"``) used to run, save and change nothing,
without a word. 7.x keeps the assignment (running code does the same) and says so.
"""

from __future__ import annotations

import subprocess
import sys
import warnings

import pytest

from hwpx import HwpxDocument
from hwpx.capabilities import find_names
from hwpx.errors import UnknownNameWarning


@pytest.fixture()
def doc():
    with HwpxDocument.new() as document:
        yield document


def _objects(doc):
    table = doc.add_table(2, 2)
    paragraph = doc.add_paragraph("글")
    return {
        "table": (table, "numberingType", "numbering_type"),
        "cell": (table.cell(0, 0), "borderFillIDRef", "border_fill_id_ref"),
        "row": (table.rows[0], "cell", "cells"),
        "paragraph": (paragraph, "paraPrIDRef", "para_pr_id_ref"),
        "run": (paragraph.runs[0], "charPrIDRef", "char_pr_id_ref"),
        "section properties": (doc.sections[0].properties, "pageSize", "page_size"),
    }


def test_assigning_to_a_missing_name_warns_with_the_public_name_and_still_assigns(doc):
    for kind, (obj, wrong, right) in _objects(doc).items():
        assert hasattr(type(obj), right), kind
        with pytest.warns(UnknownNameWarning, match=f"문서는 바뀌지 않습니다.*{right}") as caught:
            setattr(obj, wrong, "X")
        assert caught[0].filename == __file__, kind  # the warning points at the caller's line
        assert getattr(obj, wrong) == "X", kind  # 7.x: what running code does is unchanged


def test_reading_a_missing_name_names_the_public_one(doc):
    for kind, (obj, wrong, right) in _objects(doc).items():
        with pytest.raises(AttributeError, match=right) as raised:
            getattr(obj, wrong)
        assert type(raised.value).__name__ == "AttributeError", kind
        assert not hasattr(obj, wrong), kind
        assert getattr(obj, wrong, "default") == "default", kind


def test_public_names_and_the_package_itself_do_not_warn(doc):
    with warnings.catch_warnings():
        warnings.simplefilter("error", UnknownNameWarning)
        table = doc.add_table(2, 2)
        table.numbering_type = "NONE"
        table.cell(0, 0).text = "값"
        paragraph = doc.add_paragraph("글")
        paragraph.alignment = "CENTER"
        paragraph.add_run("굵게", bold=True)
        doc.notes.add_footnote("주", paragraph=paragraph)
        doc.notes.add_memo("메모", paragraph=paragraph)
        doc.page.set_header(text="머리말")
        table._scratch = 1  # a private name is the caller's own business
        doc.to_bytes()


def test_a_name_with_nothing_like_it_points_at_the_search(doc):
    table = doc.add_table(1, 1)
    with pytest.raises(AttributeError, match="find_names"):
        table.qqqzzz
    with pytest.warns(UnknownNameWarning, match="find_names"):
        table.qqqzzz = 1


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        ("numberingType", "table.numbering_type"),
        ("표 번호", "table.numbering_type"),
        ("treatAsChar", "table.treat_as_char"),
        ("footnote", "doc.notes.add_footnote"),
        ("column width", "set_column_width"),
        ("conversion loss", "on_conversion_loss"),
    ],
)
def test_find_names_finds_the_public_name(query, expected):
    found = find_names(query)
    assert any(expected in line for line in found), found[:5]


def test_find_names_limits_and_reports_nothing():
    assert find_names("qqqzzz") == []
    assert find_names("") == []
    assert len(find_names("table", limit=3)) == 3


def test_find_from_the_command_line():
    done = subprocess.run(
        [sys.executable, "-m", "hwpx.capabilities", "--find", "numberingType"],
        capture_output=True, text=True, encoding="utf-8", check=False,
    )
    assert done.returncode == 0 and "numbering_type" in done.stdout
    none = subprocess.run(
        [sys.executable, "-m", "hwpx.capabilities", "--find", "qqqzzz"],
        capture_output=True, text=True, encoding="utf-8", check=False,
    )
    assert none.returncode == 1


def test_a_property_that_fails_inside_keeps_its_own_error(doc):
    from hwpx.model import Table

    class Broken(Table):  # type: ignore[misc]
        @property
        def row_count(self) -> int:  # type: ignore[override]
            raise AttributeError("the real reason")

    table = doc.add_table(1, 1)
    table.__class__ = Broken
    with pytest.raises(AttributeError, match="the real reason"):
        table.row_count
