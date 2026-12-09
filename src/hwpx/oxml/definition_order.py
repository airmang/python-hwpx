# SPDX-License-Identifier: Apache-2.0
"""Header definition lists whose ids do not follow their place in the list.

A run points at its character shape by id (``charPrIDRef="7"``), but Hancom finds the shape by its place in
``hh:charProperties``: the eighth one, whatever its id says (Mac Hancom, 2026-12-02: three shapes moved to the
front of the list with their ids kept turned the body text red, the shape now first). Hancom itself always
writes the ids in list order, from 0 (from 1 for border fills, numberings and bullets): 1,960 Hancom-saved and
engine-made files held no list that did not. The engine reads by id, so a list out of order -- a definition
inserted in the middle by hand -- makes the engine and Hancom read different formats from the same file.
The fonts of each ``hh:fontface`` are found the same way (Hancom 2022 on Windows, #943: the first two Hangul
fonts swapped with their ids kept, and the PDF it exported held the other font).

The engine's own verbs add a definition at the end under the next id, so they never cause this.
:func:`misplaced_definitions` finds such lists; :func:`put_definitions_in_id_order` sorts one back when its ids
are exactly the numbers its places need (any order), which makes Hancom read what the engine reads.
"""

from __future__ import annotations

from typing import Any

from ..errors import HwpxStateError
from ..objects.results import MisplacedDefinitions
from .namespaces import HH

__all__ = ["DEFINITION_LISTS", "MisplacedDefinitions", "misplaced_definitions", "put_definitions_in_id_order"]

#: Each definition list of the header: its container, its items and the id of its first item.
DEFINITION_LISTS: dict[str, tuple[str, int]] = {
    "charPr": ("charProperties", 0),
    "paraPr": ("paraProperties", 0),
    "borderFill": ("borderFills", 1),
    "tabPr": ("tabProperties", 0),
    "numbering": ("numberings", 1),
    "bullet": ("bullets", 1),
    "style": ("styles", 0),
    "font": ("fontface", 0),  # one list for each language
}


def _containers(header_element: Any, kind: str) -> list[Any]:
    container, _first = DEFINITION_LISTS[kind]
    return [element for element in header_element.iter(f"{HH}{container}")]


def _items(container: Any, kind: str) -> list[Any]:
    return [child for child in container if child.tag == f"{HH}{kind}"]


def misplaced_definitions(header_element: Any) -> tuple[MisplacedDefinitions, ...]:
    """The definition lists of *header_element* (``hh:head``) whose ids are not their places, in
    :data:`DEFINITION_LISTS` order."""

    found = []
    for kind, (_container, first) in DEFINITION_LISTS.items():
        for container in _containers(header_element, kind):
            ids = tuple(item.get("id") or "" for item in _items(container, kind))
            if any(value != str(first + index) for index, value in enumerate(ids)):
                found.append(MisplacedDefinitions(kind, ids, first))
    return tuple(found)


def put_definitions_in_id_order(header_element: Any) -> tuple[str, ...]:
    """Sort each definition list of *header_element* whose ids are not their places by id; return the kinds
    sorted. Nothing changes and ``HwpxStateError(code="header-definition-ids-not-places")`` is raised when a
    list's ids are not exactly the numbers its places need (one missing or given twice): sorting would not make
    Hancom read what the engine reads, the references would have to be numbered again."""

    misplaced = misplaced_definitions(header_element)
    unsortable = [entry for entry in misplaced if not entry.sortable]
    if unsortable:
        entry = unsortable[0]
        raise HwpxStateError(
            f"the header's {entry.kind} ids {list(entry.ids)} are not the numbers its places need "
            f"({entry.first} to {entry.first + len(entry.ids) - 1}); sorting them would not match Hancom",
            code="header-definition-ids-not-places",
            context={"kind": entry.kind, "ids": list(entry.ids), "first": entry.first},
            suggestion="Open the file in Hancom and save it again: Hancom numbers the definitions afresh.",
        )
    for entry in misplaced:
        for container in _containers(header_element, entry.kind):
            items = _items(container, entry.kind)
            places = [container.index(item) for item in items]
            for item in items:
                container.remove(item)
            for place, item in zip(places, sorted(items, key=lambda element: int(element.get("id")))):
                container.insert(place, item)
    return tuple(entry.kind for entry in misplaced)
