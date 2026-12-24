# SPDX-License-Identifier: Apache-2.0
"""Hyperlinks carry the target where Hancom reads it: the field's parameters.

A link written with only ``fieldBegin@name`` survived a Hancom save but
pointed nowhere (Hancom added ``Category=HWPHYPERLINK_TYPE_HWP`` and no
``Command``). The expected forms below are the ones Hancom writes.
"""
from __future__ import annotations

import io
from pathlib import Path
from zipfile import ZipFile

import pytest

from hwpx import HwpxDocument
from hwpx.tools.check import check
from hwpx.tools.text_extractor import AnnotationOptions, TextExtractor

HP = "{http://www.hancom.co.kr/hwpml/2011/paragraph}"
FIXTURES = Path(__file__).parent / "fixtures"


def _field_begin(paragraph):
    return next(n for n in paragraph.element.iter(f"{HP}fieldBegin") if n.get("type") == "HYPERLINK")


def _params(field_begin) -> dict[str, str | None]:
    params = field_begin.find(f"{HP}parameters")
    assert params is not None
    return {p.get("name"): p.text for p in params}


def test_web_link_carries_hancoms_command_and_path() -> None:
    doc = HwpxDocument.new()
    doc.refs.add_hyperlink("https://example.com/a?b=c", "링크")
    begin = _field_begin(doc.paragraphs[-1])
    params = _params(begin)
    assert list(params) == ["Prop", "Command", "Path", "Category", "TargetType", "DocOpenType"]
    assert params["Command"] == "https\\://example.com/a\\?b=c;1;0;0;"
    assert params["Path"] == "https://example.com/a?b=c"
    assert params["Category"] == "HWPHYPERLINK_TYPE_URL"
    assert params["TargetType"] == "HWPHYPERLINK_TARGET_BOOKMARK"
    assert params["DocOpenType"] == "HWPHYPERLINK_JUMP_CURRENTTAB"
    assert begin.get("fieldid") == "627600491"
    assert begin.find(f"{HP}parameters").get("cnt") == "6"


def test_mail_link_uses_hancoms_email_form() -> None:
    doc = HwpxDocument.new()
    doc.refs.add_hyperlink("mailto:someone@example.com", "메일")
    params = _params(_field_begin(doc.paragraphs[-1]))
    assert params["Command"] == "mailto:someone@example.com;2;0;0"
    assert params["Path"] == "mailto:someone@example.com"
    assert params["Category"] == "HWPHYPERLINK_TYPE_EMAIL"


def test_bookmark_link_uses_hancoms_in_document_form() -> None:
    doc = HwpxDocument.new()
    doc.refs.add_bookmark("책갈피1", paragraph=doc.add_paragraph("대상"))
    doc.refs.add_hyperlink("#책갈피1", "책갈피로")
    params = _params(_field_begin(doc.paragraphs[-1]))
    assert params["Command"] == "?책갈피1;0;0;0;"
    assert "Path" not in params
    assert params["Category"] == "HWPHYPERLINK_TYPE_HWP"


def test_every_reader_gives_back_the_url_it_was_given() -> None:
    doc = HwpxDocument.new()
    doc.refs.add_hyperlink("https://example.com/a?b=c", "링크")
    assert doc.paragraphs[-1].hyperlinks[0].url == "https://example.com/a?b=c"
    options = AnnotationOptions(hyperlink="target", hyperlink_target_format="<{target}>")
    with ZipFile(io.BytesIO(doc.to_bytes())) as archive, TextExtractor(archive) as extractor:
        texts = [p.text(annotations=options) for p in extractor.iter_document_paragraphs(include_nested=False)]
    assert any("<https://example.com/a?b=c>" in text for text in texts)


def _hancom_link(doc: HwpxDocument, params: dict[str, str]) -> None:
    """Append a link in the exact shape Hancom writes (empty @name)."""
    paragraph = doc.add_paragraph("")
    doc.refs.add_hyperlink("https://placeholder.invalid", "한컴 링크", paragraph=paragraph)
    begin = _field_begin(paragraph)
    begin.set("name", "")
    holder = begin.find(f"{HP}parameters")
    for child in list(holder):
        holder.remove(child)
    for name, text in params.items():
        param = holder.makeelement(f"{HP}{'integerParam' if name == 'Prop' else 'stringParam'}", {"name": name})
        param.text = text
        holder.append(param)
    holder.set("cnt", str(len(params)))


def test_readers_resolve_a_hancom_authored_web_link() -> None:
    doc = HwpxDocument.new()
    _hancom_link(doc, {"Prop": "0", "Command": "https\\://www.example.go.kr;1;0;0;",
                       "Path": "https://www.example.go.kr", "Category": "HWPHYPERLINK_TYPE_URL"})
    assert doc.paragraphs[-1].hyperlinks[0].url == "https://www.example.go.kr"


def test_command_only_link_is_unescaped_and_loses_its_tail() -> None:
    doc = HwpxDocument.new()
    _hancom_link(doc, {"Prop": "0", "Command": "http\\://example.kr/a\\?b=1|tip;1;0;0;",
                       "Category": "HWPHYPERLINK_TYPE_URL"})
    assert doc.paragraphs[-1].hyperlinks[0].url == "http://example.kr/a?b=1"


def test_hancom_bookmark_link_reads_back_as_hash_name() -> None:
    doc = HwpxDocument.new()
    _hancom_link(doc, {"Prop": "0", "Command": "?책갈피1;0;0;0;", "Category": "HWPHYPERLINK_TYPE_HWP"})
    assert doc.paragraphs[-1].hyperlinks[0].url == "#책갈피1"


# #1034: Hancom 2024 (13.0.0.653) jumps to these bookmarks only from these
# Commands; ``?a|b`` goes to ``a`` (``|`` starts the tool tip), ``?#x`` is an
# outline target and ``?a;b`` ends the target at ``a``.
_MEASURED_BOOKMARK_COMMANDS = [
    ("plain", "?plain;0;0;0;"),
    ("a\\b", "?a\\\\b;0;0;0;"),
    ("a|b", "?a\\|b;0;0;0;"),
    ("#x", "?\\#x;0;0;0;"),
    ("a:b", "?a\\:b;0;0;0;"),
    ("a;b", "?a\\;b;0;0;0;"),
]


@pytest.mark.parametrize(("name", "command"), _MEASURED_BOOKMARK_COMMANDS)
def test_bookmark_link_writes_the_command_hancom_follows_and_reads_it_back(name: str, command: str) -> None:
    doc = HwpxDocument.new()
    doc.refs.add_bookmark(name, paragraph=doc.add_paragraph("target"))
    link = doc.refs.add_hyperlink("#" + name, "go")
    assert _params(_field_begin(doc.paragraphs[-1]))["Command"] == command
    assert link.url == "#" + name
    reopened = HwpxDocument.open(doc.to_bytes())
    assert reopened.paragraphs[-1].hyperlinks[0].url == "#" + name
    assert "reference-target-missing" not in {f.code for f in check(doc.to_bytes()).findings}


@pytest.mark.parametrize(("command", "url"), [
    ("?a\\\\b;0;0;0;", "#a\\b"),
    ("?a\\b;0;0;0;", "#a\\b"),  # Hancom also reaches ``a\b`` from this: ``\b`` is no escape
    ("?a\\|b;0;0;0;", "#a|b"),
    ("?a|b;0;0;0;", "#a"),
    ("?\\#x;0;0;0;", "##x"),
    ("?#x;0;0;0;", "?#x"),
    ("C\\:\\docs\\a.pdf;1;0;0;", "C:\\docs\\a.pdf"),
])
def test_hancom_bookmark_commands_read_as_hancom_follows_them(command: str, url: str) -> None:
    doc = HwpxDocument.new()
    _hancom_link(doc, {"Prop": "0", "Command": command, "Category": "HWPHYPERLINK_TYPE_HWP"})
    assert doc.paragraphs[-1].hyperlinks[0].url == url


def test_web_link_escapes_backslash_and_bar_in_its_command() -> None:
    doc = HwpxDocument.new()
    doc.refs.add_hyperlink("https://example.com/a|b\\c", "링크")
    params = _params(_field_begin(doc.paragraphs[-1]))
    assert params["Command"] == "https\\://example.com/a\\|b\\\\c;1;0;0;"
    assert params["Path"] == "https://example.com/a|b\\c"


# #1029: the display text is written as a run's text is. Hancom puts a tab of a link inside its ``hp:t`` too
# (the entries of its native table of contents are links).
_DISPLAY_TEXTS = [
    ("이름\t값\n끝", "이름<hp:tab/>값<hp:lineBreak/>끝", "이름\t값\n끝"),
    ("\t\t가운데\n\n", "<hp:tab/><hp:tab/>가운데<hp:lineBreak/><hp:lineBreak/>", "\t\t가운데\n\n"),
    ("\n가\r\n나\r다\x01\t", "<hp:lineBreak/>가<hp:lineBreak/>나<hp:lineBreak/>다<hp:tab/>", "\n가\n나\n다\t"),
]


@pytest.mark.parametrize("edited", [False, True], ids=["created", "edited"])
@pytest.mark.parametrize(("text", "xml", "reopened"), _DISPLAY_TEXTS)
def test_link_text_writes_tabs_and_line_breaks_as_a_run_does(text: str, xml: str, reopened: str, edited: bool) -> None:
    doc = HwpxDocument.new()
    cell = doc.add_table(1, 1).cell(0, 0)
    nested = cell.add_table(1, 1).cell(0, 0)
    for paragraph in (doc.add_paragraph(""), cell.paragraphs[0], nested.paragraphs[0]):
        paragraph.add_run(text)
        link = doc.refs.add_hyperlink("https://example.com", "옛 글" if edited else text, paragraph=paragraph)
        if edited:
            link.text = text
    data = doc.to_bytes()

    with ZipFile(io.BytesIO(data)) as archive:
        section = archive.read("Contents/section0.xml").decode("utf-8")
    assert section.count(f"<hp:t>{xml}</hp:t>") == 6  # the run and the link of each paragraph
    links = HwpxDocument.open(data).refs.hyperlinks
    assert [(link.url, link.text) for link in links] == [("https://example.com", reopened)] * 3


def test_editing_a_hancom_saved_link_keeps_the_tab_of_its_text() -> None:
    doc = HwpxDocument.open(FIXTURES / "m7_toc_gold" / "hancom-native-toc-A.hwpx")
    link = doc.refs.hyperlinks[0]
    assert link.text == "1. 개요 첫 번째\t1"
    link.text = "1. 바꾼 개요\t1"
    assert HwpxDocument.open(doc.to_bytes()).refs.hyperlinks[0].text == "1. 바꾼 개요\t1"
