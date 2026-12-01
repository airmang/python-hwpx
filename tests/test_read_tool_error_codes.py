"""Read tools refuse a ``.hwp``, a cut or a damaged file with a code, and with the exception they raised before (#831, #811).

``TextExtractor``, ``ObjectFinder`` and ``export_text`` let ``zipfile.BadZipFile`` through for a file that is
no HWPX archive, and a bare ``ValueError`` for a section that is not XML; ``doc.tables.map()`` the
``ValueError`` of ``int()`` for a cell span that is not a number. 7.1 keeps each of those exceptions -- the
same type, message, arguments, cause and pickled form, so ``except BadZipFile`` and every log line read as in
7.0 -- and puts on it the ``code`` and ``suggestion`` ``HwpxDocument.open`` gives the same input. (Raising a
new type instead was tried in #813 and closed: it changed ``errno``, pickling and log output.)

The differential half of the test: what the tools raise is compared with what the library underneath raises
for the same bytes (``zipfile.ZipFile``, ``int()``), so a change of type or wording shows up here.
"""

from __future__ import annotations

import io
import pickle
import traceback
import zipfile
from pathlib import Path
from typing import Any, Callable

import pytest

from hwpx import HwpxDocument
from hwpx.errors import ERROR_CODES
from hwpx.tools.exporter import export_text
from hwpx.tools.object_finder import ObjectFinder
from hwpx.tools.text_extractor import TextExtractor


def _good() -> bytes:
    document = HwpxDocument.new()
    document.add_paragraph("hello")
    document.add_table(2, 2).set_cell_text(0, 0, "c")
    return document.to_bytes()


def _rezip(data: bytes, edit: Callable[[str, bytes], bytes]) -> bytes:
    source = zipfile.ZipFile(io.BytesIO(data))
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as target:
        for info in source.infolist():
            target.writestr(info, edit(info.filename, source.read(info.filename)))
    return out.getvalue()


_GOOD = _good()
_NOT_ARCHIVES = {
    "hwp5": (b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\x00" * 1024, "open-hwp5-not-package"),
    "truncated": (_GOOD[: len(_GOOD) // 2], "open-archive-damaged"),
    "empty": (b"", "open-empty-file"),
    "text": ("그냥 글\n".encode("utf-8"), "open-not-hwpx"),
}
_READERS: dict[str, Callable[[Any], object]] = {
    "TextExtractor.extract_text": lambda source: TextExtractor(source).extract_text(),
    "TextExtractor.open": lambda source: TextExtractor(source).open(),
    "ObjectFinder.find_all": lambda source: ObjectFinder(source).find_all(tag="t"),
    "ObjectFinder.iter_annotations": lambda source: list(ObjectFinder(source).iter_annotations()),
    "export_text": lambda source: export_text(Path(source).read_bytes()),
}


def _raised(call: Callable[[], object]) -> BaseException:
    with pytest.raises(Exception) as caught:
        call()
    return caught.value


def _same_exception(ours: BaseException, theirs: BaseException) -> None:
    assert type(ours) is type(theirs)
    assert str(ours) == str(theirs) and ours.args == theirs.args
    assert getattr(ours, "__notes__", None) == getattr(theirs, "__notes__", None)
    assert traceback.format_exception_only(ours) == traceback.format_exception_only(theirs)
    clone = pickle.loads(pickle.dumps(ours))
    assert type(clone) is type(theirs) and str(clone) == str(theirs)


@pytest.mark.parametrize("kind", sorted(_NOT_ARCHIVES))
@pytest.mark.parametrize("reader", sorted(_READERS))
@pytest.mark.parametrize("form", [str, Path])
def test_a_file_that_is_no_hwpx_archive_is_the_same_bad_zip_file_with_a_code(
    tmp_path: Path, kind: str, reader: str, form: type
) -> None:
    data, code = _NOT_ARCHIVES[kind]
    path = tmp_path / f"{kind}.hwpx"
    path.write_bytes(data)

    error = _raised(lambda: _READERS[reader](form(path)))
    _same_exception(error, _raised(lambda: zipfile.ZipFile(path)))
    assert getattr(error, "code") == code and code in ERROR_CODES
    assert getattr(error, "suggestion")
    # HwpxDocument.open says the same of the input (it may open a .hwp itself, so not that one)
    if kind != "hwp5":
        assert getattr(_raised(lambda: HwpxDocument.open(path)), "code") == code


@pytest.mark.parametrize("reader", sorted(set(_READERS) - {"TextExtractor.open"}))  # open() parses nothing
def test_a_section_that_is_not_xml_is_the_same_value_error_with_a_code(tmp_path: Path, reader: str) -> None:
    path = tmp_path / "broken.hwpx"
    path.write_bytes(_rezip(_GOOD, lambda name, data: data[: len(data) // 2] if name.endswith("section0.xml") else data))

    error = _raised(lambda: _READERS[reader](str(path)))
    assert type(error) is ValueError and str(error).startswith("malformed XML: ")
    assert type(error.__cause__).__name__ == "ParseError"
    assert getattr(error, "code") == "package-xml-invalid"
    assert getattr(_raised(lambda: HwpxDocument.open(path)), "code") == "package-xml-invalid"


def test_a_cell_span_that_is_not_a_number_is_the_same_value_error_with_a_code() -> None:
    data = _rezip(_GOOD, lambda name, part: part.replace(b'rowSpan="1"', b'rowSpan="x"', 1) if name.endswith("section0.xml") else part)
    document = HwpxDocument.open(data)  # opening reads no span: it opens as in 7.0

    error = _raised(document.tables.map)
    _same_exception(error, _raised(lambda: int("x")))
    assert getattr(error, "code") == "table-cell-span-invalid" and getattr(error, "suggestion")


def test_a_good_file_reads_as_before(tmp_path: Path) -> None:
    path = tmp_path / "good.hwpx"
    path.write_bytes(_GOOD)
    assert "hello" in TextExtractor(str(path)).extract_text()
    assert ObjectFinder(path).find_all(tag="t")
    assert "hello" in export_text(_GOOD)
