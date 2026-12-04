"""The package check reads a part's root namespace declarations from the root start tag only (EFF-08).

It used to parse the whole part a second time with lxml for them. The answer must be the same as a full
parse gives, for every header and section part of the fixtures, and an empty or broken part gives none.
"""
from __future__ import annotations

import zipfile
from pathlib import Path

import pytest
from lxml import etree

from hwpx.tools.package_validator import _root_declared_namespaces

FIXTURES = Path(__file__).resolve().parent / "fixtures"


def _full_parse_namespaces(payload: bytes) -> dict[str, str]:
    parser = etree.XMLParser(resolve_entities=False, no_network=True, huge_tree=False)
    root = etree.fromstring(payload, parser=parser)
    return {"" if prefix is None else prefix: uri for prefix, uri in root.nsmap.items() if uri}


def _parts() -> list[tuple[str, bytes]]:
    parts = []
    for path in sorted(FIXTURES.rglob("*.hwpx"))[:120]:
        try:
            with zipfile.ZipFile(path) as archive:
                for name in archive.namelist():
                    if name in ("Contents/header.xml",) or (name.startswith("Contents/section") and name.endswith(".xml")):
                        parts.append((f"{path.name}:{name}", archive.read(name)))
        except zipfile.BadZipFile:
            continue
    return parts


def test_root_tag_read_matches_a_full_parse() -> None:
    checked = 0
    for label, payload in _parts():
        try:
            expected = _full_parse_namespaces(payload)
        except (etree.XMLSyntaxError, ValueError):
            continue  # the package check reports a broken part before it asks for namespaces
        assert _root_declared_namespaces(payload) == expected, label
        checked += 1
    assert checked > 50


def test_declarations_below_the_root_are_not_the_roots() -> None:
    payload = b'<?xml version="1.0"?><a xmlns:x="urn:x"><b xmlns:y="urn:y"/></a>'
    assert _root_declared_namespaces(payload) == {"x": "urn:x"}


@pytest.mark.parametrize("payload", [b"", b"<a", b"not xml at all"])
def test_an_empty_or_broken_part_declares_nothing(payload: bytes) -> None:
    assert _root_declared_namespaces(payload) == {}


def test_a_root_tag_past_the_first_read_step_is_found() -> None:
    padding = b"<!--" + b"x" * (200 * 1024) + b"-->"
    payload = b'<?xml version="1.0"?>' + padding + b'<a xmlns:x="urn:x"/>'
    assert _root_declared_namespaces(payload) == {"x": "urn:x"}
