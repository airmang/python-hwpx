# SPDX-License-Identifier: Apache-2.0
"""The one atomic writer and the command-line cases of issue 828: a refused or failed write leaves the
target as it was and no file or folder behind. Documents are built in the test."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from hwpx import HwpxDocument
from hwpx.opc.package import HwpxPackage
from hwpx.quality import save_pipeline, write_bytes_atomically
from hwpx.tools import repair as repair_module
from hwpx.tools.archive_cli import pack_hwpx, unpack_hwpx
from hwpx.tools.repair import repair_from_recovered, repair_repack


def _base() -> bytes:
    doc = HwpxDocument.new()
    doc.add_paragraph("alpha one")
    doc.add_paragraph("beta two")
    return doc.to_bytes()


def _tree(folder: Path) -> list[str]:
    return sorted(path.relative_to(folder).as_posix() for path in folder.rglob("*"))


# --------------------------------------------------------------------------- #
# The writer itself
# --------------------------------------------------------------------------- #
def test_make_parents_makes_the_folders_and_writes(tmp_path: Path) -> None:
    target = tmp_path / "a" / "b" / "out.hwpx"
    write_bytes_atomically(target, b"data", make_parents=True)
    assert target.read_bytes() == b"data"
    assert _tree(tmp_path) == ["a", "a/b", "a/b/out.hwpx"]


def test_a_failed_write_takes_back_the_folders_it_made_and_its_temporary_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def denied(_source: object, _target: object) -> None:
        raise PermissionError(13, "denied")

    monkeypatch.setattr(save_pipeline.os, "replace", denied)
    with pytest.raises(PermissionError):
        write_bytes_atomically(tmp_path / "a" / "b" / "out.hwpx", b"data", make_parents=True)
    assert _tree(tmp_path) == []


def test_without_make_parents_a_missing_folder_is_still_an_error(tmp_path: Path) -> None:
    with pytest.raises(OSError):
        write_bytes_atomically(tmp_path / "missing" / "out.hwpx", b"data")
    assert _tree(tmp_path) == []


def test_the_package_save_writes_through_the_one_writer(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    target = tmp_path / "out.hwpx"
    target.write_bytes(b"before")
    calls: list[str] = []
    real = save_pipeline.write_bytes_atomically

    def spy(path, data, **kwargs):
        calls.append(os.fspath(path))
        return real(path, data, **kwargs)

    monkeypatch.setattr(save_pipeline, "write_bytes_atomically", spy)
    HwpxPackage.open(_base()).save(target)
    assert calls == [str(target)]
    assert target.read_bytes()[:2] == b"PK"


def test_a_package_save_that_cannot_publish_leaves_the_target_and_no_temporary_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    target = tmp_path / "out.hwpx"
    target.write_bytes(b"before")

    def denied(_source: object, _target: object) -> None:
        raise PermissionError(13, "denied")

    monkeypatch.setattr(save_pipeline.os, "replace", denied)
    with pytest.raises(PermissionError):
        HwpxPackage.open(_base()).save(target)
    assert target.read_bytes() == b"before"
    assert _tree(tmp_path) == ["out.hwpx"]


# --------------------------------------------------------------------------- #
# hwpx-repair: a refused or failed repair makes no folder (it used to make the output's folder first)
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("repair", [repair_repack, repair_from_recovered], ids=["repack", "recover"])
def test_a_repair_of_an_input_that_does_not_repair_makes_no_folder(repair, tmp_path: Path) -> None:
    bad = tmp_path / "bad.hwpx"
    bad.write_bytes(b"not a zip at all")
    with pytest.raises(Exception):
        repair(bad, tmp_path / "new" / "sub" / "out.hwpx")
    assert _tree(tmp_path) == ["bad.hwpx"]


def test_a_repair_that_fails_its_checks_makes_no_folder(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    source = tmp_path / "in.hwpx"
    source.write_bytes(_base())
    monkeypatch.setattr(repair_module, "_validation_error_summary", lambda _data: "- refused for the test")
    with pytest.raises(ValueError, match="failed validation"):
        repair_repack(source, tmp_path / "new" / "out.hwpx")
    assert _tree(tmp_path) == ["in.hwpx"]


def test_the_command_line_repair_refused_leaves_no_folder(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    bad = tmp_path / "bad.hwpx"
    bad.write_bytes(b"not a zip at all")
    assert repair_module.main([str(bad), str(tmp_path / "new" / "sub" / "out.hwpx")]) != 0
    assert _tree(tmp_path) == ["bad.hwpx"]


def test_a_repair_into_a_new_folder_still_makes_it(tmp_path: Path) -> None:
    source = tmp_path / "in.hwpx"
    source.write_bytes(_base())
    result = repair_repack(source, tmp_path / "new" / "sub" / "out.hwpx")
    assert result.output_path.read_bytes()[:2] == b"PK"
    assert _tree(tmp_path) == ["in.hwpx", "new", "new/sub", "new/sub/out.hwpx"]


# --------------------------------------------------------------------------- #
# hwpx-pack: built and checked in memory, then published; a failed pack leaves nothing
# --------------------------------------------------------------------------- #
def test_a_pack_that_fails_its_checks_leaves_no_file_and_no_folder(tmp_path: Path) -> None:
    source = tmp_path / "in.hwpx"
    source.write_bytes(_base())
    folder = tmp_path / "unpacked"
    unpack_hwpx(source, folder)
    (folder / "Contents" / "section0.xml").write_bytes(b"<broken")
    with pytest.raises(ValueError):
        pack_hwpx(folder, tmp_path / "new" / "out.hwpx")
    assert not (tmp_path / "new").exists()
    assert not [p for p in tmp_path.rglob("*.tmp")]


def test_a_pack_twice_into_the_same_place_does_not_take_its_own_output_in(tmp_path: Path) -> None:
    source = tmp_path / "in.hwpx"
    source.write_bytes(_base())
    folder = tmp_path / "unpacked"
    unpack_hwpx(source, folder)
    out = tmp_path / "out" / "packed.hwpx"
    first = pack_hwpx(folder, out)
    second = pack_hwpx(folder, out, overwrite=True)
    assert first.entries == second.entries
    assert "packed.hwpx" not in " ".join(second.entries)


# --------------------------------------------------------------------------- #
# toc fidelity: the temporary copy made to render bytes is removed
# --------------------------------------------------------------------------- #
def test_the_temporary_copy_made_to_render_bytes_is_removed() -> None:
    from hwpx.tools.toc_fidelity import _resolve_toc_rendered_pdf

    seen: list[tuple[str, bool]] = []

    class Oracle:
        def available(self) -> bool:
            return True

        def render_pdf(self, path: str) -> str:
            seen.append((path, Path(path).read_bytes()[:2] == b"PK"))
            return "rendered.pdf"

    assert _resolve_toc_rendered_pdf(_base(), Oracle(), None) == "rendered.pdf"
    [(path, was_there)] = seen
    assert was_there
    assert not Path(path).exists()
