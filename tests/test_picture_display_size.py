"""A new picture shown larger or smaller than its image keeps the image whole (airmang/python-hwpx#823).

Inserting at the image's own size and then calling the public ``resize`` writes the original area
(``hp:imgClip``/``hp:imgDim``) as the image size and the display size in ``hp:sz``/``hp:curSz`` with
``hc:scaMatrix`` as the scale -- the form Hancom saves for a resized picture. Hangul 2024 drew the whole
image for this and for the direct-size form (checked 2026-12-01 with a four-corner image).
"""

from __future__ import annotations

import struct
import zlib

from hwpx import HwpxDocument

W, H = 40, 30


def _png() -> bytes:
    raw = b"".join(b"\x00" + b"\xff\x00\x00" * W for _ in range(H))

    def chunk(tag: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))


def _parts(picture) -> dict[str, dict[str, str]]:
    found: dict[str, dict[str, str]] = {}
    for child in picture.element.iter():
        tag = child.tag.rsplit("}", 1)[-1]
        if tag in {"sz", "curSz", "orgSz", "imgClip", "imgDim", "scaMatrix"}:
            found[tag] = dict(child.attrib)
    return found


def test_insert_at_image_size_then_resize_keeps_the_original_area() -> None:
    doc = HwpxDocument.new()
    picture = doc.add_picture(_png(), "png", width=W * 75, height=H * 75)
    picture.resize(6000, 4500)

    reopened = HwpxDocument.open(doc.to_bytes())
    pictures = reopened.media.pictures
    assert len(pictures) == 1
    parts = _parts(pictures[0])

    assert parts["imgClip"] == {"left": "0", "right": str(W * 75), "top": "0", "bottom": str(H * 75)}
    assert parts["imgDim"] == {"dimwidth": str(W * 75), "dimheight": str(H * 75)}
    assert parts["orgSz"] == {"width": str(W * 75), "height": str(H * 75)}
    assert (parts["sz"]["width"], parts["sz"]["height"]) == ("6000", "4500")
    assert parts["curSz"] == {"width": "6000", "height": "4500"}
    assert (parts["scaMatrix"]["e1"], parts["scaMatrix"]["e5"]) == ("2", "2")
    assert (pictures[0].width, pictures[0].height) == (6000, 4500)


def test_direct_display_size_writes_the_area_at_that_size() -> None:
    # The existing form stays as it was: the given size is also the original area.
    doc = HwpxDocument.new()
    picture = doc.add_picture(_png(), "png", width=6000, height=4500)
    parts = _parts(picture)

    assert parts["imgClip"] == {"left": "0", "right": "6000", "top": "0", "bottom": "4500"}
    assert parts["imgDim"] == {"dimwidth": "6000", "dimheight": "4500"}
    assert parts["scaMatrix"]["e1"] == "1"
