# SPDX-License-Identifier: Apache-2.0
"""Regression tests for Hancom lineseg@textpos unit alignment (#942).

Hancom Office 2022 writes ``hp:lineseg@textpos`` in UTF-16 code units (2 per
non-BMP character) and advances by 8 units per ``hp:tab`` inside ``hp:t``;
Hancom 2024 (13.0.0.653) saves the same positions. An ``hp:tab`` put directly
under ``hp:run`` is not covered: Hancom 2024 drops it on open.
"""
from __future__ import annotations

import io
import zipfile
from typing import Callable
from xml.etree import ElementTree as ET

from hwpx import HwpxDocument
from hwpx.tools.package_validator import validate_editor_open_safety

NS = {
    "hp": "http://www.hancom.co.kr/hwpml/2011/paragraph",
    "hs": "http://www.hancom.co.kr/hwpml/2011/section",
}
SEG = {
    "vertpos": "0",
    "vertsize": "1000",
    "textheight": "1000",
    "baseline": "850",
    "spacing": "600",
    "horzpos": "0",
    "horzsize": "42520",
    "flags": "393216",
}


def _build_para1_hwpx(
    setup_run: Callable[[ET.Element], None],
    segs: list[dict[str, str]],
) -> bytes:
    doc = HwpxDocument.new()
    doc.add_paragraph("P0_WITH_SECPR")
    doc.add_paragraph("P1")
    raw = doc.to_bytes()
    out = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(raw)) as zin, zipfile.ZipFile(out, "w") as zout:
        for info in zin.infolist():
            data = zin.read(info.filename)
            if info.filename == "Contents/section0.xml":
                root = ET.fromstring(data)
                p1 = root.findall(".//hp:p", NS)[1]
                for child in list(p1):
                    if child.tag.endswith("}linesegarray"):
                        p1.remove(child)
                run = p1.find("hp:run", NS)
                assert run is not None
                for child in list(run):
                    run.remove(child)
                setup_run(run)
                lsa = ET.SubElement(p1, f"{{{NS['hp']}}}linesegarray")
                for seg in segs:
                    ET.SubElement(lsa, f"{{{NS['hp']}}}lineseg", seg)
                data = ET.tostring(root, encoding="utf-8", xml_declaration=True)
            zout.writestr(info, data)
    return out.getvalue()


def test_valid_hancom_nonbmp_utf16_textpos_passes() -> None:
    """60 emoji (120 UTF-16 units) + 'ENDMARKER' (9) = 129 UTF-16 units; Hancom writes textpos=0,60,121."""

    def setup(run: ET.Element) -> None:
        t = ET.SubElement(run, f"{{{NS['hp']}}}t")
        t.text = ("\U0001f600" * 60) + "ENDMARKER"

    blob = _build_para1_hwpx(
        setup,
        [
            {**SEG, "textpos": "0"},
            {**SEG, "textpos": "60", "vertpos": "1600"},
            {**SEG, "textpos": "121", "vertpos": "3200"},
        ],
    )
    report = validate_editor_open_safety(blob)
    assert report.ok, [i.message for i in report.blocking_package_errors]


def test_out_of_range_nonbmp_utf16_textpos_still_fails() -> None:
    """Truly past the 129 UTF-16 unit length must still fail."""

    def setup(run: ET.Element) -> None:
        t = ET.SubElement(run, f"{{{NS['hp']}}}t")
        t.text = ("\U0001f600" * 60) + "ENDMARKER"

    blob = _build_para1_hwpx(
        setup,
        [
            {**SEG, "textpos": "0"},
            {**SEG, "textpos": "135", "vertpos": "1600"},
        ],
    )
    report = validate_editor_open_safety(blob)
    assert not report.ok
    assert any("textpos=135" in i.message for i in report.blocking_package_errors)


def test_inline_tabs_with_short_fitting_tail_passes() -> None:
    """Clean control: 30 inline tabs followed by a short fitting tail must pass."""

    def setup(run: ET.Element) -> None:
        t = ET.SubElement(run, f"{{{NS['hp']}}}t")
        t.text = "A"
        for _ in range(30):
            ET.SubElement(t, f"{{{NS['hp']}}}tab", {"width": "4000", "leader": "0", "type": "0"})
        list(t)[-1].tail = "SHORT_TAIL"

    blob = _build_para1_hwpx(
        setup,
        [
            {**SEG, "textpos": "0"},
            {**SEG, "textpos": "241", "vertpos": "1600"},
        ],
    )
    report = validate_editor_open_safety(blob)
    assert report.ok, [i.message for i in report.blocking_package_errors]
