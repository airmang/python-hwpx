# SPDX-License-Identifier: Apache-2.0
"""A picture whose ``hp:imgRect`` lacks its corner points fails the editor-open check (#936).

Hancom Office 2022 on Windows opens such a document and draws the picture 0 by 0,
on screen and in the PDF it exports; with ``hc:pt0``..``hc:pt3`` filled in the
picture shows. ``validate_editor_open_safety`` reports it as a blocking error.
The document still opens in Hancom, so a save is not refused: a document read
that way can be edited and saved. ``validate_document`` keeps warning, as before.
"""
from __future__ import annotations

import io
import re
import zipfile
from pathlib import Path

import pytest

from hwpx import HwpxDocument
from hwpx.tools.archive_cli import pack_hwpx, unpack_hwpx
from hwpx.tools.package_validator import _refuses_save, validate_editor_open_safety, validate_package
from hwpx.tools.validator import validate_document

SECTION = "Contents/section0.xml"
MARKER = "(picture-rect-missing)"


def _png() -> bytes:
    from PIL import Image

    buffer = io.BytesIO()
    Image.new("RGB", (8, 8), (40, 120, 200)).save(buffer, format="PNG")
    return buffer.getvalue()


def _rewrite(data: bytes, pattern: str, replacement: str) -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(data)) as source, zipfile.ZipFile(out, "w") as target:
        for info in source.infolist():
            payload = source.read(info.filename)
            if info.filename == SECTION:
                text, count = re.subn(pattern, replacement, payload.decode("utf-8"), flags=re.S)
                assert count == 1
                payload = text.encode("utf-8")
            target.writestr(info, payload)
    return out.getvalue()


@pytest.fixture(scope="module")
def saved() -> bytes:
    document = HwpxDocument.new()
    document.add_picture(_png(), image_format="png", width_mm=20, height_mm=20)
    return document.to_bytes()


CHANGES = {
    "empty": (r"<hp:imgRect>.*?</hp:imgRect>", "<hp:imgRect/>"),
    "absent": (r"<hp:imgRect>.*?</hp:imgRect>", ""),
    "one-corner-gone": (r"<hc:pt2 [^>]*/>(?=.*?</hp:imgRect>)", ""),
}


def test_the_picture_add_picture_writes_passes(saved: bytes) -> None:
    report = validate_editor_open_safety(saved)
    assert report.ok
    assert not any(MARKER in issue.message for issue in report.validate_package.issues)


@pytest.mark.parametrize("change", CHANGES)
def test_a_picture_without_its_corner_points_fails_the_editor_open_check(saved: bytes, change: str) -> None:
    broken = _rewrite(saved, *CHANGES[change])

    report = validate_editor_open_safety(broken)

    assert not report.ok
    assert [MARKER in issue.message for issue in report.blocking_package_errors] == [True]
    assert MARKER in report.summary
    assert not validate_package(broken).ok


def test_validate_document_still_passes_it_with_a_warning(saved: bytes) -> None:
    report = validate_document(_rewrite(saved, *CHANGES["empty"]))

    assert report.ok
    assert any("imgRect" in issue.message and issue.severity == "warning" for issue in report.issues)


def test_a_document_read_that_way_still_saves(saved: bytes, tmp_path: Path) -> None:
    document = HwpxDocument.open(_rewrite(saved, *CHANGES["empty"]))
    document.add_paragraph("edited")

    target = tmp_path / "edited.hwpx"
    receipt = document.save(target)

    assert "edited" in HwpxDocument.open(target).text.plain()
    assert not validate_editor_open_safety(target).ok
    assert receipt.editor_open_safety is not None
    assert not receipt.editor_open_safety.ok
    assert receipt.verification.open_safety == "failed"
    assert receipt.verification.package == "failed"
    assert receipt.verification.reopen == "passed"
    assert not receipt.ok
    assert not receipt.to_dict()["ok"]
    assert receipt.to_dict()["verification"]["openSafety"] == "failed"


def test_valid_picture_save_receipt_stays_passed(saved: bytes, tmp_path: Path) -> None:
    document = HwpxDocument.open(saved)
    document.add_paragraph("clean edit")

    target = tmp_path / "clean.hwpx"
    receipt = document.save(target)

    assert receipt.editor_open_safety is not None
    assert receipt.editor_open_safety.ok
    assert receipt.verification.open_safety == "passed"
    assert receipt.verification.package == "passed"
    assert receipt.verification.reopen == "passed"
    assert receipt.ok
    assert receipt.to_dict()["ok"]


def test_it_still_packs(saved: bytes, tmp_path: Path) -> None:
    source = tmp_path / "broken.hwpx"
    source.write_bytes(_rewrite(saved, *CHANGES["empty"]))
    unpack_hwpx(source, tmp_path / "unpacked")

    pack_hwpx(tmp_path / "unpacked", tmp_path / "packed.hwpx")

    assert (tmp_path / "packed.hwpx").is_file()


def test_another_blocking_error_beside_it_still_refuses_the_save(saved: bytes) -> None:
    broken = _rewrite(saved, *CHANGES["empty"])
    broken = _rewrite(broken, r"<hp:renderingInfo>.*?</hp:renderingInfo>", "")

    assert _refuses_save(validate_editor_open_safety(broken))
