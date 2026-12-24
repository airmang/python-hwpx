# SPDX-License-Identifier: Apache-2.0
"""Fixes that went in without a test, each pinned here.

Every fix commit of the repository was put back to how it was before the fix, one at a time, and the
tests were run. A fix whose removal no test noticed, and whose effect can be told from the files Hancom
Office saved (``tests/fixtures/hancom_saved``) or the hwpxlib project's (``tests/fixtures/hwpxlib_corpus``),
gets a test here. Each test names the fix and fails when that fix is taken out again.
"""

from __future__ import annotations

import base64
import io
import os
import re
import zipfile
from pathlib import Path

import pytest
from lxml import etree

import hwpx.layout._page_measure as page_measure
from hwpx import HwpxDocument
from hwpx.errors import HwpxValueError
from hwpx.layout.pages import estimate_pages
from hwpx.layout.report import LayoutFinding, LayoutLintReport
from hwpx.oxml.body import parse_run_element
from hwpx.patch import paragraph_patch
from hwpx.quality import QualityPolicy, SavePipeline
from hwpx.quality.save_pipeline import REFERENCE_INTEGRITY_FAILED

_FIXTURES = Path(__file__).resolve().parent / "fixtures"
_REAL = sorted(p for p in _FIXTURES.rglob("*.hwpx") if p.parent.name in {"hancom_saved", "hwpxlib_corpus"})
_HP = "http://www.hancom.co.kr/hwpml/2011/paragraph"
#: A file Hancom Office saved: a table in its first paragraph, then three paragraphs of text.
_HANCOM_SAVED = _FIXTURES / "hancom_saved" / "border_3d.hwpx"
_PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg==")


def _count(element: str) -> int:
    opening = re.compile(rb"<hp:" + element.encode() + rb"[\s/>]")
    total = 0
    for path in _REAL:
        with zipfile.ZipFile(path) as archive:
            for name in archive.namelist():
                if name.endswith(".xml"):
                    total += len(opening.findall(archive.read(name)))
    return total


def _run_holding(element: str) -> etree._Element:
    return etree.fromstring(f'<hp:run xmlns:hp="{_HP}" charPrIDRef="0"><hp:{element} id="1"/><hp:t>x</hp:t></hp:run>')


def test_a_sound_is_an_ole_object_so_hp_audio_is_kept_as_it_is_and_not_read_as_an_object() -> None:
    # #89: Hancom Office 2024 saves an inserted sound as hp:ole and writes no hp:audio. No file Hancom or
    # hwpxlib saved holds one, while hp:ole is there. An element no real document holds is kept through a
    # save as it stands and is not listed among a run's objects.
    assert _count("audio") == 0
    assert _count("ole") > 0

    sound = parse_run_element(_run_holding("audio"))
    assert sound.inline_objects == []
    assert [child.name for child in sound.other_children] == ["audio"]

    embedded = parse_run_element(_run_holding("ole"))
    assert [obj.name for obj in embedded.inline_objects] == ["ole"]


# -- a receipt says what happened (the fix "stop reporting work that did not happen") ------------------


def _only(**checks: object) -> QualityPolicy:
    off = {"render_check": "off", "require_visual_complete": False, "require_reference_integrity": False,
           "require_open_safety": False, "layout_lint": "off"}
    return QualityPolicy(**{**off, **checks})  # type: ignore[arg-type]


def _raises(*_args: object, **_kwargs: object) -> None:
    raise RuntimeError("the check broke")


def test_a_layout_lint_that_was_switched_off_is_unverified_and_one_that_ran_has_passed(tmp_path: Path) -> None:
    data = _HANCOM_SAVED.read_bytes()

    skipped = SavePipeline().run(data, output_path=tmp_path / "skipped.hwpx", quality=_only())
    assert (skipped.ok, skipped.layout.ok, skipped.layout.status) == (True, True, "unverified")
    assert skipped.layout.unverified_reason == "layout_lint policy is 'off'"
    assert skipped.to_dict()["layout"]["status"] == "unverified"

    ran = SavePipeline().run(data, output_path=tmp_path / "ran.hwpx", quality=_only(layout_lint="strict"))
    assert (ran.ok, ran.layout.status, ran.layout.unverified_reason) == (True, "passed", None)


def test_a_layout_lint_that_raised_is_unverified_not_passed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("hwpx.layout.lint.lint_layout", _raises)

    report = SavePipeline().run(
        _HANCOM_SAVED.read_bytes(), output_path=tmp_path / "out.hwpx", quality=_only(layout_lint="strict"))

    assert (report.layout.ok, report.layout.status) == (True, "unverified")  # it does not block: nothing was found
    assert report.layout.unverified_reason == "layout lint raised RuntimeError: the check broke"
    assert report.warnings == ["layout lint unverified: layout lint raised RuntimeError: the check broke"]


def test_a_reference_check_that_could_not_run_fails_the_save_that_required_it(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    data = _HANCOM_SAVED.read_bytes()
    required = _only(require_reference_integrity=True)

    checked = SavePipeline().run(data, output_path=tmp_path / "checked.hwpx", quality=required)
    assert (checked.ok, checked.error_codes) == (True, [])

    monkeypatch.setattr("hwpx.tools.id_integrity.check_id_integrity", _raises)
    unchecked = SavePipeline().run(data, output_path=tmp_path / "unchecked.hwpx", quality=required)
    assert (unchecked.ok, unchecked.error_codes) == (False, [REFERENCE_INTEGRITY_FAILED])
    assert "could not be verified: RuntimeError: the check broke" in str(unchecked.errors[0])
    assert not (tmp_path / "unchecked.hwpx").exists()


@pytest.mark.parametrize(("severities", "status"), [(["error", "warning"], "failed"), (["warning"], "warned"), ([], "passed")])
def test_a_lint_report_is_failed_warned_or_passed_by_what_it_found(severities: list[str], status: str) -> None:
    lint = LayoutLintReport(findings=[LayoutFinding("code", "message", severity) for severity in severities])  # type: ignore[arg-type]

    assert lint.to_quality_report().status == status


def test_a_patch_thrown_away_with_its_set_is_listed_as_discarded_not_applied(tmp_path: Path) -> None:
    data = _HANCOM_SAVED.read_bytes()
    there = {"section_path": "Contents/section0.xml", "paragraph_index": 1, "text": "바꾼 글"}
    not_there = {"section_path": "Contents/section0.xml", "paragraph_index": 5, "text": "없는 문단"}
    assert len(paragraph_patch(data, [there]).applied) == 1

    result = paragraph_patch(data, [there, not_there], output_path=tmp_path / "out.hwpx")

    assert result.applied == ()
    assert [(item.paragraph_index, item.replacement_text) for item in result.discarded] == [(1, "바꾼 글")]
    assert [item.reason for item in result.skipped] == ["paragraph index not found"]
    assert result.output_is_source_copy and (tmp_path / "out.hwpx").read_bytes() == data
    told = result.to_dict()
    assert len(told["discarded"]) == 1 and told["outputIsSourceCopy"] is True


# -- a picture set as a character is not placed from the paper ------------------------------------------


def _frames_of_objects_set_as_characters() -> set[tuple[str, str]]:
    place = re.compile(rb"<hp:pos\b([^>]*)>")
    frames: set[tuple[str, str]] = set()
    for path in _REAL:
        with zipfile.ZipFile(path) as archive:
            for name in archive.namelist():
                if name.endswith(".xml"):
                    for found in place.finditer(archive.read(name)):
                        attributes = dict(re.findall(rb'(\w+)="([^"]*)"', found.group(1)))
                        if attributes.get(b"treatAsChar") == b"1":
                            frames.add((attributes[b"vertRelTo"].decode(), attributes[b"horzRelTo"].decode()))
    return frames


def test_a_picture_set_as_a_character_is_refused_a_place_on_the_paper() -> None:
    # Every object Hancom or hwpxlib saved as a character (4,649 of them) is placed from its paragraph;
    # none is placed from the paper or the page. Asking for both at once is refused before anything changes.
    assert _frames_of_objects_set_as_characters() == {("PARA", "COLUMN"), ("PARA", "PARA")}

    document = HwpxDocument.new()
    item = document.media.add_image(_PNG, "png")
    paragraph = document.add_paragraph("anchor")
    before = etree.tostring(paragraph.element)
    on_paper = {"vertRelTo": "PAPER", "horzRelTo": "PAPER", "vertOffset": 1000, "horzOffset": 1000}

    with pytest.raises(HwpxValueError) as refused:
        paragraph.add_picture(item, treat_as_char=True, pos_overrides=on_paper)
    assert refused.value.code == "shape-position-unsupported"
    assert etree.tostring(paragraph.element) == before

    floating = paragraph.add_picture(item, treat_as_char=False, pos_overrides=on_paper)
    place = floating.element.find(f"{{{_HP}}}pos")
    assert (place.get("treatAsChar"), place.get("vertRelTo"), place.get("horzRelTo")) == ("0", "PAPER", "PAPER")


# -- a row Hancom split over a page end is as tall as its lines and its tables' pieces (#600) ----------


def _without_line_caches(data: bytes) -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(data)) as source, zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as target:
        for info in source.infolist():
            payload = source.read(info.filename)
            if info.filename.startswith("Contents/section"):
                root = etree.fromstring(payload)
                for cache in list(root.iter(f"{{{_HP}}}linesegarray")):
                    cache.getparent().remove(cache)
                payload = etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True)
            target.writestr(info, payload)
    return out.getvalue()


def _place(cell: etree._Element) -> tuple[int, ...]:
    steps = []
    while cell.getparent() is not None:
        steps.append(cell.getparent().index(cell))
        cell = cell.getparent()
    return tuple(reversed(steps))


_NESTED = sorted((_FIXTURES / "hancom_saved").glob("pages_*nested*.hwpx"))
#: Two of the three files in which the row came out shorter before the fix. With ``HWPX_EVERY_FIXTURE=1``
#: (the daily ``Every fixture`` workflow, and the release runbook) the check takes every file of ``_NESTED``.
_NESTED_SAMPLE = [
    _FIXTURES / "hancom_saved" / "pages_nested_table_rows_holding_tables_split.hwpx",
    _FIXTURES / "hancom_saved" / "pages_nested_tables_with_merged_rows_split_cell_by_cell.hwpx",
]
_EVERY_FIXTURE = os.environ.get("HWPX_EVERY_FIXTURE") == "1"


def test_a_row_whose_tables_split_is_as_tall_from_hancoms_line_caches_as_without_them(
        monkeypatch: pytest.MonkeyPatch) -> None:
    # The line caches of a cell Hancom split over a page end start over at the top of each page. Measured from
    # them alone the row came out shorter than its lines and its tables' pieces, and a table that overran the
    # page was kept on it. The row is as tall as it is measured without the caches, and the estimate without
    # them is the one checked against Hancom's pages and lines (tests/test_layout_page_estimate.py).
    measure_row = page_measure._cell_row
    heights: dict[tuple[int, ...], set[int]] = {}

    def recorded(measure: object, table: object, cell: etree._Element, width: int | None = None) -> object:
        row = measure_row(measure, table, cell, width)  # type: ignore[arg-type]
        if row.pieces:
            heights.setdefault(_place(cell), set()).add(row.height)
        return row

    monkeypatch.setattr(page_measure, "_cell_row", recorded)

    def rows_of(data: bytes) -> dict[tuple[int, ...], set[int]]:
        heights.clear()
        estimate_pages(data)
        return {place: set(found) for place, found in heights.items()}

    rows = files = 0
    for path in _NESTED if _EVERY_FIXTURE else _NESTED_SAMPLE:
        data = path.read_bytes()
        from_caches = rows_of(data)
        if from_caches:
            assert from_caches == rows_of(_without_line_caches(data)), path.name
            rows, files = rows + len(from_caches), files + 1
    if _EVERY_FIXTURE:
        assert rows >= 100 and files >= 15  # 111 rows in 15 of the 54 files when this was written
    else:
        assert rows == 37 and files == 2
