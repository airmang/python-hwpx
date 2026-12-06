"""A table nested n deep is measured once while the table around it is (088 S2).

Before, each table measured its cells several times (their rows, their first lines, what they keep) and every
time measured the tables in them again: the page estimate took about 3.8 times longer for each level, 49 s at
ten levels.
"""

from __future__ import annotations

import io
import re
import time
import zipfile

import hwpx.layout._page_measure as page_measure
from hwpx import HwpxDocument
from hwpx.layout.pages import estimate_layout


def _nested(depth: int) -> bytes:
    document = HwpxDocument.new()
    document.add_table(1, 1).cell(0, 0).text = "X"
    source = zipfile.ZipFile(io.BytesIO(document.to_bytes()))
    section = source.read("Contents/section0.xml").decode()
    start, end = section.find("<hp:tbl"), section.find("</hp:tbl>") + len("</hp:tbl>")
    # without layout caches, so that every table is measured rather than taken at its saved height
    table = re.sub(r"<hp:linesegarray>.*?</hp:linesegarray>", "", section[start:end])
    body = "<hp:t>X</hp:t>"
    for _ in range(depth):
        body = table.replace("<hp:t>X</hp:t>", "<hp:t>X</hp:t>" + body, 1)
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as target:
        for info in source.infolist():
            data = source.read(info)
            if info.filename == "Contents/section0.xml":
                data = (section[:start] + body + section[end:]).encode()
            target.writestr(info, data)
    return out.getvalue()


def test_a_deeply_nested_table_is_estimated_in_time() -> None:
    document = HwpxDocument.open(_nested(14))
    started = time.perf_counter()
    estimate_layout(document)
    assert time.perf_counter() - started < 2.0


def test_the_estimate_is_the_same_as_measuring_every_time(monkeypatch) -> None:
    for depth in range(1, 6):
        data = _nested(depth)
        kept = repr(estimate_layout(HwpxDocument.open(data)))
        with monkeypatch.context() as patch:
            patch.setattr(page_measure, "_inline_table_height", page_measure._measured_inline_table_height)
            measured = repr(estimate_layout(HwpxDocument.open(data)))
        assert kept == measured
