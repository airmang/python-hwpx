# SPDX-License-Identifier: Apache-2.0
"""A public call that writes and is refused leaves the document as it was, wherever it is refused.

The rule is kept in one place (:mod:`hwpx._write_guard`): every method and settable property of the
contract that writes is wrapped, and the wrapper puts back what the call could reach. These tests hold
every wrapped call to it the hard way: they let the call run to its last step and refuse it there
(``_write_guard._refuse_after``), when everything it was going to change has changed, and compare the
document with what it was -- its trees, its package parts and the bytes it saves to.

* :data:`CALLS` names a call that succeeds for each entry point the random draw below rarely gets
  through; the draw (as in ``test_refused_calls_sweep``) covers the rest.
* :func:`test_every_contract_call_is_guarded_or_reads` keeps :data:`~hwpx._write_guard.WRITES`
  and :data:`~hwpx._write_guard.READS` to the lock: a new method or setter of the contract is
  guarded unless it is listed as a reader, and a reader is held to changing nothing.
"""

from __future__ import annotations

import inspect
import json
import random
import warnings
from pathlib import Path
from typing import Any, Callable

import pytest
from lxml import etree

from tests import test_refused_calls_sweep as sweep
from hwpx import HwpxDocument
from hwpx import _write_guard
from hwpx._checkpoint import CallMark, ShallowMark, SubtreeMark
from hwpx._write_guard import FORWARDS, NARROWS, READS, WITHIN, WRITES

LOCK = Path(__file__).resolve().parent / "data" / "public_surface.json"


class Refused(Exception):
    """What the tests raise at the end of a guarded call."""


def _refuse(name: str) -> None:
    raise Refused(name)


@pytest.fixture(scope="module")
def seed() -> bytes:
    return sweep._seed_bytes()


def _snapshot(document: HwpxDocument) -> tuple[Any, ...]:
    """The trees, the bytes the document saves to, and its package parts -- read after that save, which
    puts the parts it serialises into the package."""

    try:
        saved: Any = document.to_bytes()
    except Exception as error:  # noqa: BLE001 - a document set up to be refused on save (a loose memo)
        saved = (type(error), getattr(error, "code", None))
    package = document.package
    parts = {name: package.get_part(name) for name in package.part_names()}
    return sweep._state(document), parts, saved


def _refused_at_the_end(document: HwpxDocument, call: Callable[[], Any]) -> None:
    _write_guard._refuse_after = _refuse
    try:
        result = call()
        if inspect.isgenerator(result):
            list(result)
    finally:
        _write_guard._refuse_after = None


# -- the lock and the policy ------------------------------------------------------------------------


def _contract_entries() -> dict[str, set[str]]:
    lock = json.loads(LOCK.read_text(encoding="utf-8"))

    def entries(members: dict[str, Any]) -> set[str]:
        return {
            name for name, entry in members.items()
            if not name.startswith("_")
            and (entry.get("kind") == "method" or (entry.get("kind") == "property" and entry.get("settable")))
        }

    found = {"root": entries(lock["root"])}
    found.update({f"namespaces.{name}": entries(members) for name, members in lock["namespaces"].items()})
    found.update({f"model.{name}": entries(entry["members"]) for name, entry in lock["model"].items()})
    for name, entry in lock["objects"].items():
        if isinstance(entry, dict) and "members" in entry:
            names = entries(entry["members"])
            if names - {"to_dict"}:  # a value with nothing but its dict form is not an entry point
                found[f"objects.{name}"] = names
    return {key: names for key, names in found.items() if names}


def test_every_contract_call_is_guarded_or_reads() -> None:
    contract = _contract_entries()
    listed = set(WRITES) | set(READS)
    assert listed == set(contract), sorted(listed ^ set(contract))
    for key, names in contract.items():
        writes, reads = WRITES.get(key, frozenset()), READS.get(key, frozenset())
        assert not writes & reads, (key, sorted(writes & reads))
        assert writes | reads == names, (key, sorted((writes | reads) ^ names))


def test_the_writing_calls_are_wrapped_and_the_reading_calls_are_not() -> None:
    unwrapped, wrapped = [], []
    for key, names in WRITES.items():
        cls = _write_guard.class_of(key)
        for name in names:
            static = inspect.getattr_static(cls, name)
            member = static.fset if isinstance(static, property) else static
            if not _write_guard.is_guarded(member):
                unwrapped.append(f"{key}.{name}")
    for key, names in READS.items():
        cls = _write_guard.class_of(key)
        for name in names:
            static = inspect.getattr_static(cls, name)
            member = static.fset if isinstance(static, property) else static
            if member is not None and _write_guard.is_guarded(member):
                wrapped.append(f"{key}.{name}")
    assert not unwrapped
    assert not wrapped


def test_a_subclass_that_defines_a_member_again_is_guarded_too() -> None:
    from hwpx.oxml.memo import HwpxOxmlFieldMemo

    assert _write_guard.is_guarded(inspect.getattr_static(HwpxOxmlFieldMemo, "remove"))
    assert _write_guard.is_guarded(inspect.getattr_static(HwpxOxmlFieldMemo, "text").fset)


# -- named calls that succeed, refused after their last step --------------------------------------


def _first_image(h: dict[str, Any]) -> Any:
    return h["doc"].media.images[0]


_Call = Callable[[dict[str, Any]], Any]

#: A call that succeeds on the seed document, for the entry points the random draw rarely gets through;
#: a pair is (what to do first, the call).
CALLS: dict[str, "_Call | tuple[_Call, _Call]"] = {
    "root.add_paragraph": lambda h: h["doc"].add_paragraph("새 문단"),
    "root.add_heading": lambda h: h["doc"].add_heading("머리", level=2),
    "root.add_table": lambda h: h["doc"].add_table(2, 3),
    "root.add_picture": lambda h: h["doc"].add_picture(sweep.PNG, "png"),
    "root.add_section": lambda h: h["doc"].add_section(),
    "root.remove_section": lambda h: h["doc"].remove_section(1),
    "paragraph.text": lambda h: setattr(h["paragraph"], "text", "바뀐 글"),
    "paragraph.insert_text": lambda h: h["paragraph"].insert_text(2, "끼움"),
    "paragraph.delete_range": lambda h: h["paragraph2"].delete_range(0, 2),
    "paragraph.replace_range": lambda h: h["paragraph2"].replace_range(0, 2, "XY"),
    "paragraph.format_range": lambda h: h["paragraph2"].format_range(0, 2, bold=True),
    "paragraph.move_range": lambda h: h["paragraph2"].move_range(0, 2, to=h["paragraph"]),
    "paragraph.add_run": lambda h: h["paragraph"].add_run("런", bold=True),
    "paragraph.add_table": lambda h: h["paragraph"].add_table(2, 2),
    "paragraph.add_picture": lambda h: h["paragraph"].add_picture(_first_image(h)),
    "paragraph.add_highlight": lambda h: h["paragraph2"].add_highlight(color="#FFFF00", start=0, end=2),
    "paragraph.set_bullet": (lambda h: h.update(bullet=h["doc"].styles.ensure_bullet()),
                             lambda h: h["paragraph"].set_bullet(h["bullet"])),
    "paragraph.set_numbering": (lambda h: h.update(numbering=h["doc"].styles.add_numbering()),
                                lambda h: h["paragraph"].set_numbering(h["numbering"])),
    "paragraph.alignment": lambda h: setattr(h["paragraph"], "alignment", "CENTER"),
    "paragraph.keep_with_next": lambda h: setattr(h["paragraph"], "keep_with_next", True),
    "paragraph.page_break_before": lambda h: setattr(h["paragraph"], "page_break_before", True),
    "paragraph.spacing_after_pt": lambda h: setattr(h["paragraph"], "spacing_after_pt", 6),
    "paragraph.remove": lambda h: h["paragraph"].remove(),
    "paragraph.split_at": lambda h: h["paragraph"].split_at(2),
    "paragraph.merge_with_next": lambda h: h["paragraph"].merge_with_next(),
    "paragraph.insert_after": lambda h: h["paragraph"].insert_after("뒤 문단"),
    "paragraph.move_before": lambda h: h["paragraph2"].move_before(h["doc"].paragraphs[0]),
    "paragraph.copy_to": lambda h: h["paragraph2"].copy_to(h["doc"].paragraphs[0], before=True),
    "run.text": lambda h: setattr(h["run"], "text", "런 글"),
    "run.bold": lambda h: setattr(h["run"], "bold", True),
    "run.set_format": lambda h: h["run"].set_format(italic=True, size=13),
    "run.remove": lambda h: h["run"].remove(),
    "section.insert_paragraphs": lambda h: h["section"].insert_paragraphs(0, [h["paragraph2"]]),
    "section.clear_body": lambda h: h["doc"].sections[1].clear_body(),
    "section.remove_paragraph": lambda h: h["section"].remove_paragraph(2),
    "table.set_cell_text": lambda h: h["table"].set_cell_text(1, 1, "칸 글"),
    "table.set_cell_text/logical": (lambda h: h["table"].merge_cells("A1:B1"),
                                    lambda h: h["table"].set_cell_text(0, 1, "논리 칸", logical=True)),
    "table.set_cell_text/split_merged": (lambda h: h["table"].merge_cells("A1:B1"),
                                         lambda h: h["table"].set_cell_text(0, 1, "나눈 칸", logical=True, split_merged=True)),
    "table.set_cell_text/split_paragraphs": lambda h: h["table"].set_cell_text(0, 0, "한 줄\n두 줄", split_paragraphs=True),
    "table.insert_rows": lambda h: h["table"].insert_rows(0, 2),
    "table.insert_columns": lambda h: h["table"].insert_columns(0),
    "table.delete_rows": lambda h: h["table"].delete_rows(1),
    "table.copy_rows": lambda h: h["table"].copy_rows(0, to=2),
    "table.move_rows": lambda h: h["table"].move_rows(1, to=0),
    "table.merge_cells": lambda h: h["table"].merge_cells("A1:B1"),
    "table.split_cell": lambda h: h["table"].split_cell(0, 0, rows=2),
    "table.split_merged_cell": (lambda h: h["table"].merge_cells("A1:B1"), lambda h: h["table"].split_merged_cell(0, 0)),
    "table.add_cell_zone": lambda h: h["table"].add_cell_zone("A1:B1", border_fill_id_ref=1),
    "table.set_cell_zone": (lambda h: h["table"].add_cell_zone("A1:B1", border_fill_id_ref=1),
                            lambda h: h["table"].set_cell_zone(0, cell_range="A1:A2")),
    "table.remove_cell_zone": (lambda h: h["table"].add_cell_zone("A1:B1", border_fill_id_ref=1),
                               lambda h: h["table"].remove_cell_zone(0)),
    "table.set_cell_border_fill": lambda h: h["table"].set_cell_border_fill(0, 1, 1),
    "table.set_cell_borders": lambda h: h["table"].set_cell_borders(0, 1, color="#FF0000"),
    "table.set_cell_fill_gradient": lambda h: h["table"].set_cell_fill_gradient(0, 0, ["#FF0000", "#0000FF"]),
    "table.set_cell_fill_image": lambda h: h["table"].set_cell_fill_image(0, 0, _first_image(h)),
    "table.set_cell_shading": lambda h: h["table"].set_cell_shading(1, 0, "#CCCCCC"),
    "table.set_shading": lambda h: h["table"].set_shading("A1:B2", color="#EEEEEE"),
    "table.set_column_width": lambda h: h["table"].set_column_width(0, 9000),
    "table.set_column_widths": lambda h: h["table"].set_column_widths([1, 2]),
    "table.set_row_height": lambda h: h["table"].set_row_height(0, 3000),
    "table.set_row_heights": lambda h: h["table"].set_row_heights([2000, 2500]),
    "table.set_position": lambda h: h["table"].set_position(treat_as_char=False, horizontal_offset=100),
    "table.alignment": lambda h: setattr(h["table"], "alignment", "CENTER"),
    "table.page_split": lambda h: setattr(h["table"], "page_split", "NONE"),
    "table.copy_to": lambda h: h["table"].copy_to(h["paragraph"]),
    "table.move_to": lambda h: h["table"].move_to(h["paragraph"]),
    "table.remove": lambda h: h["table"].remove(),
    "cell.text": lambda h: setattr(h["cell"], "text", "칸"),
    "cell.add_table": lambda h: h["cell"].add_table(2, 2),
    "cell.add_paragraph": lambda h: h["cell"].add_paragraph("칸 문단"),
    "cell.set_margins": lambda h: h["cell"].set_margins(left=1000),
    "cell.text_direction": lambda h: setattr(h["cell"], "text_direction", "VERTICAL"),
    "cell.clear": lambda h: h["cell"].clear(),
    "picture.resize": lambda h: h["picture"].resize(width=7200),
    "picture.flip_horizontal": lambda h: setattr(h["picture"], "flip_horizontal", True),
    "picture.copy_to": lambda h: h["picture"].copy_to(h["paragraph"]),
    "picture.remove": lambda h: h["picture"].remove(),
    "equation.script": lambda h: setattr(h["equation"], "script", "x over y"),
    "equation.font_size": lambda h: setattr(h["equation"], "font_size", 14),
    "equation.set_position": lambda h: h["equation"].set_position(treat_as_char=False, vertical_offset=50),
    "rect.resize": lambda h: h["rect"].resize(width=9000, height=4000),
    "rect.set_draw_text": lambda h: h["rect"].set_draw_text("새 글상자 글"),
    "rect.move_to": lambda h: h["rect"].move_to(h["paragraph"]),
    "footnote.text": lambda h: setattr(h["footnote"], "text", "새 각주"),
    "footnote.remove": lambda h: h["footnote"].remove(),
    "memo.text": lambda h: setattr(h["memo"], "text", "새 메모"),
    "memo.remove": lambda h: h["memo"].remove(),
    "memo.set_attribute": lambda h: h["memo"].set_attribute("memoShapeIDRef", "0"),
    "field.value": lambda h: setattr(h["field"], "value", "값"),
    "field.remove": lambda h: h["field"].remove(),
    "hyperlink.url": lambda h: setattr(h["hyperlink"], "url", "https://c.example"),
    "hyperlink.remove": lambda h: h["hyperlink"].remove(),
    "bookmark.rename": lambda h: h["bookmark"].rename("bm2"),
    "check_box.checked": lambda h: setattr(h["check_box"], "checked", True),
    "ruby.ruby_text": lambda h: setattr(h["ruby"], "ruby_text", "루비"),
    "ruby.remove": lambda h: h["ruby"].remove(),
    "ns.styles.ensure_run": lambda h: h["ns.styles"].ensure_run(bold=True, color="#123456"),
    "ns.styles.ensure_style": lambda h: h["ns.styles"].ensure_style("새 스타일"),
    "ns.styles.set_char_property": lambda h: h["ns.styles"].set_char_property(0, size=15),
    "ns.styles.set_style_format": lambda h: h["ns.styles"].set_style_format(0, bold=True),
    "ns.styles.apply_paragraph_format": lambda h: h["ns.styles"].apply_paragraph_format(paragraph=h["paragraph"], alignment="RIGHT"),
    "ns.styles.set_numbering_level": (lambda h: h.update(numbering=h["ns.styles"].add_numbering()),
                                      lambda h: h["ns.styles"].set_numbering_level(h["numbering"], 1, start=3)),
    "ns.styles.remove_style": (lambda h: h.update(style=h["ns.styles"].ensure_style("지울 스타일")),
                               lambda h: h["ns.styles"].remove_style(h["style"])),
    "ns.styles.remove_unused_definitions": (lambda h: h["ns.styles"].ensure_run(bold=True, size=31),
                                            lambda h: h["ns.styles"].remove_unused_definitions()),
    "ns.tables.insert_rows": lambda h: h["ns.tables"].insert_rows(h["table"], 0),
    "ns.tables.insert_columns": lambda h: h["ns.tables"].insert_columns(h["table"], 1),
    "ns.tables.delete_rows": lambda h: h["ns.tables"].delete_rows(h["table"], 0),
    "ns.tables.merge_cells": lambda h: h["ns.tables"].merge_cells(h["table"], "A1:A2"),
    "ns.tables.split_cell": lambda h: h["ns.tables"].split_cell(h["table"], 1, 1, cols=2),
    "ns.fields.fill": lambda h: h["ns.fields"].fill("채움", name="f"),
    "ns.fields.fill_many": lambda h: h["ns.fields"].fill_many({"f": "여럿"}),
    "ns.fields.set_check_box": lambda h: h["ns.fields"].set_check_box(True, index=0),
    "ns.fields.add": lambda h: h["ns.fields"].add("g", paragraph=h["paragraph"]),
    "ns.media.add_image": lambda h: h["ns.media"].add_image(sweep.PNG, "png"),
    "ns.media.replace_picture": lambda h: h["ns.media"].replace_picture(sweep.PNG, "png"),
    "ns.media.remove_unused_images": (lambda h: h["ns.media"].add_image(sweep.PNG, "png"),
                                      lambda h: h["ns.media"].remove_unused_images()),
    "ns.notes.add_memo": lambda h: h["ns.notes"].add_memo("메모 둘", paragraph=h["paragraph"]),
    "ns.notes.add_footnote": lambda h: h["ns.notes"].add_footnote("각주 둘", paragraph=h["paragraph"]),
    "ns.notes.attach": (lambda h: h.update(loose=h["ns.notes"].add_memo("붙일 메모")),
                        lambda h: h["ns.notes"].attach(h["paragraph"], h["loose"])),
    "ns.refs.add_hyperlink": lambda h: h["ns.refs"].add_hyperlink("https://d.example", "링크", paragraph=h["paragraph"]),
    "ns.refs.add_bookmark": lambda h: h["ns.refs"].add_bookmark("bm3", paragraph=h["paragraph"]),
    "ns.refs.add_cross_reference": lambda h: h["ns.refs"].add_cross_reference(h["bookmark"], paragraph=h["paragraph"]),
    "ns.refs.add_table_of_contents": lambda h: h["ns.refs"].add_table_of_contents(),
    "ns.shapes.add_equation": lambda h: h["ns.shapes"].add_equation("a over b", paragraph=h["paragraph"]),
    "ns.shapes.add_ruby": lambda h: h["ns.shapes"].add_ruby("본", "루", paragraph=h["paragraph"]),
    "ns.shapes.add_rectangle": lambda h: h["ns.shapes"].add_rectangle(paragraph=h["paragraph"]),
    "ns.shapes.add_polygon": lambda h: h["ns.shapes"].add_polygon([(0, 0), (10, 0), (5, 8)], paragraph=h["paragraph"]),
    "ns.shapes.add_curve": lambda h: h["ns.shapes"].add_curve([(0, 0), (10, 5), (20, 0)], paragraph=h["paragraph"]),
    "ns.shapes.add_drop_cap": lambda h: h["ns.shapes"].add_drop_cap("가", width=3000, height=3000, paragraph=h["paragraph"]),
    "ns.tracking.insert": lambda h: h["ns.tracking"].insert(h["paragraph"], " 넣음"),
    "ns.tracking.delete": lambda h: h["ns.tracking"].delete(h["paragraph"]),
    "ns.tracking.replace": lambda h: h["ns.tracking"].replace(h["paragraph"], "body", "BODY"),
    "ns.tracking.accept": lambda h: h["ns.tracking"].accept(),
    "ns.tracking.reject": lambda h: h["ns.tracking"].reject(),
    "ns.tracking.add_change": lambda h: h["ns.tracking"].add_change("Insert"),
    "ns.page.setup": lambda h: h["ns.page"].setup(paper_size="B5", orientation="LANDSCAPE"),
    "ns.page.set_margins": lambda h: h["ns.page"].set_margins(left=7000),
    "ns.page.set_columns": lambda h: h["ns.page"].set_columns(2),
    "ns.page.set_header": lambda h: h["ns.page"].set_header(text="새 머리말"),
    "ns.page.set_footnote_shape": lambda h: h["ns.page"].set_footnote_shape(number_format="ROMAN_SMALL"),
    "ns.page.set_endnote_shape": lambda h: h["ns.page"].set_endnote_shape(suffix="]"),
    "ns.page.set_page_number": lambda h: h["ns.page"].set_page_number(),
    "ns.page.remove_header": lambda h: h["ns.page"].remove_header(section=0),
    "ns.text.replace": lambda h: h["ns.text"].replace("text", "TEXT", everywhere=True),
    "ns.text.highlight": lambda h: h["ns.text"].highlight(h["paragraph"], "body"),
    "ns.text.highlight_span": lambda h: h["ns.text"].highlight_span(h["paragraph2"], 0, h["paragraph2"], 4),
    "ns.parts.add_master_page": lambda h: h["ns.parts"].add_master_page(text="바탕", section=0),
    "ns.parts.remove_master_page": (lambda h: h.update(master=h["ns.parts"].add_master_page()),
                                    lambda h: h["ns.parts"].remove_master_page(h["master"])),
    "ns.parts.set_document_metadata": lambda h: h["ns.parts"].set_document_metadata(title="제목"),
    "ns.parts.set_begin_numbers": lambda h: h["ns.parts"].set_begin_numbers(page=3),
}


def _prepared(seed: bytes, setup: _Call | None) -> tuple[HwpxDocument, dict[str, Any], tuple[Any, ...]]:
    document = HwpxDocument.open(seed)
    handles = sweep._handles(document)
    if setup is not None:
        setup(handles)
    return document, handles, _snapshot(document)


@pytest.mark.parametrize("name", sorted(CALLS))
def test_a_named_call_refused_after_its_last_step_changes_nothing(seed: bytes, name: str) -> None:
    entry = CALLS[name]
    setup, call = entry if isinstance(entry, tuple) else (None, entry)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        # it succeeds and changes the document when it is not refused
        document, handles, before = _prepared(seed, setup)
        call(handles)
        assert _snapshot(document) != before, f"{name} changed nothing: not a test of the guard"

        document, handles, before = _prepared(seed, setup)
        with pytest.raises(Refused):
            _refused_at_the_end(document, lambda: call(handles))
        assert _snapshot(document) == before

        # and the document goes on: the same call made again succeeds and saves
        call(handles)
        HwpxDocument.open(document.to_bytes())


# -- every guarded call of the random draw ---------------------------------------------------------

_TRIALS = 4
_SEED = 20261207


def test_every_guarded_call_refused_after_its_last_step_changes_nothing(seed: bytes) -> None:
    rng = random.Random(_SEED)
    left: list[str] = []
    readers: list[str] = []
    refused = 0
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        targets = sorted(set(sweep._handles(HwpxDocument.open(seed))) - {"paragraph2"})
        for target in targets:
            for name, signature in sweep._members(sweep._handles(HwpxDocument.open(seed))[target]):
                static = inspect.getattr_static(type(sweep._handles(HwpxDocument.open(seed))[target]), name)
                guarded = _write_guard.is_guarded(static.fset if isinstance(static, property) else static)
                for _ in range(_TRIALS):
                    document = HwpxDocument.open(seed)
                    handles = sweep._handles(document)
                    values = sweep._pool(handles)
                    obj = handles[target]
                    before = sweep._state(document)
                    if signature is None:
                        args, kwargs = [rng.choice(values)], {}
                    else:
                        args, kwargs = sweep._draw(signature, values, handles, rng)
                    label = f"{target}.{name}(*{args!r:.120}, **{kwargs!r:.120})"
                    try:
                        if signature is None:
                            _refused_at_the_end(document, lambda: setattr(obj, name, args[0]))
                        else:
                            _refused_at_the_end(document, lambda: getattr(obj, name)(*args, **kwargs))
                    except Refused:
                        refused += 1
                        if sweep._state(document) != before:
                            left.append(label)
                        continue
                    except Exception:  # noqa: BLE001 - refused for its arguments: test_refused_calls_sweep
                        continue
                    if guarded:
                        continue
                    # not guarded and not refused: a reader of the contract changes nothing
                    key = _key_of(type(obj))
                    if key is not None and name in READS.get(key, ()) and sweep._state(document) != before:
                        readers.append(label)
    assert refused > 300, refused  # the draw reaches the end of a guarded call at all
    assert not left, "refused after the last step, and the document changed:\n" + "\n".join(left[:20])
    assert not readers, "listed as reading, and the document changed:\n" + "\n".join(readers[:20])


def _key_of(cls: type) -> str | None:
    for key in (*WRITES, *READS):
        if _write_guard.class_of(key) in cls.__mro__:
            return key
    return None


# -- how the guard keeps what a caller holds ----------------------------------------------------


def test_a_refused_call_gives_back_the_same_elements(seed: bytes) -> None:
    """What a caller took from the document before the call is still the document's afterwards."""

    document = HwpxDocument.open(seed)
    paragraph = document.paragraphs[1]
    run = paragraph.runs[0]
    run_element = run.element
    with pytest.raises(Refused), warnings.catch_warnings():
        warnings.simplefilter("ignore")
        _refused_at_the_end(document, lambda: paragraph.remove())
    assert paragraph.element in list(paragraph.element.getparent())
    assert paragraph.runs[0].element is run_element
    run.text = "그대로 쓰인다"
    assert "그대로 쓰인다" in HwpxDocument.open(document.to_bytes()).paragraphs[1].text


def test_a_call_made_inside_a_refused_call_is_put_back_as_well(seed: bytes) -> None:
    """``doc.text.replace`` writes through ``run.text`` of runs it was not handed: those calls give the
    outer call what they reached."""

    document = HwpxDocument.open(seed)
    before = _snapshot(document)
    with pytest.raises(Refused), warnings.catch_warnings():
        warnings.simplefilter("ignore")
        _refused_at_the_end(document, lambda: document.text.replace("e", "E", everywhere=True))
    assert _snapshot(document) == before


def test_a_refusal_caught_inside_the_library_leaves_the_outer_call_going(seed: bytes) -> None:
    """A guarded call refused inside another, whose refusal the outer call catches, puts back only its
    own changes; the outer call's changes stay."""

    document = HwpxDocument.open(seed)
    paragraph = document.paragraphs[1]

    def outer() -> None:
        paragraph.text = "바깥"
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("error")
                document.paragraphs[2].text = "안 \ud800"  # refused: a lone surrogate
        except Exception:  # noqa: BLE001
            pass

    outer()
    assert paragraph.text == "바깥"
    assert "\ud800" not in document.paragraphs[2].text


def test_marks_put_back_tags_attributes_text_and_children() -> None:
    root = etree.fromstring('<r xmlns:a="u:a"><a:p k="1">t<b/>tail<c><d/></c></a:p><!--x--></r>')
    p = root[0]
    b, c = p[0], p[1]
    shallow, deep = ShallowMark(root), SubtreeMark(p)
    p.set("k", "2")
    p.text = "changed"
    b.tail = None
    p.remove(c)
    c.append(etree.Element("e"))
    etree.SubElement(p, "new")
    root.remove(p)
    deep.restore()
    shallow.restore()
    assert root[0] is p and p[0] is b and p[1] is c and len(p) == 2
    assert p.get("k") == "1" and p.text == "t" and b.tail == "tail"
    assert [child.tag for child in c] == ["d"]


# -- calls marked without the whole document (WITHIN, FORWARDS: #1047) -----------------------------


def test_the_named_exceptions_are_guarded_calls() -> None:
    """A name that matches no call would leave that call marked whole without a word."""

    known = {f"{key}.{name}" for key, names in WRITES.items() for name in names}
    assert set(WITHIN) | set(NARROWS) | FORWARDS <= known


def _with_many_tables(count: int) -> tuple[HwpxDocument, Any]:
    document = HwpxDocument.new()
    for _ in range(count):
        table = document.add_table(2, 2)
    return document, table


_CELL_WRITES: dict[str, Callable[[Any], Any]] = {
    "text": lambda table: setattr(table.cell(0, 0), "text", "값"),
    "set_text": lambda table: table.cell(0, 0).set_text("한 줄\n두 줄", split_paragraphs=True),
    "set_cell_text": lambda table: table.set_cell_text(0, 0, "값"),
}


@pytest.mark.parametrize("name", sorted(_CELL_WRITES))
def test_what_a_cell_write_marks_does_not_grow_with_the_document(monkeypatch: pytest.MonkeyPatch, name: str) -> None:
    held: list[int] = []
    shallow = ShallowMark.__init__

    def counted(self: ShallowMark, node: Any) -> None:
        shallow(self, node)
        held.append(len(self._children))

    monkeypatch.setattr(ShallowMark, "__init__", counted)
    totals = []
    for count in (2, 60):
        _, table = _with_many_tables(count)
        held.clear()
        _CELL_WRITES[name](table)
        totals.append((len(held), sum(held)))
    assert totals[0] == totals[1]


def test_setting_a_cells_text_marks_the_document_once(monkeypatch: pytest.MonkeyPatch) -> None:
    _, table = _with_many_tables(1)
    cell = table.cell(0, 0)
    made: list[CallMark] = []
    start = CallMark.__init__

    def counted(self: CallMark, **kwargs: Any) -> None:
        made.append(self)
        start(self, **kwargs)

    monkeypatch.setattr(CallMark, "__init__", counted)
    cell.text = "값"
    assert len(made) == 1


@pytest.mark.parametrize("name", sorted(_CELL_WRITES))
@pytest.mark.parametrize("case", ["plain", "nested", "line cache above"])
def test_a_refused_cell_write_changes_nothing_outside_the_cell(name: str, case: str) -> None:
    document, table = _with_many_tables(3)
    if case == "nested":
        table = table.cell(1, 1).add_table(2, 2)
    elif case == "line cache above":  # a cell's line caches go, and those of the paragraph holding its table
        holder = next(table.element.iterancestors("{*}p"))
        etree.SubElement(holder, holder.tag.replace("}p", "}linesegarray"))
    section = document.sections[0]
    roots = [part.element for part in (*document._root._sections, *document._root._headers)]
    before = [etree.tostring(root) for root in roots], section.dirty

    with pytest.raises(Refused):
        _refused_at_the_end(document, lambda: _CELL_WRITES[name](table))
    assert ([etree.tostring(root) for root in roots], section.dirty) == before

    _CELL_WRITES[name](table)
    assert [etree.tostring(root) for root in roots] != before[0]


def test_a_cell_write_refused_inside_the_setter_is_put_back() -> None:
    """``cell.text = ...`` leaves the marking to ``set_text``: an error half-way in is still undone."""

    document, table = _with_many_tables(2)
    cell = table.cell(0, 0)
    cell.text = "처음"
    before = etree.tostring(document.sections[0].element)
    with pytest.MonkeyPatch.context() as patch:
        def fail(self: Any) -> None:
            raise Refused("half-way")

        patch.setattr(type(cell), "_clear_own_layout_caches", fail)
        with pytest.raises(Refused):
            cell.text = "바뀜"
    assert etree.tostring(document.sections[0].element) == before
    assert cell.text == "처음"
