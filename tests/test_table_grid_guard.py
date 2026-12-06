"""The sizes a file gives its tables are checked once, when the part is parsed (088 S2).

``rowCnt``/``colCnt``, ``cellAddr`` and ``cellSpan`` size grids and loops in every reader of a table.
Each reader used to check them (or not) on its own. Now the parsers of this package check every
table of every part they parse, and the class test below sends the same hostile tables to every
reader of a parsed tree: each one refuses each table, and none of them loops or allocates by the
number first.
"""

from __future__ import annotations

import io
import zipfile
from pathlib import Path
from typing import Callable

import pytest

from hwpx import HwpxDocument
from hwpx.errors import HwpxValueError
from hwpx.opc.security import parse_xml_stdlib
from hwpx.opc.xml_utils import parse_untrusted_xml, parse_xml

HP = "http://www.hancom.co.kr/hwpml/2011/paragraph"


def _table(*, rows: str = "1", cols: str = "1", cells: list[tuple[str, str, str, str]] | None = None) -> str:
    """A table: *cells* are (rowAddr, colAddr, rowSpan, colSpan), one row each."""

    cells = cells if cells is not None else [("0", "0", "1", "1")]
    body = "".join(
        f'<hp:tr><hp:tc><hp:subList><hp:p id="0" paraPrIDRef="0" styleIDRef="0"><hp:run charPrIDRef="0">'
        f"<hp:t>x</hp:t></hp:run></hp:p></hp:subList>"
        f'<hp:cellAddr colAddr="{col}" rowAddr="{row}"/><hp:cellSpan colSpan="{cspan}" rowSpan="{rspan}"/>'
        f'<hp:cellSz width="1000" height="1000"/><hp:cellMargin left="0" right="0" top="0" bottom="0"/>'
        f"</hp:tc></hp:tr>"
        for row, col, rspan, cspan in cells
    )
    return (
        f'<hp:tbl id="1" rowCnt="{rows}" colCnt="{cols}" cellSpacing="0" borderFillIDRef="1">'
        f'<hp:sz width="1000" height="1000"/><hp:pos treatAsChar="1"/>{body}</hp:tbl>'
    )


HOSTILE_TABLES: dict[str, str] = {
    "rowCnt-past-16-bits": _table(rows="70000"),
    "colCnt-many-digits": _table(cols="0" * 3 + "9" * 30),
    "declared-grid-too-large": _table(rows="2000", cols="2000"),
    "rowSpan-past-16-bits": _table(cells=[("0", "0", "4294967295", "1")]),
    "colSpan-past-16-bits": _table(cells=[("0", "0", "1", "99999999999")]),
    "rowAddr-past-16-bits": _table(cells=[("65535", "0", "1", "1")]),
    "spans-cover-too-much": _table(rows="2", cols="2", cells=[("0", "0", "1000", "600"), ("1", "0", "1000", "600")]),
}

ORDINARY_TABLES: dict[str, str] = {
    "zero-padded": _table(rows="0001", cols="00002", cells=[("0", "0", "01", "2")]),
    "not-a-number": _table(rows="many", cols="", cells=[("0", "0", "x", "1.5")]),
    "negative": _table(cells=[("-1", "0", "-3", "1")]),
    "largest-real": _table(rows="65535", cols="1", cells=[("65534", "0", "1", "1")]),
}


def _section(table: str) -> bytes:
    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        f'<hs:sec xmlns:hs="http://www.hancom.co.kr/hwpml/2011/section" xmlns:hp="{HP}">'
        '<hp:p id="1" paraPrIDRef="0" styleIDRef="0"><hp:run charPrIDRef="0">'
        f"{table}<hp:t/></hp:run></hp:p></hs:sec>"
    ).encode()


def _document(table: str) -> bytes:
    """A blank document from the engine with *table* as its section's only paragraph content."""

    blank = HwpxDocument.new().to_bytes()
    out = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(blank)) as source, zipfile.ZipFile(out, "w") as target:
        for info in source.infolist():
            data = source.read(info.filename)
            if info.filename == "Contents/section0.xml":
                data = _with_table(data, table)
            target.writestr(info, data)
    return out.getvalue()


def _with_table(section: bytes, table: str) -> bytes:
    """*section* with *table* put at the end of the last run of its last paragraph."""

    at = section.rindex(b"</hp:run>")
    return section[:at] + table.encode() + section[at:]


# --------------------------------------------------------------------------- #
# The guard
# --------------------------------------------------------------------------- #
PARSERS: dict[str, Callable[[bytes], object]] = {
    "parse_xml": parse_xml,
    "parse_untrusted_xml": parse_untrusted_xml,
    "parse_xml_stdlib": parse_xml_stdlib,
}


@pytest.mark.parametrize("parser", sorted(PARSERS))
@pytest.mark.parametrize("hostile", sorted(HOSTILE_TABLES))
def test_every_parser_refuses_every_hostile_table(parser: str, hostile: str) -> None:
    with pytest.raises(HwpxValueError) as caught:
        PARSERS[parser](_section(HOSTILE_TABLES[hostile]))
    assert caught.value.code == "table-grid-too-large"


@pytest.mark.parametrize("parser", sorted(PARSERS))
@pytest.mark.parametrize("ordinary", sorted(ORDINARY_TABLES))
def test_sizes_that_size_nothing_are_left_to_the_reader(parser: str, ordinary: str) -> None:
    PARSERS[parser](_section(ORDINARY_TABLES[ordinary]))


def test_a_nested_table_is_checked_too() -> None:
    inner = HOSTILE_TABLES["rowSpan-past-16-bits"]
    outer = _table().replace("<hp:t>x</hp:t>", f"<hp:t>x</hp:t>{inner}", 1)
    with pytest.raises(HwpxValueError):
        parse_xml(_section(outer))


# --------------------------------------------------------------------------- #
# The class test: every reader of a table x every hostile table
# --------------------------------------------------------------------------- #
def _readers() -> dict[str, Callable[[bytes, Path], object]]:
    from hwpx.hwp5.writer import write_hwp5
    from hwpx.layout.lint import lint_layout
    from hwpx.tools.exporter import export_text
    from hwpx.tools.ir_equality import project_document
    from hwpx.tools.page_guard import collect_metrics
    from hwpx.tools.template_analyzer import analyze_template
    from hwpx.tools.text_extractor import TextExtractor

    def files(data: bytes) -> dict[str, bytes]:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            return {name: archive.read(name) for name in archive.namelist()}

    def write(data: bytes, tmp: Path) -> Path:
        path = tmp / "input.hwpx"
        path.write_bytes(data)
        return path

    def extract(data: bytes, _tmp: Path) -> object:
        with TextExtractor(io.BytesIO(data)) as extractor:
            return extractor.extract_text(include_nested=True)

    return {
        "HwpxDocument.open": lambda data, _tmp: HwpxDocument.open(data),
        "TextExtractor": extract,
        "export_text": lambda data, _tmp: export_text(data),
        "project_document": lambda data, _tmp: project_document(data),
        "lint_layout": lambda data, _tmp: lint_layout(data),
        "write_hwp5": lambda data, _tmp: write_hwp5(files(data)),
        "analyze_template": lambda data, tmp: analyze_template(write(data, tmp)),
        "collect_metrics": lambda data, _tmp: collect_metrics(data),
    }


@pytest.mark.parametrize("hostile", sorted(HOSTILE_TABLES))
@pytest.mark.parametrize("reader", sorted(_readers()))
def test_every_table_reader_refuses_every_hostile_table(reader: str, hostile: str, tmp_path: Path) -> None:
    data = _document(HOSTILE_TABLES[hostile])
    with pytest.raises(HwpxValueError) as caught:
        _readers()[reader](data, tmp_path)
    assert caught.value.code == "table-grid-too-large"
