# SPDX-License-Identifier: Apache-2.0
"""The "XML you may be looking for -> public name" tables name things that exist and do what they say.

The tables sit where code written without reading the manual still meets them: the class docstrings of
the table and the cell (``help()``, a source search for the XML attribute name) and the bundled
``known-traps`` document. A row that names a method that is not there would send a reader back to
``.element``, so every ``table.x`` / ``cell.x`` / ``paragraph.x`` / ``run.x`` in them is looked up on a
live object, and the statements about behaviour are run.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from hwpx import HwpxDocument
from hwpx.capabilities import contract_document
from hwpx.errors import UnknownNameWarning
from hwpx.oxml.table import HwpxOxmlTable, HwpxOxmlTableCell

ROOT = Path(__file__).resolve().parents[1]
#: Spellings the tables show as mistakes: they must stay absent, or the warning about them is wrong.
NOT_PUBLIC = {"numberingType", "hasMargin"}


def _section(text: str) -> str:
    start = text.index("## XML을 직접 고치기 전에")
    return text[start : text.index("\n## ", start + 1)]


def _sources() -> dict[str, str]:
    return {
        "known-traps": _section((ROOT / "docs" / "known-traps.md").read_text(encoding="utf-8")),
        "HwpxOxmlTable": HwpxOxmlTable.__doc__ or "",
        "HwpxOxmlTableCell": HwpxOxmlTableCell.__doc__ or "",
    }


@pytest.mark.parametrize("source", sorted(_sources()))
def test_every_name_in_the_tables_is_on_the_live_object(source: str) -> None:
    text = _sources()[source]
    with HwpxDocument.new() as doc:
        paragraph = doc.add_paragraph("글")
        table = doc.add_table(2, 2)
        note = doc.notes.add_footnote("주", paragraph=paragraph)
        owners = {"table": table, "cell": table.cell(0, 0), "paragraph": paragraph, "run": paragraph.runs[0],
                  "note": note, "document": doc}
        found = re.findall(r"\b(table|cell|paragraph|run|note|document)((?:\.[A-Za-z_]\w*)+)", text)
        assert len(found) >= 8, f"{source}: the table lost its rows"
        for owner, path in found:
            value = owners[owner]
            for name in path.lstrip(".").split("."):
                if name in NOT_PUBLIC or name == "element":
                    break
                assert hasattr(value, name), f"{source} names {owner}{path}, which does not exist"
                value = getattr(value, name)
        for name in NOT_PUBLIC:
            assert not hasattr(type(table), name) and not hasattr(type(table.cell(0, 0)), name)


def test_the_bundled_copy_carries_the_table() -> None:
    assert "table.numbering_type" in _section(contract_document("known-traps"))


def test_what_the_tables_say_the_names_do() -> None:
    with HwpxDocument.new() as doc:
        table = doc.add_table(2, 2, width=12000)
        cell = table.cell(0, 0)

        table.numbering_type = "NONE"
        assert table.element.get("numberingType") == "NONE"

        table.set_column_widths([2000, 4000])  # weights: the table keeps its width
        assert table.column_widths == (4000, 8000) and table.width == 12000

        table.set_row_heights([3000, 4000])
        assert table.height == 7000
        with pytest.raises(AttributeError):
            table.height = 9000  # type: ignore[misc]

        cell.set_margins(left=100, right=100)
        assert cell.element.get("hasMargin") == "1"

        # A new table is treated as a character: its place on the line is the paragraph's alignment.
        assert table.treat_as_char
        table.set_position(horizontal_alignment="CENTER")
        assert table.alignment == "LEFT"
        table.alignment = "CENTER"
        assert table.alignment == "CENTER"

        # Rows about the header parts, notes and the page.
        paragraph = doc.add_paragraph("앞 구역", section=0)
        base = doc.styles.ensure_run(ratio=95, letter_spacing=-3)
        raised = doc.styles.ensure_run(base_char_pr_id_ref=base, bold=True, script="sup")
        assert raised != base and doc.styles.ensure_run(base_char_pr_id_ref=base, bold=True, script="sup") == raised
        paragraph.add_bookmark("자리", offset=0)
        note = doc.notes.add_footnote("", paragraph=paragraph)
        note.add_run("굵게", char_pr_id_ref=raised)
        assert note.text == "굵게"
        doc.page.set_page_number(position="BOTTOM_CENTER", prefix="- ", suffix=" -")
        doc.page.set_start_numbers(page=1, section=0)
        # What the page says has no public name yet is still refused.
        with pytest.raises(ValueError):
            doc.refs.add_cross_reference(note, paragraph=paragraph)  # type: ignore[arg-type]

        # A name that is not public makes a Python attribute and leaves the file alone.
        table.numbering_type = "TABLE"
        with pytest.warns(UnknownNameWarning, match="numbering_type"):
            table.numberingType = "NONE"  # type: ignore[attr-defined]
        assert table.numbering_type == "TABLE"


# --- The complete index of public names (docs/api-index.md) -------------------------------------

#: Public names whose docstring is still missing. The index prints them as "(설명 없음)". This number
#: only goes down: document a name and lower it; a new public name comes with its docstring.
UNDOCUMENTED_AT_MOST = 0


def _index() -> str:
    return (ROOT / "docs" / "api-index.md").read_text(encoding="utf-8")


def test_the_api_index_is_what_the_generator_writes() -> None:
    import subprocess
    import sys

    done = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "generate_api_index.py"), "--check"],
        capture_output=True, text=True, encoding="utf-8",
    )
    assert done.returncode == 0, done.stdout + done.stderr


def test_the_api_index_names_every_public_name_of_the_lock() -> None:
    import json

    lock = json.loads((ROOT / "tests" / "data" / "public_surface.json").read_text(encoding="utf-8"))
    text = _index()
    missing = [f"doc.{name}" for name in lock["root"]
               if f"`doc.{name}" not in text and f"`HwpxDocument.{name}" not in text]
    for space, members in lock["namespaces"].items():
        missing += [f"doc.{space}.{name}" for name in members if f"`doc.{space}.{name}" not in text]
    for cls, entry in lock["model"].items():
        missing += [f"{cls}.{name}" for name in entry.get("members", {}) if f"`{cls}.{name}" not in text]
    for name in lock["objects"]:
        if f"hwpx.objects.{name}" not in text:
            missing.append(f"hwpx.objects.{name}")
    for module, names in lock["module"].items():
        missing += [f"{module}.{name}" for name in names if f"{module}.{name}" not in text]
    assert not missing, f"the index leaves out {len(missing)} public names: {missing[:10]}"


def test_public_names_without_a_description_do_not_grow() -> None:
    assert _index().count("(설명 없음)") <= UNDOCUMENTED_AT_MOST


def test_the_api_index_ships_in_the_package() -> None:
    assert contract_document("api-index") == _index()
