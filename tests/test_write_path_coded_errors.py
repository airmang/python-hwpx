# SPDX-License-Identifier: Apache-2.0
"""Refusals on the write paths carry a code and a way out, and leave the target as it was (issue 831,
the write-path part). Each case through 7.0.3 raised a bare Python error. Documents are built in the
test."""

from __future__ import annotations

import io
import os
import warnings
from pathlib import Path

import pytest

from hwpx import HwpxDocument
from hwpx.body_patch import apply_body_ops
from hwpx.errors import HwpxError, HwpxTypeError, HwpxValueError, SaveTargetError
from hwpx.opc.package import HwpxArchiveError
from hwpx.patch import paragraph_patch, replace_package_text
from hwpx.plan import PlanValidationError, apply_edit_plan, validate_edit_plan
from hwpx.quality import write_bytes_atomically
from hwpx.table_patch import apply_table_ops, fill_cells
from hwpx.tools.repair import normalize_package_namespaces


def _base() -> bytes:
    doc = HwpxDocument.new()
    doc.add_paragraph("alpha one")
    doc.add_paragraph("beta two")
    table = doc.add_table(2, 2)
    for row in range(2):
        for col in range(2):
            table.set_cell_text(row, col, f"c{row}{col}")
    return doc.to_bytes()


def _tree(folder: Path) -> list[str]:
    return sorted(path.relative_to(folder).as_posix() for path in folder.rglob("*"))


_ROUTES = {
    "paragraph_patch": lambda s, o, t="N": paragraph_patch(s, [{"paragraph_index": 1, "text": t}], output_path=o),
    "fill_cells": lambda s, o, t="N": fill_cells(s, [{"table_index": 0, "row": 0, "col": 0, "text": t}], output_path=o),
    "apply_table_ops": lambda s, o, t="N": apply_table_ops(
        s, [{"op": "fill_cell", "table_index": 0, "row": 0, "col": 0, "text": t}], output_path=o),
    "apply_body_ops": lambda s, o, t="N": apply_body_ops(
        s, [{"op": "set_paragraph_text", "index": 1, "text": t}], output_path=o),
    "apply_body_ops replace_text": lambda s, o, t="N": apply_body_ops(
        s, [{"op": "replace_text", "find": "alpha", "replace": t}], output_path=o),
    "apply_body_ops insert texts": lambda s, o, t="N": apply_body_ops(
        s, [{"op": "insert_paragraph_by_clone", "ref_index": 1, "texts": [t]}], output_path=o),
    "replace_package_text": lambda s, o, t="N": replace_package_text(s, {"alpha": t}, output_path=o),
}


# --------------------------------------------------------------------------- #
# A target the file system will not write: SaveTargetError with a code (still the OSError Python raised)
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("route", list(_ROUTES))
def test_a_folder_as_the_output_is_a_coded_save_target_error(route: str, tmp_path: Path) -> None:
    source = tmp_path / "doc.hwpx"
    source.write_bytes(_base())
    folder = tmp_path / "out"
    folder.mkdir()

    with pytest.raises(SaveTargetError) as refused:
        _ROUTES[route](source, folder)

    assert refused.value.code == "save-target-is-folder"
    assert isinstance(refused.value, OSError)
    assert _tree(tmp_path) == ["doc.hwpx", "out"]


@pytest.mark.parametrize("route", list(_ROUTES))
def test_a_missing_folder_is_a_coded_save_target_error(route: str, tmp_path: Path) -> None:
    source = tmp_path / "doc.hwpx"
    source.write_bytes(_base())

    with pytest.raises(SaveTargetError) as refused:
        _ROUTES[route](source, tmp_path / "missing" / "out.hwpx")

    assert refused.value.code == "save-target-folder-missing"
    assert isinstance(refused.value, FileNotFoundError)  # an existing ``except FileNotFoundError`` still holds
    assert _tree(tmp_path) == ["doc.hwpx"]


def test_a_denied_target_is_a_coded_save_target_error_and_still_a_permission_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from hwpx.quality import save_pipeline

    def denied(_source: object, _target: object) -> None:
        raise PermissionError(13, "denied")

    monkeypatch.setattr(save_pipeline.os, "replace", denied)
    target = tmp_path / "out.hwpx"
    target.write_bytes(b"before")
    with pytest.raises(PermissionError) as refused:
        write_bytes_atomically(target, b"data")
    assert isinstance(refused.value, SaveTargetError) and refused.value.code == "save-target-denied"
    assert refused.value.context["path"] == os.path.abspath(target)
    assert target.read_bytes() == b"before" and _tree(tmp_path) == ["out.hwpx"]


# --------------------------------------------------------------------------- #
# Text XML cannot hold: refused before anything is built
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("route", list(_ROUTES))
def test_text_xml_cannot_hold_is_refused_with_a_code(route: str, tmp_path: Path) -> None:
    original = _base()
    source = tmp_path / "doc.hwpx"
    source.write_bytes(original)

    with pytest.raises(HwpxValueError) as refused:
        _ROUTES[route](source, source, "bad\x01text")

    assert refused.value.code == "text-invalid-xml-character"
    assert refused.value.context["character"] == "U+0001"
    assert source.read_bytes() == original and _tree(tmp_path) == ["doc.hwpx"]


@pytest.mark.parametrize("route", list(_ROUTES))
def test_a_tab_and_a_line_break_are_still_text(route: str, tmp_path: Path) -> None:
    source = tmp_path / "doc.hwpx"
    source.write_bytes(_base())
    result = _ROUTES[route](source, None, "one\ttwo\nthree")
    assert result.ok


# --------------------------------------------------------------------------- #
# An .hwp (or any non-ZIP) source: the open-style coded error, still a BadZipFile
# --------------------------------------------------------------------------- #
def _hwp(tmp_path: Path) -> Path:
    path = tmp_path / "doc.hwp"
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        HwpxDocument.open(_base()).save(path)
    return path


@pytest.mark.parametrize("route", [*_ROUTES, "normalize_package_namespaces"])
def test_an_hwp_source_is_refused_with_a_code(route: str, tmp_path: Path) -> None:
    from zipfile import BadZipFile

    hwp = _hwp(tmp_path)
    before = hwp.read_bytes()
    call = (lambda: normalize_package_namespaces(hwp)) if route == "normalize_package_namespaces" else (
        lambda: _ROUTES[route](hwp, None)
    )
    with pytest.raises(HwpxArchiveError) as refused:
        call()
    assert refused.value.code == "open-hwp5-not-package"
    assert isinstance(refused.value, BadZipFile)
    assert hwp.read_bytes() == before and _tree(tmp_path) == ["doc.hwp"]


def test_bytes_that_are_not_an_archive_are_refused_with_a_code() -> None:
    with pytest.raises(HwpxArchiveError) as refused:
        fill_cells(b"", [{"table_index": 0, "row": 0, "col": 0, "text": "N"}])
    assert refused.value.code == "open-empty-file"


# --------------------------------------------------------------------------- #
# The edit plan's output is a folder: refused when the plan is checked, before anything runs
# --------------------------------------------------------------------------- #
def test_a_folder_as_the_plan_output_is_refused_when_the_plan_is_checked(tmp_path: Path) -> None:
    source = tmp_path / "doc.hwpx"
    source.write_bytes(_base())
    folder = tmp_path / "out"
    folder.mkdir()
    plan = {
        "schemaVersion": "hwpx.edit-plan/v1",
        "source": str(source),
        "output": str(folder),
        "steps": [{"id": "s", "op": "paragraph_patch", "args": {"patches": [{"paragraph_index": 1, "text": "N"}]}}],
    }
    for check in (lambda: validate_edit_plan(plan), lambda: apply_edit_plan(plan), lambda: apply_edit_plan(plan, dry_run=True)):
        with pytest.raises(PlanValidationError) as refused:
            check()
        assert refused.value.code == "plan-invalid"
        assert refused.value.context["output"] == str(folder)
    assert _tree(tmp_path) == ["doc.hwpx", "out"]


# --------------------------------------------------------------------------- #
# Streams and the quality argument of doc.save
# --------------------------------------------------------------------------- #
class _WriteOnly(io.RawIOBase):
    def writable(self) -> bool:
        return True

    def write(self, data) -> int:  # type: ignore[override]
        return len(data)


def test_a_write_only_stream_is_a_coded_save_target_error() -> None:
    doc = HwpxDocument.open(_base())
    doc.paragraphs[0].text = "EDITED"
    with pytest.raises(SaveTargetError) as refused:
        doc.save(_WriteOnly())
    assert refused.value.code == "save-target-stream-not-seekable"
    assert isinstance(refused.value, OSError)


class _ShortWrites(io.BytesIO):
    def write(self, data) -> int:  # type: ignore[override]
        super().write(bytes(data)[:10])
        return 10


def test_a_stream_that_takes_part_of_the_bytes_is_a_coded_save_target_error() -> None:
    stream = _ShortWrites(b"before")
    stream.seek(0, io.SEEK_END)
    with pytest.raises(SaveTargetError) as refused:
        HwpxDocument.open(_base()).save(stream)
    assert refused.value.code == "save-target-stream-short-write"
    assert stream.getvalue() == b"before"


@pytest.mark.parametrize("quality", ["strict", 1, object()])
def test_a_quality_that_is_not_a_policy_is_refused_before_the_document_changes(quality, tmp_path: Path) -> None:
    doc = HwpxDocument.open(_base())
    doc.paragraphs[0].text = "EDITED"
    before = {name: doc.package.get_part(name) for name in doc.package.part_names()}

    with pytest.raises(HwpxTypeError) as refused:
        doc.save(tmp_path / "out.hwpx", quality=quality)

    assert refused.value.code == "save-quality-invalid-type"
    assert {name: doc.package.get_part(name) for name in doc.package.part_names()} == before
    assert list(tmp_path.iterdir()) == []
    doc.save(tmp_path / "out.hwpx")  # the edit is still pending and saves
    assert "EDITED" in HwpxDocument.open(tmp_path / "out.hwpx").text.plain()


def test_every_code_raised_here_is_registered() -> None:
    from hwpx.errors import ERROR_CODES

    for code in (
        "save-target-is-folder", "save-target-folder-missing", "save-target-denied",
        "save-target-stream-not-seekable", "save-target-stream-short-write", "save-quality-invalid-type",
        "text-invalid-xml-character", "open-hwp5-not-package", "plan-invalid",
    ):
        assert code in ERROR_CODES, code
    assert issubclass(SaveTargetError, HwpxError)
