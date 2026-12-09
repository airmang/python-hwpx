# SPDX-License-Identifier: Apache-2.0
"""A picture whose ``hp:imgRect`` lacks its corner points fails the editor-open check (#936).

Hancom Office 2022 on Windows opens such a document and draws the picture 0 by 0,
on screen and in the PDF it exports; with ``hc:pt0``..``hc:pt3`` filled in the
picture shows. ``validate_editor_open_safety`` reports it as a blocking error.
The document still opens in Hancom, so a save is not refused: a document read
that way can be edited and saved. ``validate_document`` keeps warning, as before.

The same goes for corner points that are there and draw nothing (#943): all four
at one place, or written in the paragraph namespace (``hp:pt0``) where Hancom
reads the core one (``hc:pt0``).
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


def _points(text: str, change) -> bytes:
    """*text* with *change* applied to its ``hp:imgRect`` element."""

    rect = re.search(r"<hp:imgRect>.*?</hp:imgRect>", text, flags=re.S)
    assert rect is not None
    return text.replace(rect.group(0), change(rect.group(0)))


def _rewrite_rect(data: bytes, change) -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(data)) as source, zipfile.ZipFile(out, "w") as target:
        for info in source.infolist():
            payload = source.read(info.filename)
            if info.filename == SECTION:
                payload = _points(payload.decode("utf-8"), change).encode("utf-8")
            target.writestr(info, payload)
    return out.getvalue()


#: Corner points that are all there and span no area, or sit in the wrong namespace (#943).
DRAWN_NOWHERE = {
    "all-at-zero": ("(picture-rect-empty)", lambda rect: re.sub(r'\b([xy])="-?\d+"', r'\1="0"', rect)),
    "all-at-one-place": ("(picture-rect-empty)", lambda rect: re.sub(r'\b([xy])="-?\d+"', r'\1="100"', rect)),
    "no-width": ("(picture-rect-empty)", lambda rect: re.sub(r'\bx="-?\d+"', 'x="0"', rect)),
    "no-height": ("(picture-rect-empty)", lambda rect: re.sub(r'\by="-?\d+"', 'y="0"', rect)),
    "paragraph-namespace": (MARKER, lambda rect: rect.replace("<hc:pt", "<hp:pt")),
}


@pytest.mark.parametrize("change", DRAWN_NOWHERE)
def test_corner_points_that_draw_nothing_fail_the_editor_open_check(saved: bytes, change: str) -> None:
    marker, edit = DRAWN_NOWHERE[change]
    broken = _rewrite_rect(saved, edit)

    report = validate_editor_open_safety(broken)

    assert not report.ok
    assert [marker in issue.message for issue in report.blocking_package_errors] == [True]
    assert not validate_package(broken).ok
    assert not _refuses_save(report)


@pytest.mark.parametrize("change", DRAWN_NOWHERE)
def test_validate_document_warns_about_them_and_passes(saved: bytes, change: str) -> None:
    marker, edit = DRAWN_NOWHERE[change]

    report = validate_document(_rewrite_rect(saved, edit))

    assert report.ok
    assert [issue.severity for issue in report.issues if marker in issue.message] == ["warning"]


def test_a_document_with_such_points_still_saves(saved: bytes) -> None:
    document = HwpxDocument.open(_rewrite_rect(saved, DRAWN_NOWHERE["all-at-zero"][1]))
    document.add_paragraph("edited")

    data = document.to_bytes()

    assert "edited" in HwpxDocument.open(data).text.plain()
    assert not validate_editor_open_safety(data).ok


def test_points_that_are_not_whole_numbers_are_left_to_the_schema(saved: bytes) -> None:
    report = validate_editor_open_safety(_rewrite_rect(saved, lambda rect: re.sub(r'\bx="-?\d+"', 'x="wide"', rect)))

    assert not any("(picture-rect-" in issue.message for issue in report.validate_package.issues)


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
    document.save(target)

    assert "edited" in HwpxDocument.open(target).text.plain()
    assert not validate_editor_open_safety(target).ok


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
