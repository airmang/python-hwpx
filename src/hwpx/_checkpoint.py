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

import threading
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

    __slots__ = ("_obj", "_cls", "_attrs", "_slots", "_contents")

    def __init__(self, obj: Any) -> None:
        self._obj = obj
        self._cls = type(obj)  # a memo folded into its field becomes a field memo
        self._attrs = dict(getattr(obj, "__dict__", {}))
        self._slots = {name: getattr(obj, name) for name in _slot_names(obj)}
        self._contents = [
            (value, _contents(value)) for value in (*self._attrs.values(), *self._slots.values())
        ]

    def restore(self) -> None:
        if type(self._obj) is not self._cls:
            self._obj.__class__ = self._cls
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


# -- a public call that writes: the same rule, at the cost of what the call can reach -----------------
#
# A Checkpoint marks every element of the document, which is what a merge needs and far more than a
# call on one paragraph or one cell does: marking a document of 60,000 elements costs about a fifth of
# a second, and setting a run's text twenty microseconds. A guarded public call (:func:`guarded_call`)
# marks what it can reach instead: the document's own state and package as a Checkpoint does, the
# root of every part with the lists the header keeps its definitions in (one level each), each object
# it was handed down to its last element (:class:`SubtreeMark`), and the elements above each of those
# (one level each). What a call reaches beyond that is named for it where it is guarded
# (:mod:`hwpx._write_guard`), and ``tests/test_refusal_rolls_back.py`` refuses every guarded call
# after its last step to find what is not.


class ShallowMark:
    """One element as it is now -- tag, attributes, text, tail and which children it holds, in order --
    but not what is inside those children."""

    __slots__ = ("_node", "_tag", "_attrib", "_text", "_tail", "_children")

    def __init__(self, node: Any) -> None:
        self._node = node
        self._tag = node.tag
        self._attrib = dict(node.attrib) if isinstance(node.tag, str) else None
        self._text = node.text
        self._tail = node.tail
        self._children = list(node)

    def restore(self) -> None:
        node = self._node
        if node.tag != self._tag:
            node.tag = self._tag
        if self._attrib is not None and dict(node.attrib) != self._attrib:
            node.attrib.clear()
            node.attrib.update(self._attrib)
        if node.text != self._text:
            node.text = self._text
        if node.tail != self._tail:
            node.tail = self._tail
        _put_children(node, self._children)


class TailMark:
    """An element's last child now: put back by taking off what was added after it. Only for a call that
    adds at the end and changes no child it finds, on an element that holds children; one that does more
    is marked with a :class:`ShallowMark` (``tests/test_refusal_rolls_back.py`` holds each to it). It
    neither counts nor lists the children (lxml counts by walking them all)."""

    __slots__ = ("_node", "_last")

    def __init__(self, node: Any) -> None:
        self._node = node
        self._last = node[-1]

    def restore(self) -> None:
        last = self._last
        if last.getparent() is not self._node:  # a mark taken earlier put the children back already
            return
        for child in list(last.itersiblings()):
            self._node.remove(child)


def _put_children(node: Any, children: list[Any]) -> None:
    current = list(node)
    if len(current) != len(children) or any(a is not b for a, b in zip(current, children)):
        for child in current:
            node.remove(child)
        node.extend(children)


_SUBTREE_PARSER: Any = None


def _subtree_parser() -> Any:
    global _SUBTREE_PARSER
    if _SUBTREE_PARSER is None:
        from lxml import etree

        # what the marked bytes were written from: a tree, parsed already -- nothing to fetch or expand
        _SUBTREE_PARSER = etree.XMLParser(
            resolve_entities=False, no_network=True, huge_tree=True, remove_blank_text=False,
            strip_cdata=False, remove_comments=False, remove_pis=False,
        )
    return _SUBTREE_PARSER


class SubtreeMark:
    """Every element under *root* (itself included) as it is now, like :class:`TreeMark`, kept as the
    list of the elements and the bytes the subtree serialises to: both are made in C, at about a fifth of
    the cost of :class:`TreeMark`. :meth:`restore` reads the bytes back and puts each element back as the
    element at its place in them says. An lxml tree only; one holding an entity reference is marked
    with a :class:`TreeMark`."""

    __slots__ = ("_nodes", "_data", "_tail", "_fallback")

    def __init__(self, root: Any) -> None:
        from lxml import etree

        self._fallback: TreeMark | None = None
        self._nodes: list[Any] = []
        self._data = b""
        self._tail = root.tail
        if next(root.iter(etree.Entity), None) is not None:
            self._fallback = TreeMark(root)
            return
        self._nodes = list(root.iter())
        self._data = etree.tostring(root, with_tail=False, encoding="UTF-8")  # a comment or a name keeps its letters

    def restore(self) -> None:
        if self._fallback is not None:
            self._fallback.restore()
            return
        from lxml import etree

        old_root = etree.fromstring(self._data, _subtree_parser())
        olds = list(old_root.iter())
        nodes = self._nodes
        assert len(olds) == len(nodes), "a serialised subtree reads back to the same nodes"
        place = {id(old): index for index, old in enumerate(olds)}
        for index, (node, old) in enumerate(zip(nodes, olds)):
            if isinstance(old.tag, str):
                if node.tag != old.tag:
                    node.tag = old.tag
                attrib = dict(old.attrib)
                if dict(node.attrib) != attrib:
                    node.attrib.clear()
                    node.attrib.update(attrib)
            if node.text != old.text:
                node.text = old.text
            tail = self._tail if index == 0 else old.tail
            if node.tail != tail:
                node.tail = tail
            _put_children(node, [nodes[place[id(child)]] for child in old])


def _is_lxml(node: Any) -> bool:
    return hasattr(node, "getparent")


#: Every XML document made in this process and still alive (:func:`remember_document`), so that the
#: document an element is in can be found from the element (:func:`_owner_document`).
_LIVE_DOCUMENTS: "weakref.WeakSet[Any]" = weakref.WeakSet()
#: Held to add to that set and to list it: a document made in another thread while it is listed
#: raised ``RuntimeError: Set changed size during iteration`` out of an edit of an unrelated document (#1061).
_LIVE_DOCUMENTS_LOCK = threading.RLock()
_DOCUMENT_OF_ROOT: dict[int, Any] = {}


def remember_document(document: Any) -> None:
    """Note an XML document of a :class:`~hwpx.document.HwpxDocument` (it does so when it is made)."""

    with _LIVE_DOCUMENTS_LOCK:
        _LIVE_DOCUMENTS.add(document)


def _part_roots(document: Any) -> list[Any]:
    # ``_element`` and not the ``element`` property: this runs for every guarded call, over every live
    # document, so it calls nothing of the parts.
    return [getattr(part, "_element", None) for part in _parts(document)]


def _owner_document(element: Any) -> Any:
    """The XML document (``HwpxOxmlDocument``) whose part *element* is in, or ``None``."""

    root = element.getroottree().getroot()
    held = _DOCUMENT_OF_ROOT.get(id(root))
    document = held() if held is not None else None
    if document is not None and any(part is root for part in _part_roots(document)):
        return document
    with _LIVE_DOCUMENTS_LOCK:
        live = list(_LIVE_DOCUMENTS)
    for document in live:
        if any(part is root for part in _part_roots(document)):
            _DOCUMENT_OF_ROOT[id(root)] = weakref.ref(document)
            return document
    _DOCUMENT_OF_ROOT.pop(id(root), None)
    return None


class CallMark:
    """What one guarded call can reach, as it is when the call starts. Marks are kept in the order they
    are taken and put back last first, so an element marked twice ends as it was the first time.

    *within*: the call changes no tree outside the objects it is handed and the elements above them, so
    the roots of the parts and the lists of the header are not marked (:data:`hwpx._write_guard.WITHIN`).
    Listing them costs a call on one cell more the more paragraphs and definitions the document has."""

    __slots__ = ("_marks", "_deep", "_shallow", "_documents", "_packages", "_objects", "_kept", "_within")

    def __init__(self, *, within: bool = False) -> None:
        self._within = within
        self._kept: list[tuple[Any, dict[str, Any]]] = []
        self._objects: set[int] = set()
        self._marks: list[Any] = []
        self._deep: set[int] = set()
        self._shallow: set[int] = set()
        self._documents: list[Any] = []
        self._packages: list[Any] = []

    @property
    def documents(self) -> tuple[Any, ...]:
        """The XML documents marked so far."""

        return tuple(self._documents)

    # what is marked ------------------------------------------------------------------------------
    def document(self, root: Any, facade: Any = None, *, state: bool = True) -> None:
        """The XML document *root* (and its facade): with *state*, its own state, its parts' state, its id
        source and its package; always the root of each part, one level down, and the lists of the
        header."""

        if root is None or any(known is root for known in self._documents):
            return
        self._documents.append(root)
        marks = self._marks
        if state:
            if facade is None:
                held = getattr(root, "_facade", None)
                facade = held() if held is not None else None
            if facade is not None:
                marks.append(StateMark(facade))
                doc_ids = getattr(facade, "_id_source", None)
                if doc_ids is not None and doc_ids is not getattr(root, "_id_source", None):
                    marks.append(StateMark(doc_ids))
            marks.append(StateMark(root))
            ids = getattr(root, "_id_source", None)
            if ids is not None:
                marks.append(StateMark(ids))
            package = getattr(getattr(root, "_manifest_source", None), "__self__", None)
            if package is None and facade is not None:
                package = getattr(facade, "_package", None)
            snapshot = getattr(package, "_snapshot_state", None)
            if snapshot is not None and all(known is not package for known in self._packages):
                self._packages.append(package)
                marks.append(_PackageMark(package, snapshot()))
        for part in _parts(root):
            if state:
                marks.append(StateMark(part))
                tracked = getattr(part, "_tracked_caches", None)
                if tracked is not None:
                    marks.append(StateMark(tracked))
            element = getattr(part, "element", None)
            if element is None:
                continue
            if self._within and getattr(part, "_unattached_properties", None) is None:
                self._shallow.add(id(element))  # left out here and when what is above an object is marked
                continue
            self.shallow(element)  # a section whose settings are not in it yet takes them on any write
        if self._within:
            return
        for header in getattr(root, "_headers", ()) or ():
            for child in header.element:
                self.shallow(child)
                for grandchild in child:  # hh:refList's lists (fontfaces, charProperties ...)
                    self.shallow(grandchild)
                    if isinstance(grandchild.tag, str) and grandchild.tag.endswith("}fontfaces"):
                        for fontface in grandchild:
                            self.shallow(fontface)

    def state(self, obj: Any) -> None:
        """The attributes of an object the call is made on or handed (a memo that a call folds into its
        field holds the field's element afterwards)."""

        key = id(obj)
        if key in self._objects:
            return
        self._objects.add(key)
        self._marks.append(StateMark(obj))

    def tail(self, element: Any) -> None:
        """*element*'s children as far as the call only adds after them (:class:`TailMark`); it is not
        marked :meth:`shallow` afterwards. For a call that appends to a long list (a section's
        paragraphs): it costs nothing for the length of the list."""

        key = id(element)
        if key in self._shallow:
            return
        self._shallow.add(key)
        self._marks.append(TailMark(element))

    def shallow(self, element: Any) -> None:
        key = id(element)
        if key in self._shallow:
            return
        self._shallow.add(key)
        self._marks.append(ShallowMark(element))

    def deep(self, element: Any) -> None:
        """*element* and everything in it, and each element above it one level."""

        key = id(element)
        if key in self._deep:
            return
        lxml = _is_lxml(element)
        if lxml:
            for above in element.iterancestors():
                if id(above) in self._deep:
                    break
            else:
                above = None
            if above is None:
                self._marks.append(SubtreeMark(element))
            for parent in element.iterancestors():
                self.shallow(parent)
        else:
            self._marks.append(TreeMark(element))
        self._deep.add(key)

    def adopt(self, inner: "CallMark") -> None:
        """Take on the marks of a call made inside this one, which ran without error: when this call is
        refused, what that call changed is put back too (to how it was when that call started)."""

        self._marks.extend(inner._marks)
        for root in inner._documents:
            if all(known is not root for known in self._documents):
                self._documents.append(root)

    def rebase(self, inner: "CallMark") -> None:
        """Take what a call made inside this one by the caller's own code reached (an argument that edits
        the document while it is read, a warning hook) as it is now that the call ran, ahead of every
        other mark: when this call is refused, that edit stays, since it is not this call's to undo."""

        fresh = [_mark_again(mark) for mark in inner._marks]
        self._marks[:0] = [mark for mark in fresh if mark is not None]
        for root in inner._documents:
            if all(known is not root for known in self._documents):
                self._documents.append(root)

    def nodes(self) -> list[Any]:
        """Every element a mark of this call holds (the elements of a marked subtree as they were)."""

        found: list[Any] = []
        for mark in self._marks:
            if isinstance(mark, (ShallowMark, TailMark)):
                found.append(mark._node)
            elif isinstance(mark, SubtreeMark):
                found.extend(mark._nodes if mark._fallback is None else (node for node, *_ in mark._fallback._nodes))
            elif isinstance(mark, TreeMark):
                found.extend(node for node, *_ in mark._nodes)
        return found

    def keep(self, changes: list[tuple[Any, dict[str, Any]]]) -> None:
        """What the caller's own code changed while the call ran (an argument read, a hook): each element
        with the parts of it that changed, as they became. A refusal puts the rest back and then these:
        the caller's edit is not the call's to undo."""

        self._kept.extend(changes)

    def restore(self) -> None:
        for mark in reversed(self._marks):
            mark.restore()
        for node, changed in self._kept:
            _put_back(node, changed)
        for root in self._documents:
            clear = getattr(root, "invalidate_char_property_cache", None)
            if clear is not None:
                clear()


def node_state(node: Any) -> tuple[Any, ...]:
    """An element's tag, attributes, text, tail and children, to tell what changed in it."""

    return node.tag, (dict(node.attrib) if isinstance(node.tag, str) else None), node.text, node.tail, list(node)


_FIELDS = ("tag", "attrib", "text", "tail", "children")


def changes_between(before: dict[int, tuple[Any, tuple[Any, ...]]]) -> list[tuple[Any, dict[str, Any]]]:
    """Each element of *before* (``id`` -> element and :func:`node_state`) that changed since, with the
    parts of it that did, as they are now."""

    found = []
    for node, was in before.values():
        now = node_state(node)
        if now != was:
            changed = {}
            for name, old, new in zip(_FIELDS, was, now):
                if name == "children":
                    if len(old) != len(new) or any(a is not b for a, b in zip(old, new)):
                        changed[name] = _children_moved(old, new)
                elif old != new:
                    changed[name] = new
            found.append((node, changed))
    return found


def _children_moved(old: list[Any], new: list[Any]) -> tuple[list[Any], list[tuple[Any, list[Any]]]]:
    """What happened to a list of children: the ones taken out, and each one put in (or moved) with the
    children before it in the new list, nearest first, to find its place again. Of the children that
    stayed, the longest run still in their old order counts as staying put; only the rest moved (one
    child moved to the end moves that child, not every child it went past)."""

    at = {id(child): index for index, child in enumerate(old)}
    stayed = [child for child in new if id(child) in at]
    still = _in_order(stayed, at)
    now = {id(child) for child in new}
    taken = [child for child in old if id(child) not in now or (id(child) in at and id(child) not in still)]
    put = [
        (child, list(reversed(new[:index])))
        for index, child in enumerate(new)
        if id(child) not in at or id(child) not in still
    ]
    return taken, put


def _in_order(stayed: list[Any], at: dict[int, int]) -> set[int]:
    """ids of the longest run of *stayed* whose old places (*at*) rise: the children that kept their
    order (a longest increasing subsequence, n log n)."""

    import bisect

    tails: list[int] = []  # old place ending the best run of each length
    ends: list[int] = []  # index in *stayed* of that end
    back: list[int] = [-1] * len(stayed)
    for index, child in enumerate(stayed):
        place = at[id(child)]
        length = bisect.bisect_left(tails, place)
        if length == len(tails):
            tails.append(place)
            ends.append(index)
        else:
            tails[length] = place
            ends[length] = index
        back[index] = ends[length - 1] if length else -1
    found: set[int] = set()
    index = ends[-1] if ends else -1
    while index >= 0:
        found.add(id(stayed[index]))
        index = back[index]
    return found


def without_put(changes: list[tuple[Any, dict[str, Any]]], skip: set[int]) -> list[tuple[Any, dict[str, Any]]]:
    """*changes* without putting in again the children in *skip* (elements the call itself made before
    the caller's code ran): a refusal takes those out, whatever the caller's code did around them."""

    if not skip:
        return changes
    found = []
    for node, changed in changes:
        moved = changed.get("children")
        if moved is not None:
            taken, put = moved
            changed = {**changed, "children": (taken, [(child, before) for child, before in put if id(child) not in skip])}
        found.append((node, changed))
    return found


def _move_children(node: Any, moved: tuple[list[Any], list[tuple[Any, list[Any]]]]) -> None:
    """Do again to *node*'s children, as they are after a refusal, what the caller's own code did: take
    out what it took out, and put each child it put in after the nearest child before it that is there."""

    taken, put = moved
    for child in taken:
        if child.getparent() is node:
            node.remove(child)
    for child, before in put:
        anchor = next((other for other in before if other.getparent() is node and other is not child), None)
        if anchor is None:
            node.insert(0, child)
        else:
            anchor.addnext(child)


def _put_back(node: Any, changed: dict[str, Any]) -> None:
    if "tag" in changed:
        node.tag = changed["tag"]
    if "attrib" in changed and changed["attrib"] is not None:
        node.attrib.clear()
        node.attrib.update(changed["attrib"])
    if "text" in changed:
        node.text = changed["text"]
    if "children" in changed:
        _move_children(node, changed["children"])
    if "tail" in changed:
        node.tail = changed["tail"]


def _mark_again(mark: Any) -> Any:
    """A new mark of what *mark* marked, as it is now."""

    if isinstance(mark, ShallowMark):
        return ShallowMark(mark._node)
    if isinstance(mark, SubtreeMark):
        if mark._fallback is not None:
            return TreeMark(mark._fallback._nodes[0][0])
        return SubtreeMark(mark._nodes[0])
    if isinstance(mark, TreeMark):
        return TreeMark(mark._nodes[0][0])
    if isinstance(mark, StateMark):
        return StateMark(mark._obj)
    if isinstance(mark, TailMark):
        return TailMark(mark._node)
    if isinstance(mark, _PackageMark):
        return _PackageMark(mark._package, mark._package._snapshot_state())
    return None


class _PackageMark:
    __slots__ = ("_package", "_state")

    def __init__(self, package: Any, state: Any) -> None:
        self._package = package
        self._state = state

    def restore(self) -> None:
        self._package._restore_state(self._state)
