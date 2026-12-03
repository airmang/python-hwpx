# SPDX-License-Identifier: Apache-2.0
"""``Section.clear_body()``.

Blanking a document down to a template keeps the page setup (``hp:secPr``)
and section controls (``hp:ctrl``) of the first run and removes the rest of
the body. The success path must write exactly the bytes that the hand-rolled
tree edit callers used before this primitive existed, so the byte tests below
replay that edit on one copy and ``clear_body()`` on another.
"""

from __future__ import annotations

import copy
import io
from pathlib import Path

import pytest
from lxml import etree

from hwpx import HwpxDocument
from hwpx.errors import HwpxValueError
from hwpx.objects import ClearBodyReport
from hwpx.oxml._paragraph_text_edit import remove_paragraph_element
from hwpx.oxml.body import INLINE_OBJECT_NAMES
from hwpx.oxml.namespaces import HP, tag_local_name

FIXTURES = Path(__file__).resolve().parent / "fixtures"
_PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 40


# --------------------------------------------------------------------------
# Test-local replay of the pre-primitive tree edit (raw elements only)


def _content_tags_in(run: etree._Element) -> list[str]:
    tags: list[str] = []
    forbidden = INLINE_OBJECT_NAMES | {"tbl"}
    for node in run.iter():
        if node is run:
            continue
        name = tag_local_name(node.tag)
        if name == "t":
            if not (node.text or "").strip() and not any((c.tail or "").strip() for c in node):
                continue
        elif name not in forbidden:
            continue
        tag = f"hp:{name}"
        if tag not in tags:
            tags.append(tag)
    return tags


def _replay_manual_blank(section) -> dict[str, int]:
    first = section.paragraphs[0]
    runs = first.element.findall(f"{HP}run")
    kept = {f"{HP}secPr", f"{HP}ctrl"}
    stripped = 0
    for run in runs:
        for child in list(run):
            if child.tag not in kept:
                run.remove(child)
                stripped += 1
    if any(_content_tags_in(run) for run in runs):
        raise AssertionError("fixture holds control content; the replay would refuse it")
    # a later run stays only for the controls it holds
    later_runs = [run for run in runs[1:] if len(run) == 0]
    for run in later_runs:
        first.element.remove(run)
    for cache in first.element.findall(f"{HP}linesegarray"):
        first.element.remove(cache)
    later_paragraphs = section.paragraphs[1:]
    for paragraph in later_paragraphs:
        # the paragraph alone: paragraph.remove() also takes the images and field ends only it held (7.1),
        # which clear_body() leaves for doc.media.remove_unused_images()
        remove_paragraph_element(paragraph.element, section.element)
    section.mark_dirty()
    return {
        "removed_paragraphs": len(later_paragraphs),
        "removed_runs": len(later_runs),
        "stripped_run_children": stripped,
    }


# --------------------------------------------------------------------------
# Fixtures


def _generated_source() -> bytes:
    """Many paragraphs, tables, a picture, and text beside secPr/ctrl."""

    document = HwpxDocument.new(empty_first_line=True)
    first = document.sections[0].paragraphs[0]
    first.text = "첫 문단 본문"
    first.add_table(2, 2)
    item = document.media.add_image(_PNG, "png")
    picture = first.add_picture(str(item))
    first.add_table(1, 3)
    document.add_paragraph("둘째 문단")
    document.add_table(3, 2)
    document.add_paragraph("셋째 문단")
    document.add_picture(_PNG, "png")
    document.add_paragraph("넷째 문단")

    # Move a table and the picture into the first run itself, next to
    # secPr/ctrl/t, so the whitelist strip has objects to remove.
    first_run = first.runs[0].element
    later_run = first.runs[1].element
    table = later_run.find(f"{HP}tbl")
    first_run.append(copy.deepcopy(table))
    first_run.append(copy.deepcopy(picture.element))
    document.sections[0].mark_dirty()
    return document.to_bytes()


_REAL_FIXTURES = (
    # 38 paragraphs, two runs in the first paragraph, several sections.
    "m3_gongmun_gold/mfds_admin_notice.hwpx",
    # secPr, ctrl, tbl and t all in the first run.
    "hwpxlib_corpus/error__20241104__mot.hwpx",
    # 101 paragraphs, layout caches on the first paragraph.
    "exam/A_form.hwpx",
)


def _sources() -> list[tuple[str, bytes]]:
    sources = [("generated", _generated_source())]
    for name in _REAL_FIXTURES:
        sources.append((name, (FIXTURES / name).read_bytes()))
    return sources


def _open(data: bytes) -> HwpxDocument:
    return HwpxDocument.open(io.BytesIO(data))


# --------------------------------------------------------------------------
# Byte preservation against the manual edit


@pytest.mark.parametrize("name,data", _sources(), ids=[name for name, _ in _sources()])
def test_clear_body_writes_the_same_bytes_as_the_manual_edit(name: str, data: bytes) -> None:
    replayed = _open(data)
    cleared = _open(data)

    expected = _replay_manual_blank(replayed.sections[0])
    report = cleared.sections[0].clear_body()

    assert cleared.to_bytes() == replayed.to_bytes()
    assert isinstance(report, ClearBodyReport)
    assert report.removed_paragraphs == expected["removed_paragraphs"]
    assert report.removed_runs == expected["removed_runs"]
    assert report.stripped_run_children == expected["stripped_run_children"]
    assert report.control_content == ()
    assert report.stripped_controls == 0
    assert report.stripped_section_stories == 0


def test_the_generated_fixture_exercises_every_removal_step() -> None:
    document = _open(_generated_source())
    section = document.sections[0]
    first_run_names = [tag_local_name(child.tag) for child in section.paragraphs[0].runs[0].element]
    assert {"secPr", "ctrl", "t", "tbl", "pic"} <= set(first_run_names)
    body_children = sum(
        1
        for run in section.paragraphs[0].runs
        for child in run.element
        if tag_local_name(child.tag) not in {"secPr", "ctrl"}
    )

    report = section.clear_body()

    assert report.removed_paragraphs >= 4
    assert report.removed_runs >= 2
    assert report.stripped_run_children == body_children  # t, tbl, pic and the later runs' objects
    (paragraph,) = section.paragraphs
    (run,) = paragraph.runs
    assert [tag_local_name(child.tag) for child in run.element] == ["secPr", "ctrl"]
    assert paragraph.element.find(f"{HP}linesegarray") is None
    assert section.dirty


@pytest.mark.parametrize("name,data", _sources(), ids=[name for name, _ in _sources()])
def test_a_cleared_section_saves_reopens_and_validates(name: str, data: bytes) -> None:
    document = _open(data)
    section_properties = etree.tostring(document.sections[0].element.find(f".//{HP}secPr"))
    document.sections[0].clear_body()

    reopened = _open(document.to_bytes())

    assert reopened.validate().ok
    (paragraph,) = reopened.sections[0].paragraphs
    assert paragraph.text == ""
    assert etree.tostring(reopened.sections[0].element.find(f".//{HP}secPr")) == section_properties


def test_clear_body_leaves_other_section_children_and_attributes_alone() -> None:
    document = HwpxDocument.new(empty_first_line=True)
    document.add_paragraph("본문")
    section = document.sections[0]
    section.add_memo("메모")
    attributes_before = dict(section.element.attrib)
    first_attributes_before = dict(section.paragraphs[0].element.attrib)

    section.clear_body()

    assert dict(section.element.attrib) == attributes_before
    assert dict(section.paragraphs[0].element.attrib) == first_attributes_before
    assert section.element.find(f"{HP}memogroup") is not None


def test_clear_body_report_to_dict_is_camel_case() -> None:
    report = ClearBodyReport(
        removed_paragraphs=3,
        removed_runs=1,
        stripped_run_children=2,
        control_content=("hp:t",),
        stripped_controls=1,
        stripped_section_stories=2,
    )
    assert report.to_dict() == {
        "removedParagraphs": 3,
        "removedRuns": 1,
        "strippedRunChildren": 2,
        "controlContent": ["hp:t"],
        "strippedControls": 1,
        "strippedSectionStories": 2,
    }


# --------------------------------------------------------------------------
# Control content: raise / keep / strip


def _with_header_text() -> bytes:
    document = HwpxDocument.new(empty_first_line=True)
    document.page.set_header(text="머리말 글")
    document.add_paragraph("본문")
    first_run = document.sections[0].paragraphs[0].runs[0].element
    names = [tag_local_name(child.tag) for child in first_run]
    assert names.count("ctrl") == 2, names  # colPr ctrl + header ctrl
    return document.to_bytes()


def test_control_content_raises_by_default_and_changes_nothing() -> None:
    data = _with_header_text()
    document = _open(data)
    before = document.to_bytes()

    with pytest.raises(HwpxValueError) as caught:
        document.sections[0].clear_body()

    assert caught.value.code == "section-clear-control-content"
    assert caught.value.context["tags"] == ["hp:t"]
    assert isinstance(caught.value, ValueError)
    assert document.to_bytes() == before
    assert not document.sections[0].dirty


def test_control_content_can_be_kept_and_reported() -> None:
    document = _open(_with_header_text())
    section = document.sections[0]

    report = section.clear_body(on_control_content="keep")

    assert report.control_content == ("hp:t",)
    assert report.stripped_controls == 0
    names = [tag_local_name(child.tag) for child in section.paragraphs[0].runs[0].element]
    assert names == ["secPr", "ctrl", "ctrl"]
    assert "머리말 글" in etree.tostring(section.element, encoding="unicode")


def test_control_content_can_be_stripped() -> None:
    document = _open(_with_header_text())
    section = document.sections[0]

    report = section.clear_body(on_control_content="strip")

    assert report.control_content == ("hp:t",)
    assert report.stripped_controls == 1
    names = [tag_local_name(child.tag) for child in section.paragraphs[0].runs[0].element]
    assert names == ["secPr", "ctrl"]
    assert report.stripped_section_stories == 0  # 7.0 writes no copy under hp:secPr
    assert "머리말 글" not in etree.tostring(section.element, encoding="unicode")
    assert _open(document.to_bytes()).validate().ok


def _nonblank_texts(element: etree._Element) -> list[str]:
    return [t.text for t in element.iter(f"{HP}t") if (t.text or "").strip()]


def _as_written_by_6x(document: HwpxDocument) -> HwpxDocument:
    """*document* with each header/footer also kept under hp:secPr, as python-hwpx up to 6.x wrote it."""

    import copy

    run = document.sections[0].paragraphs[0].runs[0].element
    section_properties = run.find(f"{HP}secPr")
    for ctrl in run.findall(f"{HP}ctrl"):
        for story in ctrl:
            name = tag_local_name(story.tag)
            if name in ("header", "footer"):
                section_properties.append(copy.deepcopy(story))
                apply = section_properties.makeelement(
                    f"{HP}{name}Apply", {"idRef": story.get("id"), "applyPageType": story.get("applyPageType")}
                )
                section_properties.append(apply)
    return _open(document.to_bytes())


def test_strip_removes_the_story_copies_python_hwpx_writes_into_secpr() -> None:
    # python-hwpx up to 6.x wrote the story twice: into hp:ctrl (what Hancom
    # reads) and as a non-schema copy inside hp:secPr.
    document = HwpxDocument.new(empty_first_line=True)
    document.page.set_header(text="머리말 글")
    document.page.set_footer(text="꼬리말 글")
    document.add_paragraph("본문")
    document = _as_written_by_6x(document)
    section = document.sections[0]
    section_properties = section.paragraphs[0].runs[0].element.find(f"{HP}secPr")
    assert {"머리말 글", "꼬리말 글"} <= set(_nonblank_texts(section_properties))

    report = section.clear_body(on_control_content="strip")

    assert report.stripped_controls == 2
    assert report.stripped_section_stories == 2
    assert report.control_content == ("hp:t",)
    (paragraph,) = section.paragraphs
    assert _nonblank_texts(paragraph.element) == []
    section_properties = paragraph.runs[0].element.find(f"{HP}secPr")
    for tag in ("header", "footer", "headerApply", "footerApply"):
        assert section_properties.find(f"{HP}{tag}") is None, tag
    assert section_properties.find(f"{HP}pagePr") is not None

    reopened = _open(document.to_bytes())
    assert reopened.validate().ok
    assert _nonblank_texts(reopened.sections[0].paragraphs[0].element) == []


@pytest.mark.parametrize("round_trip_first", [True, False], ids=["reopened", "in-memory"])
def test_stripped_stories_do_not_come_back_on_save(round_trip_first: bool) -> None:
    # The save path rewrites a header/footer's hp:ctrl copy from its hp:secPr
    # copy. Once "strip" has removed both, saving must not bring either back,
    # including when the hp:secPr copy was edited after set_header() and the
    # control copy is still stale in memory.
    document = HwpxDocument.new(empty_first_line=True)
    header = document.page.set_header(text="처음 머리말")
    header.text = "고친 머리말"
    document.page.set_footer(text="꼬리말 글")
    document.add_paragraph("본문")
    if round_trip_first:
        document = _open(document.to_bytes())
    section = document.sections[0]

    section.clear_body(on_control_content="strip")
    saved = document.to_bytes()
    reopened = _open(saved)

    assert reopened.validate().ok
    section_xml = etree.tostring(reopened.sections[0].element, encoding="unicode")
    for text in ("처음 머리말", "고친 머리말", "꼬리말 글"):
        assert text not in section_xml
    properties = reopened.sections[0].properties
    assert [story.text for story in properties.headers] == []
    assert [story.text for story in properties.footers] == []
    assert _open(reopened.to_bytes()).to_bytes() == reopened.to_bytes()


def test_strip_refuses_content_it_cannot_remove_and_changes_nothing() -> None:
    document = HwpxDocument.new(empty_first_line=True)
    document.page.set_header(text="머리말 글")
    document.add_paragraph("본문")
    document = _open(document.to_bytes())
    section_properties = document.sections[0].paragraphs[0].runs[0].element.find(f"{HP}secPr")
    stray = etree.SubElement(section_properties, f"{HP}presentation")
    etree.SubElement(stray, f"{HP}t").text = "지울 수 없는 글"
    document.sections[0].reset_dirty()
    before = etree.tostring(document.sections[0].element)

    with pytest.raises(HwpxValueError) as caught:
        document.sections[0].clear_body(on_control_content="strip")

    assert caught.value.code == "section-clear-control-content"
    assert caught.value.context["tags"] == ["hp:t"]
    assert caught.value.context["mode"] == "strip"
    assert etree.tostring(document.sections[0].element) == before
    assert not document.sections[0].dirty


def test_control_content_tags_come_in_first_seen_order_without_duplicates() -> None:
    document = HwpxDocument.new(empty_first_line=True)
    first_run = document.sections[0].paragraphs[0].runs[0].element
    ctrl = etree.SubElement(first_run, f"{HP}ctrl")
    footer = etree.SubElement(ctrl, f"{HP}footer")
    sub_list = etree.SubElement(footer, f"{HP}subList")
    for text in ("가", "나"):
        paragraph = etree.SubElement(sub_list, f"{HP}p")
        run = etree.SubElement(paragraph, f"{HP}run")
        etree.SubElement(run, f"{HP}tbl")
        etree.SubElement(run, f"{HP}t").text = text
        etree.SubElement(run, f"{HP}rect")
    # Whitespace-only text is not content.
    etree.SubElement(etree.SubElement(ctrl, f"{HP}header"), f"{HP}t").text = "  "

    with pytest.raises(HwpxValueError) as caught:
        document.sections[0].clear_body()

    assert caught.value.context["tags"] == ["hp:tbl", "hp:t", "hp:rect"]


def test_the_real_header_footer_fixture_is_refused_and_can_be_stripped() -> None:
    data = (FIXTURES / "hwpxlib_corpus/reader_writer__HeaderFooter.hwpx").read_bytes()

    with pytest.raises(HwpxValueError) as caught:
        _open(data).sections[0].clear_body()
    assert caught.value.code == "section-clear-control-content"
    assert "hp:t" in caught.value.context["tags"]

    document = _open(data)
    report = document.sections[0].clear_body(on_control_content="strip")
    assert report.stripped_controls >= 1
    assert "hp:t" in report.control_content
    assert _nonblank_texts(document.sections[0].paragraphs[0].element) == []
    reopened = _open(document.to_bytes())
    assert reopened.validate().ok
    assert _content_tags_in(reopened.sections[0].paragraphs[0].runs[0].element) == []


# --------------------------------------------------------------------------
# Preconditions fail before any mutation


def test_an_unknown_mode_is_refused_before_anything_changes() -> None:
    document = HwpxDocument.new(empty_first_line=True)
    document.add_paragraph("본문")
    before = document.to_bytes()

    with pytest.raises(HwpxValueError) as caught:
        document.sections[0].clear_body(on_control_content="report")

    assert caught.value.code == "section-clear-mode-invalid"
    assert document.to_bytes() == before


def test_a_first_run_without_section_properties_is_refused() -> None:
    data = (FIXTURES / "reader_robustness/irb_form_blank.hwpx").read_bytes()
    section = _open(data).sections[0]
    before = etree.tostring(section.element)

    with pytest.raises(HwpxValueError) as caught:
        section.clear_body()

    assert caught.value.code == "section-clear-no-section-properties"
    assert etree.tostring(section.element) == before
    assert not section.dirty


def test_section_properties_outside_the_first_run_are_refused() -> None:
    document = HwpxDocument.new(empty_first_line=True)
    first = document.sections[0].paragraphs[0]
    first.element.insert(0, first.element.makeelement(f"{HP}run", {"charPrIDRef": "0"}))
    document.add_paragraph("본문")
    before = document.to_bytes()

    with pytest.raises(HwpxValueError) as caught:
        document.sections[0].clear_body()

    assert caught.value.code == "section-clear-no-section-properties"
    assert document.to_bytes() == before


def test_a_section_without_paragraphs_is_refused() -> None:
    document = HwpxDocument.new(empty_first_line=True)
    section = document.sections[0]
    for paragraph in list(section.element):
        section.element.remove(paragraph)

    with pytest.raises(HwpxValueError) as caught:
        section.clear_body()

    assert caught.value.code == "section-clear-no-section-properties"


def test_clear_body_is_idempotent() -> None:
    document = _open(_generated_source())
    section = document.sections[0]
    section.clear_body()
    once = document.to_bytes()

    report = section.clear_body()

    assert report == ClearBodyReport(0, 0, 0, (), 0, 0)
    assert document.to_bytes() == once


def test_a_call_with_nothing_to_remove_leaves_the_section_clean() -> None:
    document = _open(_generated_source())
    section = document.sections[0]
    section.clear_body()
    reopened = _open(document.to_bytes())
    section = reopened.sections[0]
    section.reset_dirty()

    report = section.clear_body()

    assert report == ClearBodyReport(0, 0, 0, (), 0, 0)
    assert not section.dirty


def test_a_call_that_only_drops_the_layout_cache_marks_the_section_dirty() -> None:
    document = HwpxDocument.new(empty_first_line=True)
    section = document.sections[0]
    first = section.paragraphs[0]
    for cache in first.element.findall(f"{HP}linesegarray"):
        first.element.remove(cache)
    etree.SubElement(first.element, f"{HP}linesegarray")
    section.reset_dirty()

    section.clear_body()

    assert first.element.find(f"{HP}linesegarray") is None
    assert section.dirty


@pytest.mark.parametrize(
    "name",
    ["btn", "radioBtn", "checkBtn", "comboBox", "listBox", "edit", "scrollBar", "compose", "dutmal"],
)
def test_form_objects_and_text_atoms_in_a_control_count_as_content(name: str) -> None:
    document = HwpxDocument.new(empty_first_line=True)
    document.add_paragraph("본문")
    first_run = document.sections[0].paragraphs[0].runs[0].element
    ctrl = etree.SubElement(first_run, f"{HP}ctrl")
    run = etree.SubElement(
        etree.SubElement(etree.SubElement(etree.SubElement(ctrl, f"{HP}header"), f"{HP}subList"), f"{HP}p"),
        f"{HP}run",
    )
    etree.SubElement(run, f"{HP}{name}")
    section = document.sections[0]
    section.reset_dirty()
    before = etree.tostring(section.element)

    with pytest.raises(HwpxValueError) as caught:
        section.clear_body()

    assert caught.value.context["tags"] == [f"hp:{name}"]
    assert etree.tostring(section.element) == before
    assert not section.dirty

    report = section.clear_body(on_control_content="strip")
    assert report.control_content == (f"hp:{name}",)
    assert report.stripped_controls == 1


def test_a_form_object_in_the_real_corpus_control_is_refused() -> None:
    # A Hancom-saved form object, moved into a kept control's header story.
    buttons = _open((FIXTURES / "hwpxlib_corpus/reader_writer__SimpleButtons.hwpx").read_bytes())
    button = buttons.sections[0].paragraphs[0].runs[0].element.find(f"{HP}checkBtn")
    document = HwpxDocument.new(empty_first_line=True)
    first_run = document.sections[0].paragraphs[0].runs[0].element
    ctrl = etree.SubElement(first_run, f"{HP}ctrl")
    story_run = etree.SubElement(
        etree.SubElement(etree.SubElement(etree.SubElement(ctrl, f"{HP}footer"), f"{HP}subList"), f"{HP}p"),
        f"{HP}run",
    )
    story_run.append(copy.deepcopy(button))

    with pytest.raises(HwpxValueError) as caught:
        document.sections[0].clear_body()

    assert caught.value.context["tags"] == ["hp:checkBtn"]


# --------------------------------------------------------------------------
# Controls Hancom writes in a later run of the first paragraph


def _control_counts(section) -> dict[str, int]:
    """Controls held by the first paragraph's runs, the ones clear_body keeps.

    (A control inside a table in that paragraph goes with the table.)
    """
    controls = section.paragraphs[0].element.findall(f"{HP}run/{HP}ctrl")
    return {
        name: sum(len(control.findall(f"{HP}{name}")) for control in controls)
        for name in ("pageNum", "header", "pageHiding")
    }


def test_controls_in_a_later_run_of_the_first_paragraph_stay() -> None:
    # Hancom-saved: the page number and the header sit in the second run.
    document = _open((FIXTURES / "m2_corpus/public_official_table.hwpx").read_bytes())
    section = document.sections[0]
    before = _control_counts(section)
    assert before["pageNum"] == 1 and before["header"] == 1

    section.clear_body(on_control_content="keep")

    assert _control_counts(section) == before
    reopened = _open(document.to_bytes())
    assert _control_counts(reopened.sections[0]) == before
    assert reopened.validate().ok


def test_page_hiding_and_numbering_in_the_second_run_stay() -> None:
    document = _open((FIXTURES / "m3_gongmun_gold/mfds_admin_notice.hwpx").read_bytes())
    for section in document.sections:
        before = _control_counts(section)
        section.clear_body(on_control_content="keep")
        assert _control_counts(section) == before


def test_text_after_a_child_in_a_kept_header_counts_as_content() -> None:
    from hwpx.errors import HwpxValueError

    document = HwpxDocument.new(empty_first_line=True)
    document.page.set_header(text="x")
    section = document.sections[0]
    header = next(section.element.iter(f"{HP}header"))
    text = next(header.iter(f"{HP}t"))
    text.text = None
    tab = etree.SubElement(text, f"{HP}tab")
    tab.tail = "홍길동"

    with pytest.raises(HwpxValueError) as caught:
        section.clear_body()
    assert caught.value.code == "section-clear-control-content"

    section.clear_body(on_control_content="strip")
    assert not any(
        (node.text or "").strip() or (node.tail or "").strip()
        for header in section.element.iter(f"{HP}header")
        for node in header.iter()
    )


# -- keep_column_changes (asks10b) -----------------------------------------------------------------

_COLUMNS = Path(__file__).parent / "fixtures" / "hancom_saved" / "pages_columns_change_text_after_definition.hwpx"


def test_keep_column_changes_keeps_the_paragraphs_that_change_the_columns() -> None:
    # Hangul writes a change of columns in the middle of a section as an hp:ctrl holding hp:colPr in a later
    # paragraph's run (here paragraphs 4 and 11: two columns, then one again).
    with HwpxDocument.open(_COLUMNS) as doc:
        section = doc.sections[0]
        ids = [section.paragraphs[i].element.get("id") for i in (4, 11)]
        counts = [section.paragraphs[i].element.find(f".//{HP}colPr").get("colCount") for i in (4, 11)]
        report = section.clear_body(keep_column_changes=True)
        assert report.kept_column_paragraphs == 2
        assert report.removed_paragraphs == 15 - 1 - 2
        assert report.to_dict()["keptColumnParagraphs"] == 2
        kept = section.paragraphs[1:]
        assert [p.element.get("id") for p in kept] == ids
        assert [p.element.find(f".//{HP}colPr").get("colCount") for p in kept] == counts
        for paragraph in kept:
            assert paragraph.text == "" and paragraph.element.find(f"{HP}linesegarray") is None
            assert [child.tag for run in paragraph.element.findall(f"{HP}run") for child in run] == [f"{HP}ctrl"]
        assert section.clear_body(keep_column_changes=True).kept_column_paragraphs == 2  # again: nothing left to do


def test_by_default_the_column_changes_go_as_before() -> None:
    with HwpxDocument.open(_COLUMNS) as doc:
        report = doc.sections[0].clear_body()
        assert report.removed_paragraphs == 14 and len(doc.sections[0].paragraphs) == 1
        assert "keptColumnParagraphs" not in report.to_dict()
        with pytest.raises(HwpxValueError) as caught:
            doc.sections[0].clear_body(keep_column_changes=1)  # type: ignore[arg-type]
        assert caught.value.code == "section-clear-mode-invalid"


def test_a_kept_column_change_holding_content_follows_on_control_content() -> None:
    # nothing in a kept column change goes silently: content beside the column definition (here a footnote put in
    # the same hp:ctrl) is refused by default, kept with "keep", removed and reported with "strip"
    def opened() -> HwpxDocument:
        doc = HwpxDocument.open(_COLUMNS)
        donor = HwpxDocument.new()
        donor.notes.add_footnote("주", paragraph=donor.add_paragraph("가"))
        note = copy.deepcopy(donor.paragraphs[0].element.find(f".//{HP}footNote"))
        doc.sections[0].paragraphs[4].element.find(f".//{HP}colPr").getparent().append(note)
        return doc

    with opened() as doc:
        before = etree.tostring(doc.sections[0].element)
        with pytest.raises(HwpxValueError) as caught:
            doc.sections[0].clear_body(keep_column_changes=True)
        assert caught.value.code == "section-clear-control-content"
        assert etree.tostring(doc.sections[0].element) == before  # refused before anything changed
    with opened() as doc:
        report = doc.sections[0].clear_body(keep_column_changes=True, on_control_content="strip")
        assert report.kept_column_paragraphs == 2 and report.stripped_controls == 1 and "hp:t" in report.control_content
        assert doc.sections[0].element.find(f".//{HP}footNote") is None
    with opened() as doc:
        doc.sections[0].clear_body(keep_column_changes=True, on_control_content="keep")
        assert doc.sections[0].paragraphs[1].element.find(f".//{HP}footNote") is not None


def test_clear_content_empties_a_paragraph_and_keeps_its_section_settings() -> None:
    with HwpxDocument.new() as doc:
        first = doc.add_paragraph("첫 문단")
        doc.page.set_header(text="머리말")
        first.add_table(1, 1)
        doc.notes.add_footnote("각주", paragraph=first)
        first.add_bookmark("책갈피")
        with pytest.raises(HwpxValueError) as caught:
            first.clear_content()  # the header's text stays only with "keep" or goes with "strip"
        assert caught.value.code == "section-clear-control-content"
        report = first.clear_content(on_control_content="keep")
        assert first.text == ""
        names = [[tag_local_name(child.tag) for child in run] for run in first.element.findall(f"{HP}run")]
        assert names[0][0] == "secPr" and names[-1] == ["t"]
        controls = [tag_local_name(inner.tag) for ctrl in first.element.iter(f"{HP}ctrl") for inner in ctrl]
        assert "colPr" in controls and "header" in controls
        assert not {"tbl", "footNote", "bookmark"} & {tag_local_name(n.tag) for n in first.element.iter()}
        assert report.stripped_run_children >= 3
        first.clear_content(keep_headers=False)
        controls = [tag_local_name(inner.tag) for ctrl in first.element.iter(f"{HP}ctrl") for inner in ctrl]
        assert controls == ["colPr"]
        HwpxDocument.open(doc.to_bytes()).close()


def test_clear_content_of_a_later_paragraph_leaves_an_empty_line() -> None:
    with HwpxDocument.new() as doc:
        doc.add_paragraph("첫")
        later = doc.add_paragraph("둘째 문단")
        later.add_run("굵게", bold=True)
        later.clear_content()
        assert later.text == "" and [len(run) for run in later.element.findall(f"{HP}run")] == [1]
