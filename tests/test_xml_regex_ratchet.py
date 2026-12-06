"""Regular expressions that read XML structure only go down (088 S3).

Reading a part's XML as text belongs in :mod:`hwpx._xml_text`: markup tokens, element spans, decoded
search in ``t``, header definition copies and fresh numbers for copies. Each regular expression another
module writes for the same job is one more reading that can be right in one place and wrong in another (a
self-closing element, a comment, an entity, a prefix). This lock counts, per module, the regular
expressions whose pattern holds an element (``<`` then a name, a prefix pattern or ``/``). A module may
have fewer than its count, never more, and a module that has none may not start.

When a count goes down, write the lock again::

    python tests/test_xml_regex_ratchet.py --update
"""

from __future__ import annotations

import ast
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src" / "hwpx"
LOCK = ROOT / "tests" / "data" / "xml_regex_census.json"
#: The one module that reads XML text with regular expressions on purpose.
HOME = "hwpx/_xml_text.py"
_RE_FUNCTIONS = {"compile", "search", "match", "fullmatch", "sub", "subn", "finditer", "findall", "split"}
#: An element in a pattern: ``<`` then a name, a prefix pattern, ``/`` or ``(``.
_ELEMENT = re.compile(r"<(?:/|\(|\[|[A-Za-z_])")


def _literal(node: ast.expr) -> str | None:
    if isinstance(node, ast.Constant) and isinstance(node.value, (str, bytes)):
        value = node.value
        return value.decode("latin-1") if isinstance(value, bytes) else value
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        parts = [_literal(node.left), _literal(node.right)]
        return "".join(part or "" for part in parts)
    if isinstance(node, ast.JoinedStr):
        return "".join(_literal(value) or "" for value in node.values if isinstance(value, ast.Constant))
    return None


def census() -> dict[str, int]:
    counts: dict[str, int] = {}
    for path in sorted(SRC.rglob("*.py")):
        rel = path.relative_to(SRC.parent).as_posix()
        if rel == HOME:
            continue
        count = 0
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if not isinstance(node, ast.Call) or not node.args:
                continue
            func = node.func
            if not (
                isinstance(func, ast.Attribute)
                and func.attr in _RE_FUNCTIONS
                and isinstance(func.value, ast.Name)
                and func.value.id == "re"
            ):
                continue
            pattern = _literal(node.args[0])
            if pattern is not None and _ELEMENT.search(pattern):
                count += 1
        if count:
            counts[rel] = count
    return counts


def test_no_module_reads_more_xml_with_regular_expressions() -> None:
    locked: dict[str, int] = json.loads(LOCK.read_text(encoding="utf-8"))["modules"]
    current = census()
    grown = {rel: (locked.get(rel, 0), count) for rel, count in current.items() if count > locked.get(rel, 0)}
    assert not grown, (
        "read XML text through hwpx._xml_text (tags, element spans, decoded text, header copies, copy "
        "numbering) instead of a new regular expression; more than locked (locked, now): " + repr(grown)
    )


def test_the_lock_follows_every_reduction() -> None:
    locked: dict[str, int] = json.loads(LOCK.read_text(encoding="utf-8"))["modules"]
    assert census() == locked, "counts went down: python tests/test_xml_regex_ratchet.py --update"


if __name__ == "__main__" and sys.argv[1:] == ["--update"]:
    counts = census()
    LOCK.write_text(
        json.dumps({"total": sum(counts.values()), "modules": counts}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"{sum(counts.values())} regular expressions in {len(counts)} modules")
