# SPDX-License-Identifier: Apache-2.0
"""Reference model for short edit histories. Roles survive changes of paragraph index."""

from __future__ import annotations

import hashlib
from collections import Counter
from dataclasses import dataclass, replace
from random import Random
from xml.etree import ElementTree as ET

from tests.test_cross_document_invariants import (
    BOOKMARK,
    EXTERNAL,
    FORM,
    MEMOS,
    PICTURE,
    _parts,
)
from tests.test_reference_edit_invariants import _references
from tests.test_table_edit_invariants import SECTION, read_archive_members

SOURCES = {
    "memo": (MEMOS, 1),
    "second": (MEMOS, 2),
    "picture": (EXTERNAL / "reader_writer__SimplePicture.hwpx", 0),
    "table": (EXTERNAL / "reader_writer__SimpleTable.hwpx", 0),
    "equation": (EXTERNAL / "reader_writer__SimpleEquation.hwpx", 0),
}
ROLES = ("first", "mark", "link", "cross", "last")
MAX_STEPS = 10


@dataclass(frozen=True)
class Step:
    op: str
    role: str = ""
    value: str = ""


@dataclass(frozen=True)
class Row:
    text: str
    memo: str = ""
    mark: str = ""
    link: str = ""
    cross: str = ""
    contents: bool = False
    image: str = ""
    table: tuple[str, ...] = ()
    equation: str = ""


class Mismatch(Exception):
    def __init__(self, rule, role, expected, actual):
        self.rule = rule
        self.role = role
        self.expected = expected
        self.actual = actual
        super().__init__(rule, role, expected, actual)


def require(rule, role, expected, actual):
    if actual != expected:
        raise Mismatch(rule, role, expected, actual)


def paragraphs(data):
    return ET.fromstring(read_archive_members(data)[SECTION]).findall("./{*}p")


def read_row(para, role):
    """Inspect controls in the saved XML, independently of the editing API."""
    text, fields = _references(para)
    row = Row(text)
    if len(fields) > 1:
        raise Mismatch("field-count", role, "at most one", len(fields))
    if fields:
        kind, name, key, params, start, end, display = fields[0]
        values = dict(params)
        if kind == "MEMO":
            require("selection", role, (0, len(text), text), (start, end, display))
            field = para.find(f".//{{*}}fieldBegin[@id='{key}']")
            row = replace(row, memo="".join(field.find("./{*}subList").itertext()))
        elif kind == "point":
            require("offset", role, 5, start)
            row = replace(row, mark=name)
        elif kind == "HYPERLINK":
            require("label", role, "이동", display)
            command = values["Command"]
            require("link-name", role, "#" + command[1:].split(";")[0], name)
            row = replace(row, link=command)
        elif kind == "CROSSREF":
            contents = values["RefContentType"] == "OBJECT_TYPE_CONTENTS"
            require(
                "cross-content",
                role,
                "OBJECT_TYPE_CONTENTS" if contents else "OBJECT_TYPE_PAGE",
                values["RefContentType"],
            )
            require(
                "cross-link",
                role,
                "true" if contents else "false",
                values["RefHyperLink"],
            )
            suffix = "6;2;1;0;" if contents else "6;0;0;0;"
            require(
                "cross-command", role, values["RefPath"] + suffix, values["Command"]
            )
            row = replace(row, cross=values["RefPath"], contents=contents)
        else:
            raise Mismatch("field-type", role, "known field", kind)
    return row


class Inputs:
    """Read only committed fixtures. A scenario never supplies filesystem paths."""

    def __init__(self):
        files = {BOOKMARK, FORM, PICTURE, *(p for p, _ in SOURCES.values())}
        self.raw = {p: p.read_bytes() for p in sorted(files)}
        self.hashes = {
            p.name: hashlib.sha256(data).hexdigest() for p, data in self.raw.items()
        }
        (self.png,) = [
            v
            for k, v in read_archive_members(self.raw[PICTURE]).items()
            if k.startswith("BinData/")
        ]
        self.base = {
            role: read_row(p, role)
            for role, p in zip(ROLES, paragraphs(self.raw[BOOKMARK]), strict=True)
        }
        self.copies = {}
        for kind, (path, index) in SOURCES.items():
            data = self.raw[path]
            row = read_row(paragraphs(data)[index], kind)
            _, images, equations, tables = _parts(data)
            self.copies[kind] = replace(
                row,
                image=next(iter(images), ""),
                table=next(iter(tables), ()),
                equation=next(iter(equations), ""),
            )


class InvalidPlan(ValueError):
    """A removed prerequisite cannot count as a failure of the editor."""


def advance(rows, step, inputs):
    """Predict only from the requested operation and the previous expectation."""
    op, role, value = step.op, step.role, step.value
    result = rows.copy()
    if op in {"save", "reopen", "refuse"} and not role and not value:
        return result
    if op == "copy" and role not in rows and role and value in SOURCES:
        result[role] = inputs.copies[value]
        return result
    if role not in rows:
        raise InvalidPlan(step)
    row = rows[role]
    if op == "move" and role != value and value in rows and role != "first":
        result = {}
        for key, item in rows.items():
            if key != role:
                result[key] = item
            if key == value:
                result[role] = row
    elif op == "replace" and (row.memo or role == "last") and value:
        result[role] = replace(row, text=value)
    elif op == "insert-at-mark" and role == "mark" and value:
        result[role] = replace(row, text=row.text[:5] + value + row.text[5:])
    elif op == "swap" and row.image and not value:
        result[role] = replace(row, image=hashlib.sha256(inputs.png).hexdigest())
    elif op == "delete" and role not in ROLES[:-1] and value in ("batch", "single"):
        del result[role]
    elif op == "link" and role == "link" and not row.link and not value:
        result[role] = replace(
            row, text=row.text + "이동", link=f"?{rows['mark'].mark};0;0;0;"
        )
    elif (
        op == "cross"
        and role == "cross"
        and not row.cross
        and value in ("", "contents")
    ):
        result[role] = replace(
            row, cross=f"?{rows['mark'].mark};", contents=bool(value)
        )
    elif op == "rename" and role == "mark" and value:
        result[role] = replace(row, mark=value)
        if rows["link"].link:
            result["link"] = replace(rows["link"], link=f"?{value};0;0;0;")
        if rows["cross"].cross:
            result["cross"] = replace(rows["cross"], cross=f"?{value};")
    else:
        raise InvalidPlan(step)
    return result


def generate(seed):
    """Interleave independent operations while keeping causal edges explicit."""
    rng = Random(seed)
    delete = rng.choice(["single", "batch"])
    anchor = rng.choice(["first", "mark", "link", "cross"])
    text = f"수정한 문단 {seed}"
    profile = seed % 4
    if profile == 0:
        references = [Step("cross", "cross")]
        if seed % 8 == 4:
            references = [
                Step("cross", "cross", "contents"),
                Step("insert-at-mark", "mark", "추가"),
            ]
        chains = [
            [
                Step("copy", "a", "memo"),
                Step("move", "a", anchor),
                Step("replace", "a", text),
            ],
            [*references, Step("rename", "mark", f"위치{seed}")],
            [Step("link", "link")],
            [Step("delete", "last", delete)],
        ]
    elif profile == 1:
        chains = [
            [
                Step("copy", "a", "picture"),
                Step("move", "a", anchor),
                Step("swap", "a"),
            ],
            [Step("copy", "b", "picture"), Step("delete", "b", delete)],
            [Step("replace", "last", text)],
            [Step("refuse")],
        ]
    elif profile == 2:
        chains = [
            [
                Step("copy", "a", "memo"),
                Step("replace", "a", text),
                Step("move", "a", anchor),
            ],
            [Step("copy", "b", "second"), Step("delete", "b", delete)],
            [Step("refuse")],
            [Step("link", "link")],
        ]
    else:
        chains = [
            [Step("copy", "a", "table"), Step("move", "a", anchor)],
            [Step("copy", "b", "equation"), Step("move", "b", anchor)],
            [Step("replace", "last", text), Step("delete", "last", delete)],
            [Step("rename", "mark", f"위치{seed}")],
        ]
    steps = []
    while chains:
        chain = rng.choice(chains)
        steps.append(chain.pop(0))
        if not chain:
            chains.remove(chain)
    # Exercise both continued editing on the same instance and a fresh open.
    for gap, op in sorted(
        zip(rng.sample(range(1, len(steps)), 2), ("save", "reopen")), reverse=True
    ):
        steps.insert(gap, Step(op))
    return tuple(steps)


def verify(data, rows):
    paras = paragraphs(data)
    require("paragraph-count", "body", len(rows), len(paras))
    hashes, images, equations, tables = _parts(data)
    expected_images = [r.image for r in rows.values() if r.image]
    require("image-references", "body", expected_images, images)
    require("image-parts", "package", Counter(set(expected_images)), hashes)
    require(
        "equations",
        "body",
        [r.equation for r in rows.values() if r.equation],
        equations,
    )
    require("tables", "body", [r.table for r in rows.values() if r.table], tables)
    ids, numbers, bodies = set(), set(), set()
    for (role, expected), para in zip(rows.items(), paras, strict=True):
        actual = read_row(para, role)
        for name in ("text", "memo", "mark", "link", "cross", "contents"):
            require(name, role, getattr(expected, name), getattr(actual, name))
        for name, tag in (("image", "pic"), ("equation", "equation"), ("table", "tbl")):
            require(
                name + "-position",
                role,
                int(bool(getattr(expected, name))),
                len(para.findall("./{*}run/{*}" + tag)),
            )
        for field in para.findall("./{*}run/{*}ctrl/{*}fieldBegin"):
            key = field.get("id")
            require("unique-field", role, True, bool(key and key not in ids))
            ids.add(key)
            if field.get("type") == "MEMO":
                values = {
                    n.get("name"): n.text for n in field.findall("./{*}parameters/*")
                }
                for name, seen in (("Number", numbers), ("ID", bodies)):
                    key = values[name]
                    require(
                        "unique-memo-" + name, role, True, bool(key and key not in seen)
                    )
                    seen.add(key)
                require(
                    "memo-order",
                    role,
                    (values["Number"],) * 2,
                    (field.get("zorder"), values["Command"].split("/")[2]),
                )
