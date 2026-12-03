# SPDX-License-Identifier: Apache-2.0
"""A ``mimetype`` entry that is compressed or not first is a warning, not an error.

Hancom opens such files and saves some of them that way itself, and a save keeps the
entry as it was read, so ``validate_package`` reports the layout and leaves the fix
to ``hwpx-repair``. A missing or wrong ``mimetype`` stays an error.
"""
from __future__ import annotations

import io
import zipfile

import pytest

from hwpx import HwpxDocument
from hwpx.tools.package_validator import validate_package


def _entries() -> list[tuple[zipfile.ZipInfo, bytes]]:
    with zipfile.ZipFile(io.BytesIO(HwpxDocument.new().to_bytes())) as zf:
        return [(info, zf.read(info)) for info in zf.infolist()]


def _rezip(entries: list[tuple[zipfile.ZipInfo, bytes]], *, mimetype_last: bool, deflate: bool) -> bytes:
    if mimetype_last:
        entries = [e for e in entries if e[0].filename != "mimetype"] + [e for e in entries if e[0].filename == "mimetype"]
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as zf:
        for info, data in entries:
            stored = info.filename == "mimetype" and not deflate
            zf.writestr(info.filename, data, compress_type=zipfile.ZIP_STORED if stored else zipfile.ZIP_DEFLATED)
    return out.getvalue()


@pytest.mark.parametrize(
    ("mimetype_last", "deflate", "message"),
    [
        (True, False, "must be the first ZIP entry"),
        (False, True, "must use ZIP_STORED"),
    ],
)
def test_a_mimetype_layout_hancom_opens_is_a_warning(mimetype_last: bool, deflate: bool, message: str) -> None:
    report = validate_package(_rezip(_entries(), mimetype_last=mimetype_last, deflate=deflate))
    assert report.ok, [str(issue) for issue in report.errors]
    assert [i.level for i in report.issues if i.part_name == "mimetype" and message in i.message] == ["warning"]


def test_a_wrong_mimetype_stays_an_error() -> None:
    entries = [(info, b"application/zip" if info.filename == "mimetype" else data) for info, data in _entries()]
    report = validate_package(_rezip(entries, mimetype_last=False, deflate=False))
    assert not report.ok
    assert any(i.part_name == "mimetype" and i.is_error for i in report.issues)
