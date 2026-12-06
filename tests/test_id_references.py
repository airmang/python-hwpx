"""The reference table answers for every ``*IDRef`` the schema declares and Hancom writes (088 S4)."""

from __future__ import annotations

import ast
import glob
import json
import zipfile
from pathlib import Path

import pytest
from lxml import etree

from hwpx.oxml.id_references import HEADER_LISTS, REFERENCES, unknown_references

ROOT = Path(__file__).resolve().parents[1]
SCHEMAS = ROOT / "src" / "hwpx" / "tools" / "_schemas"
XS = "{http://www.w3.org/2001/XMLSchema}"
_TABLE = {(ref.owner, ref.attribute) for ref in REFERENCES}
_NOT_HEADER = {"binaryItem", "heading", "fieldBegin", "shape", "paragraphList", "chart", "masterPage",
               "headerFooter", "value"}


def _schema_references() -> set[tuple[str, str]]:
    """(element, attribute) of each ``*IDRef`` attribute the vendored OWPML schema declares."""

    roots = [etree.parse(str(path)).getroot() for path in sorted(SCHEMAS.glob("owpml-*.xsd"))]

    def users(type_name: str, seen: frozenset[str] = frozenset()) -> set[str]:
        found: set[str] = set()
        for root in roots:
            for element in root.iter(f"{XS}element"):
                if (element.get("type") or "").split(":")[-1] == type_name and element.get("name"):
                    found.add(element.get("name"))
            for extension in root.iter(f"{XS}extension"):
                if (extension.get("base") or "").split(":")[-1] != type_name:
                    continue
                holder = extension.getparent()
                while holder is not None and not holder.get("name"):
                    holder = holder.getparent()
                if holder is None:
                    continue
                name = holder.get("name")
                if etree.QName(holder).localname == "element":
                    found.add(name)
                elif name not in seen:
                    found |= users(name, seen | {name})
        return found

    pairs: set[tuple[str, str]] = set()
    for root in roots:
        for attribute in root.iter(f"{XS}attribute"):
            name = attribute.get("name") or ""
            if not name.endswith("IDRef"):
                continue
            holder = attribute.getparent()
            while holder is not None and not holder.get("name"):
                holder = holder.getparent()
            assert holder is not None
            if etree.QName(holder).localname == "element":
                pairs.add((holder.get("name"), name))
            else:
                owners = users(holder.get("name"))
                assert owners, f"no element uses {holder.get('name')}"
                pairs |= {(owner, name) for owner in owners}
    return pairs


def test_every_reference_the_schema_declares_is_in_the_table() -> None:
    missing = _schema_references() - _TABLE
    assert not missing, f"say what these name in hwpx.oxml.id_references.REFERENCES: {sorted(missing)}"


def test_what_the_table_calls_schema_is_in_the_schema() -> None:
    schema = _schema_references()
    stale = [(ref.owner, ref.attribute) for ref in REFERENCES if ref.origin == "schema"
             and (ref.owner, ref.attribute) not in schema]
    assert not stale, f"not declared by the schema; mark them origin='hancom': {stale}"


def test_one_answer_per_element_and_attribute() -> None:
    assert len(_TABLE) == len(REFERENCES)
    kinds = {ref.kind for ref in REFERENCES}
    assert kinds <= set(HEADER_LISTS) | _NOT_HEADER, kinds - set(HEADER_LISTS) - _NOT_HEADER


def test_every_reference_hancom_wrote_in_the_corpus_is_in_the_table() -> None:
    """An observer we do not control: the Hancom-saved and hwpxlib documents, every XML part."""

    found: dict[tuple[str, str], str] = {}
    paths = sorted(glob.glob(str(ROOT / "tests" / "fixtures" / "hancom_saved" / "*.hwpx")))
    paths += sorted(glob.glob(str(ROOT / "tests" / "fixtures" / "hwpxlib_corpus" / "*.hwpx")))
    assert len(paths) > 100
    parser = etree.XMLParser(resolve_entities=False, huge_tree=True)
    for path in paths:
        try:
            archive = zipfile.ZipFile(path)
        except zipfile.BadZipFile:
            continue
        for name in archive.namelist():
            if not (name.startswith("Contents/") and name.endswith(".xml")):
                continue
            try:
                root = etree.fromstring(archive.read(name), parser)
            except etree.XMLSyntaxError:
                continue
            for pair in unknown_references([root]):
                found.setdefault(pair, Path(path).name)
    assert not found, f"Hancom writes references the table does not know: {found}"


# --------------------------------------------------------------------------- #
# Readers ask the table
# --------------------------------------------------------------------------- #
SRC = ROOT / "src" / "hwpx"
LOCK = ROOT / "tests" / "data" / "id_reference_tables.json"


def _is_reference_name(node: ast.expr | None) -> bool:
    return isinstance(node, ast.Constant) and isinstance(node.value, str) and node.value.endswith(("IDRef", "IdRef"))


def _is_name(node: ast.expr) -> bool:
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return bool(node.value) and not node.value.isdigit()
    return isinstance(node, (ast.Set, ast.Tuple, ast.List))


def _reference_tables() -> dict[str, int]:
    """Per module, the dict and tuple literals that tie a ``*IDRef`` attribute name to something."""

    counts: dict[str, int] = {}
    for path in sorted(SRC.rglob("*.py")):
        rel = path.relative_to(SRC.parent).as_posix()
        if rel == "hwpx/oxml/id_references.py":
            continue
        count = 0
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            pairs: list[tuple[ast.expr | None, list[ast.expr]]] = []
            if isinstance(node, ast.Dict):
                pairs = [(key, [value]) for key, value in zip(node.keys, node.values)]
            elif isinstance(node, ast.Tuple) and node.elts and all(isinstance(e, ast.Tuple) for e in node.elts):
                pairs = [(e.elts[-1], list(e.elts[:-1])) for e in node.elts if isinstance(e, ast.Tuple) and e.elts]
            # An attribute name tied to a name (a list, a kind), not to an id value being written.
            if any(
                _is_reference_name(key) and any(_is_name(value) for value in values)
                for key, values in pairs
            ):
                count += 1
        if count:
            counts[rel] = count
    return counts


def test_no_reader_keeps_its_own_reference_table() -> None:
    locked = json.loads(LOCK.read_text(encoding="utf-8"))["modules"]
    current = _reference_tables()
    grown = {rel: (locked.get(rel, 0), n) for rel, n in current.items() if n > locked.get(rel, 0)}
    assert not grown, (
        "ask hwpx.oxml.id_references what a reference names instead of a table of attribute names; "
        f"more than locked (locked, now): {grown}"
    )
    assert current == locked, "counts went down: python tests/test_id_references.py --update"


if __name__ == "__main__":
    import sys

    if sys.argv[1:] == ["--update"]:
        counts = _reference_tables()
        LOCK.write_text(json.dumps({"modules": counts}, indent=2) + "\n", encoding="utf-8")
        print(counts)
    else:
        pytest.main([__file__])
