# SPDX-License-Identifier: Apache-2.0
"""Byte patches that refuse (issue 826): bytes that fail the open-safety gate are neither written nor
handed back (``data`` is the source the call was given), all or nothing is a choice the caller can make (``partial=False``), and a line break in a
``replace_package_text`` value goes in as Hancom writes it. Documents are built in the test.
"""

from __future__ import annotations

import io
import json
import warnings
import zipfile
from pathlib import Path

import pytest

from hwpx import HwpxDocument
from hwpx.body_patch import apply_body_ops, recolor_runs_by_color, strip_runs_by_color
from hwpx.errors import HwpxValueError
from hwpx.patch import paragraph_patch, replace_package_text
from hwpx.table_patch import apply_table_ops, fill_cells, strip_trailing_table_captions, strip_trailing_table_text
from hwpx.tools import validator as validator_module
from hwpx.tools.package_validator import validate_editor_open_safety
from hwpx.tools.repair import normalize_package_namespaces

SECTION = "Contents/section0.xml"


def _base(title: str | None = None) -> bytes:
    doc = HwpxDocument.new()
    doc.add_paragraph("alpha one")
    doc.add_paragraph("beta two")
    table = doc.add_table(2, 2)
    for row in range(2):
        for col in range(2):
            table.set_cell_text(row, col, f"c{row}{col}")
    doc.add_paragraph("gamma three")
    if title is not None:
        doc.package.set_document_metadata(title=title)
    return doc.to_bytes()


def _part(data: bytes, name: str = SECTION) -> str:
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        return archive.read(name).decode("utf-8")


def _names(folder: Path) -> list[str]:
    return sorted(path.name for path in folder.iterdir())


#: Every byte patch, with and without a dry run where it has one: (source, output) -> result.
_ROUTES = {
    "paragraph_patch": lambda s, o: paragraph_patch(s, [{"paragraph_index": 1, "text": "NEW"}], output_path=o),
    "fill_cells": lambda s, o: fill_cells(s, [{"table_index": 0, "row": 0, "col": 0, "text": "NEW"}], output_path=o),
    "apply_table_ops": lambda s, o: apply_table_ops(
        s, [{"op": "delete_row", "table_index": 0, "row": 1}], output_path=o),
    "apply_table_ops dry_run": lambda s, o: apply_table_ops(
        s, [{"op": "delete_row", "table_index": 0, "row": 1}], output_path=o, dry_run=True),
    "apply_table_ops fill_cell": lambda s, o: apply_table_ops(
        s, [{"op": "fill_cell", "table_index": 0, "row": 0, "col": 0, "text": "NEW"}], output_path=o),
    "apply_body_ops": lambda s, o: apply_body_ops(
        s, [{"op": "set_paragraph_text", "index": 1, "text": "NEW"}], output_path=o),
    "apply_body_ops dry_run": lambda s, o: apply_body_ops(
        s, [{"op": "set_paragraph_text", "index": 1, "text": "NEW"}], output_path=o, dry_run=True),
    "recolor_runs_by_color": lambda s, o: recolor_runs_by_color(s, ["#000000"], "#FF0000", output_path=o),
    "strip_runs_by_color": lambda s, o: strip_runs_by_color(s, ["#000000"], output_path=o),
    "strip_trailing_table_captions": lambda s, o: strip_trailing_table_captions(s, output_path=o),
    "strip_trailing_table_text": lambda s, o: strip_trailing_table_text(s, predicate=lambda t: False, output_path=o),
    "replace_package_text": lambda s, o: replace_package_text(s, {"alpha": "NEW"}, output_path=o),
    "normalize_package_namespaces": lambda s, o: normalize_package_namespaces(s, output_path=o),
}


# --------------------------------------------------------------------------- #
# Bytes that fail the gate: not written, and not handed back.
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("route", list(_ROUTES))
def test_bytes_that_fail_the_gate_are_not_handed_back_the_source_is(route: str, tmp_path: Path, monkeypatch) -> None:
    original = _base()
    source = tmp_path / "doc.hwpx"
    source.write_bytes(original)

    def fail_validation(_source: object) -> object:
        raise RuntimeError("schema unavailable")

    monkeypatch.setattr(validator_module, "validate_document", fail_validation)
    result = _ROUTES[route](source, source)

    assert not result.ok and result.open_safety["ok"] is False
    # the document as it stands after a refused call: what the call was given, unchanged
    assert result.data == original
    assert getattr(result, "byte_identical", True) is True
    assert tuple(getattr(result, "changed_parts", ())) == ()
    assert source.read_bytes() == original
    assert _names(tmp_path) == ["doc.hwpx"]
    if hasattr(result, "as_mutation_report"):
        assert result.as_mutation_report(source=original).verification.open_safety == "failed"


def test_bytes_that_fail_the_gate_given_as_bytes_come_back_as_given(monkeypatch) -> None:
    original = _base()
    monkeypatch.setattr(validator_module, "validate_document", lambda _s: (_ for _ in ()).throw(RuntimeError("x")))
    result = fill_cells(original, [{"table_index": 0, "row": 0, "col": 0, "text": "NEW"}])
    assert not result.ok and result.data is original


@pytest.mark.parametrize("route", list(_ROUTES))
def test_bytes_that_pass_the_gate_are_handed_back_and_written(route: str, tmp_path: Path) -> None:
    source = tmp_path / "doc.hwpx"
    source.write_bytes(_base())
    out = tmp_path / "out.hwpx"

    result = _ROUTES[route](source, out)

    assert result.open_safety["ok"] is True
    assert result.data[:2] == b"PK" and validate_editor_open_safety(result.data).ok
    if "dry_run" not in route:
        assert out.read_bytes() == result.data


# --------------------------------------------------------------------------- #
# A refused op among good ones: partial=False applies and writes nothing.
# --------------------------------------------------------------------------- #
_MIXED = {
    "fill_cells": lambda s, o, **k: fill_cells(s, [
        {"table_index": 0, "row": 0, "col": 0, "text": "NEW"},
        {"table_index": 9, "row": 0, "col": 0, "text": "NOWHERE"},
    ], output_path=o, **k),
    "apply_table_ops structure": lambda s, o, **k: apply_table_ops(s, [
        {"op": "delete_row", "table_index": 0, "row": 1},
        {"op": "delete_row", "table_index": 9, "row": 1},
    ], output_path=o, **k),
    "apply_table_ops fill": lambda s, o, **k: apply_table_ops(s, [
        {"op": "delete_row", "table_index": 0, "row": 1},
        {"op": "fill_cell", "table_index": 0, "row": 0, "col": 0, "text": "NEW"},
        {"op": "fill_cell", "table_index": 0, "row": 7, "col": 0, "text": "NOWHERE"},
    ], output_path=o, **k),
    "apply_table_ops dry_run": lambda s, o, **k: apply_table_ops(s, [
        {"op": "delete_row", "table_index": 0, "row": 1},
        {"op": "delete_row", "table_index": 9, "row": 1},
    ], output_path=o, dry_run=True, **k),
    "apply_body_ops": lambda s, o, **k: apply_body_ops(s, [
        {"op": "set_paragraph_text", "index": 1, "text": "NEW"},
        {"op": "no_such_op"},
    ], output_path=o, **k),
    "apply_body_ops dry_run": lambda s, o, **k: apply_body_ops(s, [
        {"op": "set_paragraph_text", "index": 1, "text": "NEW"},
        {"op": "replace_text", "find": "not in the document", "replace": "x"},
    ], output_path=o, dry_run=True, **k),
}


@pytest.mark.parametrize("in_place", [True, False], ids=["in place", "new file"])
@pytest.mark.parametrize("route", list(_MIXED))
def test_all_or_nothing_writes_nothing_when_one_op_is_refused(route: str, in_place: bool, tmp_path: Path) -> None:
    original = _base()
    source = tmp_path / "doc.hwpx"
    source.write_bytes(original)
    out = source if in_place else tmp_path / "out.hwpx"

    result = _MIXED[route](source, out, partial=False)

    assert not result.ok and result.skipped
    assert result.data == original and result.byte_identical and not result.changed_parts
    transcript = getattr(result, "transcript", ())
    # the edit that matched is reported as discarded (a fill in ``discarded``, an op in the transcript)
    assert result.discarded or any(entry.get("status") == "discarded" for entry in transcript)
    assert getattr(result, "applied", ()) == ()
    assert all(entry.get("status") not in ("applied", "would_apply") for entry in transcript)
    assert source.read_bytes() == original
    assert _names(tmp_path) == ["doc.hwpx"]
    assert "discarded" in json.dumps(result.to_dict(), default=str)


@pytest.mark.parametrize("route", list(_MIXED))
def test_all_or_nothing_called_twice_gives_the_same_answer(route: str, tmp_path: Path) -> None:
    source = tmp_path / "doc.hwpx"
    source.write_bytes(_base())
    first = _MIXED[route](source, source, partial=False)
    second = _MIXED[route](source, source, partial=False)
    assert first.to_dict() == second.to_dict()


@pytest.mark.parametrize("partial", [None, True], ids=["default", "partial=True"])
@pytest.mark.parametrize("route", [name for name in _MIXED if "dry_run" not in name])
def test_the_7_x_default_still_applies_the_rest_and_says_8_0_will_not(route: str, partial, tmp_path: Path) -> None:
    original = _base()
    source = tmp_path / "doc.hwpx"
    source.write_bytes(original)
    kwargs = {} if partial is None else {"partial": partial}

    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        result = _MIXED[route](source, source, **kwargs)

    assert not result.ok and result.skipped
    assert source.read_bytes() == result.data != original
    assert not getattr(result, "discarded", ())
    said = [str(w.message) for w in caught if issubclass(w.category, DeprecationWarning)]
    if partial is None:
        assert len(said) == 1, said
        assert "In 8.0 partial=False (all or nothing) becomes the default" in said[0]
        assert "partial=True" in said[0]
    else:
        assert said == []


@pytest.mark.parametrize("route", ["fill_cells", "apply_table_ops", "apply_body_ops"])
def test_no_warning_when_no_op_is_refused(route: str, tmp_path: Path) -> None:
    source = tmp_path / "doc.hwpx"
    source.write_bytes(_base())
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        result = _ROUTES[route](source, source)
    assert result.ok
    assert not [w for w in caught if issubclass(w.category, DeprecationWarning)]


@pytest.mark.parametrize("route", ["fill_cells", "apply_table_ops structure", "apply_body_ops"])
def test_no_warning_when_every_op_is_refused(route: str, tmp_path: Path) -> None:
    # nothing applied is not a partial apply
    source = tmp_path / "doc.hwpx"
    source.write_bytes(_base())
    only_refused = {
        "fill_cells": lambda: fill_cells(source, [{"table_index": 9, "row": 0, "col": 0, "text": "X"}]),
        "apply_table_ops structure": lambda: apply_table_ops(source, [{"op": "delete_row", "table_index": 9, "row": 1}]),
        "apply_body_ops": lambda: apply_body_ops(source, [{"op": "no_such_op"}]),
    }
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        result = only_refused[route]()
    assert not result.ok
    assert not [w for w in caught if issubclass(w.category, DeprecationWarning)]


# --------------------------------------------------------------------------- #
# replace_package_text: a line break is an hp:lineBreak in paragraph text, refused anywhere else.
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("value", ["one\ntwo", "one\r\ntwo", "one\rtwo"], ids=["LF", "CRLF", "CR"])
def test_a_line_break_in_a_value_is_an_hp_line_break(value: str) -> None:
    result = replace_package_text(_base(), {"alpha": value})

    xml = _part(result.data)
    assert result.ok and result.replacements == 1
    assert "<hp:t>one<hp:lineBreak/>two one</hp:t>" in xml
    assert "one\ntwo" not in xml and "one\r" not in xml
    assert "one\ntwo one" in HwpxDocument.open(result.data).text.plain()


def test_a_tab_in_a_value_is_an_hp_tab_in_paragraph_text() -> None:
    result = replace_package_text(_base(), {"alpha": "one\ttwo"})
    assert "<hp:t>one<hp:tab/>two one</hp:t>" in _part(result.data)


def test_a_line_break_in_a_table_cell_value_is_an_hp_line_break_too() -> None:
    result = replace_package_text(_base(), {"c01": "first\nsecond"})
    assert "first<hp:lineBreak/>second" in _part(result.data)


def test_a_line_break_that_would_land_outside_paragraph_text_is_refused(tmp_path: Path) -> None:
    original = _base(title="PLACEHOLDER_TITLE")
    source = tmp_path / "doc.hwpx"
    source.write_bytes(original)

    with pytest.raises(HwpxValueError) as refused:
        replace_package_text(source, {"PLACEHOLDER_TITLE": "two\nlines"}, output_path=source)

    assert refused.value.code == "package-text-line-break-outside-paragraph"
    assert source.read_bytes() == original
    assert _names(tmp_path) == ["doc.hwpx"]
    # without a line break the same key is replaced in the metadata as before
    replaced = replace_package_text(source, {"PLACEHOLDER_TITLE": "one line"})
    assert "one line" in _part(replaced.data, "Contents/content.hpf")


@pytest.mark.parametrize("bad", ["a\x01b", "a\x0bb", "￾"])
def test_a_character_xml_cannot_hold_is_refused_before_anything_is_written(bad: str, tmp_path: Path) -> None:
    original = _base()
    source = tmp_path / "doc.hwpx"
    source.write_bytes(original)

    with pytest.raises(HwpxValueError) as refused:
        replace_package_text(source, {"alpha": bad}, output_path=source)

    assert refused.value.code == "text-invalid-xml-character"
    assert source.read_bytes() == original
    assert _names(tmp_path) == ["doc.hwpx"]
