# SPDX-License-Identifier: Apache-2.0
"""A change that is refused leaves the document as it was before the call (#926).

Every way content comes into a document from another one -- a whole document merged in, a paragraph,
a range or an object copied or moved over -- runs under one checkpoint (``hwpx._checkpoint``). The
class test refuses each of them at points spread over everything the call does (a refusal injected at
the k-th function call inside ``hwpx``) and compares the documents' bytes with the bytes before."""

from __future__ import annotations

import ast
import inspect
import io
import sys
import zipfile
from pathlib import Path
from typing import Any, Callable

import pytest

from hwpx import HwpxDocument
from hwpx.errors import HwpxValueError
from hwpx.tools.document_merge import append_document, insert_document

FIXTURES = Path(__file__).parent / "fixtures" / "hancom_saved"
PICTURE = FIXTURES / "pages_empty_paragraph_picture_down_1600.hwpx"
MEMOS = FIXTURES / "hancom2024_memo_fields.hwpx"
SRC = Path(__file__).resolve().parents[1] / "src" / "hwpx"


class Injected(BaseException):
    """The refusal the test puts in (not an ``Exception``: no fallback of the code under test takes it)."""


def _parts(data: bytes) -> dict[str, bytes]:
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        return {name: archive.read(name) for name in archive.namelist()}


_RESUMABLE = inspect.CO_GENERATOR | inspect.CO_COROUTINE | inspect.CO_ASYNC_GENERATOR


def _counting(stop_at: int | None) -> tuple[Callable[..., Any], list[int]]:
    """A trace function counting calls into hwpx (the checkpoint's own left out); at *stop_at* it raises."""

    seen = [0]
    checkpoint = (str(SRC / "_checkpoint.py"), str(SRC / "_write_guard.py"))  # the guard's own calls too
    root = str(SRC)

    def trace(frame: Any, event: str, arg: Any) -> None:
        if event != "call":
            return None
        filename = frame.f_code.co_filename
        if not filename.startswith(root) or filename in checkpoint:
            return None
        if frame.f_code.co_flags & _RESUMABLE:  # a generator's step: what it raises may not come out
            return None
        seen[0] += 1
        if stop_at is not None and seen[0] == stop_at:
            raise Injected(f"refused at call {stop_at}: {frame.f_code.co_name}")
        return None

    return trace, seen


def _run(action: Callable[[], Any], stop_at: int | None) -> int:
    trace, seen = _counting(stop_at)
    sys.settrace(trace)
    try:
        action()
    finally:
        sys.settrace(None)
    return seen[0]


def _docs() -> dict[str, HwpxDocument]:
    target = HwpxDocument.new()
    target.add_paragraph("keep my edits")
    target.add_paragraph("and this one")
    return {
        "target": target,
        "picture": HwpxDocument.open(PICTURE),
        "memos": HwpxDocument.open(MEMOS),
    }


def _picture_paragraph(doc: HwpxDocument) -> Any:
    return next(paragraph for paragraph in doc.paragraphs if paragraph.pictures)


# Each entry: (the call, the documents it may change).
ENTRY_POINTS: dict[str, tuple[Callable[[dict[str, HwpxDocument]], Any], tuple[str, ...]]] = {
    "append_document": (lambda d: append_document(d["target"], d["picture"]), ("target",)),
    "append_document memos": (lambda d: append_document(d["target"], d["memos"]), ("target",)),
    "insert_document": (lambda d: insert_document(d["target"], d["picture"], after_paragraph_index=0), ("target",)),
    "paragraph.copy_to": (
        lambda d: _picture_paragraph(d["picture"]).copy_to(d["target"].paragraphs[1]),
        ("target",),
    ),
    "paragraph.copy_range": (
        lambda d: d["memos"].paragraphs[1].copy_range(0, 3, to=d["target"].paragraphs[1], offset=0),
        ("target",),
    ),
    "paragraph.move_range": (
        lambda d: d["memos"].paragraphs[1].move_range(0, 3, to=d["target"].paragraphs[1], offset=0),
        ("target", "memos"),
    ),
    "picture.copy_to": (
        lambda d: _picture_paragraph(d["picture"]).pictures[0].copy_to(d["target"].paragraphs[1]),
        ("target",),
    ),
    "picture.move_to": (
        lambda d: _picture_paragraph(d["picture"]).pictures[0].move_to(d["target"].paragraphs[1]),
        ("target", "picture"),
    ),
}


@pytest.mark.parametrize("name", list(ENTRY_POINTS))
def test_a_refusal_at_any_step_leaves_the_documents_as_they_were(name: str) -> None:
    action, changed = ENTRY_POINTS[name]
    action(_docs())  # warm what the module-level caches keep, so every run below makes the same calls
    docs = _docs()
    total = _run(lambda: action(docs), None)  # the call goes through when nothing refuses it
    assert total > 10, f"{name} made only {total} calls"
    for doc in changed:
        assert _parts(docs[doc].to_bytes()) != _parts(_docs()[doc].to_bytes()), f"{name} changed nothing in {doc}"

    stops = sorted({1, 2, 3, *(total * step // 24 for step in range(1, 24)), total - 1})
    for stop in stops:
        docs = _docs()
        before = {doc: _parts(docs[doc].to_bytes()) for doc in changed}
        with pytest.raises(Injected):
            _run(lambda: action(docs), stop)
        for doc in changed:
            assert _parts(docs[doc].to_bytes()) == before[doc], f"{name} refused at call {stop}/{total} changed {doc}"


def test_a_merge_refused_for_a_missing_fill_image_leaves_the_target() -> None:
    source = HwpxDocument.new()
    name, data = next((n, v) for n, v in _parts(PICTURE.read_bytes()).items() if n.startswith("BinData/"))
    image_id = source.media.add_image(data, Path(name).suffix.lstrip("."))
    source.add_table(1, 1).set_cell_fill_image(0, 0, image_id)
    image = next(n for n in source.parts.headers[0].element.iter() if n.get("binaryItemIDRef"))
    image.set("binaryItemIDRef", "missingImage")
    target = HwpxDocument.new()
    target.add_paragraph("keep my edits")
    before = _parts(target.to_bytes())
    with pytest.raises(HwpxValueError, match="missingImage"):
        append_document(target, source)
    assert _parts(target.to_bytes()) == before


def test_a_package_snapshot_puts_back_trees_changed_in_place() -> None:
    doc = HwpxDocument.new()
    package = doc.package
    manifest = package.manifest_tree()
    opf = "{http://www.idpf.org/2007/opf/}"
    items = manifest.find(f"{opf}manifest")
    count, major = len(items), package._version.get("major")

    state = package._snapshot_state()
    items.append(items.makeelement(f"{opf}item", {"id": "x", "href": "Contents/x.xml", "media-type": "application/xml"}))
    items[0].set("href", "moved.xml")
    package._version.set("major", "99")
    package._restore_state(state)

    assert len(package.manifest_tree().find(f"{opf}manifest")) == count
    assert package.manifest_tree().find(f"{opf}manifest")[0].get("href") != "moved.xml"
    assert package._version.get("major") == major
    assert not package._version.dirty


def test_elements_held_before_a_refusal_are_the_documents_afterwards() -> None:
    append_document(_docs()["target"], _docs()["picture"])
    counted = _docs()
    stop = _run(lambda: append_document(counted["target"], counted["picture"]), None) // 2
    docs = _docs()
    header = docs["target"].parts.headers[0].element
    held = list(header.iter())
    with pytest.raises(Injected):
        _run(lambda: append_document(docs["target"], docs["picture"]), stop)
    assert list(docs["target"].parts.headers[0].element.iter()) == held


CARRIERS = {"_merge_paragraphs", "carry_object_parts"}
# Every function that brings another document's content in, and the checkpointed entry it runs under.
GUARDED_CALLERS = {
    ("tools/document_merge.py", "append_document"),
    ("tools/document_merge.py", "insert_document"),
    ("tools/document_merge.py", "_copy_paragraph"),  # under copy_paragraph
    ("oxml/text_ranges.py", "_copy_into_other_document"),  # under copy_range / move_range
    ("oxml/shape_position.py", "_place_in_other_document_steps"),  # under _place_in_other_document
}


def test_every_caller_that_brings_content_in_is_checkpointed() -> None:
    found: set[tuple[str, str]] = set()
    for path in SRC.rglob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for function in ast.walk(tree):
            if not isinstance(function, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            for node in ast.walk(function):
                if isinstance(node, ast.Call):
                    callee = node.func
                    called = callee.attr if isinstance(callee, ast.Attribute) else getattr(callee, "id", None)
                    if called in CARRIERS:
                        found.add((path.relative_to(SRC).as_posix(), function.name))
    assert found == GUARDED_CALLERS, (
        "a new place brings another document's content in: run it under hwpx._checkpoint.all_or_nothing "
        "and add it, with its entry point, to ENTRY_POINTS and GUARDED_CALLERS"
    )
