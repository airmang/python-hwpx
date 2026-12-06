"""One reader for ZIP archives from outside (088 S1).

Three kinds of test:

* the reader itself: one budget across reads, duplicate names, damaged members, streaming verify;
* a ratchet: no module outside ``hwpx.opc.security`` opens a ZIP for reading or inflates a member
  except through ``ArchiveReader``, apart from the listed metadata-only and engine-built sites;
* the class test: the same set of hostile archives goes to every public entry point that takes
  bytes or a file from outside, and every one refuses each of them.

The class test replaces one test per reported site: a new entry point is added to ``ENTRY_POINTS``
and is checked against every hostile archive at once.
"""

from __future__ import annotations

import ast
import io
import struct
import zipfile
import zlib
from pathlib import Path
from typing import Callable

import pytest

import hwpx.opc.security as security
from hwpx.opc.security import ArchiveReader, HwpxSecurityError, ZipGuardLimits

SRC = Path(__file__).resolve().parents[1] / "src" / "hwpx"

_SECTION = (
    b'<?xml version="1.0" encoding="UTF-8"?>'
    b'<hs:sec xmlns:hs="http://www.hancom.co.kr/hwpml/2011/section" '
    b'xmlns:hp="http://www.hancom.co.kr/hwpml/2011/paragraph">'
    b'<hp:p id="1" paraPrIDRef="0" styleIDRef="0"><hp:run charPrIDRef="0"><hp:t>abc</hp:t></hp:run></hp:p>'
    b"</hs:sec>"
)
_HEADER = b'<?xml version="1.0" encoding="UTF-8"?><hh:head xmlns:hh="http://www.hancom.co.kr/hwpml/2011/head"/>'
_CONTAINER = (
    b'<?xml version="1.0" encoding="UTF-8"?>'
    b'<ocf:container xmlns:ocf="urn:oasis:names:tc:opendocument:xmlns:container">'
    b'<ocf:rootfiles><ocf:rootfile full-path="Contents/content.hpf" media-type="application/hwpml-package+xml"/>'
    b"</ocf:rootfiles></ocf:container>"
)
_MANIFEST = (
    b'<?xml version="1.0" encoding="UTF-8"?>'
    b'<opf:package xmlns:opf="http://www.idpf.org/2007/opf/"><opf:manifest>'
    b'<opf:item id="header" href="Contents/header.xml" media-type="application/xml"/>'
    b'<opf:item id="section0" href="Contents/section0.xml" media-type="application/xml"/>'
    b'</opf:manifest><opf:spine><opf:itemref idref="section0"/></opf:spine></opf:package>'
)


def _zip(entries: list[tuple[str, bytes]], *, method: int = zipfile.ZIP_DEFLATED) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for name, data in entries:
            archive.writestr(name, data, compress_type=zipfile.ZIP_STORED if name == "mimetype" else method)
    return buffer.getvalue()


def _base(extra: list[tuple[str, bytes]] = (), *, method: int = zipfile.ZIP_DEFLATED) -> bytes:
    return _zip(
        [
            ("mimetype", b"application/hwp+zip"),
            ("META-INF/container.xml", _CONTAINER),
            ("Contents/content.hpf", _MANIFEST),
            ("Contents/header.xml", _HEADER),
            ("Contents/section0.xml", _SECTION),
            *extra,
        ],
        method=method,
    )


def _claim_size(data: bytes, name: str, size: int) -> bytes:
    raw = bytearray(data)
    encoded = name.encode()
    for signature, size_at, name_len_at, name_at in ((b"PK\x03\x04", 22, 26, 30), (b"PK\x01\x02", 24, 28, 46)):
        start = 0
        while (start := raw.find(signature, start)) != -1:
            (name_len,) = struct.unpack_from("<H", raw, start + name_len_at)
            if bytes(raw[start + name_at : start + name_at + name_len]) == encoded:
                struct.pack_into("<I", raw, start + size_at, size)
            start += 4
    return bytes(raw)


# --------------------------------------------------------------------------- #
# The reader
# --------------------------------------------------------------------------- #
def test_reads_share_one_running_total() -> None:
    data = _zip([("a", b"x" * 3000), ("b", b"y" * 3000)])
    limits = ZipGuardLimits(max_total_uncompressed_bytes=10_000)
    with ArchiveReader(data, limits=limits) as reader:
        reader.read("a")
        reader.read("b")
        reader.read("a")  # a second read is charged again: the bound is on work done
        with pytest.raises(HwpxSecurityError, match="total uncompressed size limit"):
            reader.read("b")


def test_limit_narrows_one_read_only() -> None:
    data = _zip([("a", b"x" * 3000)])
    with ArchiveReader(data) as reader:
        with pytest.raises(HwpxSecurityError, match="uncompressed size limit"):
            reader.read("a", limit=100)
        assert reader.read("a") == b"x" * 3000


def test_duplicate_names_read_the_last_entry_or_are_refused() -> None:
    with pytest.warns(UserWarning):
        data = _zip([("a", b"first"), ("b", b"-"), ("a", b"last")])
    with ArchiveReader(data) as reader:
        assert reader.names() == ["a", "b"]
        assert reader.duplicates == ("a",)
        assert reader.read("a") == b"last"
        assert reader.read_all() == {"a": b"last", "b": b"-"}
    with pytest.raises(HwpxSecurityError, match="more than one entry"):
        ArchiveReader(data, duplicates="reject")


def test_a_damaged_member_carries_the_open_code() -> None:
    data = bytearray(_zip([("a", b"x" * 5000)]))
    at = data.find(b"PK\x03\x04") + 30 + 1 + 10
    data[at] ^= 0xFF
    with ArchiveReader(bytes(data)) as reader:
        with pytest.raises((zipfile.BadZipFile, zlib.error, EOFError)) as caught:
            reader.read("a")
    assert getattr(caught.value, "code", None) == "open-archive-damaged"


def test_not_an_archive_carries_the_open_code() -> None:
    with pytest.raises(zipfile.BadZipFile) as caught:
        ArchiveReader(b"plain text")
    assert getattr(caught.value, "code", None)


def test_verify_streams_and_keeps_nothing() -> None:
    import tracemalloc

    data = _zip([("big", b"\0" * (32 * 1024 * 1024))])
    with ArchiveReader(data) as reader:
        tracemalloc.start()
        try:
            reader.verify("big")
            peak = tracemalloc.get_traced_memory()[1]
        finally:
            tracemalloc.stop()
        assert reader.bytes_read == 32 * 1024 * 1024
    assert peak < 4 * 1024 * 1024


def test_borrowed_zipfile_stays_open_and_owned_one_closes_on_refusal() -> None:
    data = _zip([("a", b"x")])
    archive = zipfile.ZipFile(io.BytesIO(data))
    with ArchiveReader(archive) as reader:
        reader.read("a")
    assert archive.read("a") == b"x"

    closed: list[bool] = []
    real_close = zipfile.ZipFile.close

    def tracking_close(self: zipfile.ZipFile) -> None:
        closed.append(True)
        real_close(self)

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(zipfile.ZipFile, "close", tracking_close)
        with pytest.raises(HwpxSecurityError):
            ArchiveReader(_zip([("../evil", b"x")]))
    assert closed


def test_limits_follow_the_module_constants_at_call_time(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(security, "MAX_ZIP_MEMBER_BYTES", 100)
    with pytest.raises(HwpxSecurityError, match="uncompressed size limit"):
        ArchiveReader(_zip([("a", b"x" * 1000)]))


# --------------------------------------------------------------------------- #
# The ratchet
# --------------------------------------------------------------------------- #
#: (module, function) -> why it may open a ZIP for reading without ArchiveReader. Nothing here
#: inflates a member from outside: each one reads only the central directory, or reads bytes the
#: engine itself made, or hands the opened archive straight to ArchiveReader.
ALLOWED_DIRECT_ZIP_READS: dict[tuple[str, str], str] = {
    ("hwpx/mutation_report.py", "read_archive_infos"): "central directory only (ZipInfo)",
    ("hwpx/mutation_report.py", "_zipfile_records"): "central directory only (header offsets)",
    ("hwpx/opc/package.py", "_SourceArchive.comment"): "central directory only (archive comment)",
    ("hwpx/opc/package.py", "HwpxPackage._keep_source_layout"): "central directory only (record order)",
    ("hwpx/templates.py", "_blank_document_members"): "the engine's own blank template",
    ("hwpx/tools/archive_cli.py", "_warn_duplicate_entries"): "central directory only (names)",
    ("hwpx/tools/package_reconcile.py", "_count_section_parts"): "central directory only (names)",
    ("hwpx/tools/package_validator.py", "_open_zip"): "opened for validate_package, which reads through ArchiveReader",
    ("hwpx/tools/text_extract_cli.py", "_hwpx_source"): "bytes the engine converted; TextExtractor reads them through ArchiveReader",
    ("hwpx/tools/text_extract_cli.py", "_warn_duplicate_entries"): "central directory only (names)",
}

_READ_CALLS = ("ZipFile", "read_member", "read_zip_members", "testzip")


def _direct_zip_reads() -> set[tuple[str, str, str]]:
    found: set[tuple[str, str, str]] = set()
    for path in sorted(SRC.rglob("*.py")):
        rel = path.relative_to(SRC.parent).as_posix()
        if rel == "hwpx/opc/security.py":
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        stack: list[str] = []

        class Visitor(ast.NodeVisitor):
            def visit_FunctionDef(self, node: ast.AST) -> None:
                stack.append(node.name)  # type: ignore[attr-defined]
                self.generic_visit(node)
                stack.pop()

            visit_AsyncFunctionDef = visit_FunctionDef
            visit_ClassDef = visit_FunctionDef

            def visit_Call(self, node: ast.Call) -> None:
                func = node.func
                name = func.id if isinstance(func, ast.Name) else getattr(func, "attr", None)
                if name in _READ_CALLS:
                    mode = None
                    if name == "ZipFile":
                        if len(node.args) > 1 and isinstance(node.args[1], ast.Constant):
                            mode = node.args[1].value
                        for keyword in node.keywords:
                            if keyword.arg == "mode" and isinstance(keyword.value, ast.Constant):
                                mode = keyword.value.value
                    if mode not in ("w", "a", "x"):
                        found.add((rel, ".".join(stack) or "<module>", name))
                self.generic_visit(node)

        Visitor().visit(tree)
    return found


def test_zip_reads_go_through_archive_reader() -> None:
    found = _direct_zip_reads()
    unlisted = sorted(
        f"{rel} {where}: {name}(...)"
        for rel, where, name in found
        if name != "ZipFile" or (rel, where) not in ALLOWED_DIRECT_ZIP_READS
    )
    assert not unlisted, (
        "read ZIP archives from outside through hwpx.opc.security.ArchiveReader, which holds the "
        "limits in one place; a site that reads only the central directory or engine-made bytes may "
        "be added to ALLOWED_DIRECT_ZIP_READS with its reason:\n" + "\n".join(unlisted)
    )
    stale = sorted(
        f"{rel} {where}"
        for rel, where in ALLOWED_DIRECT_ZIP_READS
        if (rel, where, "ZipFile") not in found
    )
    assert not stale, "remove from ALLOWED_DIRECT_ZIP_READS (no longer there):\n" + "\n".join(stale)


# --------------------------------------------------------------------------- #
# The class test: every entry point x every hostile archive
# --------------------------------------------------------------------------- #
def _bomb_member_too_large(monkeypatch: pytest.MonkeyPatch) -> bytes:
    monkeypatch.setattr(security, "MAX_ZIP_MEMBER_BYTES", 64 * 1024)
    return _base([("BinData/big.bin", b"\0" * (100 * 1024))])


def _bomb_total_too_large(monkeypatch: pytest.MonkeyPatch) -> bytes:
    monkeypatch.setattr(security, "MAX_ZIP_TOTAL_UNCOMPRESSED_BYTES", 150 * 1024)
    return _base([("BinData/a.bin", b"\0" * (100 * 1024)), ("BinData/b.bin", b"\0" * (100 * 1024))])


def _bomb_too_many_entries(monkeypatch: pytest.MonkeyPatch) -> bytes:
    monkeypatch.setattr(security, "MAX_ZIP_ENTRIES", 8)
    return _base([(f"BinData/{index}.bin", b"x") for index in range(20)])


def _bomb_unsafe_name(monkeypatch: pytest.MonkeyPatch) -> bytes:
    return _base([("../outside.xml", b"<x/>")])


def _bomb_lying_ratio(monkeypatch: pytest.MonkeyPatch) -> bytes:
    data = _base([("BinData/x.bin", b"\0" * (64 * 1024))])
    compressed = zipfile.ZipFile(io.BytesIO(data)).getinfo("BinData/x.bin").compress_size
    return _claim_size(data, "BinData/x.bin", compressed * 2000)


def _bomb_unbounded_method(monkeypatch: pytest.MonkeyPatch) -> bytes:
    return _base([("BinData/x.bin", b"\0" * 4096)], method=zipfile.ZIP_BZIP2)


HOSTILE_ARCHIVES: dict[str, Callable[[pytest.MonkeyPatch], bytes]] = {
    "member-too-large": _bomb_member_too_large,
    "total-too-large": _bomb_total_too_large,
    "too-many-entries": _bomb_too_many_entries,
    "unsafe-name": _bomb_unsafe_name,
    "lying-ratio": _bomb_lying_ratio,
    "unbounded-method": _bomb_unbounded_method,
}


def _write(tmp_path: Path, data: bytes) -> Path:
    path = tmp_path / "input.hwpx"
    path.write_bytes(data)
    return path


def _entry_points() -> dict[str, Callable[[bytes, Path], object]]:
    from hwpx import HwpxDocument
    from hwpx.body_patch import apply_body_ops, recolor_runs_by_color, strip_runs_by_color
    from hwpx.layout.lint import lint_layout
    from hwpx.mutation_report import read_archive_members
    from hwpx.opc.package import HwpxPackage
    from hwpx.patch import paragraph_patch, replace_package_text, rewrite_package_parts
    from hwpx.quality import SavePipeline
    from hwpx.table_patch import resolve_cell_target
    from hwpx.tools.archive_cli import unpack_hwpx
    from hwpx.tools.exporter import export_text
    from hwpx.tools.idempotence import check_idempotent_pair
    from hwpx.tools.ir_equality import project_document
    from hwpx.tools.repair import repair_repack
    from hwpx.tools.text_extractor import TextExtractor

    def extract(data: bytes, _tmp: Path) -> object:
        with TextExtractor(io.BytesIO(data)) as extractor:
            return extractor.extract_text()

    return {
        "HwpxPackage.open": lambda data, _tmp: HwpxPackage.open(data),
        "HwpxDocument.open": lambda data, _tmp: HwpxDocument.open(data),
        "TextExtractor": extract,
        "export_text": lambda data, _tmp: export_text(data),
        "project_document": lambda data, _tmp: project_document(data),
        "check_idempotent_pair": lambda data, _tmp: check_idempotent_pair(data, data),
        "read_archive_members": lambda data, _tmp: read_archive_members(data),
        "paragraph_patch": lambda data, _tmp: paragraph_patch(
            data, [{"section_path": "Contents/section0.xml", "paragraph_index": 0, "text": "x"}]
        ),
        "paragraph_patch(no edits)": lambda data, _tmp: paragraph_patch(data, []),
        "rewrite_package_parts": lambda data, _tmp: rewrite_package_parts(data, {}),
        "replace_package_text": lambda data, _tmp: replace_package_text(data, {"abc": "def"}),
        "apply_body_ops": lambda data, _tmp: apply_body_ops(data, []),
        "recolor_runs_by_color": lambda data, _tmp: recolor_runs_by_color(
            data, from_hexes=["#0000FF"], to_color="#000000"
        ),
        "strip_runs_by_color": lambda data, _tmp: strip_runs_by_color(data, hex_colors=["#0000FF"]),
        "resolve_cell_target": lambda data, _tmp: resolve_cell_target(data, {"tableIndex": 0, "row": 0, "col": 0}),
        "lint_layout": lambda data, _tmp: lint_layout(data),
        "SavePipeline.run": lambda data, _tmp: SavePipeline().run(data),
        "unpack_hwpx": lambda data, tmp: unpack_hwpx(_write(tmp, data), tmp / "out"),
        "repair_repack": lambda data, tmp: repair_repack(_write(tmp, data), tmp / "repaired.hwpx"),
    }


ENTRY_POINTS = sorted(_entry_points())


@pytest.mark.parametrize("hostile", sorted(HOSTILE_ARCHIVES))
@pytest.mark.parametrize("entry", ENTRY_POINTS)
def test_every_entry_point_refuses_every_hostile_archive(
    entry: str, hostile: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    data = HOSTILE_ARCHIVES[hostile](monkeypatch)
    with pytest.raises(HwpxSecurityError):
        _entry_points()[entry](data, tmp_path)


@pytest.mark.parametrize("hostile", sorted(HOSTILE_ARCHIVES))
def test_validate_package_reports_every_hostile_archive(
    hostile: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    from hwpx.tools.package_validator import validate_package

    report = validate_package(HOSTILE_ARCHIVES[hostile](monkeypatch))
    assert not report.ok


def _white_bmp(width: int, height: int) -> bytes:
    row = b"\xff" * (width * 3)
    row += b"\0" * ((4 - len(row) % 4) % 4)
    pixels = row * height
    header = struct.pack("<2sIHHI", b"BM", 54 + len(pixels), 0, 0, 54)
    info = struct.pack("<IiiHHIIiiII", 40, width, height, 1, 24, 0, len(pixels), 2835, 2835, 0, 0)
    return header + info + pixels


def test_a_large_uniform_picture_saves_and_reopens() -> None:
    """Deflate packs a white picture near its 1032:1 ceiling; that is ordinary input (088 D1)."""

    from hwpx import HwpxDocument

    image = _white_bmp(1000, 1000)
    assert len(image) / len(zlib.compress(image, 9)) > 1000
    document = HwpxDocument.new()
    document.add_picture(image, "bmp", width_mm=50, height_mm=50)
    data = document.to_bytes()
    HwpxDocument.open(data)
