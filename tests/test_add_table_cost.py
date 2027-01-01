# SPDX-License-Identifier: Apache-2.0
"""Adding a table reads the existing objects once for both ids and stacking."""

from copy import deepcopy
from datetime import datetime, timezone
from hashlib import sha256
from io import BytesIO
from xml.etree import ElementTree
from zipfile import ZipFile

import pytest

from hwpx import HwpxDocument, _write_guard
from hwpx.oxml import shape_position
from hwpx.oxml.namespaces import HP

NOW = datetime(2026, 1, 1, tzinfo=timezone.utc)
SEED = 1048


def test_a_new_table_walks_each_section_once(monkeypatch: pytest.MonkeyPatch) -> None:
    with HwpxDocument.new() as doc:
        doc.add_table(8, 4)
        doc.add_section()
        doc.add_table(8, 4)
        sections = [section.element for section in doc.sections]
        passes = []
        object_nodes = shape_position._object_nodes
        top_z_order = shape_position._top_z_order

        def count_nodes(root, **kwargs):
            if root in sections:
                passes.append(root)
            return object_nodes(root, **kwargs)

        def count_separate_stacking_pass(section, **kwargs):
            # The separate stack lookup used to iterate the section roots directly.
            passes.extend(sections)
            return top_z_order(section, **kwargs)

        monkeypatch.setattr(shape_position, "_object_nodes", count_nodes)
        monkeypatch.setattr(shape_position, "_top_z_order", count_separate_stacking_pass)

        doc.add_table(8, 4)

        assert passes == sections


@pytest.mark.parametrize("edit", ["xml", "model"])
def test_a_new_table_sees_an_edited_id_and_order_in_another_section(edit: str) -> None:
    with HwpxDocument.new(seed=SEED, now=NOW) as doc:
        existing = doc.add_table(1, 1)
        section = doc.add_section()
        doc.add_table(1, 1, section=section)
        ids = deepcopy(doc.oxml._id_source)
        ids.next_id()  # the new table's anchor paragraph
        collision = ids.next_id()

        if edit == "xml":
            existing.element.set("id", collision)
            existing.element.set("zOrder", "123")
        else:
            paragraph = existing.paragraph
            model = paragraph.to_model()
            model.runs[-1].tables[0].attributes.update(id=collision, zOrder="123")
            paragraph.apply_model(model)

        created = doc.add_table(1, 1, section=section)

        assert created.element.get("id") != collision
        assert created.element.get("zOrder") == "124"
        values = [node.get("id") for part in doc.sections for node in part.element.iter(f"{HP}tbl")]
        assert collision in values
        assert len(values) == len(set(values))


def _mixed_document() -> bytes:
    with HwpxDocument.new(seed=SEED, now=NOW) as doc:
        doc.page.set_columns(2, section=0)
        header = doc.page.set_header(text="머리말", section=0)
        header.paragraphs[0].add_table(1, 1)
        footer = doc.page.set_footer(text="꼬리말", section=0)
        footer.paragraphs[0].add_table(1, 1)
        body = doc.add_table(2, 2, section=0, header_rows=1)
        body.cell(0, 0).text = "항목"
        body.cell(1, 0).add_table(1, 1)
        body.cell(1, 1).paragraphs[0].add_rectangle(width=1000, height=1000)
        target = doc.add_section().paragraphs[0]
        body.copy_to(target)
        body.move_to(target)
        doc.add_table(2, 3, width=18000, treat_as_char=False)
        return doc.to_bytes()


def _member_digest(data: bytes) -> str:
    """Compare the ZIP members' bytes independently of the platform's deflater."""
    digest = sha256()
    with ZipFile(BytesIO(data)) as archive:
        for name in sorted(archive.namelist()):
            member = archive.read(name)
            digest.update(name.encode("utf-8") + b"\0" + len(member).to_bytes(8, "big") + member)
    return digest.hexdigest()


def test_mixed_document_keeps_its_archive_members() -> None:
    # Captured from the same operations before the shared object walk.
    assert _member_digest(_mixed_document()) == "d5edc3b9cfba2e0b02c35fa6b069c58b9784d8b2ae047284dba0f4e77b9cc519"


def test_a_refusal_restores_seeded_table_creation(monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse(name):
        if name == "root.add_table":
            raise RuntimeError("refused after adding the table")

    with HwpxDocument.new(seed=SEED, now=NOW) as doc, HwpxDocument.new(seed=SEED, now=NOW) as expected:
        doc.add_table(2, 2)
        expected.add_table(2, 2)
        with monkeypatch.context() as patch:
            patch.setattr(_write_guard, "_refuse_after", refuse)
            with pytest.raises(RuntimeError, match="refused after adding the table"):
                doc.add_table(1, 3)

        doc.add_table(1, 3)
        expected.add_table(1, 3)
        assert doc.to_bytes() == expected.to_bytes()


def test_a_new_table_does_not_serialize_an_intermediate_tree(monkeypatch: pytest.MonkeyPatch) -> None:
    with HwpxDocument.new() as doc:
        serializations = 0
        tostring = ElementTree.tostring

        def count_table_serialization(element, *args, **kwargs):
            nonlocal serializations
            if element.tag == f"{HP}tbl":
                serializations += 1
            return tostring(element, *args, **kwargs)

        monkeypatch.setattr(ElementTree, "tostring", count_table_serialization)
        doc.add_table(65, 4)

        assert serializations == 0
