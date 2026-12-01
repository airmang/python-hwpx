"""Receipts say only what was done (#829): a check that did not run never reads as a pass.

* ``MutationReport.ok`` means "no check failed"; ``unverified`` names the checks that did not run and
  ``verified`` is true only when all four ran and passed.
* ``doc.text.apply_changes`` lists a changed cell whose room it could not measure in ``unmeasured`` and in
  ``warnings`` (it was in neither ``overflow`` nor ``warnings``).
* Opening an ``.hwp`` file reports the signs of damage the reader collected (``conversion_report.damaged``),
  and warns about them.
"""

from __future__ import annotations

import io
import itertools
import warnings

import pytest

from hwpx import HwpxDocument
from hwpx.errors import Hwp5ConversionWarning
from hwpx.hwp5 import records as rec
from hwpx.mutation_report import MutationReport, PreservationCounts, PreservationSummary, VerificationSummary
from tests.test_hwp5_open import _para_header, _u16, make_hwp

LONG = "가나다라마바사아자차카타파하 " * 60
_CHECKS = ("passed", "failed", "not_performed")


def _receipt(package: str, open_safety: str, reopen: str, visual: str) -> MutationReport:
    return MutationReport(
        requested_mode="auto",
        actual_mode="rebuild",
        fallback_used=False,
        changed_parts=(),
        preservation=PreservationSummary(
            untouched_part_payloads=PreservationCounts(verified=0, changed=0),
            untouched_local_zip_records=PreservationCounts(verified=0, changed=0),
            whole_package_identical=False,
        ),
        verification=VerificationSummary(package, open_safety, reopen, visual),  # type: ignore[arg-type]
    )


@pytest.mark.parametrize("values", list(itertools.product(_CHECKS, repeat=4)))
def test_a_check_that_did_not_run_never_reads_as_a_pass(values: tuple[str, str, str, str]) -> None:
    receipt = _receipt(*values)
    keys = ("package", "openSafety", "reopen", "visual")
    assert receipt.ok == ("failed" not in values)  # ok: no check failed -- what it has always meant
    assert receipt.unverified == tuple(key for key, value in zip(keys, values) if value == "not_performed")
    assert receipt.verified == all(value == "passed" for value in values)
    assert receipt.to_dict()["ok"] == receipt.ok  # ok means what it meant in 7.0
    assert "unverified" not in receipt.to_dict()  # hwpx.mutation-report/v1 keeps its 7.0 keys; read receipt.unverified


def test_a_save_receipt_names_the_checks_it_did_not_run(tmp_path) -> None:
    document = HwpxDocument.new()
    document.add_paragraph("x")
    receipt = document.save(tmp_path / "out.hwpx")
    assert receipt.ok
    assert "visual" in receipt.unverified  # no render oracle here
    assert not receipt.verified


def test_a_cell_whose_room_is_not_measured_is_reported() -> None:
    document = HwpxDocument.new()
    table = document.add_table(3, 2)
    for row in range(3):
        for col in range(2):
            table.set_cell_text(row, col, f"r{row}c{col}")
    table.merge_cells("A1:A2")  # merged over two rows: its height is one row's
    table.cell(2, 0).text_direction = "VERTICAL"
    document = HwpxDocument.open(document.to_bytes())
    ids = {block.text: block.id for block in document.text.iter_blocks()}

    report = document.text.apply_changes({ids["r0c0"]: LONG, ids["r2c1"]: LONG, ids["r2c0"]: LONG})

    assert set(report.changed) == {ids["r0c0"], ids["r2c1"], ids["r2c0"]}
    overflow = {entry["id"]: entry for entry in report.overflow}
    unmeasured = {entry["id"]: entry for entry in report.unmeasured}
    # every changed cell is accounted for: measured (overflow or fits) or said to be unmeasured
    assert ids["r0c0"] in unmeasured and ids["r0c0"] not in overflow
    assert any(ids["r0c0"] in warning for warning in report.warnings)
    assert overflow[ids["r2c1"]]["confidence"] == "high"
    assert overflow[ids["r2c0"]]["confidence"] == "low"  # vertical text: measured as horizontal lines
    assert report.to_dict()["unmeasured"] == [dict(entry) for entry in report.unmeasured]
    assert any(ids["r0c0"] in warning for warning in report.to_dict()["warnings"])


def _short_paragraph() -> list[rec.Record]:
    """A paragraph whose header counts 40 characters and whose text holds 4: the rest was lost."""

    text = "abc".encode("utf-16-le") + _u16(13)
    return [
        rec.Record(rec.PARA_HEADER, 0, _para_header(40, 1)),
        rec.Record(rec.PARA_TEXT, 1, text),
        rec.Record(rec.PARA_CHAR_SHAPE, 1, b"\0" * 8),
    ]


def test_opening_a_damaged_hwp_reports_the_damage() -> None:
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        damaged = HwpxDocument.open(io.BytesIO(make_hwp(extra_paragraphs=_short_paragraph())))
    report = damaged.conversion_report
    assert report is not None and report.damaged.get("paragraph-text-short") == 1
    assert any(
        issubclass(item.category, Hwp5ConversionWarning) and "damage" in str(item.message) for item in caught
    )

    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        sound = HwpxDocument.open(io.BytesIO(make_hwp()))
    assert sound.conversion_report is not None and dict(sound.conversion_report.damaged) == {}
