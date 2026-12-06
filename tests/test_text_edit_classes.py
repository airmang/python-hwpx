"""The byte-preserving editors read XML text the same way (088 S3).

Each test sends one kind of input to every editor that meets it:

* text holding characters XML escapes: a search finds the decoded text and only that;
* definitions written as XML allows but not as Hancom usually writes them (a self-closing ``charPr``,
  attributes in another order): copying one gives one well-formed definition and a right ``itemCnt``;
* a copy of content with fields and objects: nothing it holds shares a number with the document;
* paragraphs in comments, self-closing paragraphs and another prefix: a paragraph index means the same
  paragraph to every editor.
"""

from __future__ import annotations

import collections
import io
import re
import zipfile

import pytest
from lxml import etree

from hwpx import HwpxDocument
from hwpx.body_patch import apply_body_ops, direct_paragraph_spans
from hwpx.patch import replace_package_text
from hwpx.table_patch import fill_cells

HH = "http://www.hancom.co.kr/hwpml/2011/head"


def _bytes(document: HwpxDocument) -> bytes:
    buffer = io.BytesIO()
    document.save(buffer)
    return buffer.getvalue()


def _part(data: bytes, name: str) -> str:
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        return archive.read(name).decode("utf-8")


def _with_part(data: bytes, name: str, text: str) -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(data)) as source, zipfile.ZipFile(out, "w") as target:
        for info in source.infolist():
            target.writestr(info, text.encode("utf-8") if info.filename == name else source.read(info))
    return out.getvalue()


def _texts(data: bytes) -> str:
    root = etree.fromstring(_part(data, "Contents/section0.xml").encode())
    return "|".join(t.text or "" for t in root.iter("{*}t"))


# --------------------------------------------------------------------------- #
# Decoded text
# --------------------------------------------------------------------------- #
def _escaped_document() -> bytes:
    document = HwpxDocument.new()
    document.add_paragraph("R&D <보기> \"q\"")
    document.add_paragraph("second")
    return _bytes(document)


SEARCHES = {
    "replace_text": lambda data, find: apply_body_ops(data, [{"op": "replace_text", "find": find, "replace": "X"}]),
    "restyle_text": lambda data, find: apply_body_ops(
        data, [{"op": "restyle_text", "find": find, "text_color": "#FF0000"}]
    ),
    "replace_package_text": lambda data, find: replace_package_text(data, {find: "X"}),
}


@pytest.mark.parametrize("editor", sorted(SEARCHES))
@pytest.mark.parametrize("find", ["R&D", "<보기>", '"q"'])
def test_every_editor_finds_the_decoded_text(editor: str, find: str) -> None:
    result = SEARCHES[editor](_escaped_document(), find)
    data = result.data if hasattr(result, "data") else result.output_bytes
    changed = data != _escaped_document() if editor != "replace_text" else find not in _texts(data)
    assert changed, f"{editor} did not find {find!r}"
    etree.fromstring(_part(data, "Contents/section0.xml").encode())


@pytest.mark.parametrize("editor", ["replace_text", "restyle_text"])
@pytest.mark.parametrize("find", ["amp", "lt;", "&amp;", "gt"])
def test_no_editor_finds_the_escape_itself(editor: str, find: str) -> None:
    result = SEARCHES[editor](_escaped_document(), find)
    assert not result.ok
    assert _texts(result.data) == _texts(_escaped_document())


# --------------------------------------------------------------------------- #
# Definitions in any form XML allows
# --------------------------------------------------------------------------- #
def _self_closing_char_pr(data: bytes, char_pr: str) -> bytes:
    """*data* with charPr *char_pr* written self-closing, ``height`` before ``id``."""

    header = _part(data, "Contents/header.xml")
    match = re.search(r'<hh:charPr id="' + char_pr + r'"[^>]*>.*?</hh:charPr>', header, re.S)
    assert match is not None
    attrs = dict(re.findall(r'(\w+)="([^"]*)"', match.group(0)[: match.group(0).index(">")]))
    ordered = [("height", attrs.pop("height"))] + list(attrs.items())
    element = "<hh:charPr " + " ".join(f'{k}="{v}"' for k, v in ordered) + "/>"
    return _with_part(data, "Contents/header.xml", header[: match.start()] + element + header[match.end():])


def _header_is_sound(data: bytes) -> None:
    root = etree.fromstring(_part(data, "Contents/header.xml").encode())
    properties = root.find(f".//{{{HH}}}charProperties")
    ids = [item.get("id") for item in properties]
    assert len(ids) == len(set(ids)), collections.Counter(ids)
    assert int(properties.get("itemCnt")) == len(ids)


def test_a_self_closing_char_pr_is_copied_when_text_is_restyled() -> None:
    data = _self_closing_char_pr(_escaped_document(), "0")
    result = apply_body_ops(data, [{"op": "restyle_text", "find": "second", "text_color": "#FF0000"}])
    assert result.ok, result.skipped
    _header_is_sound(result.data)


def test_a_self_closing_char_pr_is_copied_when_a_cell_font_shrinks() -> None:
    document = HwpxDocument.new()
    document.add_paragraph("x")
    document.add_table(1, 1)
    data = _self_closing_char_pr(_bytes(document), "0")
    result = fill_cells(
        data, [{"table_index": 0, "row": 0, "col": 0, "text": "가나다라마바사아자차" * 6}], fit_max_lines=1, min_font_pt=4
    )
    assert result.applied
    _header_is_sound(result.data)


# --------------------------------------------------------------------------- #
# Copies take fresh numbers
# --------------------------------------------------------------------------- #
_NUMBERED = re.compile(r'<hp:(fieldBegin|equation|pic|p)\b[^>]*?\s(id|instid)="(\d+)"')


def test_a_copied_paragraph_shares_no_number_with_the_document() -> None:
    document = HwpxDocument.new()
    document.add_paragraph("first")
    document.add_paragraph("see ").add_hyperlink("https://example.com", "link")
    document.add_paragraph("eq ").add_equation("a+b")
    data = _bytes(document)
    result = apply_body_ops(
        data,
        [
            {"op": "insert_paragraph_by_clone", "ref_index": 1, "count": 2},
            {"op": "insert_paragraph_by_clone", "ref_index": 4, "count": 1},
        ],
    )
    assert result.ok, result.skipped
    section = _part(result.data, "Contents/section0.xml")
    numbers = collections.Counter((kind, attr, value) for kind, attr, value in _NUMBERED.findall(section) if kind != "p")
    assert all(count == 1 for count in numbers.values()), numbers
    begins = re.findall(r'<hp:fieldBegin\b[^>]*?\sid="(\d+)"', section)
    ends = re.findall(r'<hp:fieldEnd\b[^>]*?\sbeginIDRef="(\d+)"', section)
    assert sorted(begins) == sorted(ends) and len(set(begins)) == 3
    paragraph_ids = [value for kind, _attr, value in _NUMBERED.findall(section) if kind == "p" and value != "0"]
    assert len(paragraph_ids) == len(set(paragraph_ids))


# --------------------------------------------------------------------------- #
# A paragraph index means one paragraph
# --------------------------------------------------------------------------- #
def test_paragraphs_are_counted_as_xml_has_them() -> None:
    document = HwpxDocument.new()
    for text in ("zero", "one", "two"):
        document.add_paragraph(text)
    section = _part(_bytes(document), "Contents/section0.xml")
    first = section.index("<hp:p ", section.index("<hp:t>zero</hp:t>") - 400)
    section = section[:first] + '<!-- <hp:p id="9"><hp:run><hp:t>not a paragraph</hp:t></hp:run></hp:p> -->' + section[first:]
    spans = direct_paragraph_spans(section)
    texts = [re.sub(r"<[^>]+>", "", section[a:b]) for a, b in spans]
    assert not any("not a paragraph" in text for text in texts)
    data = _with_part(_bytes(document), "Contents/section0.xml", section)
    index = next(i for i, text in enumerate(texts) if text.endswith("one"))
    result = apply_body_ops(data, [{"op": "delete_paragraph", "index": index}])
    assert result.ok, result.skipped
    after = _texts(result.data)
    assert "one" not in after.split("|") and "zero" in after and "two" in after
