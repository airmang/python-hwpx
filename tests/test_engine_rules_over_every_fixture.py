# SPDX-License-Identifier: Apache-2.0
"""Engine rules checked over every fixture -- and three the engine does not keep.

Three of these are promises of the engine contract (``docs/stable-api.md``). The contract's own tests
check them on a sample of the files Hancom saved; here they run over the fixtures:

* An untouched document saves to the bytes it was opened from (promise 2).
* A save is a fixed point, also after an edit: opening what a save wrote and saving again gives the same
  bytes (promise 2, asked of the engine's own output).
* With ``seed=``, the same edit of an opened document writes the same bytes every time (promise 7).
  Without it the new paragraph's id is random, as documented, so the bytes differ.

**How many files.** With ``HWPX_EVERY_FIXTURE=1`` these three take every fixture: all 1,355 ``.hwpx`` under
``tests/fixtures`` for the first, the 1,321 that Hancom or hwpxlib saved for the other two. That run is
the ``Every fixture`` workflow (once a day) and a step of the release runbook. Without the variable, as
in a pull request, they take a sample: for the first every fixture that neither Hancom nor hwpxlib saved,
and one Hancom-saved file in 25 (not the ones ``tests/test_engine_contract.py`` takes) with one hwpxlib
file in 5; fewer for the other two.

The others are stated nowhere else, and run the same either way:

* The only fixtures that open but do not save are the IRB pair, which Hancom refuses to open too. The
  first check above is what shows every other file saves, so this holds for the files that check took.
* Every local-name helper that takes an element agrees with :func:`hwpx.oxml.utils.local_name` on
  every element of the corpus, and every one that takes a tag agrees with
  :func:`hwpx.oxml.namespaces.tag_local_name` on every tag in it.
* Paragraph text reads back what was written for every code point XML can hold, apart from the carriage
  return (a line break, read back as ``"\\n"``), also after a save; cell text the same.
* Every ``hh:breakSetting`` of the files Hancom or hwpxlib saved carries the same seven attributes.

Broken (``strict`` xfail holding the smallest counterexample: the day the engine starts keeping the
rule, the test turns into a failure that says to move it up here):

* The depth guard judges the same bytes the same way whichever parser read them: 256 nested elements
  with a comment in the innermost pass after the stdlib parse (it drops comments) and are refused
  after the lxml parse (the comment is a 257th level).
* Every element read as an inline object is one a real document holds (the reason ``hp:audio`` was
  taken off the list, #89): ``drawingObject``, ``picture``, ``polyline`` and ``shape`` are on the list
  and in none of the 1,321 files Hancom or hwpxlib saved.
* A break setting the engine writes carries the attributes Hancom always writes: one the engine makes
  for a paragraph shape that had none (a file of another program) carries only what was asked for.
  How Hancom reads such a setting has not been measured.
"""

from __future__ import annotations

import functools
import importlib
import os
import re
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

import pytest
from lxml import etree

from hwpx import HwpxDocument
from hwpx.errors import HwpxError
from hwpx.opc.security import HwpxSecurityError, guard_xml_depth
from hwpx.oxml.namespaces import tag_local_name
from hwpx.oxml.utils import local_name

_ROOT = Path(__file__).resolve().parents[1]
_FIXTURES = _ROOT / "tests" / "fixtures"
_ALL = sorted(_FIXTURES.rglob("*.hwpx"))
_HANCOM = [p for p in _ALL if p.parent.name == "hancom_saved"]
_HWPXLIB = [p for p in _ALL if p.parent.name == "hwpxlib_corpus"]
_EXTERNAL = _HANCOM + _HWPXLIB
_OTHERS = sorted(set(_ALL) - set(_EXTERNAL))

#: Set to "1" by the daily ``Every fixture`` workflow and in the release runbook: the three checks below
#: then take every fixture. A pull request leaves it unset and takes the samples.
_EVERY_FIXTURE = os.environ.get("HWPX_EVERY_FIXTURE") == "1"
#: ``tests/test_engine_contract.py`` takes ``hancom[::25]``; the sample here starts twelve files on.
_UNTOUCHED = _ALL if _EVERY_FIXTURE else _OTHERS + _HANCOM[12::25] + _HWPXLIB[::5]
#: The fixed-point check costs three saves a file and the seeded one four.
_FIXED_POINT = _EXTERNAL if _EVERY_FIXTURE else _HANCOM[12::50] + _HWPXLIB[::8]
_SEEDED = _EXTERNAL if _EVERY_FIXTURE else _HANCOM[12::100] + _HWPXLIB[::8]

#: Hancom refuses these two as damaged (non-standard OPF); the engine opens them and refuses to save.
_OPEN_BUT_NOT_SAVE = {"reader_robustness/irb_form_blank.hwpx", "reader_robustness/irb_form_filled.hwpx"}


def _rel(path: Path) -> str:
    return path.relative_to(_FIXTURES).as_posix()


@pytest.fixture(autouse=True)
def _quiet(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("CRITICAL")


@pytest.mark.parametrize("path", _UNTOUCHED, ids=_rel)
def test_an_untouched_document_saves_to_the_bytes_it_was_opened_from(path: Path) -> None:
    source = path.read_bytes()
    document = HwpxDocument.open(source)
    if _rel(path) in _OPEN_BUT_NOT_SAVE:
        with pytest.raises(HwpxError) as refused:
            document.to_bytes()
        assert refused.value.code == "open-safety-failed"
        return
    assert document.to_bytes() == source


def test_only_the_irb_pair_opens_but_does_not_save() -> None:
    # Exact: every other fixture saves (the test above). A new fixture that opens and cannot save is
    # added to the set on purpose, with the reason Hancom gives for refusing it.
    assert sorted(_rel(p) for p in _ALL if _rel(p) in _OPEN_BUT_NOT_SAVE) == sorted(_OPEN_BUT_NOT_SAVE)


def _append_to_last_paragraph(document: HwpxDocument) -> None:
    last = document.paragraphs[-1]
    last.text = (last.text or "") + "x"


@pytest.mark.parametrize("path", _FIXED_POINT, ids=_rel)
@pytest.mark.parametrize("edit", ["add_paragraph", "append_to_last_paragraph"])
def test_a_save_is_a_fixed_point_after_an_edit(path: Path, edit: str) -> None:
    document = HwpxDocument.open(path.read_bytes())
    try:
        if edit == "add_paragraph":
            document.add_paragraph("추가 문단")
        else:
            _append_to_last_paragraph(document)
    except HwpxError as exc:
        # the paragraph ends inside a field or mark: where "x" would go is not the engine's to guess
        assert exc.code == "ref-text-range-unsupported", exc.code
        return
    written = document.to_bytes()
    assert HwpxDocument.open(written).to_bytes() == written


@pytest.mark.parametrize("path", _SEEDED, ids=_rel)
def test_a_seeded_edit_of_an_opened_document_writes_the_same_bytes_every_time(path: Path) -> None:
    # Without seed= the new paragraph takes a random id (documented: documents edited apart must not
    # share ids when they are combined later), so the same edit writes different bytes each time.
    def edited(seed: "int | None") -> bytes:
        document = HwpxDocument.open(path.read_bytes(), seed=seed)
        document.add_paragraph("추가 문단")
        return document.to_bytes()

    assert edited(7) == edited(7)
    assert edited(None) != edited(None)


def test_a_new_documents_save_is_a_fixed_point() -> None:
    # Two new documents are the same bytes only when made at the same moment: each is stamped with the
    # clock unless ``now=`` is given (``tests/test_deterministic_creation.py``).
    first = HwpxDocument.new().to_bytes()
    assert HwpxDocument.open(first).to_bytes() == first


# -- local names ----------------------------------------------------------------------------------

_HELPER_DEF = re.compile(r"^def (_?(?:local_name|_local_name|_local|tag_local_name|_element_local_name))\(", re.MULTILINE)


def _helpers() -> list[tuple[str, object]]:
    found: list[tuple[str, object]] = []
    for path in sorted((_ROOT / "src" / "hwpx").rglob("*.py")):
        for name in _HELPER_DEF.findall(path.read_text(encoding="utf-8")):
            module = ".".join(path.relative_to(_ROOT / "src").with_suffix("").parts)
            found.append((f"{module}.{name}", getattr(importlib.import_module(module), name)))
    return found


def _takes_tags(helper: object) -> bool:
    try:
        return helper("{urn:x}a") == "a"  # type: ignore[operator]
    except Exception:  # noqa: BLE001 - an element-only helper fails on a string in its own way
        return False


def _corpus_elements() -> list[etree._Element]:
    elements: list[etree._Element] = []
    parser = etree.XMLParser(resolve_entities=False, no_network=True)
    for path in _FIXTURES.joinpath("hwpxlib_corpus").glob("*.hwpx"):
        with zipfile.ZipFile(path) as archive:
            for name in archive.namelist():
                if name.endswith((".xml", ".hpf")):
                    try:
                        elements.extend(etree.fromstring(archive.read(name), parser).iter())
                    except etree.XMLSyntaxError:
                        continue
    return elements


def test_there_are_as_many_local_name_helpers_as_this_test_knows() -> None:
    # 33 copies of one idea. A new one is a reason to use an existing one instead.
    assert len(_helpers()) == 33


def test_every_local_name_helper_agrees_on_every_element_and_tag_of_the_corpus() -> None:
    elements = _corpus_elements()
    tags = sorted({e.tag for e in elements if isinstance(e.tag, str)})
    assert len(tags) > 300
    tag_helpers = [(name, h) for name, h in _helpers() if _takes_tags(h)]
    node_helpers = [(name, h) for name, h in _helpers() if not _takes_tags(h)]
    assert len(tag_helpers) == 12 and len(node_helpers) == 21
    for name, helper in tag_helpers:
        assert [helper(t) for t in tags] == [tag_local_name(t) for t in tags], name  # type: ignore[operator]
    element_nodes = [e for e in elements if isinstance(e.tag, str)]
    expected = [local_name(e) for e in element_nodes]
    for name, helper in node_helpers:
        assert [helper(e) for e in element_nodes] == expected, name  # type: ignore[operator]


def test_local_name_helpers_differ_only_on_comments_where_no_call_site_can_tell() -> None:
    # hwpx.oxml.container._local gives a comment the repr of lxml's Comment factory where every other
    # helper gives "". Each of its call sites compares the name with an element name ("container",
    # the member tags, the three matrix names), which neither value is, so no caller can see it.
    from hwpx.oxml.container import _local

    comment = etree.fromstring(b"<r><!--c--></r>")[0]
    assert local_name(comment) == ""
    assert _local(comment).startswith("<cyfunction Comment")


# -- text ------------------------------------------------------------------------------------------

#: Every code point XML 1.0 can hold as text, minus the carriage return (normalised, see below).
_WRITABLE = "".join(
    chr(c)
    for c in range(0x20, 0x10000)
    if not (0xD800 <= c <= 0xDFFF) and c not in (0xFFFE, 0xFFFF)
) + "\t\n" + "".join(chr(c) for c in (0x10000, 0x1F600, 0x10FFFF))


def _chunks(text: str, size: int = 2048) -> list[str]:
    return [text[i : i + size] for i in range(0, len(text), size)]


def test_paragraph_and_cell_text_read_back_every_writable_code_point_also_after_a_save() -> None:
    chunks = _chunks(_WRITABLE)
    document = HwpxDocument.new()
    paragraphs = [document.add_paragraph("x") for _ in chunks]
    table = document.add_table(len(chunks), 1)
    for index, chunk in enumerate(chunks):
        paragraphs[index].text = chunk
        table.cell(index, 0).text = chunk
        assert paragraphs[index].text == chunk
        assert table.cell(index, 0).text == chunk
    reopened = HwpxDocument.open(document.to_bytes())
    texts = [p.text for p in reopened.paragraphs]
    reread = reopened.tables.all[0]
    for index, chunk in enumerate(chunks):
        assert chunk in texts
        assert reread.cell(index, 0).text == chunk


# -- the depth guard -------------------------------------------------------------------------------


@pytest.mark.xfail(strict=True, reason="a comment counts as a level after the lxml parse, not after the stdlib one")
def test_the_depth_guard_judges_the_same_bytes_the_same_whichever_parser_read_them() -> None:
    payload = b"<a>" * 256 + b"<!--c-->" + b"</a>" * 256
    lxml_tree = etree.fromstring(payload, etree.XMLParser(resolve_entities=False, no_network=True))
    guard_xml_depth(ET.fromstring(payload))  # passes: ElementTree drops the comment
    guard_xml_depth(lxml_tree)  # HwpxSecurityError: 257 > 256


def test_the_depth_guard_is_not_redundant_after_an_lxml_parse() -> None:
    # Some lxml builds refuse a 257th element level themselves and some do not (the Windows wheel does
    # not), so nothing here depends on it: the guard is what stops both. ``huge_tree`` lets the 257
    # elements through every build; a processing instruction at that level passes every build anyway.
    elements = etree.fromstring(b"<a>" * 257 + b"</a>" * 257, etree.XMLParser(huge_tree=True))
    with pytest.raises(HwpxSecurityError):
        guard_xml_depth(elements)
    instruction = etree.fromstring(b"<a>" * 256 + b"<?pi x?>" + b"</a>" * 256)
    with pytest.raises(HwpxSecurityError):
        guard_xml_depth(instruction)


# -- fields ----------------------------------------------------------------------------------------


@functools.cache
def _inline_object_names_in_no_real_document() -> list[str]:
    from hwpx.oxml.body import INLINE_OBJECT_NAMES

    opening = re.compile(rb"<hp:(" + b"|".join(sorted(name.encode() for name in INLINE_OBJECT_NAMES)) + rb")[\s/>]")
    seen: set[str] = set()
    for path in _EXTERNAL:
        with zipfile.ZipFile(path) as archive:
            for name in archive.namelist():
                if name.endswith(".xml"):
                    seen.update(found.decode() for found in opening.findall(archive.read(name)))
    return sorted(INLINE_OBJECT_NAMES - seen)


@pytest.mark.xfail(strict=True, reason="drawingObject, picture, polyline and shape are read as objects; no real file holds one")
def test_every_element_read_as_an_inline_object_is_one_a_real_document_holds() -> None:
    # hp:audio was taken off the list for this reason (#89): Hancom writes a sound as hp:ole, and no
    # real document holds an hp:audio. Four names still on the list are in no file either.
    assert _inline_object_names_in_no_real_document() == []


def test_the_inline_object_names_no_real_document_holds_are_exactly_these_four() -> None:
    assert _inline_object_names_in_no_real_document() == ["drawingObject", "picture", "polyline", "shape"]


_HH = "http://www.hancom.co.kr/hwpml/2011/head"
_BREAK_SETTING = ["breakLatinWord", "breakNonLatinWord", "keepLines", "keepWithNext", "lineWrap", "pageBreakBefore",
                  "widowOrphan"]


def test_every_break_setting_of_a_real_document_carries_the_same_seven_attributes() -> None:
    written = re.compile(rb"<hh:breakSetting\b([^>]*?)/?>")
    kinds: set[tuple[str, ...]] = set()
    for path in _EXTERNAL:
        with zipfile.ZipFile(path) as archive:
            for name in archive.namelist():
                if name.endswith("header.xml"):
                    for found in written.finditer(archive.read(name)):
                        kinds.add(tuple(sorted(a.decode() for a in re.findall(rb'(\w+)="', found.group(1)))))
    assert kinds == {tuple(_BREAK_SETTING)}


@pytest.mark.xfail(strict=True, reason="a break setting made for a shape that had none carries only what was asked for")
def test_a_break_setting_the_engine_writes_carries_the_attributes_hancom_always_writes() -> None:
    # A paragraph shape without hh:breakSetting comes from another program (every one Hancom saved has it,
    # see above). Asked to keep such a paragraph with the next, the engine writes keepWithNext alone, and
    # the save passes its own checks. What Hancom makes of the element was not measured.
    document = HwpxDocument.open((_FIXTURES / "hancom_saved" / "border_3d.hwpx").read_bytes())
    header = document.oxml.headers[0]
    shape = header.element.find(f".//{{{_HH}}}paraPr")
    shape.remove(shape.find(f"{{{_HH}}}breakSetting"))

    made = header.ensure_paragraph_format(base_para_pr_id=shape.get("id"), break_setting={"keep_with_next": True})

    setting = header.element.find(f".//{{{_HH}}}paraPr[@id='{made}']/{{{_HH}}}breakSetting")
    assert sorted(setting.attrib) == _BREAK_SETTING


def test_text_around_a_field_that_fills_its_paragraph_is_refused_not_guessed() -> None:
    # "p.text = p.text + s is always accepted" does not hold: when the paragraph is one field's
    # value, whether s goes inside the field or after it is not the engine's to guess.
    path = _FIXTURES / "hancom_saved" / "header_before_field_saved.hwpx"
    for value in ("{}x", "x{}"):
        paragraph = HwpxDocument.open(path).paragraphs[0]
        with pytest.raises(HwpxError) as refused:
            paragraph.text = value.format(paragraph.text)
        assert refused.value.code == "ref-text-range-unsupported"
    paragraph = HwpxDocument.open(path).paragraphs[0]
    paragraph.text = paragraph.text  # the same text is fine
