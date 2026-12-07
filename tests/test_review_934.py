# SPDX-License-Identifier: Apache-2.0
"""The cases the owner's review of #934 found, each as it was reported."""

from __future__ import annotations

import io
import time
import warnings
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import pytest
from lxml import etree

from hwpx import HwpxDocument, _write_guard
from hwpx.oxml._line_caches import cache_elements

HANCOM = Path(__file__).parent / "fixtures" / "hancom_saved"
FORM = HANCOM / "formfit_glyph_cells.hwpx"
HP = "{http://www.hancom.co.kr/hwpml/2011/paragraph}"


class Refused(BaseException):
    pass


def _refusing(name: str) -> None:
    raise Refused(name)


@contextmanager
def _refused_after_its_last_step() -> Any:
    _write_guard._refuse_after = _refusing
    try:
        with pytest.raises(Refused):
            yield
    finally:
        _write_guard._refuse_after = None


def _section_bytes(doc: HwpxDocument) -> bytes:
    return etree.tostring(doc.oxml.sections[0].element)


def test_what_an_argument_wrote_while_it_was_read_stays_when_the_call_is_refused() -> None:
    doc = HwpxDocument.new()
    paragraph = doc.add_paragraph("원래 글")
    node = next(paragraph.element.iter(f"{HP}t"))
    runs = len(paragraph.runs)

    class Widths:
        def __iter__(self) -> Any:
            node.text = "콜백이 쓴 글"
            yield -1

    with pytest.raises(Exception) as refused:
        paragraph.add_run("\t", tab_widths=Widths())
    assert getattr(refused.value, "code", None) == "paragraph-tab-widths"
    assert node.text == "콜백이 쓴 글"
    assert len(paragraph.runs) == runs


@pytest.mark.parametrize("extra", ["comment", "element"])
def test_a_refusal_puts_korean_comments_and_names_back_as_they_were(extra: str) -> None:
    doc = HwpxDocument.open(FORM)
    paragraph = doc.paragraphs[0]
    if extra == "comment":
        paragraph.element.append(etree.Comment("검토 메모"))
    else:
        etree.SubElement(paragraph.element, "{urn:x}확장").text = "값"
    before = _section_bytes(doc)

    with pytest.raises(TypeError):
        paragraph.add_run("x", attributes={"bad": 1})

    assert _section_bytes(doc) == before


def test_a_manifest_edited_on_its_tree_is_saved() -> None:
    doc = HwpxDocument.open(FORM)
    next(doc.oxml.manifest.iter("{*}title")).text = "새 문서명"

    again = HwpxDocument.open(io.BytesIO(doc.to_bytes()))

    assert next(again.oxml.manifest.iter("{*}title")).text == "새 문서명"


def test_a_header_reordered_on_its_tree_is_checked_before_the_save() -> None:
    doc = HwpxDocument.open(FORM)
    shapes = next(doc.oxml.headers[0].element.iter("{*}charProperties"))
    first, second = (next(node for node in shapes if node.get("id") == ident) for ident in ("0", "1"))
    shapes.remove(second)
    shapes.insert(list(shapes).index(first), second)

    with pytest.warns(UserWarning, match="header-definition-ids-not-places|where Hancom reads"):
        doc.to_bytes()


@pytest.mark.parametrize("on", ["section", "document"])
def test_a_refused_clear_layout_cache_puts_the_caches_back(on: str) -> None:
    doc = HwpxDocument.open(FORM)
    section = doc.oxml.sections[0]
    before = _section_bytes(doc)
    assert len(cache_elements(section.element)) == 73

    with _refused_after_its_last_step():
        (section if on == "section" else doc.oxml).clear_layout_cache()

    assert _section_bytes(doc) == before
    assert not section.dirty


def test_a_refused_add_paragraph_on_a_long_body_takes_off_only_the_new_paragraph() -> None:
    doc = HwpxDocument.new()
    for index in range(50):
        doc.add_paragraph(f"문단 {index}")
    before = _section_bytes(doc)

    with _refused_after_its_last_step():
        doc.add_paragraph("거부됨")

    assert _section_bytes(doc) == before


def _appending(count: int) -> float:
    doc = HwpxDocument.new()
    for index in range(count):
        doc.add_paragraph(f"p{index}")
    started = time.perf_counter()
    for _ in range(100):
        doc.add_paragraph("new")
    return time.perf_counter() - started


def test_adding_a_paragraph_costs_no_more_on_a_long_body() -> None:
    short, long = min(_appending(100) for _ in range(2)), min(_appending(5000) for _ in range(2))
    assert long < short * 3 + 0.05, (short, long)  # was ~25x before the review: the whole body was listed


def _cached_texts(doc: HwpxDocument) -> int:
    saved = HwpxDocument.open(io.BytesIO(doc.to_bytes()))
    return sum(len(cache_elements(section.element)) for section in saved.oxml.sections)


def test_columns_given_other_widths_take_the_body_caches() -> None:
    doc = HwpxDocument.open(HANCOM / "columns_unequal_widths_written_as_shares.hwpx")
    before = _cached_texts(doc)
    sizes = list(doc.oxml.sections[0].element.iter(f"{HP}colSz"))
    sizes[0].set("width", "4000")
    sizes[1].set("width", "27997")

    assert before > 0
    assert _cached_texts(doc) == 0


def test_a_cell_turned_vertical_loses_its_caches() -> None:
    doc = HwpxDocument.open(FORM)
    cells = list(doc.oxml.sections[0].element.iter(f"{HP}tc"))
    place, cell = next((index, cell) for index, cell in enumerate(cells) if cell.find(f".//{HP}linesegarray") is not None)
    cell.find(f"{HP}subList").set("textDirection", "VERTICAL")

    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        saved = HwpxDocument.open(io.BytesIO(doc.to_bytes()))

    assert cache_elements(list(saved.oxml.sections[0].element.iter(f"{HP}tc"))[place]) == []


# -- the second round ------------------------------------------------------------------------------


def _paragraph_with_text() -> tuple[HwpxDocument, Any, Any, int]:
    doc = HwpxDocument.new()
    paragraph = doc.add_paragraph("원래 글")
    return doc, paragraph, next(paragraph.element.iter(f"{HP}t")), len(paragraph.runs)


def test_a_str_subclass_argument_that_edits_the_text_keeps_its_edit() -> None:
    doc, paragraph, node, runs = _paragraph_with_text()

    class Text(str):
        def count(self, *args: Any) -> int:
            node.text = "str 콜백"
            return super().count(*args)

    with pytest.raises(Exception) as refused:
        paragraph.add_run(Text("\t"), tab_widths=[-1])
    assert getattr(refused.value, "code", None) == "paragraph-tab-widths"
    assert node.text == "str 콜백"
    assert len(paragraph.runs) == runs


def test_a_refused_add_run_leaves_no_tab_in_the_saved_file_and_the_callers_edit_in_it() -> None:
    doc, paragraph, node, runs = _paragraph_with_text()

    class Width(int):
        def __str__(self) -> str:
            node.text = "int 콜백"
            raise ValueError("no width")

    class Widths(list):  # type: ignore[type-arg]
        pass

    with pytest.raises(ValueError):
        paragraph.add_run("\t", tab_widths=Widths([Width(400)]))

    out = io.BytesIO()
    doc.save(out)
    again = HwpxDocument.open(out.getvalue()).paragraphs[-1]
    assert again.text == "int 콜백"
    assert len(again.runs) == runs


def test_a_call_under_cprofile_runs_and_leaves_no_guard_behind() -> None:
    import cProfile

    doc, paragraph, _node, runs = _paragraph_with_text()

    class Widths(list):  # type: ignore[type-arg]
        pass

    run = cProfile.Profile().runcall(paragraph.add_run, "\t", tab_widths=Widths([400]))

    assert run is not None and len(paragraph.runs) == runs + 1
    assert _write_guard._RUNNING.get() == ()


def test_a_manifest_edit_made_before_the_metadata_is_written_is_saved_with_it() -> None:
    doc = HwpxDocument.open(FORM)
    lang = "{http://www.w3.org/XML/1998/namespace}lang"
    next(doc.oxml.manifest.iter("{*}title")).set(lang, "ko")
    doc.parts.set_document_metadata(creator="검토자")

    out = io.BytesIO()
    doc.save(out)

    again = HwpxDocument.open(out.getvalue())
    assert next(again.oxml.manifest.iter("{*}title")).get(lang) == "ko"
    assert again.parts.metadata.creator == "검토자"


# -- the third round -------------------------------------------------------------------------------


def test_a_run_the_argument_adds_stays_and_the_refused_tab_goes() -> None:
    import copy

    doc, paragraph, _node, runs = _paragraph_with_text()

    class Width(int):
        def __str__(self) -> str:
            original = next(run for run in paragraph.element.findall(f"{HP}run") if run.find(f"{HP}t") is not None)
            extra = copy.deepcopy(original)
            next(extra.iter(f"{HP}t")).text = "콜백 글"
            paragraph.element.append(extra)
            raise ValueError("no width")

    with pytest.raises(ValueError):
        paragraph.add_run("\t", tab_widths=[Width(400)])

    out = io.BytesIO()
    doc.save(out)
    again = HwpxDocument.open(out.getvalue()).paragraphs[-1]
    assert again.text == "원래 글콜백 글"
    assert len(again.runs) == runs + 1


@pytest.mark.parametrize("profiled", [False, True])
def test_a_refused_call_saves_the_same_with_or_without_a_profiler(profiled: bool) -> None:
    import cProfile

    doc, paragraph, node, runs = _paragraph_with_text()

    class Widths(list):  # type: ignore[type-arg]
        def __iter__(self) -> Any:
            node.text = "콜백 글"
            return iter([-1])

    def edit() -> Any:
        return paragraph.add_run("\t", tab_widths=Widths([-1]))

    with pytest.raises(Exception) as refused:
        cProfile.Profile().runcall(edit) if profiled else edit()

    assert getattr(refused.value, "code", None) == "paragraph-tab-widths"
    assert _write_guard._RUNNING.get() == ()
    again = HwpxDocument.open(io.BytesIO(doc.to_bytes())).paragraphs[-1]
    assert (again.text, len(again.runs)) == ("콜백 글", runs)


# -- the fourth round ------------------------------------------------------------------------------


def test_a_run_the_argument_moves_lands_where_it_was_moved_and_the_refused_tab_goes() -> None:
    doc = HwpxDocument.new()
    paragraph = doc.add_paragraph("A")
    paragraph.add_run("B")
    runs = len(paragraph.runs)
    first = next(run for run in paragraph.element.findall(f"{HP}run") if run.findtext(f"{HP}t") == "A")

    class Width(int):
        def __str__(self) -> str:
            paragraph.element.append(first)  # A to the end, past the tab the call put in
            raise ValueError("no width")

    with pytest.raises(ValueError):
        paragraph.add_run("\t", tab_widths=[Width(400)])

    out = io.BytesIO()
    doc.save(out)
    again = HwpxDocument.open(out.getvalue()).paragraphs[-1]
    assert again.text == "BA"
    assert len(again.runs) == runs


@pytest.mark.parametrize("hooks", ["cprofile", "cprofile+trace", "trace"])
def test_a_refused_call_saves_the_same_under_a_python_tracer_too(hooks: str) -> None:
    import cProfile
    import sys

    doc, paragraph, node, runs = _paragraph_with_text()
    seen: list[str] = []

    def trace(frame: Any, event: str, arg: Any) -> Any:
        seen.append(event)
        return trace

    class Widths(list):  # type: ignore[type-arg]
        def __iter__(self) -> Any:
            node.text = "콜백 글"
            return iter([-1])

    def edit() -> Any:
        return paragraph.add_run("\t", tab_widths=Widths([-1]))

    held = sys.gettrace()
    if "trace" in hooks:
        sys.settrace(trace)
    try:
        with pytest.raises(Exception) as refused:
            cProfile.Profile().runcall(edit) if "cprofile" in hooks else edit()
        after = sys.gettrace()
    finally:
        sys.settrace(held)

    assert getattr(refused.value, "code", None) == "paragraph-tab-widths"
    if "trace" in hooks:
        assert after is trace  # the tracer is handed back as it was, and was told of the call
        assert "call" in seen and "return" in seen
    assert _write_guard._RUNNING.get() == ()
    again = HwpxDocument.open(io.BytesIO(doc.to_bytes())).paragraphs[-1]
    assert (again.text, len(again.runs)) == ("콜백 글", runs)


# -- the fifth round -------------------------------------------------------------------------------


def test_validate_leaves_the_package_as_it_was_and_the_title_edit_is_still_saved() -> None:
    doc = HwpxDocument.open(io.BytesIO(HwpxDocument.new().to_bytes()))
    package = doc.package
    path = package.main_content.full_path
    title = doc.oxml.manifest.find(".//{*}title")
    assert title is not None
    title.text = "검증 뒤에도 남는 제목"

    before = package.read(path)
    doc.validate()
    assert package.read(path) == before  # a validation reads the document
    assert title.text == "검증 뒤에도 남는 제목"

    out = io.BytesIO()
    doc.save(out)
    again = HwpxDocument.open(out.getvalue())
    saved = again.oxml.manifest.find(".//{*}title")
    assert saved is not None and saved.text == "검증 뒤에도 남는 제목"


def test_a_refused_save_leaves_a_title_edit_pending_for_the_next_save() -> None:
    doc = HwpxDocument.open(io.BytesIO(HwpxDocument.new().to_bytes()))
    package = doc.package
    path = package.main_content.full_path
    title = doc.oxml.manifest.find(".//{*}title")
    assert title is not None
    title.text = "거부 뒤에도 남는 제목"
    before = package.read(path)

    with pytest.raises(Exception):
        doc.save(io.BytesIO(), mode="patch", fallback="error")  # a manifest rewrite is no patch
    assert package.read(path) == before

    out = io.BytesIO()
    doc.save(out)
    saved = HwpxDocument.open(out.getvalue()).oxml.manifest.find(".//{*}title")
    assert saved is not None and saved.text == "거부 뒤에도 남는 제목"
