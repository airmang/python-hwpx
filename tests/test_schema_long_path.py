"""Schemas load from a folder longer than Windows MAX_PATH.

A plugin install under a long settings folder put the bundled schemas past 260
characters. libxml2 could not open them (nor the files they import), so the
first validation failed. ``load_schema`` now reads every schema file in Python.
"""
from __future__ import annotations

import os
import shutil
from pathlib import Path

from lxml import etree

from hwpx.oxml import load_schema
from hwpx.oxml.schema import _readable

SCHEMAS = Path(__file__).resolve().parents[1] / "src" / "hwpx" / "tools" / "_schemas"


def _deep_copy_of_schemas(base: Path) -> Path:
    deep = base
    while len(str(deep)) < 280:
        deep = deep / ("segment" + "z" * 24)
    target = deep / "_schemas"
    # Create each level through the readable form so the test itself does not
    # depend on the Windows long-path setting.
    missing = []
    current = target
    while not os.path.exists(_readable(current)):
        missing.append(current)
        current = current.parent
    for folder in reversed(missing):
        os.mkdir(_readable(folder))
    for item in SCHEMAS.iterdir():
        if item.suffix == ".xsd":
            shutil.copyfile(item, _readable(target / item.name))
    return target


def test_full_owpml_schema_and_its_imports_load_past_max_path(tmp_path: Path) -> None:
    target = _deep_copy_of_schemas(tmp_path)
    assert len(str(target / "owpml-paralist.xsd")) > 260

    header = load_schema(target / "owpml-header.xsd")  # imports owpml-core.xsd
    body = load_schema(target / "owpml-body.xsd")  # imports paralist -> core, xml

    assert isinstance(header, etree.XMLSchema)
    assert isinstance(body, etree.XMLSchema)


def test_reference_schemas_load_past_max_path(tmp_path: Path) -> None:
    target = _deep_copy_of_schemas(tmp_path)

    assert isinstance(load_schema(target / "header.xsd"), etree.XMLSchema)
    assert isinstance(load_schema(target / "section.xsd"), etree.XMLSchema)


def test_schema_loaded_from_bytes_still_validates(tmp_path: Path) -> None:
    schema = load_schema(SCHEMAS / "owpml-header.xsd")
    root = etree.fromstring(
        b"<hh:head xmlns:hh='http://www.owpml.org/owpml/2024/head' version='1.4' secCnt='1'/>"
    )
    # Validity of this minimal element is not the point; validation must run.
    assert schema.validate(root) in {True, False}


def test_missing_schema_still_raises(tmp_path: Path) -> None:
    try:
        load_schema(tmp_path / "absent.xsd")
    except OSError:
        return
    raise AssertionError("a missing schema must raise")
