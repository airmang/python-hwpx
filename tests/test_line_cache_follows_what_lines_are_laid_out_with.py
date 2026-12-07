# SPDX-License-Identifier: Apache-2.0
"""A line cache goes when what its paragraph is laid out with changes, not only its own content.

Hancom presses a paragraph's text into the lines of its cached ``hp:linesegarray``. Those lines were
computed with the header definitions the paragraph names (paragraph shape, style, character shapes
and their fonts) and the width of the box it sits in (its cell, text box or page). The save's
judgement (``oxml._line_caches``) is the one place that decides: a cache read with the file goes when
any of that differs from what it was read with, whichever way it was changed -- an API that forgot to
clear it, or an edit made straight on the tree. A definition added since, or one no cached paragraph
names, changes no cache."""

from __future__ import annotations

import io
from pathlib import Path

from hwpx import HwpxDocument

FIXTURE = Path(__file__).parent / "fixtures" / "hancom_saved" / "formfit_glyph_cells.hwpx"
HP = "{http://www.hancom.co.kr/hwpml/2011/paragraph}"
HH = "{http://www.hancom.co.kr/hwpml/2011/head}"


def _cached(doc: HwpxDocument) -> list[tuple[str, ...]]:
    """Each cached paragraph of the saved document, by its text and its runs' character shapes."""

    saved = HwpxDocument.open(io.BytesIO(doc.to_bytes()))
    found = []
    for section in saved._root.sections:
        for cache in section.element.iter(f"{HP}linesegarray"):
            paragraph = cache.getparent()
            text = "".join(paragraph.itertext())
            found.append((text, *(run.get("charPrIDRef") for run in paragraph.findall(f"{HP}run"))))
    return found


def _char_shape(doc: HwpxDocument, ident: str) -> object:
    return next(node for node in doc._root.headers[0].element.iter(f"{HH}charPr") if node.get("id") == ident)


def test_an_untouched_document_keeps_every_cache() -> None:
    doc = HwpxDocument.open(FIXTURE)
    assert len(_cached(doc)) == 73


def test_a_character_shape_changed_on_the_tree_takes_the_caches_that_name_it() -> None:
    doc = HwpxDocument.open(FIXTURE)
    before = _cached(doc)
    shape = _char_shape(doc, "7")
    shape.set("height", str(int(shape.get("height")) * 2))

    after = _cached(doc)

    assert [entry for entry in before if "7" in entry[1:]]
    assert after == [entry for entry in before if "7" not in entry[1:]]


def test_a_font_changed_takes_the_caches_of_the_shapes_that_name_it() -> None:
    doc = HwpxDocument.open(FIXTURE)
    shape = _char_shape(doc, "0")
    hangul = shape.find(f"{HH}fontRef").get("hangul")
    font = next(
        node
        for face in doc._root.headers[0].element.iter(f"{HH}fontface")
        if face.get("lang") == "HANGUL"
        for node in face
        if node.get("id") == hangul
    )
    font.set("face", font.get("face") + " 다른")

    assert all("0" not in entry[1:] for entry in _cached(doc))


def test_a_definition_added_or_one_no_cache_names_changes_no_cache() -> None:
    doc = HwpxDocument.open(FIXTURE)
    before = _cached(doc)
    doc.styles.ensure_run(bold=True, italic=True, size=23)
    named = {ident for entry in before for ident in entry[1:]}
    unused = next(node for node in doc._root.headers[0].element.iter(f"{HH}charPr") if node.get("id") not in named)
    unused.set("height", "4321")

    assert _cached(doc) == before


def test_a_cell_made_narrower_takes_its_own_caches_only() -> None:
    doc = HwpxDocument.open(FIXTURE)
    before = _cached(doc)
    cell = next(
        cell for cell in doc._root.sections[0].element.iter(f"{HP}tc") if cell.find(f".//{HP}linesegarray") is not None
    )
    inside = ["".join(cache.getparent().itertext()) for cache in cell.iter(f"{HP}linesegarray")]
    size = cell.find(f"{HP}cellSz")
    size.set("width", str(int(size.get("width")) // 2))

    after = _cached(doc)

    # the cell's own, and the body paragraph holding the table (its content changed: the cell's size)
    assert len(after) == len(before) - len(inside) - 1
    assert len(after) > len(before) // 2


def _in_cells(doc: HwpxDocument) -> int:
    return sum(
        1
        for cache in doc._root.sections[0].element.iter(f"{HP}linesegarray")
        if any(ancestor.tag == f"{HP}tc" for ancestor in cache.iterancestors())
    )


def test_a_cell_made_taller_keeps_its_caches() -> None:
    doc = HwpxDocument.open(FIXTURE)
    before = _in_cells(doc)
    for size in doc._root.sections[0].element.iter(f"{HP}cellSz"):
        size.set("height", str(int(size.get("height")) + 100))
    doc.to_bytes()

    assert _in_cells(doc) == before == 24


def test_a_page_made_narrower_takes_the_body_caches() -> None:
    doc = HwpxDocument.open(FIXTURE)
    before = _cached(doc)
    margin = next(doc._root.sections[0].element.iter(f"{HP}margin"))
    margin.set("left", str(int(margin.get("left")) + 2000))

    after = _cached(doc)

    assert len(after) == _in_cells(doc) == 24 < len(before)
