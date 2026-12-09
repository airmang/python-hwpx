"""Two things the engine and Hancom read differently, caught when a document is written (Mac Hancom,
2026-12-02): a line layout cache the text has outgrown hides a line break, and Hancom finds a header
definition by its place in the list, not its id."""

from __future__ import annotations

import io
import warnings
from collections.abc import Callable

import pytest
from lxml import etree

from hwpx import HwpxDocument
from hwpx.errors import HwpxStateError
from hwpx.layout.line_cache import write_line_caches
from hwpx.oxml.namespaces import HH, HP

_TEXT = "첫째줄입니다 둘째줄입니다"


def _cached() -> tuple[HwpxDocument, object]:
    doc = HwpxDocument.new()
    doc.add_paragraph("머리")
    paragraph = doc.add_paragraph(_TEXT)
    write_line_caches(doc)
    assert paragraph.element.find(f"{HP}linesegarray") is not None
    return doc, paragraph


_EDITS: dict[str, Callable[[object], None]] = {
    "paragraph.text": lambda p: setattr(p, "text", "첫째줄\n둘째줄"),
    "set_text_preserving_runs": lambda p: p.set_text_preserving_runs("첫째줄\n둘째줄"),
    "insert_text": lambda p: p.insert_text(3, "\n"),
    "replace_range": lambda p: p.replace_range(0, 3, "하나\n"),
    "add_run": lambda p: p.add_run("\n덧붙임"),
    "clear_text": lambda p: p.clear_text(),
    "run.text": lambda p: setattr(p.runs[0], "text", "첫째\n둘째"),
    "run.replace_text": lambda p: p.runs[0].replace_text("둘째", "\n둘째"),
    "doc.text.replace": lambda p: p._doc_for_test.text.replace("둘째", "셋째\n넷째"),
}


@pytest.mark.parametrize("name", sorted(_EDITS))
def test_every_text_verb_drops_the_paragraph_line_cache(name: str) -> None:
    doc, paragraph = _cached()
    paragraph._doc_for_test = doc  # type: ignore[attr-defined]
    _EDITS[name](paragraph)
    assert paragraph.element.find(f"{HP}linesegarray") is None, name
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        doc.to_bytes()


def test_cell_text_drops_the_cell_paragraph_line_cache() -> None:
    doc = HwpxDocument.new()
    table = doc.add_table(1, 1, treat_as_char=False)
    table.cell(0, 0).text = _TEXT
    write_line_caches(doc)
    cell_paragraph = table.cell(0, 0).paragraphs[0].element
    if cell_paragraph.find(f"{HP}linesegarray") is None:
        pytest.skip("no cache written for the cell")
    table.cell(0, 0).text = "첫째줄\n둘째줄"
    assert all(p.find(f"{HP}linesegarray") is None for p in table.cell(0, 0).element.iter(f"{HP}p"))


def test_a_line_break_written_by_hand_under_an_old_cache_has_the_cache_dropped_on_save() -> None:
    doc, paragraph = _cached()
    t = paragraph.element.find(f"{HP}run/{HP}t")
    t.text = "첫째줄입니다"
    etree.SubElement(t, f"{HP}lineBreak").tail = "둘째줄입니다"
    doc.sections[0].mark_dirty()
    with pytest.warns(UserWarning, match=r"stale-line-cache-dropped"):
        data = doc.to_bytes()
    reopened = HwpxDocument.open(io.BytesIO(data))
    assert all(p.element.find(f"{HP}linesegarray") is None for p in reopened.paragraphs if "둘째" in p.text)
    assert paragraph.element.find(f"{HP}linesegarray") is None


def test_text_cut_short_by_hand_under_an_old_cache_has_it_dropped() -> None:
    doc, paragraph = _cached()
    cache = paragraph.element.find(f"{HP}linesegarray")
    second = etree.SubElement(cache, f"{HP}lineseg", dict(cache[0].attrib))
    second.set("textpos", "7")  # a second line starting at 둘째줄입니다
    paragraph.element.find(f"{HP}run/{HP}t").text = "첫"
    doc.sections[0].mark_dirty()
    with pytest.warns(UserWarning, match=r"stale-line-cache-dropped"):
        doc.to_bytes()


def test_a_cache_that_still_fits_is_left_alone_and_a_hand_edit_is_an_edit() -> None:
    doc, paragraph = _cached()
    data = doc.to_bytes()
    reopened = HwpxDocument.open(io.BytesIO(data))
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        assert reopened.to_bytes() == reopened.to_bytes()
    target = next(p for p in reopened.paragraphs if p.text == _TEXT)
    assert target.element.find(f"{HP}linesegarray") is not None
    t = target.element.find(f"{HP}run/{HP}t")
    etree.SubElement(t, f"{HP}lineBreak").tail = "덧"  # by hand, section not marked changed
    with pytest.warns(UserWarning, match=r"stale-line-cache-dropped"):
        saved = reopened.to_bytes()
    # the save finds the edit (7.3) before its checks: the cache the line break outgrew is dropped with
    # the warning a section marked changed gets, and the edit is written
    assert target.element.find(f"{HP}linesegarray") is None
    assert "덧" in HwpxDocument.open(io.BytesIO(saved)).paragraphs[[p.text for p in reopened.paragraphs].index(target.text)].text


def _shapes_moved_to_front() -> HwpxDocument:
    doc = HwpxDocument.new()
    for color in ("#FF0000", "#0000FF"):
        doc.add_paragraph("").add_run("글").set_format(color=color)
    container = doc.parts.headers[0].element.find(f".//{HH}charProperties")
    moved = [c for c in container if c.tag == f"{HH}charPr"][-2:]
    for index, element in enumerate(moved):
        container.remove(element)
        container.insert(index, element)
    doc.parts.headers[0].mark_dirty()
    return doc


def test_save_warns_about_a_definition_list_out_of_order_and_styles_puts_it_back() -> None:
    doc = _shapes_moved_to_front()
    [entry] = doc.styles.misplaced_definitions()
    assert entry.kind == "charPr" and entry.sortable and entry.first_misplaced == 0
    with pytest.warns(UserWarning, match=r"header-definition-ids-not-places"):
        doc.to_bytes()
    assert doc.styles.put_definitions_in_id_order() == ("charPr",)
    assert doc.styles.misplaced_definitions() == ()
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        data = doc.to_bytes()
    ids = [c.get("id") for c in HwpxDocument.open(io.BytesIO(data)).parts.headers[0].element.find(
        f".//{HH}charProperties") if c.tag == f"{HH}charPr"]
    assert ids == [str(i) for i in range(len(ids))]


def _hangul_fonts_swapped() -> HwpxDocument:
    doc = HwpxDocument.new()
    doc.add_paragraph("한글기본글꼴")
    header = doc.parts.headers[0]
    face = next(f for f in header.element.iter(f"{HH}fontface") if f.get("lang") == "HANGUL")
    fonts = [c for c in face if c.tag == f"{HH}font"]
    face.remove(fonts[1])
    face.insert(list(face).index(fonts[0]), fonts[1])  # ids kept: Hancom 2022 drew the other font (#943)
    header.mark_dirty()
    return doc


def test_a_font_list_out_of_order_is_found_warned_about_and_put_back() -> None:
    doc = _hangul_fonts_swapped()
    [entry] = doc.styles.misplaced_definitions()
    assert (entry.kind, entry.ids[:2], entry.sortable) == ("font", ("1", "0"), True)
    with pytest.warns(UserWarning, match=r"font list holds id 1 at place 0.*header-definition-ids-not-places"):
        doc.to_bytes()
    assert doc.styles.put_definitions_in_id_order() == ("font",)
    assert doc.styles.misplaced_definitions() == ()
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        doc.to_bytes()


def test_validate_package_warns_about_a_list_out_of_order_in_a_file_it_is_given() -> None:
    from hwpx.tools.package_validator import validate_editor_open_safety, validate_package

    for doc, kind in ((_hangul_fonts_swapped(), "font"), (_shapes_moved_to_front(), "charPr")):
        with pytest.warns(UserWarning, match=r"header-definition-ids-not-places"):
            data = doc.to_bytes()
        report = validate_package(data)
        assert report.ok  # a warning: the file opens, and a save is not refused
        assert [f"the {kind} list holds id" in issue.message for issue in report.warnings
                if "(header-definition-ids-not-places)" in issue.message] == [True]
        assert validate_editor_open_safety(data).ok
    assert not any("header-definition-ids-not-places" in issue.message
                   for issue in validate_package(HwpxDocument.new().to_bytes()).issues)


def test_ids_that_are_not_the_places_numbers_are_refused_unchanged() -> None:
    doc = _shapes_moved_to_front()
    container = doc.parts.headers[0].element.find(f".//{HH}charProperties")
    container[0].set("id", "99")  # one missing, one past the end
    before = etree.tostring(container)
    with pytest.raises(HwpxStateError) as caught:
        doc.styles.put_definitions_in_id_order()
    assert caught.value.code == "header-definition-ids-not-places"
    assert etree.tostring(container) == before


def test_the_engines_format_verbs_keep_every_list_in_order() -> None:
    doc = HwpxDocument.new()
    paragraph = doc.add_paragraph("")
    paragraph.add_run("굵게").set_format(bold=True, color="#123456")
    doc.styles.ensure_bullet("●")
    doc.styles.add_numbering()
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        doc.to_bytes()
    assert doc.styles.misplaced_definitions() == ()
