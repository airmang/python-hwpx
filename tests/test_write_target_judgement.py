# SPDX-License-Identifier: Apache-2.0
"""One judgement of a write's target (issue 827): every route that puts a document on a path asks
:func:`hwpx.opc.package.judge_document_target`, and the table below runs route x case.

Cases: the ``.hwp`` the document was opened from, HWP 5.0 from a document that lost content when it
was opened, and a name that does not say what the file holds (a warning, the file is still written).
An ``.hwp`` that is already there is the fourth case; ``tests/test_write_gates.py`` runs it over every
route (``test_no_route_writes_over_an_hwp_file_that_is_already_there``).
Documents are built in the test.
"""

from __future__ import annotations

import ast
import io
import warnings
from pathlib import Path

import pytest

from hwpx import HwpxDocument
from hwpx.body_patch import apply_body_ops, recolor_runs_by_color, strip_runs_by_color
from hwpx.errors import Hwp5Error
from hwpx.hwp5.errors import Hwp5ConversionReport
from hwpx.opc.package import HwpxPackage, judge_document_target
from hwpx.patch import paragraph_patch, replace_package_text
from hwpx.plan import apply_edit_plan
from hwpx.quality import QualityPolicy
from hwpx.table_patch import apply_table_ops, fill_cells, strip_trailing_table_captions, strip_trailing_table_text
from hwpx.tools.archive_cli import pack_hwpx, unpack_hwpx
from hwpx.tools.repair import normalize_package_namespaces, repair_from_recovered, repair_repack

SRC = Path(__file__).resolve().parents[1] / "src" / "hwpx"
_NAME_WARNINGS = ("Saving HWPX data to a file named", "Saving HWP 5.0 data to a file named")


def _base() -> bytes:
    doc = HwpxDocument.new()
    doc.add_paragraph("alpha one")
    doc.add_paragraph("beta two")
    table = doc.add_table(2, 2)
    for row in range(2):
        for col in range(2):
            table.set_cell_text(row, col, f"c{row}{col}")
    doc.add_paragraph("gamma three")
    return doc.to_bytes()


def _quietly(call):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return call()


def _plan(source: Path, output: Path) -> dict:
    return {
        "schemaVersion": "hwpx.edit-plan/v1",
        "source": str(source),
        "output": str(output),
        "steps": [{"id": "s", "op": "paragraph_patch", "args": {"patches": [{"paragraph_index": 1, "text": "N"}]}}],
    }


def _plan_messages(report) -> list[str]:
    return [lint["message"] for lint in report.lints if lint.get("code") == "output-name-not-hwpx"]


def _unpacked(source: Path) -> Path:
    folder = source.parent.parent / "unpacked"
    if not folder.exists():
        unpack_hwpx(source, folder)
    return folder


#: Every route that writes an HWPX document to a path: (source .hwpx, target) -> what the route said
#: besides Python warnings (the edit plan says it in its lints).
_HWPX_ROUTES = {
    "doc.save": lambda source, target: HwpxDocument.open(source).save(target) and [],
    "doc.save format=hwpx": lambda source, target: HwpxDocument.open(source).save(target, format="hwpx") and [],
    "doc.save quality": lambda source, target: HwpxDocument.open(source).save(
        target, quality=QualityPolicy.transparent()) and [],
    "doc.package.save": lambda source, target: HwpxDocument.open(source).package.save(target) and [],
    "HwpxPackage.save updates": lambda source, target: HwpxPackage.open(source).save(target, {"extra.txt": b"x"}) and [],
    "paragraph_patch": lambda source, target: paragraph_patch(
        source, [{"paragraph_index": 1, "text": "N"}], output_path=target) and [],
    "fill_cells": lambda source, target: fill_cells(
        source, [{"table_index": 0, "row": 0, "col": 0, "text": "N"}], output_path=target) and [],
    "apply_table_ops": lambda source, target: apply_table_ops(
        source, [{"op": "delete_row", "table_index": 0, "row": 1}], output_path=target) and [],
    "apply_body_ops": lambda source, target: apply_body_ops(
        source, [{"op": "set_paragraph_text", "index": 1, "text": "N"}], output_path=target) and [],
    "recolor_runs_by_color": lambda source, target: recolor_runs_by_color(
        source, ["#000000"], "#FF0000", output_path=target) and [],
    "strip_runs_by_color": lambda source, target: strip_runs_by_color(source, ["#000000"], output_path=target) and [],
    "strip_trailing_table_captions": lambda source, target: strip_trailing_table_captions(
        source, output_path=target) and [],
    "strip_trailing_table_text": lambda source, target: strip_trailing_table_text(
        source, predicate=lambda text: False, output_path=target) and [],
    "replace_package_text": lambda source, target: replace_package_text(
        source, {"alpha": "N"}, output_path=target) and [],
    "normalize_package_namespaces": lambda source, target: normalize_package_namespaces(
        source, output_path=target) and [],
    "apply_edit_plan": lambda source, target: _plan_messages(apply_edit_plan(_plan(source, target))),
    "repair_repack": lambda source, target: repair_repack(source, target) and [],
    "repair_from_recovered": lambda source, target: repair_from_recovered(source, target) and [],
    "pack_hwpx": lambda source, target: pack_hwpx(_unpacked(source), target) and [],
}

#: The routes that write HWP 5.0 to a path.
_HWP_ROUTES = {
    "doc.save format=hwp": lambda doc, target: doc.save(target, format="hwp"),
    "doc.save format=hwp quality": lambda doc, target: doc.save(
        target, format="hwp", quality=QualityPolicy.transparent()),
}


def _said(route, source: Path, target: Path) -> list[str]:
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        lints = route(source, target)
    return [str(w.message) for w in caught if str(w.message).startswith(_NAME_WARNINGS)] + list(lints)


def _folder(tmp_path: Path) -> tuple[Path, Path]:
    folder = tmp_path / "docs"
    folder.mkdir()
    source = folder / "doc.hwpx"
    source.write_bytes(_base())
    return folder, source


# --------------------------------------------------------------------------- #
# The name does not say what the file holds: written, with one warning that says so.
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("name", ["out.txt", "new.hwp"])
@pytest.mark.parametrize("route", list(_HWPX_ROUTES))
def test_hwpx_under_a_name_that_says_otherwise_is_written_with_a_warning(
    route: str, name: str, tmp_path: Path
) -> None:
    if route in {"doc.save", "doc.save quality"} and name.endswith(".hwp"):
        pytest.skip("the document save takes an .hwp name to mean HWP 5.0")
    folder, source = _folder(tmp_path)
    target = folder / name

    said = _said(_HWPX_ROUTES[route], source, target)

    assert target.read_bytes()[:2] == b"PK"
    if route == "doc.save format=hwpx" and not name.endswith(".hwp"):
        # The caller said the format outright, and the name says no other one: quiet, as in 7.0.
        assert said == []
        return
    assert len(said) == 1, said
    assert said[0].startswith("Saving HWPX data to a file named") and repr(name) in said[0]


@pytest.mark.parametrize("route", list(_HWPX_ROUTES))
def test_hwpx_under_an_hwpx_name_is_written_quietly(route: str, tmp_path: Path) -> None:
    folder, source = _folder(tmp_path)
    target = folder / "out.hwpx"

    said = _said(_HWPX_ROUTES[route], source, target)

    assert target.read_bytes()[:2] == b"PK"
    assert said == []


@pytest.mark.parametrize("route", list(_HWP_ROUTES))
def test_hwp_under_a_name_that_is_not_hwp_is_written_with_a_warning(route: str, tmp_path: Path) -> None:
    target = tmp_path / "out.hwpx"
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        _HWP_ROUTES[route](HwpxDocument.open(_base()), target)
    said = [str(w.message) for w in caught if str(w.message).startswith(_NAME_WARNINGS)]

    assert target.read_bytes()[:8] == bytes.fromhex("d0cf11e0a1b11ae1")
    assert said == [said[0]] and said[0].startswith("Saving HWP 5.0 data to a file named 'out.hwpx'")


@pytest.mark.parametrize("route", list(_HWP_ROUTES))
def test_hwp_under_an_hwp_name_says_nothing_about_the_name(route: str, tmp_path: Path) -> None:
    target = tmp_path / "new.hwp"
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        _HWP_ROUTES[route](HwpxDocument.open(_base()), target)

    assert not [w for w in caught if str(w.message).startswith(_NAME_WARNINGS)]


# --------------------------------------------------------------------------- #
# The .hwp a document was opened from: no route writes to it, in any format.
# --------------------------------------------------------------------------- #
def _opened_from_hwp(tmp_path: Path) -> tuple[Path, bytes, HwpxDocument]:
    original = tmp_path / "original.hwp"
    _quietly(lambda: HwpxDocument.open(_base()).save(original))
    document = _quietly(lambda: HwpxDocument.open(original))
    document.add_paragraph("edited")
    return original, original.read_bytes(), document


_DOCUMENT_ROUTES = {
    "doc.save": lambda doc, target: doc.save(target),
    "doc.save format=hwpx": lambda doc, target: doc.save(target, format="hwpx"),
    "doc.save format=hwp": lambda doc, target: doc.save(target, format="hwp"),
    "doc.save quality": lambda doc, target: doc.save(target, quality=QualityPolicy.transparent()),
    "doc.package.save": lambda doc, target: doc.package.save(target),
}


@pytest.mark.parametrize("route", list(_DOCUMENT_ROUTES))
def test_the_hwp_a_document_was_opened_from_is_not_written_by_any_route(route: str, tmp_path: Path) -> None:
    original, before, document = _opened_from_hwp(tmp_path)

    with pytest.raises(Hwp5Error) as refused:
        _quietly(lambda: _DOCUMENT_ROUTES[route](document, original))

    # The document routes know where the document came from; the package route sees an .hwp on disk.
    assert refused.value.code in {"hwp5-overwrite-source", "hwp5-overwrite-existing"}
    assert original.read_bytes() == before
    assert sorted(p.name for p in tmp_path.iterdir()) == ["original.hwp"]


# --------------------------------------------------------------------------- #
# HWP 5.0 from a document that lost content when it was opened: refused with a path or without.
# --------------------------------------------------------------------------- #
_LOSSY_ROUTES = {
    "doc.save .hwp": lambda doc, target: doc.save(target),
    "doc.save format=hwp": lambda doc, target: doc.save(target.with_suffix(".bin"), format="hwp"),
    "doc.save stream format=hwp": lambda doc, target: doc.save(io.BytesIO(), format="hwp"),
    "doc.to_bytes format=hwp": lambda doc, target: doc.to_bytes(format="hwp"),
}


@pytest.mark.parametrize("route", list(_LOSSY_ROUTES))
def test_hwp_is_not_made_from_a_document_that_lost_content_when_it_was_opened(route: str, tmp_path: Path) -> None:
    document = HwpxDocument.open(_base())
    document._hwp5_report = Hwp5ConversionReport.of({"equation": 1}, {})

    with pytest.raises(Hwp5Error) as refused:
        _quietly(lambda: _LOSSY_ROUTES[route](document, tmp_path / "copy.hwp"))

    assert refused.value.code == "hwp5-write-lossy-source"
    assert refused.value.context["unconverted"] == {"equation": 1}
    assert list(tmp_path.iterdir()) == []
    _quietly(lambda: document.save(tmp_path / "kept.hwpx"))  # HWPX is still written


def test_signs_of_damage_in_the_conversion_report_are_a_loss_too() -> None:
    # The reader's damage signs (conversion_report.damaged, where the report has the field) stop HWP 5.0
    # as unconverted and dropped content does.
    class Report:
        unconverted: dict = {}
        dropped: dict = {}
        damaged = {"record-truncated": 1}

    with pytest.raises(Hwp5Error) as refused:
        judge_document_target(None, writes="hwp", conversion_report=Report())
    assert refused.value.code == "hwp5-write-lossy-source"
    assert refused.value.context["damaged"] == {"record-truncated": 1}
    Report.damaged = {}
    assert judge_document_target(None, writes="hwp", conversion_report=Report()) == ()


def test_the_judgement_order_and_its_stream_case() -> None:
    lossy = Hwp5ConversionReport.of({}, {"range": 1})
    assert judge_document_target(None, writes="hwp") == ()
    with pytest.raises(Hwp5Error) as refused:
        judge_document_target(None, writes="hwp", conversion_report=lossy)
    assert refused.value.code == "hwp5-write-lossy-source"
    # HWPX from that document is not a loss: the report only stops HWP 5.0.
    assert judge_document_target(None, writes="hwpx", conversion_report=lossy) == ()
    # A stated format quiets a temporary name, never an .hwp one.
    assert judge_document_target("out.hwpx.tmp", writes="hwpx", stated=True) == ()
    assert len(judge_document_target("new.hwp", writes="hwpx", stated=True)) == 1
    assert judge_document_target("notes.txt", writes="other") == ()


# --------------------------------------------------------------------------- #
# The judgement lives in one place: the refusal codes are raised nowhere else in the engine.
# --------------------------------------------------------------------------- #
_TARGET_CODES = {"hwp5-overwrite-source", "hwp5-overwrite-existing", "hwp5-write-lossy-source"}
_JUDGE = ("opc/package.py", {"judge_document_target", "_refuse_existing_hwp"})


def _functions_raising_target_codes() -> set[tuple[str, str]]:
    found: set[tuple[str, str]] = set()
    for path in sorted(SRC.rglob("*.py")):
        relative = path.relative_to(SRC).as_posix()
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for function in ast.walk(tree):
            if not isinstance(function, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            for node in ast.walk(function):
                if (
                    isinstance(node, ast.keyword)
                    and node.arg == "code"
                    and isinstance(node.value, ast.Constant)
                    and node.value.value in _TARGET_CODES
                ):
                    found.add((relative, function.name))
    return found


def test_the_hwp_target_refusals_are_raised_only_by_the_one_judgement() -> None:
    found = _functions_raising_target_codes()
    assert found == {(_JUDGE[0], name) for name in _JUDGE[1]}, found


def test_every_writer_of_a_path_reaches_the_judgement_through_the_one_atomic_writer() -> None:
    # The atomic writer every document route publishes through asks the judgement itself, so a route
    # added later cannot write an .hwp over without passing it (the route x case tables above and the
    # write-call ratchet in tests/test_write_call_ratchet.py hold the rest).
    from hwpx.quality import save_pipeline

    source = ast.parse(Path(save_pipeline.__file__).read_text(encoding="utf-8"))
    writer = next(
        node for node in ast.walk(source)
        if isinstance(node, ast.FunctionDef) and node.name == "write_bytes_atomically"
    )
    called = {
        node.func.id for node in ast.walk(writer)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
    }
    assert "judge_document_target" in called
