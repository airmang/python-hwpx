# SPDX-License-Identifier: Apache-2.0
"""A validation, and a save the engine refuses, leave the package holding the parts it held (#902)."""

from __future__ import annotations

import io

import pytest

from hwpx import HwpxDocument
from hwpx.mutation_report import (
    ChangedPart,
    PreservationCounts,
    PreservationDowngradeError,
    PreservationMeasurement,
    PreservationSummary,
)


def _edited() -> HwpxDocument:
    document = HwpxDocument.open(HwpxDocument.new().to_bytes())
    document.add_paragraph("검증 전에 더한 합성 문단")
    return document


def _state(document: HwpxDocument) -> tuple[dict[str, bytes], list[str]]:
    package = document._package
    return dict(package._files), list(package._zip_order)


def test_validate_leaves_the_package_as_it_was() -> None:
    document = _edited()
    before = _state(document)
    assert not document.validate().issues
    assert _state(document) == before
    # The edit is still pending and the next save writes it.
    assert "검증 전에 더한 합성 문단" in HwpxDocument.open(document.to_bytes()).text.plain()


class _BrokenStream(io.BytesIO):
    def write(self, data) -> int:  # type: ignore[override]
        raise OSError("합성 쓰기 실패")


def test_a_save_refused_while_writing_leaves_the_package_as_it_was() -> None:
    document = _edited()
    before = _state(document)
    with pytest.raises(OSError):
        document.save(_BrokenStream())
    assert _state(document) == before


def _injected_measurement(*_args: object, **_kwargs: object) -> PreservationMeasurement:
    """A measurement that says an untouched part changed, so ``mode="patch"`` is refused."""

    return PreservationMeasurement(
        changed_parts=(ChangedPart(path="Contents/header.xml", reason="unexpected", ranges=None),),
        preservation=PreservationSummary(
            untouched_part_payloads=PreservationCounts(verified=9, changed=1),
            untouched_local_zip_records=PreservationCounts(verified=10, changed=0),
            whole_package_identical=False,
        ),
        offending_parts=("Contents/header.xml",),
    )


@pytest.mark.parametrize("call", ["save", "to_bytes"])
def test_a_refused_patch_grade_leaves_the_package_as_it_was(call, tmp_path, monkeypatch) -> None:
    monkeypatch.setattr("hwpx._document.persistence.measure_save", _injected_measurement)
    document = _edited()
    before = _state(document)
    with pytest.raises(PreservationDowngradeError):
        if call == "save":
            document.save(tmp_path / "out.hwpx", mode="patch", fallback="error")
        else:
            document.to_bytes(mode="patch", fallback="error")
    assert _state(document) == before
    assert not (tmp_path / "out.hwpx").exists()
