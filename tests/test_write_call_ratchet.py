# SPDX-License-Identifier: Apache-2.0
"""Every call under ``src/hwpx`` that can write to the file system, held to a classified list (issue 828).

A document file reaches disk only through the one atomic writer
(:func:`hwpx.quality.write_bytes_atomically`). Every other write is listed below by (file, function)
with its kind:

- ``writer``: the atomic writer and the folder helpers it uses;
- ``memory``: a ZIP built in a ``BytesIO``, nothing on disk;
- ``temporary``: a copy in a temporary file or folder that the same function removes;
- ``caller-stream``: the stream a caller handed to a save, put back or cut to what was written;
- ``not-a-document``: an output that is not a document (text, JSON, a journal, an unpacked folder, an
  XML part) -- the command-line outputs and the plan journal judge their target with
  ``refuse_existing_hwp_target`` and ``names_same_file`` (``tests/test_cli_output_targets.py``,
  ``tests/test_edit_plan_journal_target.py``).

A write call in a function that is not listed fails this test, and so does a listed function that no
longer writes (the list only shrinks with the code). No document write lives outside the writer.
"""

from __future__ import annotations

import ast
from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / "src" / "hwpx"

#: Methods and functions that write, rename, remove or make something on disk.
_WRITING_ATTRIBUTES = frozenset({
    "write_bytes", "write_text", "rename", "unlink", "rmdir", "mkdir", "makedirs", "mkstemp", "mkdtemp",
    "NamedTemporaryFile", "TemporaryDirectory", "fdopen", "rmtree", "copyfile", "copytree", "touch",
    "symlink_to", "hardlink_to", "truncate",
})
#: Module functions that write only when called on that module (``os.replace``, ``shutil.copy``...).
_WRITING_MODULE_FUNCTIONS = {
    "os": {"replace", "remove", "rename", "renames", "link", "symlink", "truncate", "removedirs"},
    "shutil": {"copy", "copy2", "move"},
}

WRITER = "writer"
MEMORY = "memory"
TEMPORARY = "temporary"
CALLER_STREAM = "caller-stream"
NOT_A_DOCUMENT = "not-a-document"

#: (file under src/hwpx, function) -> kind. Shrinks only: a new writer of a document goes through
#: write_bytes_atomically instead of joining this list.
ALLOWED: dict[tuple[str, str], str] = {
    ("quality/save_pipeline.py", "write_bytes_atomically"): WRITER,
    ("quality/save_pipeline.py", "_make_missing_folders"): WRITER,
    ("quality/save_pipeline.py", "_remove_made_folders"): WRITER,
    ("hwp5/package.py", "to_hwpx_bytes"): MEMORY,
    ("opc/package.py", "HwpxPackage._assemble_archive"): MEMORY,
    ("patch.py", "_rewrite_zip_entries"): MEMORY,
    ("templates.py", "new_document_bytes"): MEMORY,
    ("tools/archive_cli.py", "pack_hwpx"): MEMORY,
    ("tools/repair.py", "repair_repack"): MEMORY,
    ("tools/repair.py", "repair_from_recovered"): MEMORY,
    ("tools/repair.py", "normalize_package_namespaces"): MEMORY,
    ("quality/save_pipeline.py", "SavePipeline._check_visual"): TEMPORARY,
    ("table_patch.py", "verify_fill"): TEMPORARY,
    ("tools/toc_fidelity.py", "_resolve_toc_rendered_pdf"): TEMPORARY,
    ("quality/save_pipeline.py", "_rollback_stream"): CALLER_STREAM,
    ("quality/save_pipeline.py", "settle_written_stream"): CALLER_STREAM,
    ("_update_check.py", "_write_entry"): NOT_A_DOCUMENT,
    ("plan/_execute.py", "_Journal.append"): NOT_A_DOCUMENT,
    ("tools/archive_cli.py", "_move_into_place"): NOT_A_DOCUMENT,
    ("tools/archive_cli.py", "_write_pack_metadata"): NOT_A_DOCUMENT,
    ("tools/archive_cli.py", "unpack_hwpx"): NOT_A_DOCUMENT,
    ("tools/generic_inventory.py", "write_inventory"): NOT_A_DOCUMENT,
    ("tools/template_analyzer.py", "_write_part"): NOT_A_DOCUMENT,
    ("tools/template_analyzer.py", "extract_template_parts"): NOT_A_DOCUMENT,
    ("tools/template_analyzer.py", "main"): NOT_A_DOCUMENT,
    ("tools/text_extract_cli.py", "main"): NOT_A_DOCUMENT,
}


def _constant_mode(call: ast.Call) -> str | None:
    if len(call.args) >= 2 and isinstance(call.args[1], ast.Constant) and isinstance(call.args[1].value, str):
        return call.args[1].value
    for keyword in call.keywords:
        if keyword.arg == "mode":
            return keyword.value.value if isinstance(keyword.value, ast.Constant) else "?"
    return None


def _writes(call: ast.Call) -> str | None:
    func = call.func
    if isinstance(func, ast.Attribute):
        if func.attr in _WRITING_ATTRIBUTES:
            return func.attr
        owner = func.value.id if isinstance(func.value, ast.Name) else None
        if owner in _WRITING_MODULE_FUNCTIONS and func.attr in _WRITING_MODULE_FUNCTIONS[owner]:
            return f"{owner}.{func.attr}"
    name = func.attr if isinstance(func, ast.Attribute) else func.id if isinstance(func, ast.Name) else None
    if name == "open":
        # builtin open(path, mode) and Path.open(mode): a mode that writes, or one that is not a constant
        mode = _constant_mode(call) if isinstance(func, ast.Name) else (
            call.args[0].value if call.args and isinstance(call.args[0], ast.Constant) else _constant_mode(call)
        )
        if mode is not None and (not isinstance(mode, str) or set(mode) & set("wax+?")):
            return f"open({mode})"
    if name == "ZipFile":
        mode = _constant_mode(call)
        if mode is not None and mode != "r":
            return f"ZipFile({mode})"
    return None


def _write_calls() -> dict[tuple[str, str], list[str]]:
    found: dict[tuple[str, str], list[str]] = {}
    for path in sorted(SRC.rglob("*.py")):
        relative = path.relative_to(SRC).as_posix()
        tree = ast.parse(path.read_text(encoding="utf-8"))
        scope: list[str] = []

        class Visitor(ast.NodeVisitor):
            def visit_ClassDef(self, node: ast.ClassDef) -> None:
                scope.append(node.name)
                self.generic_visit(node)
                scope.pop()

            def visit_FunctionDef(self, node: ast.FunctionDef | ast.AsyncFunctionDef) -> None:
                scope.append(node.name)
                self.generic_visit(node)
                scope.pop()

            visit_AsyncFunctionDef = visit_FunctionDef  # type: ignore[assignment]

            def visit_Call(self, node: ast.Call) -> None:
                what = _writes(node)
                if what is not None:
                    found.setdefault((relative, ".".join(scope) or "<module>"), []).append(f"{what}@{node.lineno}")
                self.generic_visit(node)

        Visitor().visit(tree)
    return found


def test_every_write_call_is_in_a_listed_function() -> None:
    found = _write_calls()
    unlisted = {key: calls for key, calls in found.items() if key not in ALLOWED}
    assert not unlisted, (
        "a new write to the file system; publish a document through hwpx.quality.write_bytes_atomically, "
        f"or list a write that is not a document here with its kind: {unlisted}"
    )


def test_the_list_holds_no_function_that_no_longer_writes() -> None:
    stale = sorted(set(ALLOWED) - set(_write_calls()))
    assert not stale, f"these no longer write; take them off the list: {stale}"


def test_a_document_reaches_disk_only_through_the_one_atomic_writer() -> None:
    writers = sorted(key for key, kind in ALLOWED.items() if kind == WRITER)
    assert writers == [
        ("quality/save_pipeline.py", "_make_missing_folders"),
        ("quality/save_pipeline.py", "_remove_made_folders"),
        ("quality/save_pipeline.py", "write_bytes_atomically"),
    ]
    assert set(ALLOWED.values()) == {WRITER, MEMORY, TEMPORARY, CALLER_STREAM, NOT_A_DOCUMENT}
    # the counts the issue's end condition asks for, said by the test rather than by hand
    counts = {kind: sum(1 for value in ALLOWED.values() if value == kind) for kind in set(ALLOWED.values())}
    assert counts == {WRITER: 3, MEMORY: 8, TEMPORARY: 3, CALLER_STREAM: 2, NOT_A_DOCUMENT: 10}


def test_memory_writes_write_to_a_buffer() -> None:
    # A ZIP written by a function listed as "memory" names a BytesIO it made, never a path.
    for path in sorted(SRC.rglob("*.py")):
        relative = path.relative_to(SRC).as_posix()
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for function in ast.walk(tree):
            if not isinstance(function, ast.FunctionDef) or not any(
                kind == MEMORY and file == relative and name.split(".")[-1] == function.name
                for (file, name), kind in ALLOWED.items()
            ):
                continue
            buffers = {
                target.id
                for node in ast.walk(function)
                if isinstance(node, ast.Assign)
                and isinstance(node.value, ast.Call)
                and getattr(node.value.func, "attr", getattr(node.value.func, "id", None)) == "BytesIO"
                for target in node.targets
                if isinstance(target, ast.Name)
            }
            for node in ast.walk(function):
                if isinstance(node, ast.Call) and _writes(node) and _writes(node).startswith("ZipFile"):
                    first = node.args[0]
                    assert isinstance(first, ast.Name) and first.id in buffers, (relative, function.name)


def test_the_save_pipeline_docstring_says_what_this_test_holds() -> None:
    from hwpx.quality import save_pipeline

    text = save_pipeline.__doc__ or ""
    assert "tests/test_write_call_ratchet.py" in text
    assert "No test asserts" not in text
