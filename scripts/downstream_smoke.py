# SPDX-License-Identifier: Apache-2.0
"""Run the calls public downstream projects make, against the installed python-hwpx.

The release runs this on the built wheel in a clean environment before it publishes, so a
7.x release that breaks what downstream code calls stops there (reliability promise 4, #832).

Core calls (always): a table with a header row, an equation from LaTeX, a picture and a two-column
page, saved and opened again and read back, and the task examples that ship in the package. A 6.x call that 7.0 removed must fail with an error that
names the new call, not succeed silently with another meaning.

Markdown calls (when ``python-hwpx-automation`` is installed, or always with ``--require-automation``):
Markdown with a table to HWPX and back to Markdown, keeping the header, separator and body rows.

Synthetic content only. Exit status 0 when every check passed; each failure is printed.

    python scripts/downstream_smoke.py [--require-automation] [--expect-version X.Y.Z] [--work-dir DIR]
"""

from __future__ import annotations

import argparse
import struct
import subprocess
import sys
import tempfile
import traceback
import zlib
from collections.abc import Callable
from pathlib import Path
from typing import Any

#: The calls each check stands for, so a failure names what downstream code would hit.
CHECKS: list[tuple[str, Callable[[Path], None]]] = []


def check(name: str) -> Callable[[Callable[[Path], None]], Callable[[Path], None]]:
    def register(function: Callable[[Path], None]) -> Callable[[Path], None]:
        CHECKS.append((name, function))
        return function

    return register


def _png(width: int = 2, height: int = 2) -> bytes:
    """A tiny valid PNG, so the smoke needs no imaging package."""

    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)

    raw = b"".join(b"\x00" + b"\x80\x80\x80" * width for _ in range(height))
    header = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b"")


def make_table() -> Any:
    """The small synthetic table document (also timed by ``measure_first_use.py``)."""

    from hwpx import HwpxDocument

    doc = HwpxDocument.new()
    doc.add_paragraph("합성 표")
    table = doc.add_table(2, 2)
    for (row, col), text in {(0, 0): "항목", (0, 1): "값", (1, 0): "가", (1, 1): "1"}.items():
        table.cell(row, col).text = text
    return doc


def check_table(target: Path) -> None:
    """Open what ``make_table`` saved and compare the values."""

    from hwpx import HwpxDocument

    with HwpxDocument.open(target) as doc:
        tables = list(doc.tables)
        assert len(tables) == 1, f"expected 1 table, read {len(tables)}"
        texts = [[tables[0].cell(r, c).text for c in range(2)] for r in range(2)]
        assert texts == [["항목", "값"], ["가", "1"]], texts


@check("table with a header row: doc.add_table / table.cell().text, save, open, read")
def _table(work: Path) -> None:
    target = work / "table.hwpx"
    with make_table() as doc:
        doc.save(target)
    check_table(target)


@check("equation from LaTeX: hwpx.equation.latex_to_eqedit + doc.shapes.add_equation")
def _equation(work: Path) -> None:
    from hwpx import HwpxDocument
    from hwpx.equation import latex_to_eqedit

    script = latex_to_eqedit(r"\frac{a}{b} + x^{2}")
    assert script.strip(), "latex_to_eqedit returned an empty script"
    target = work / "equation.hwpx"
    with HwpxDocument.new() as doc:
        doc.add_paragraph("합성 수식")
        doc.shapes.add_equation(script)
        doc.save(target)
    with HwpxDocument.open(target) as doc:
        found = [item.script for item in doc.shapes.equations]
        assert found == [script], found


@check("picture: doc.add_picture(bytes, 'png'), save, open, doc.media.pictures")
def _picture(work: Path) -> None:
    from hwpx import HwpxDocument

    target = work / "picture.hwpx"
    with HwpxDocument.new() as doc:
        doc.add_paragraph("합성 그림")
        doc.add_picture(_png(), "png", width_mm=20, height_mm=20)
        doc.save(target)
    with HwpxDocument.open(target) as doc:
        pictures = list(doc.media.pictures)
        assert len(pictures) == 1, f"expected 1 picture, read {len(pictures)}"


@check("two columns: doc.page.set_columns(2), save, open, doc.page.columns()")
def _columns(work: Path) -> None:
    from hwpx import HwpxDocument

    target = work / "columns.hwpx"
    with HwpxDocument.new() as doc:
        doc.add_paragraph("합성 2단")
        doc.page.set_columns(2)
        doc.save(target)
    with HwpxDocument.open(target) as doc:
        counts = [column.count for column in doc.page.columns()]
        assert 2 in counts, counts


@check("bundled task examples: hwpx.capabilities.task_example, each run as written without a network")
def _task_examples(work: Path) -> None:
    from hwpx.capabilities import task_example, task_examples

    offline = "import socket\ndef _refuse(*a, **k): raise OSError('no network here')\nsocket.socket.connect = _refuse\n"
    folder = work / "examples"
    folder.mkdir()
    with make_table() as doc:
        doc.add_paragraph("{{담당자}}")
        doc.save(folder / "form.hwpx")
    (folder / "photo.png").write_bytes(_png())
    codes = {task: task_example(task)["code"] for task in task_examples()}
    assert sum(map(bool, codes.values())) >= 5, sorted(codes)
    for task, code in codes.items():
        if code:
            done = subprocess.run(
                [sys.executable, "-I", "-X", "utf8", "-c", offline + code],
                cwd=folder, capture_output=True, text=True, encoding="utf-8",
            )
            assert done.returncode == 0, f"{task}: {done.stderr[-400:]}"


@check("a 6.x save call removed in 7.0 names the 7.x call")
def _removed_call(work: Path) -> None:
    from hwpx import HwpxDocument

    with HwpxDocument.new() as doc:
        try:
            doc.save_to_path(work / "old.hwpx")  # type: ignore[attr-defined]
        except AttributeError as exc:
            assert "save(" in str(exc), str(exc)
        else:  # pragma: no cover - the failure this check exists for
            raise AssertionError("save_to_path succeeded; 7.0 removed it")


def _markdown_round_trip(work: Path) -> None:
    from hwpx_automation.markdown import from_markdown, to_markdown

    source = "# 합성 보고\n\n본문 문단.\n\n| 항목 | 값 |\n| --- | --- |\n| 가 | 1 |\n| 나 | 2 |\n"
    doc = from_markdown(source)
    target = work / "markdown.hwpx"
    doc.save(target)
    from hwpx import HwpxDocument

    with HwpxDocument.open(target) as reopened:
        text = to_markdown(reopened)
    # The default report look frames the title in a table of its own; find the data table by its header.
    lines = [line.strip() for line in text.splitlines()]
    headers = [index for index, line in enumerate(lines) if line.startswith("|") and "항목" in line and "값" in line]
    assert headers, f"the table header row is missing (a plain-text fallback is not a table):\n{text}"
    rows = lines[headers[0] : headers[0] + 4]
    assert len(rows) == 4 and all(row.startswith("|") for row in rows), rows
    assert set(rows[1].replace("|", "").replace(" ", "")) <= set("-:"), f"no separator row: {rows}"
    assert "가" in rows[2] and "1" in rows[2] and "나" in rows[3] and "2" in rows[3], rows


def run(work: Path, *, require_automation: bool) -> list[str]:
    failures: list[str] = []
    checks = list(CHECKS)
    try:
        import hwpx_automation.markdown  # noqa: F401
    except ImportError as exc:
        if require_automation:
            failures.append(f"python-hwpx-automation is required and could not be imported: {exc}")
    else:
        checks.append(("Markdown with a table to HWPX and back (python-hwpx-automation)", _markdown_round_trip))
    for name, function in checks:
        try:
            function(work)
        except Exception:  # noqa: BLE001 - every failure is reported, none stops the others
            failures.append(f"{name}\n{traceback.format_exc(limit=4)}")
        else:
            print(f"ok   {name}")
    return failures


def _installed_version() -> str:
    from importlib.metadata import PackageNotFoundError, version

    try:
        return version("python-hwpx")
    except PackageNotFoundError:
        return "?"


def version_problem(expected: str) -> str | None:
    """Why the installed core is not the one being released (installing automation may pull another)."""

    installed = _installed_version()
    wanted = expected.removeprefix("v")
    if installed != wanted:
        return f"the installed python-hwpx is {installed}, not the release {wanted}"
    return None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--require-automation", action="store_true", help="fail when python-hwpx-automation is absent")
    parser.add_argument("--expect-version", help="fail unless the installed python-hwpx is this version (the release)")
    parser.add_argument("--work-dir", type=Path, help="where to write the synthetic documents (default: a temp dir)")
    args = parser.parse_args(argv)

    print(f"python-hwpx {_installed_version()}")
    if args.expect_version:
        problem = version_problem(args.expect_version)
        if problem:
            print(f"FAIL {problem}", file=sys.stderr)
            return 1
    if args.work_dir:
        args.work_dir.mkdir(parents=True, exist_ok=True)
        failures = run(args.work_dir, require_automation=args.require_automation)
    else:
        with tempfile.TemporaryDirectory() as temp:
            failures = run(Path(temp), require_automation=args.require_automation)
    for failure in failures:
        print(f"FAIL {failure}", file=sys.stderr)
    print(f"downstream smoke: {len(failures)} failed")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
