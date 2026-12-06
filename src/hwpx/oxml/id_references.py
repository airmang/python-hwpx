# SPDX-License-Identifier: Apache-2.0
"""What each ``*IDRef`` attribute of a HWPX document names: one table for every reader.

A copy between documents has to carry each definition the copied content names and point the reference at
the copy; a check of a document has to find each reference that names nothing. Both depend on knowing, for
every element and attribute, *what* the value names. Written once per reader, the answer drifted: a merge
renumbered ``charPrIDRef`` but not the ``prIDRef`` a 덧말/글자 겹침 ``charPr`` carries for the same character
shapes, nor a video's ``imageIDRef``, and the check counted neither.

:data:`REFERENCES` is that answer. ``tests/test_id_references.py`` holds it against the vendored OWPML
schema (every ``*IDRef`` attribute it declares is here) and against what Hancom writes beyond the schema.
:func:`references` walks a subtree and yields each reference with its kind; a reader asks for kinds, never
for attribute names.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Iterable, Iterator

__all__ = [
    "HEADER_LISTS",
    "REFERENCES",
    "Reference",
    "kind_of",
    "names",
    "reference_for",
    "references",
    "renumber",
    "unknown_references",
]

#: The unset character shape (UINT32 -1): names no definition.
_UNSET_CHAR_PR = frozenset({"4294967295"})


@dataclass(frozen=True)
class Reference:
    """``owner/@attribute`` names a *kind* of thing; *unset* values name nothing."""

    owner: str
    attribute: str
    kind: str
    unset: frozenset[str] = frozenset()
    #: ``"schema"``: declared by the vendored OWPML schema; ``"hancom"``: written by Hancom, not declared there.
    origin: str = "schema"


#: The header lists the definition kinds live in: kind -> (list element, item element).
HEADER_LISTS: dict[str, tuple[str, str]] = {
    "charPr": ("charProperties", "charPr"),
    "paraPr": ("paraProperties", "paraPr"),
    "style": ("styles", "style"),
    "borderFill": ("borderFills", "borderFill"),
    "tabPr": ("tabProperties", "tabPr"),
    "memoShape": ("memoProperties", "memoPr"),
    "numbering": ("numberings", "numbering"),
    "bullet": ("bullets", "bullet"),
}

#: Kinds that are not header definitions:
#:
#: * ``binaryItem`` -- a package manifest item (``BinData``), named by its id;
#: * ``heading`` -- a numbering or a bullet, as the element's ``type`` says (:func:`kind_of`);
#: * ``fieldBegin`` -- the field the end closes, in the same section;
#: * ``shape`` -- the drawing object a connector is attached to (its ``instid``);
#: * ``paragraphList`` -- the next text box of a linked chain;
#: * ``chart`` -- a chart part, by its path;
#: * ``masterPage`` / ``headerFooter`` -- a master page, a header or footer control, by its id;
#: * ``value`` -- not a reference: a number named like one (a form object's border line kind).
REFERENCES: tuple[Reference, ...] = (
    # Body content
    Reference("p", "paraPrIDRef", "paraPr"),
    Reference("p", "styleIDRef", "style"),
    Reference("run", "charPrIDRef", "charPr", _UNSET_CHAR_PR),
    Reference("t", "charStyleIDRef", "style"),
    Reference("charPr", "prIDRef", "charPr", _UNSET_CHAR_PR),  # hp:compose/hp:charPr
    Reference("dutmal", "styleIDRef", "style"),
    Reference("tbl", "borderFillIDRef", "borderFill"),
    Reference("tc", "borderFillIDRef", "borderFill"),
    Reference("cellzone", "borderFillIDRef", "borderFill"),
    Reference("img", "binaryItemIDRef", "binaryItem"),
    Reference("ole", "binaryItemIDRef", "binaryItem"),
    Reference("video", "imageIDRef", "binaryItem"),
    Reference("video", "fileIDRef", "binaryItem"),
    Reference("formCharPr", "charPrIDRef", "charPr", _UNSET_CHAR_PR),
    Reference("fieldEnd", "beginIDRef", "fieldBegin"),
    Reference("startPt", "subjectIDRef", "shape"),
    Reference("endPt", "subjectIDRef", "shape"),
    Reference("subList", "linkListIDRef", "paragraphList"),
    Reference("subList", "linkListNextIDRef", "paragraphList"),
    Reference("memo", "memoShapeIDRef", "memoShape", origin="hancom"),
    Reference("chart", "chartIDRef", "chart", origin="hancom"),
    Reference("headerApply", "idRef", "headerFooter", origin="hancom"),
    Reference("footerApply", "idRef", "headerFooter", origin="hancom"),
    Reference("masterPage", "idRef", "masterPage", origin="hancom"),
    *(
        Reference(owner, "borderTypeIDRef", "value")
        for owner in ("btn", "radioBtn", "checkBtn", "comboBox", "listBox", "edit", "scrollBar")
    ),
    # Section settings (hp:secPr). "0" names nothing: Hancom's "no memo shape of its own", and the outline
    # numbering of a document with no numbering (91 Hancom-saved corpus files; numbering ids start at 1).
    Reference("secPr", "memoShapeIDRef", "memoShape", frozenset({"0"})),
    Reference("secPr", "outlineShapeIDRef", "numbering", frozenset({"0"})),
    Reference("pageBorderFill", "borderFillIDRef", "borderFill"),
    Reference("presentation", "soundIDRef", "binaryItem"),
    # Header definitions
    Reference("charPr", "borderFillIDRef", "borderFill"),  # hh:charPr's character border
    Reference("border", "borderFillIDRef", "borderFill"),  # hh:paraPr/hh:border
    Reference("paraPr", "tabPrIDRef", "tabPr"),
    Reference("heading", "idRef", "heading", origin="hancom"),
    Reference("paraHead", "charPrIDRef", "charPr", _UNSET_CHAR_PR),
    Reference("style", "paraPrIDRef", "paraPr"),
    Reference("style", "charPrIDRef", "charPr", _UNSET_CHAR_PR),
    Reference("style", "nextStyleIDRef", "style"),
    Reference("style", "charStyleIDRef", "style", origin="hancom"),
    Reference("font", "binaryItemIDRef", "binaryItem"),
    Reference("substFont", "binaryItemIDRef", "binaryItem"),
)

_BY_KEY: dict[tuple[str, str], Reference] = {(ref.owner, ref.attribute): ref for ref in REFERENCES}
_HEADING_KINDS = {"NUMBER": "numbering", "OUTLINE": "numbering", "BULLET": "bullet"}


def _local(name: Any) -> str:
    text = str(name)
    return text.rsplit("}", 1)[-1]


def _looks_like_reference(attribute: str) -> bool:
    return attribute.endswith(("IDRef", "IdRef")) or attribute == "idRef"


def reference_for(owner: str, attribute: str) -> Reference | None:
    """What ``owner/@attribute`` (local names) names, or ``None`` when the table does not know it."""

    return _BY_KEY.get((owner, attribute))


def kind_of(node: Any, reference: Reference) -> str | None:
    """The kind *reference* names on *node*: a ``heading`` names a numbering or a bullet by its ``type``
    (``None`` for a heading of no list)."""

    if reference.kind != "heading":
        return reference.kind
    return _HEADING_KINDS.get(str(node.get("type") or "").upper())


def references(roots: Iterable[Any], *kinds: str) -> Iterator[tuple[Any, Reference, str]]:
    """Each reference in the subtrees *roots* that names something, as (element, reference, value); only
    the *kinds* named, when any are."""

    wanted = set(kinds)
    for root in roots:
        for node in root.iter():
            if not isinstance(node.tag, str):
                continue
            owner = _local(node.tag)
            for name, value in node.attrib.items():
                reference = _BY_KEY.get((owner, _local(name)))
                if reference is None or not value or value in reference.unset:
                    continue
                if wanted and kind_of(node, reference) not in wanted:
                    continue
                yield node, reference, str(value)


def names(roots: Iterable[Any], kind: str) -> set[str]:
    """The values the references of *kind* in *roots* hold."""

    return {value for _node, _reference, value in references(roots, kind)}


def renumber(roots: Iterable[Any], kind: str, mapping: dict[str, str]) -> None:
    """Point each reference of *kind* in *roots* whose value *mapping* holds at its new value."""

    if not mapping:
        return
    for node, reference, value in list(references(roots, kind)):
        if value in mapping:
            node.set(next(name for name in node.attrib if _local(name) == reference.attribute), mapping[value])


def unknown_references(roots: Iterable[Any]) -> list[tuple[str, str]]:
    """(element, attribute) of each attribute in *roots* named like a reference that :data:`REFERENCES`
    does not know: a reader cannot tell what it names, so it can neither carry nor check it."""

    found: dict[tuple[str, str], None] = {}
    for root in roots:
        for node in root.iter():
            if not isinstance(node.tag, str):
                continue
            owner = _local(node.tag)
            for name in node.attrib:
                attribute = _local(name)
                if _looks_like_reference(attribute) and (owner, attribute) not in _BY_KEY:
                    found.setdefault((owner, attribute))
    return list(found)
