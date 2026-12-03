"""``doc.styles.ensure_outline_styles()`` gives a document without outline styles Hancom's own (#811).

Documents from other tools often define no ``개요 N`` style, and ``add_heading`` refuses them
(``heading-style-missing``) rather than invent styles behind the caller's back. The caller can now ask for
them: the styles are made as Hancom's new document defines them -- which the engine's blank document holds
as Hancom saved it, so the paragraph shapes made here are the very ones it already has.
"""

from __future__ import annotations

import io
import warnings

import pytest

from hwpx import HwpxDocument, validate_package
from hwpx.errors import HwpxLookupError

_HH = "{http://www.hancom.co.kr/hwpml/2011/head}"


def _document_without_outline_styles() -> HwpxDocument:
    """A blank document with its outline styles taken out and the styles left numbered by their places,
    as a document saved without them is."""

    document = HwpxDocument.new()
    styles = next(document.oxml.headers[0].element.iter(f"{_HH}styles"))
    for style in list(styles):
        if (style.get("engName") or "").startswith("Outline"):
            styles.remove(style)
    places = {style.get("id"): str(place) for place, style in enumerate(styles)}
    for style in styles:
        style.set("id", places[style.get("id")])
        style.set("nextStyleIDRef", places.get(style.get("nextStyleIDRef"), style.get("id")))
    styles.set("itemCnt", str(len(styles)))
    document.oxml.headers[0].mark_dirty()
    document.oxml.invalidate_char_property_cache()
    return document


def _outline_paragraph_shapes(document: HwpxDocument) -> list[tuple]:
    shapes = []
    for level in range(1, 11):
        style = document.styles.outline_style(level)
        shape = document.styles.paragraph_property(style.para_pr_id_ref)
        shapes.append((style.name, style.eng_name, shape.heading.type, shape.heading.level, shape.margin.left))
    return shapes


def test_add_heading_still_refuses_without_outline_styles() -> None:
    document = _document_without_outline_styles()

    with pytest.raises(HwpxLookupError) as caught:
        document.add_heading("제목", level=1)

    assert caught.value.code == "heading-style-missing"
    assert "ensure_outline_styles()" in caught.value.suggestion


def test_the_styles_made_are_the_blank_documents_and_headings_go_in() -> None:
    document = _document_without_outline_styles()

    made = document.styles.ensure_outline_styles()
    for level in (1, 2, 10):
        document.add_heading(f"제목 {level}", level=level)

    assert [style.name for style in made] == [f"개요 {level}" for level in range(1, 11)]
    assert _outline_paragraph_shapes(document) == _outline_paragraph_shapes(HwpxDocument.new())
    with warnings.catch_warnings():
        warnings.simplefilter("error")  # the styles go at the end: their ids are their places
        data = document.to_bytes()
    assert validate_package(io.BytesIO(data)).ok
    reopened = HwpxDocument.open(io.BytesIO(data))
    assert [paragraph.text for paragraph in reopened.paragraphs][-3:] == ["제목 1", "제목 2", "제목 10"]
    assert [reopened.styles.outline_level(paragraph.style_id_ref) for paragraph in reopened.paragraphs][-3:] \
        == [1, 2, 10]


def test_a_document_that_has_them_keeps_them() -> None:
    document = HwpxDocument.new()
    before = dict(document.oxml.styles)

    made = document.styles.ensure_outline_styles()

    assert dict(document.oxml.styles) == before
    assert [style.id for style in made] == list(range(2, 12))


def test_only_the_missing_levels_are_made() -> None:
    document = _document_without_outline_styles()
    first = document.styles.ensure_outline_styles()
    count = len(document.oxml.styles)

    assert document.styles.ensure_outline_styles() == first
    assert len(document.oxml.styles) == count
