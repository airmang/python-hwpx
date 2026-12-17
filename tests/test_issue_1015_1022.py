"""#1015: a converted package deflates the binary parts that shrink. #1022: a change mark with no end
is not written to HWP as a change running to the end of the text."""

from __future__ import annotations

import io
import zipfile

from hwpx import HwpxDocument
from hwpx.hwp5.package import to_hwpx_bytes

HP = "{http://www.hancom.co.kr/hwpml/2011/paragraph}"


def _methods(data: bytes) -> dict[str, int]:
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        return {info.filename: info.compress_type for info in archive.infolist()}


def test_a_binary_part_is_deflated_only_when_that_makes_it_smaller() -> None:
    import hashlib

    # as good as random, like a picture compressed already: deflating it gains nothing
    packed = b"".join(hashlib.sha256(str(i).encode()).digest() for i in range(1024))
    bitmap = b"BM" + bytes(200_000)
    files = {
        "mimetype": b"application/hwp+zip",
        "version.xml": b"<v/>",
        "Contents/section0.xml": b"<s>" + b"a" * 500 + b"</s>",
        "BinData/image1.bmp": bitmap,
        "BinData/image2.png": packed,
    }
    data = to_hwpx_bytes(files)
    methods = _methods(data)
    assert methods["mimetype"] == zipfile.ZIP_STORED
    assert methods["version.xml"] == zipfile.ZIP_STORED
    assert methods["BinData/image1.bmp"] == zipfile.ZIP_DEFLATED
    assert methods["BinData/image2.png"] == zipfile.ZIP_STORED
    assert len(data) < len(packed) + len(bitmap) // 10
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        assert archive.namelist()[0] == "mimetype"
        assert {name: archive.read(name) for name in files} == files


def _mark(paragraph, name: str, attrs: dict[str, str], tail: str = "") -> None:
    text = paragraph.element.find(f".//{HP}t")
    mark = text.makeelement(f"{HP}{name}", attrs)
    mark.tail = tail
    text.append(mark)


def test_hwp_save_does_not_turn_a_delete_begin_with_no_end_into_a_deletion() -> None:
    document = HwpxDocument.new()
    _mark(document.add_paragraph("head"), "deleteBegin", {"Id": "1", "TcId": "42"}, "tail")
    document.add_paragraph("next paragraph")
    paired = document.add_paragraph("left")
    _mark(paired, "deleteBegin", {"Id": "2", "TcId": "43"}, "[deleted]")
    _mark(paired, "deleteEnd", {"Id": "2", "TcId": "43"}, "right")

    def lines(text: str) -> list[str]:
        return [line for line in text.split("\n") if line]

    before = lines(document.text.plain(tracked_deletions="drop"))
    assert before == ["headtail", "next paragraph", "leftright"]

    reread = HwpxDocument.open(document.to_bytes(format="hwp"))
    assert lines(reread.text.plain()) == ["headtail", "next paragraph", "left[deleted]right"]
    assert lines(reread.text.plain(tracked_deletions="drop")) == before
    reread.tracking.accept()
    assert lines(reread.text.plain()) == before
