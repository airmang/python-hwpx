# SPDX-License-Identifier: Apache-2.0
"""A refused paragraph call puts back the line cache it dropped only over the content the cache was for (#807).

A method that makes a run for something new (``add_control``, ``add_shape`` ...) drops the paragraph's line
cache, and puts it back when it raises. A callback of the caller's that runs during the call -- here a warning
hook -- can change the text of the same paragraph and then raise: the old cache went back onto the new text,
and stayed in memory until the save dropped it.
"""

from __future__ import annotations

import warnings

import pytest
from lxml import etree

from hwpx import HwpxDocument

HP = "{http://www.hancom.co.kr/hwpml/2011/paragraph}"


class _Raised(Exception):
    pass


def _with_cache() -> tuple[HwpxDocument, object]:
    doc = HwpxDocument.new()
    doc.add_paragraph("첫 문단")
    paragraph = doc.add_paragraph("가나다라")
    cache = etree.SubElement(paragraph.element, f"{HP}linesegarray")
    etree.SubElement(cache, f"{HP}lineseg", {
        "textpos": "0", "vertpos": "0", "vertsize": "1000", "textheight": "1000", "baseline": "850",
        "spacing": "600", "horzpos": "0", "horzsize": "42520", "flags": "393216",
    })
    paragraph.section.mark_dirty()
    doc = HwpxDocument.open(doc.to_bytes())  # the cache as read from the file
    paragraph = next(p for p in doc.paragraphs if p.text == "가나다라")
    assert paragraph.element.find(f"{HP}linesegarray") is not None
    return doc, paragraph


def _call_with_hook(paragraph, hook) -> None:
    with warnings.catch_warnings():
        warnings.simplefilter("always")
        warnings.showwarning = hook
        with pytest.raises(_Raised):
            paragraph.add_control()  # warns: an empty hp:ctrl


def test_a_callback_that_changed_the_paragraph_and_raised_leaves_no_old_cache() -> None:
    doc, paragraph = _with_cache()

    def hook(*_args, **_kwargs):
        paragraph.runs[0].text = "다른 글"
        raise _Raised

    _call_with_hook(paragraph, hook)

    assert paragraph.text == "다른 글"  # the hook's change stays
    assert paragraph.element.find(f"{HP}linesegarray") is None  # before: the cache of "가나다라"
    assert paragraph.element.find(f".//{HP}ctrl") is None  # the run the call made went


def test_a_callback_that_changed_nothing_gets_the_cache_back() -> None:
    doc, paragraph = _with_cache()
    before = etree.tostring(paragraph.element)

    def hook(*_args, **_kwargs):
        raise _Raised

    _call_with_hook(paragraph, hook)

    assert etree.tostring(paragraph.element) == before  # as it was, its line cache too
