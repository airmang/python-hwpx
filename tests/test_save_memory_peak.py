"""How much memory a save of a picture-heavy document holds at once (#898).

Pictures dominate such a package and barely compress, so a copy of the package is about the size of its
pictures (P). 6.6.0 held about 2 P during a save; 7.0 to 7.1 held about 5 P: besides the assembled archive and
the members its integrity test inflated, the reopen of the open-safety check and the preservation measurement
each copied every member again, and a save to bytes copied the archive once more through a BytesIO. The
checks now share the inflated members and the checked archive is handed back as it is.
"""

from __future__ import annotations

import io
import random
import struct
import tracemalloc
import zlib
from pathlib import Path
from zipfile import ZipFile

import pytest

from hwpx import HwpxDocument
from hwpx.opc.security import (
    HwpxSecurityError,
    open_archive,
    read_member,
    register_written_archive,
    sharing_archive_reads,
)

MB = 1024 * 1024


def _noise_png(seed: int, side: int) -> bytes:
    """A valid RGB PNG of random pixels, stored uncompressed: about ``3 * side * side`` bytes."""

    rows = random.Random(seed).randbytes(side * side * 3)
    raw = b"".join(b"\x00" + rows[y * side * 3 : (y + 1) * side * 3] for y in range(side))

    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    header = struct.pack(">IIBBBBB", side, side, 8, 2, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", zlib.compress(raw, 0)) + chunk(b"IEND", b"")


@pytest.fixture(scope="module")
def pictures() -> list[bytes]:
    return [_noise_png(898 + index, 600) for index in range(6)]  # about 6.2 MB in all


def _document(pictures: list[bytes]) -> HwpxDocument:
    doc = HwpxDocument.new()
    for data in pictures:
        doc.add_picture(data, "png", width_mm=40, height_mm=40)
    return doc


def _peak(action) -> int:
    tracemalloc.start()
    try:
        action()
        return tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()


@pytest.mark.parametrize("sink", ["path", "bytes"])
def test_a_save_holds_about_two_copies_of_the_pictures(tmp_path: Path, pictures: list[bytes], sink: str) -> None:
    doc = _document(pictures)
    total = sum(len(data) for data in pictures)
    target = tmp_path / "pictures.hwpx"
    result: dict[str, bytes] = {}

    def save() -> None:
        if sink == "path":
            doc.save(target)
        else:
            result["data"] = doc.to_bytes()

    peak = _peak(save)
    data = target.read_bytes() if sink == "path" else result["data"]

    # 7.1.0 peaked at about 5.0 P here; with the copies gone it is about 2.1 P.
    assert peak < 3 * total, f"save held {peak / total:.2f} times the pictures' size ({peak / MB:.1f} MB)"
    with ZipFile(io.BytesIO(data)) as archive:
        saved = sorted(archive.read(name) for name in archive.namelist() if name.startswith("BinData/"))
    assert saved == sorted(pictures)


def test_inside_a_save_read_member_hands_on_the_one_inflated_copy() -> None:
    buffer = io.BytesIO()
    with ZipFile(buffer, "w") as archive:
        archive.writestr("BinData/a.bin", b"x" * 4096)
    data = buffer.getvalue()

    with sharing_archive_reads():
        register_written_archive(data)
        with open_archive(data) as first, open_archive(data) as second:
            payload = read_member(first, "BinData/a.bin")
            assert payload == b"x" * 4096
            assert read_member(second, "BinData/a.bin") is payload
            # The caller's bound still holds for the shared copy.
            with pytest.raises(HwpxSecurityError, match="exceeds uncompressed size limit"):
                read_member(second, "BinData/a.bin", limit=4095)

    # Outside a save nothing is shared: two reads are two objects with the same content.
    with ZipFile(io.BytesIO(data)) as archive:
        assert read_member(archive, "BinData/a.bin") == read_member(archive, "BinData/a.bin")
