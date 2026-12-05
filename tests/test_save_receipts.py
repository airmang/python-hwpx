# SPDX-License-Identifier: Apache-2.0
"""The save receipt says what the save did (issue 829, the save-path part): ``to_bytes()`` does not move
the baseline the receipt measures against, ``doc.package.save`` says when the document's edits are not
in what it wrote, and a save that moved a section's settings says so in the receipt.
Documents are built in the test."""

from __future__ import annotations

import io
import re
import warnings
import zipfile
from pathlib import Path

import pytest

from hwpx import HwpxDocument
from hwpx.capabilities import contract_json_schema
from hwpx.mutation_report import PreservationDowngradeError

SECTION = "Contents/section0.xml"


def _base() -> bytes:
    doc = HwpxDocument.new()
    doc.add_paragraph("alpha one")
    doc.add_paragraph("beta two")
    return doc.to_bytes()


def _changed(report) -> list[str]:
    return [part.path for part in report.changed_parts]


# --------------------------------------------------------------------------- #
# to_bytes() hands bytes back: it does not move the baseline
# --------------------------------------------------------------------------- #
def test_an_edit_handed_out_by_to_bytes_is_still_in_the_next_receipt(tmp_path: Path) -> None:
    direct = HwpxDocument.open(_base())
    direct.paragraphs[1].text = "EDITED"
    expected = direct.save(tmp_path / "direct.hwpx")

    doc = HwpxDocument.open(_base())
    doc.paragraphs[1].text = "EDITED"
    doc.to_bytes()  # a preview, a size check: nothing is written
    report = doc.save(tmp_path / "after.hwpx")

    assert _changed(report) == _changed(expected) == [SECTION]
    assert report.preservation.whole_package_identical is False
    assert report.changed_parts[0].reason == "dirty-part"


def test_to_bytes_twice_then_save_still_names_the_edit(tmp_path: Path) -> None:
    doc = HwpxDocument.open(_base())
    doc.paragraphs[1].text = "EDITED"
    doc.to_bytes()
    doc.paragraphs[0].text = "EDITED AGAIN"
    doc.to_bytes()
    assert _changed(doc.save(tmp_path / "out.hwpx")) == [SECTION]


def _low_level_change(doc: HwpxDocument) -> None:
    header = doc.package.get_part("Contents/header.xml")
    doc.package.set_part("Contents/header.xml", header.replace(b"</hh:head>", b"<!--x--></hh:head>"))


def test_to_bytes_does_not_launder_a_change_past_mode_patch(tmp_path: Path) -> None:
    doc = HwpxDocument.open(_base())
    _low_level_change(doc)
    doc.to_bytes()
    with pytest.raises(PreservationDowngradeError) as refused:
        doc.save(tmp_path / "out.hwpx", mode="patch")
    assert "Contents/header.xml" in refused.value.offending_parts
    assert not (tmp_path / "out.hwpx").exists()


def test_a_save_still_moves_the_baseline(tmp_path: Path) -> None:
    doc = HwpxDocument.open(_base())
    doc.paragraphs[1].text = "EDITED"
    doc.save(tmp_path / "first.hwpx")
    second = doc.save(tmp_path / "second.hwpx")
    assert _changed(second) == []
    assert second.preservation.whole_package_identical is True


def test_to_bytes_keeps_its_bytes_and_marks_the_document_clean_as_before() -> None:
    doc = HwpxDocument.open(_base())
    doc.paragraphs[1].text = "EDITED"
    data = doc.to_bytes()
    assert "EDITED" in HwpxDocument.open(data).text.plain()
    assert doc.to_bytes() == data


# --------------------------------------------------------------------------- #
# doc.package.save writes the package alone: it says when the document's edits are not in it
# --------------------------------------------------------------------------- #
def test_a_package_save_without_the_documents_edits_says_so(tmp_path: Path) -> None:
    doc = HwpxDocument.open(_base())
    doc.paragraphs[1].text = "EDITED"
    target = tmp_path / "pkg.hwpx"

    with pytest.warns(UserWarning, match="package-save-without-document-edits") as caught:
        doc.package.save(target)

    assert SECTION in str(caught[0].message)
    assert "EDITED" not in HwpxDocument.open(target).text.plain()  # what it wrote, as before


def test_a_package_save_after_the_document_saved_says_nothing(tmp_path: Path) -> None:
    doc = HwpxDocument.open(_base())
    doc.paragraphs[1].text = "EDITED"
    doc.save(tmp_path / "doc.hwpx")
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        doc.package.save(tmp_path / "pkg.hwpx")
    assert "EDITED" in HwpxDocument.open(tmp_path / "pkg.hwpx").text.plain()


def test_a_package_save_to_a_stream_says_so_too() -> None:
    doc = HwpxDocument.open(_base())
    doc.paragraphs[0].text = "EDITED"
    with pytest.warns(UserWarning, match="package-save-without-document-edits"):
        doc.package.save(io.BytesIO())


# --------------------------------------------------------------------------- #
# A save that moved a section's settings says so in the receipt
# --------------------------------------------------------------------------- #
def _settings_in_the_second_paragraph() -> bytes:
    data = _base()
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        xml = archive.read(SECTION).decode("utf-8")
    # move the first paragraph's first run (which holds hp:secPr) to after the second paragraph's start
    paragraphs = list(re.finditer(r"<hp:p [^>]*>", xml))
    run = re.search(r"<hp:run [^>]*><hp:secPr.*?</hp:run>", xml, re.S)
    assert run is not None and len(paragraphs) >= 2
    without = xml[: run.start()] + xml[run.end():]
    second = list(re.finditer(r"<hp:p [^>]*>", without))[1]
    moved = without[: second.end()] + run.group(0) + without[second.end():]
    out = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(data)) as source, zipfile.ZipFile(out, "w") as target:
        for info in source.infolist():
            target.writestr(info, moved.encode("utf-8") if info.filename == SECTION else source.read(info.filename))
    return out.getvalue()


def test_a_save_of_settings_in_a_later_paragraph_says_so_in_the_receipt(tmp_path: Path) -> None:
    doc = HwpxDocument.open(_settings_in_the_second_paragraph())
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        report = doc.save(tmp_path / "out.hwpx")

    assert len(report.notices) == 1
    assert report.notices[0].startswith("section-properties-not-first: Contents/section0.xml")
    assert report.to_dict()["notices"] == list(report.notices)


def test_a_plain_save_has_no_notices_and_the_schema_allows_them(tmp_path: Path) -> None:
    report = HwpxDocument.open(_base()).save(tmp_path / "out.hwpx")
    assert report.notices == ()
    assert "notices" not in report.to_dict()
    assert contract_json_schema("hwpx.mutation-report/v1")["properties"]["notices"] == {"type": "array", "items": {"type": "string"}}
