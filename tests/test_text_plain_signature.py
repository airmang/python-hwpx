# SPDX-License-Identifier: Apache-2.0
"""``doc.text.plain()`` names the options it takes (#811): they were hidden behind ``**kwargs``."""

from __future__ import annotations

import inspect

import pytest

from hwpx import HwpxDocument
from hwpx.errors import HwpxTypeError
from hwpx.tools.exporter import export_text


def _options(function: object) -> dict[str, object]:
    return {
        name: parameter.default
        for name, parameter in inspect.signature(function).parameters.items()
        if parameter.kind is inspect.Parameter.KEYWORD_ONLY
    }


def test_plain_names_every_option_export_text_takes_with_the_same_defaults() -> None:
    assert _options(HwpxDocument.new().text.plain) == _options(export_text)


def test_plain_gives_what_export_text_gives() -> None:
    doc = HwpxDocument.new()
    doc.add_paragraph("첫째\t둘째")
    doc.add_table(1, 2).cell(0, 1).text = "칸"
    for options in ({}, {"tab_token": " | ", "include_tables": False}, {"paragraph_separator": "/"}):
        assert doc.text.plain(**options) == export_text(doc, **options)


def test_an_option_plain_does_not_take_is_refused_with_a_code() -> None:
    with pytest.raises(HwpxTypeError) as caught:
        HwpxDocument.new().text.plain(list_label=True)
    assert caught.value.code == "text-plain-argument-unknown"
    assert caught.value.context == {"arguments": ["list_label"]}
    assert isinstance(caught.value, TypeError)
