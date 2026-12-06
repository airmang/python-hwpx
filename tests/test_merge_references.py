"""A merged copy names what the original named (088 S4).

The invariant: for every reference in the copied content that names a header definition or a package
item, the definition it names in the receiving document is the same as the one the original named in the
source -- compared by content, with the definitions *it* names compared the same way (a character shape's
border fill, fonts and their embedded files, a style's base shapes, a numbering's character shape).
Renumbering, folding into an equal definition the receiving document already had, and saving must all
keep that.

Inputs we did not write: Hancom-saved and hwpxlib documents, merged into a Hancom-saved document whose
definitions take the same numbers for other things. Every reference kind the table lists is compared,
so a kind the merge does not carry fails here whichever document holds it.
"""

from __future__ import annotations

import copy
import glob
import hashlib
import io
import os
from pathlib import Path
from typing import Any

import pytest

from hwpx import HwpxDocument
from hwpx.errors import HwpxError
from hwpx.oxml import id_references as refs
from hwpx.tools.document_merge import _strip_embedded_section_properties, append_document

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures"
TARGET = FIXTURES / "hancom_saved" / "formfit_inline_objects.hwpx"
_FONT_LANGS = {"hangul": "HANGUL", "latin": "LATIN", "hanja": "HANJA", "japanese": "JAPANESE",
               "other": "OTHER", "symbol": "SYMBOL", "user": "USER"}
_CARRIED = set(refs.HEADER_LISTS) | {"binaryItem"}


def _local(tag: Any) -> str:
    return str(tag).rsplit("}", 1)[-1]


class _Definitions:
    """A document's definitions, each read as a digest of its content and of what it names."""

    def __init__(self, document: HwpxDocument) -> None:
        self.document = document
        header = document.oxml.headers[0].element
        self.lists: dict[str, dict[str, Any]] = {}
        for kind, (list_name, item_name) in refs.HEADER_LISTS.items():
            holder = next((n for n in header.iter() if isinstance(n.tag, str) and _local(n.tag) == list_name), None)
            items = [n for n in holder if isinstance(n.tag, str) and _local(n.tag) == item_name] if holder is not None else []
            self.lists[kind] = {str(n.get("id")): n for n in items}
        self.fonts: dict[str, dict[str, Any]] = {}
        for face in (n for n in header.iter() if isinstance(n.tag, str) and _local(n.tag) == "fontface"):
            self.fonts[str(face.get("lang"))] = {str(n.get("id")): n for n in face if _local(n.tag) == "font"}
        self.items = {str(item.get("id")): str(item.get("href") or "") for item in document._package._manifest_items()}
        self.memo: dict[tuple[str, str], str] = {}

    def digest(self, kind: str, value: str, depth: int = 0) -> str:
        key = (kind, value)
        if key in self.memo:
            return self.memo[key]
        if kind == "binaryItem":
            href = self.items.get(value)
            try:
                data = self.document.package.read(href) if href else None
            except Exception:  # noqa: BLE001 - a missing part is what the digest reports
                data = None
            found = "bin:" + hashlib.sha1(data).hexdigest() if data else f"bin:missing:{href or value}"
        elif kind.startswith("font:"):
            item = self.fonts.get(kind[5:], {}).get(value)
            found = self._element(item, depth) if item is not None else f"{kind}:missing"
        else:
            item = self.lists.get(kind, {}).get(value)
            found = self._element(item, depth) if item is not None else f"{kind}:missing"
        self.memo[key] = found
        return found

    def _element(self, element: Any, depth: int) -> str:
        if depth > 6:
            return "deep"
        own = element.get("id")

        def shape(node: Any) -> Any:
            attributes = []
            owner = _local(node.tag)
            for name, value in sorted(node.attrib.items()):
                name = _local(name)
                if node is element and name == "id":
                    continue
                reference = refs.reference_for(owner, name)
                if owner == "fontRef" and name in _FONT_LANGS:
                    value = self.digest("font:" + _FONT_LANGS[name], value, depth + 1)
                elif reference is not None and value and value not in reference.unset:
                    kind = refs.kind_of(node, reference)
                    if kind in _CARRIED:
                        value = "itself" if (kind == "style" and value == own and node is element) else \
                            self.digest(kind, value, depth + 1)
                attributes.append((name, value))
            children = [shape(child) for child in node if isinstance(child.tag, str)]
            return (owner, tuple(attributes), (node.text or "").strip(), tuple(children))

        return hashlib.sha1(repr(shape(element)).encode()).hexdigest()


def _named(paragraphs: list[Any], definitions: _Definitions) -> list[tuple[str, str, str]]:
    """(element, attribute, digest of what it names) for each carried reference, in document order;
    section settings are left out (the merge keeps the receiving section's)."""

    out = []
    for node, reference, value in refs.references(paragraphs):
        if any(_local(a.tag) == "secPr" for a in node.iterancestors()) or reference.owner in ("secPr",):
            continue
        kind = refs.kind_of(node, reference)
        if kind in _CARRIED:
            out.append((reference.owner, reference.attribute, definitions.digest(kind, value)))
    return out


def _sources() -> list[str]:
    hancom = sorted(glob.glob(str(FIXTURES / "hancom_saved" / "*.hwpx")))
    # Every twelfth by default; HWPX_MERGE_REFERENCES_ALL=1 merges all of them (the evidence run).
    picked = hancom if os.environ.get("HWPX_MERGE_REFERENCES_ALL") else hancom[::12]
    for name in ("reader_writer__SimpleVideo", "reader_writer__SimpleButtons", "reader_writer__SimpleEdit",
                 "reader_writer__SimpleComboBox", "reader_writer__SimpleCompose"):
        picked.append(str(FIXTURES / "hwpxlib_corpus" / f"{name}.hwpx"))
    picked += [path for path in hancom if "compose" in path or "ruby" in path or "dutmal" in path][:6]
    picked.append(str(FIXTURES / "m2_corpus" / "public_official_table.hwpx"))  # a non-default compose prIDRef
    return sorted(dict.fromkeys(picked))


@pytest.mark.parametrize("source_path", _sources(), ids=lambda p: Path(p).stem)
def test_a_merged_copy_names_what_the_original_named(source_path: str) -> None:
    source = HwpxDocument.open(source_path)
    # What the merge carries: section settings stay the receiving section's (and a run left empty goes).
    source_paragraphs = [copy.deepcopy(p.element) for section in source.sections for p in section.paragraphs]
    _strip_embedded_section_properties(source_paragraphs)
    expected = _named(source_paragraphs, _Definitions(source))
    target = HwpxDocument.open(str(TARGET))
    try:
        report = append_document(target, source)
    except HwpxError as error:
        pytest.skip(f"refused: {getattr(error, 'code', error)}")
    buffer = io.BytesIO()
    target.save(buffer)
    reopened = HwpxDocument.open(buffer.getvalue())
    copies = [p.element for p in reopened.sections[-1].paragraphs][-report["paragraphsInserted"]:]
    actual = _named(copies, _Definitions(reopened))
    assert len(actual) == len(expected)
    wrong = [(e[0], e[1]) for e, a in zip(expected, actual) if e != a]
    assert not wrong, f"{len(wrong)} references name something else after the merge: {sorted(set(wrong))}"


def _with_char_style_on_text(height: str) -> HwpxDocument:
    """A document whose text names a character style (``hp:t/@charStyleIDRef``) of its own character shape;
    Hancom writes the attribute, the corpus holds none."""

    from lxml import etree

    document = HwpxDocument.new()
    document.add_paragraph("plain").add_run("styled")
    header = document.oxml.headers[0]
    root = header.element
    char_props = next(n for n in root.iter() if _local(n.tag) == "charProperties")
    styles = next(n for n in root.iter() if _local(n.tag) == "styles")
    shape = copy.deepcopy(char_props[0])
    shape.set("id", str(len(char_props)))
    shape.set("height", height)
    char_props.append(shape)
    char_props.set("itemCnt", str(len(char_props)))
    style = copy.deepcopy(styles[0])
    style.set("id", str(len(styles)))
    style.set("type", "CHAR")
    style.set("name", "글자 " + height)
    style.set("engName", "Char " + height)
    style.set("charPrIDRef", shape.get("id"))
    style.set("nextStyleIDRef", style.get("id"))
    styles.append(style)
    styles.set("itemCnt", str(len(styles)))
    header.mark_dirty()
    texts = [n for n in document.sections[0].element.iter() if _local(n.tag) == "t" and n.text == "styled"]
    texts[0].set("charStyleIDRef", style.get("id"))
    document.sections[0].mark_dirty()
    buffer = io.BytesIO()
    document.save(buffer)
    assert etree is not None
    return HwpxDocument.open(buffer.getvalue())


@pytest.mark.parametrize("target_has_it", [False, True], ids=["new-to-target", "target-has-an-equal-one"])
def test_text_naming_a_character_style_keeps_it(target_has_it: bool) -> None:
    source = _with_char_style_on_text("2345")
    target = _with_char_style_on_text("2345") if target_has_it else HwpxDocument.open(str(TARGET))
    source_paragraphs = [copy.deepcopy(p.element) for section in source.sections for p in section.paragraphs]
    _strip_embedded_section_properties(source_paragraphs)
    expected = _named(source_paragraphs, _Definitions(source))
    assert ("t", "charStyleIDRef") in {(e[0], e[1]) for e in expected}
    report = append_document(target, source)
    buffer = io.BytesIO()
    target.save(buffer)
    reopened = HwpxDocument.open(buffer.getvalue())
    copies = [p.element for p in reopened.sections[-1].paragraphs][-report["paragraphsInserted"]:]
    assert _named(copies, _Definitions(reopened)) == expected
