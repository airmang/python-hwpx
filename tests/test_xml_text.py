"""The one layer that reads and edits a part's XML as text (088 S3).

The class tests compare every answer with the XML parser's reading of the same text: random text with
entities, character references, tabs and markup-like characters goes in, and a search, a replacement or
an element span must agree with what lxml reads.
"""

from __future__ import annotations

import html
import random

import pytest
from lxml import etree

from hwpx._xml_text import (
    attributes,
    clone_list_item,
    element_spans,
    escape_text,
    find_element,
    find_text,
    mark_clone,
    number_clones,
    set_attribute,
)

HP = "http://www.hancom.co.kr/hwpml/2011/paragraph"
_ALPHABET = ["a", "b", "R", "D", "&", "<", ">", '"', "'", ";", "#", "amp", "lt", "가", "나", " ", "x"]


def _encoded(text: str, rng: random.Random) -> str:
    """*text* as a file might hold it: each special character escaped one of the ways XML allows,
    ordinary characters now and then as a character reference."""

    out = []
    for character in text:
        if character == "&":
            out.append(rng.choice(["&amp;", "&#38;", "&#x26;"]))
        elif character == "<":
            out.append(rng.choice(["&lt;", "&#60;"]))
        elif character == ">":
            out.append(rng.choice([">", "&gt;"]))
        elif rng.random() < 0.1:
            out.append(f"&#{ord(character)};")
        else:
            out.append(character)
    return "".join(out)


def _section(paragraphs: list[str]) -> str:
    body = "".join(f'<hp:p id="0"><hp:run charPrIDRef="0"><hp:t>{text}</hp:t></hp:run></hp:p>' for text in paragraphs)
    return f'<hs:sec xmlns:hs="u:s" xmlns:hp="{HP}">{body}</hs:sec>'


def _texts(xml: str) -> list[str]:
    root = etree.fromstring(xml.encode())
    return [element.text or "" for element in root.iter(f"{{{HP}}}t")]


@pytest.mark.parametrize("seed", range(200))
def test_search_and_replace_agree_with_the_decoded_text(seed: int) -> None:
    rng = random.Random(seed)
    texts = ["".join(rng.choice(_ALPHABET) for _ in range(rng.randint(0, 12))) for _ in range(3)]
    xml = _section([_encoded(text, rng) for text in texts])
    assert _texts(xml) == texts
    source = rng.choice(texts) or "amp"
    a = rng.randint(0, max(len(source) - 1, 0))
    needle = source[a : a + rng.randint(1, 4)] or "&"
    hits = find_text(xml, needle)
    assert len(hits) == sum(text.count(needle) for text in texts)
    replacement = rng.choice(["", "Z", "&", "<b>", "a\tb", "x\ny"])
    edited = xml
    for start, end in reversed(hits):
        edited = edited[:start] + escape_text(replacement) + edited[end:]
    expected = [text.replace(needle, replacement) for text in texts]
    root = etree.fromstring(edited.encode())
    read = []
    for t in root.iter(f"{{{HP}}}t"):
        parts = [t.text or ""]
        for child in t:
            parts.append({"tab": "\t", "lineBreak": "\n"}[etree.QName(child).localname])
            parts.append(child.tail or "")
        read.append("".join(parts))
    assert read == expected


def test_markup_lookalikes_are_not_text_or_elements() -> None:
    xml = (
        f'<hs:sec xmlns:hs="u:s" xmlns:hp="{HP}" xmlns:x="{HP}">'
        '<!-- <hp:p><hp:t>amp</hp:t></hp:p> -->'
        '<hp:p id="1" note="a > b"><hp:run><hp:t>one<![CDATA[ amp ]]>two</hp:t></hp:run></hp:p>'
        '<?pi <hp:p>?>'
        '<x:p id="2"/>'
        '<hp:p\n id="3"><hp:run><hp:tbl><hp:tr><hp:tc><hp:subList><hp:p id="4"><hp:run><hp:t>in</hp:t>'
        "</hp:run></hp:p></hp:subList></hp:tc></hp:tr></hp:tbl></hp:run></hp:p>"
        "</hs:sec>"
    )
    spans = element_spans(xml, "p")
    assert [attributes(xml[a:b])["id"] for a, b in spans] == ["1", "2", "3", "4"]
    outer = element_spans(xml, "p", outermost=True)
    assert [attributes(xml[a:b])["id"] for a, b in outer] == ["1", "2", "3"]
    assert find_text(xml, "amp") == []
    assert len(find_text(xml, "one")) == 1 and len(find_text(xml, "in")) == 1


def test_a_definition_is_copied_whatever_its_form() -> None:
    header = (
        '<hh:head xmlns:hh="u:h"><hh:charProperties itemCnt="3">'
        '<hh:charPr id="0" height="1000"><hh:italic/></hh:charPr>'
        '<hh:charPr textColor="#000000" id="1"/>'
        '<hh:charPr id="2" height="900"><hh:bold/></hh:charPr>'
        "</hh:charProperties></hh:head>"
    )

    def taller(copy: str) -> str:
        end = copy.index(">") + 1
        start = copy[:end]
        return set_attribute(start, "height", "500") + copy[end:]

    out, new_id = clone_list_item(header, "charProperties", "charPr", "1", taller)
    assert new_id == "3"
    root = etree.fromstring(out.encode())
    items = root.find("{u:h}charProperties")
    assert items.get("itemCnt") == "4"
    copy = items[-1]
    assert (copy.get("id"), copy.get("height"), copy.get("textColor"), len(copy)) == ("3", "500", "#000000", 0)
    assert [item.get("id") for item in items] == ["0", "1", "2", "3"]
    with pytest.raises(KeyError):
        clone_list_item(header, "charProperties", "charPr", "9", taller)


def test_attributes_are_read_and_set_in_any_order() -> None:
    tag = '<hh:charPr height="1000" id="5" note="x &amp; y">'
    assert attributes(tag) == {"height": "1000", "id": "5", "note": "x & y"}
    assert set_attribute(tag, "id", "6") == '<hh:charPr height="1000" id="6" note="x &amp; y">'
    assert set_attribute("<a/>", "b", '1"') == '<a b="1&quot;"/>'
    assert find_element('<r><c id="1"/><c id="10">x</c></r>', "c", attribute=("id", "10")) is not None


def test_a_copy_takes_fresh_numbers_for_what_it_must_not_share() -> None:
    paragraph = (
        '<hp:p id="0"><hp:run><hp:ctrl><hp:fieldBegin id="7" type="HYPERLINK" fieldid="9"/></hp:ctrl>'
        '<hp:t>x</hp:t><hp:ctrl><hp:fieldEnd beginIDRef="7" fieldid="9"/></hp:ctrl>'
        '<hp:equation id="11" zOrder="3" instid="12"/></hp:run></hp:p>'
        '<hp:p id="0"><hp:run><hp:t>y</hp:t></hp:run></hp:p>'
    )
    context = paragraph
    copy = number_clones(mark_clone(paragraph, paragraphs=True), context)
    begin = [attributes(t) for t in _starts(copy, "fieldBegin")][0]
    end = [attributes(t) for t in _starts(copy, "fieldEnd")][0]
    equation = [attributes(t) for t in _starts(copy, "equation")][0]
    paragraph_ids = [attributes(t)["id"] for t in _starts(copy, "p")]
    assert begin["id"] == end["beginIDRef"] and begin["id"] != "7" and begin["fieldid"] == "9"
    assert equation["id"] not in ("11", "12") and equation["instid"] not in ("11", "12")
    assert int(equation["zOrder"]) > 3
    assert len(set(paragraph_ids)) == 2 and "0" not in paragraph_ids
    used = {"7", "11", "12", begin["id"], equation["id"], equation["instid"], *paragraph_ids}
    assert len(used) == 8  # three kept by the original, five fresh


def _starts(xml: str, local: str) -> list[str]:
    return [xml[a:b][: xml[a:b].index(">") + 1] for a, b in element_spans(xml, local)]


def test_escape_text_writes_tabs_and_line_breaks_as_elements() -> None:
    assert escape_text("a\tb\r\nc<&") == "a<hp:tab/>b<hp:lineBreak/>c&lt;&amp;"
    assert html.unescape(escape_text("plain")) == "plain"
