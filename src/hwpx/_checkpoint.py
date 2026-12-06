# SPDX-License-Identifier: Apache-2.0
"""One rule for a change that is refused: the document is left as it was before the call.

A merge or a copy from another document changes the target in many steps -- definitions added to its
header, images added to its package, items added to its manifest, paragraphs put in its section -- and
a refusal can come at any of them. A step that undoes its own work leaves the work of the steps before
it, so no step undoes anything here: the entry point takes a :class:`Checkpoint` of the target first
and puts it back when anything is raised (:func:`all_or_nothing`).

A checkpoint keeps the objects a caller may hold. An XML tree is put back on its own elements
(:class:`TreeMark`): each gets back its tag, attributes, text, tail and children, so an element taken
from the document before the call is still the document's afterwards, and an element made during the
call is in no tree. An object's attributes are put back the same way (:class:`StateMark`): a list,
dict or set it held is the one it holds afterwards, with the items it had.
"""

from __future__ import annotations

import weakref
from contextlib import contextmanager
from random import Random
from typing import Any, Iterator

__all__ = ["Checkpoint", "StateMark", "TreeMark", "all_or_nothing"]

_MAPPINGS = (dict, weakref.WeakKeyDictionary, weakref.WeakValueDictionary)


class TreeMark:
    """Every element of a tree as it is now: :meth:`restore` puts each back on the same element.

    Works for ``xml.etree.ElementTree`` and ``lxml`` trees alike. An element moved during the call goes
    back under its old parent; one removed comes back; one added is left out of the tree."""

    __slots__ = ("_nodes",)

    def __init__(self, root: Any) -> None:
        self._nodes = [
            (node, node.tag, dict(node.attrib) if isinstance(node.tag, str) else None, node.text, node.tail, list(node))
            for node in root.iter()
        ]

    def restore(self) -> None:
        # Parents come before their children in document order: a child is put under its parent first,
        # then its own tail is set, since lxml carries a tail along with the element it follows.
        for node, tag, attrib, text, tail, children in self._nodes:
            if node.tag != tag:
                node.tag = tag
            if attrib is not None and dict(node.attrib) != attrib:
                node.attrib.clear()
                node.attrib.update(attrib)
            if node.text != text:
                node.text = text
            if node.tail != tail:
                node.tail = tail
            current = list(node)
            if len(current) != len(children) or any(a is not b for a, b in zip(current, children)):
                for child in current:
                    node.remove(child)
                node.extend(children)


def _contents(value: Any) -> Any:
    if isinstance(value, _MAPPINGS):
        return dict(value.items())
    if isinstance(value, (list, set)):
        return list(value)
    if isinstance(value, Random):
        return value.getstate()
    return None


def _refill(value: Any, contents: Any) -> None:
    if isinstance(value, _MAPPINGS):
        value.clear()
        value.update(contents)
    elif isinstance(value, list):
        value[:] = contents
    elif isinstance(value, set):
        value.clear()
        value.update(contents)
    elif isinstance(value, Random):
        value.setstate(contents)


def _slot_names(obj: Any) -> list[str]:
    return [
        name
        for cls in type(obj).__mro__
        for name in getattr(cls, "__slots__", ())
        if name not in ("__dict__", "__weakref__") and hasattr(obj, name)
    ]


class StateMark:
    """An object's attributes as they are now, with the items of each list, dict, set (and the state of
    each random source) it holds: :meth:`restore` puts them back, in the same containers."""

    __slots__ = ("_obj", "_attrs", "_slots", "_contents")

    def __init__(self, obj: Any) -> None:
        self._obj = obj
        self._attrs = dict(getattr(obj, "__dict__", {}))
        self._slots = {name: getattr(obj, name) for name in _slot_names(obj)}
        self._contents = [
            (value, _contents(value)) for value in (*self._attrs.values(), *self._slots.values())
        ]

    def restore(self) -> None:
        for value, contents in self._contents:
            if contents is not None:
                _refill(value, contents)
        held = getattr(self._obj, "__dict__", None)
        if held is not None:
            # straight into the instance's own attributes: a property of the same name is not called
            held.clear()
            held.update(self._attrs)
        for name, value in self._slots.items():
            setattr(self._obj, name, value)


class Checkpoint:
    """A document as it is now: its facade, its XML parts and their trees, its id source and its package.

    *doc* is an :class:`~hwpx.document.HwpxDocument`, or the ``HwpxOxmlDocument`` a paragraph's section
    belongs to. The package keeps its own record (``HwpxPackage._snapshot_state``), which a save or a
    validation already puts back the same way."""

    __slots__ = ("_marks", "_package", "_package_state", "_root")

    def __init__(self, doc: Any) -> None:
        marks: list[Any] = []
        if hasattr(doc, "_sections"):  # the XML document itself
            root, package = doc, getattr(getattr(doc, "_manifest_source", None), "__self__", None)
        else:
            marks.append(StateMark(doc))
            root, package = getattr(doc, "_root", None), getattr(doc, "_package", None)
            doc_ids = getattr(doc, "_id_source", None)
            if doc_ids is not None and doc_ids is not getattr(root, "_id_source", None):
                marks.append(StateMark(doc_ids))
        self._root = root
        if root is not None:
            marks.append(StateMark(root))
            ids = getattr(root, "_id_source", None)
            if ids is not None:
                marks.append(StateMark(ids))
            manifest = getattr(root, "_manifest_element", None)
            if manifest is not None:
                marks.append(TreeMark(manifest))
            for part in _parts(root):
                marks.append(StateMark(part))
                tracked = getattr(part, "_tracked_caches", None)
                if tracked is not None:
                    marks.append(StateMark(tracked))
                marks.append(TreeMark(part.element))
        self._marks = marks
        self._package = package
        snapshot = getattr(package, "_snapshot_state", None)
        self._package_state = None if snapshot is None else snapshot()

    def restore(self) -> None:
        for mark in self._marks:
            mark.restore()
        package = self._package
        if package is not None and self._package_state is not None:
            package._restore_state(self._package_state)
        if self._root is not None:
            # parsed character shapes check the header on every read; a cleared cache costs one read
            clear = getattr(self._root, "invalidate_char_property_cache", None)
            if clear is not None:
                clear()


def _parts(root: Any) -> list[Any]:
    parts: list[Any] = []
    for name in ("_sections", "_headers", "_master_pages", "_histories"):
        parts.extend(getattr(root, name, ()) or ())
    for name in ("_version", "_settings"):
        part = getattr(root, name, None)
        if part is not None:
            parts.append(part)
    return parts


@contextmanager
def all_or_nothing(*docs: Any) -> Iterator[None]:
    """Run the block; when it raises, each of *docs* is put back as it was before the block, and the error
    goes on. A document given twice (or as its facade and its XML document) is marked once."""

    checkpoints: list[Checkpoint] = []
    seen: set[int] = set()
    for doc in docs:
        root = doc if hasattr(doc, "_sections") else getattr(doc, "_root", doc)
        if id(root) not in seen:
            seen.add(id(root))
            checkpoints.append(Checkpoint(doc))
    try:
        yield
    except BaseException:
        for checkpoint in checkpoints:
            checkpoint.restore()
        raise
