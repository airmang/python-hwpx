# SPDX-License-Identifier: Apache-2.0
"""``set_footer(text=..., keep_page_number=True)`` changes the words and keeps the page number (#811).

``set_footer(text=)`` replaces the whole footer, the page number with it, and warns: that stays the
default (the tests in ``test_page_header_footer_replace.py``). Asked to keep it, the page number controls
the footer held -- Hancom's own, or ``set_page_number``'s -- stay as they were, after the new text.
"""

from __future__ import annotations

import io
import warnings
from pathlib import Path

import pytest

from hwpx import HwpxDocument, validate_package
from hwpx.errors import HwpxTypeError, HwpxValueError

HP = "{http://www.hancom.co.kr/hwpml/2011/paragraph}"
FIXTURES = Path(__file__).parent / "fixtures" / "hancom_saved"


def _footer(doc: HwpxDocument):
    (footer,) = [node for node in doc.sections[0].element.iter(f"{HP}footer")]
    return footer


def _numbers(footer) -> list[tuple[str, str | None]]:
    return [(node.tag.rsplit("}", 1)[1], node.get("numType")) for node in footer.iter()
            if node.tag in (f"{HP}autoNum", f"{HP}pageNum")]


def _text(footer) -> str:
    return "".join(node.text or "" for node in footer.iter(f"{HP}t"))


def _reopened(doc: HwpxDocument) -> HwpxDocument:
    data = doc.to_bytes()
    assert validate_package(io.BytesIO(data)).ok
    return HwpxDocument.open(io.BytesIO(data))


def test_the_page_number_set_page_number_wrote_stays_without_a_warning() -> None:
    doc = HwpxDocument.new()
    doc.page.set_page_number(prefix="- ", format="page/total")
    before = _numbers(_footer(doc))

    with warnings.catch_warnings():
        warnings.simplefilter("error")
        doc.page.set_footer(text="대외비 ", keep_page_number=True)

    footer = _footer(_reopened(doc))
    assert _numbers(footer) == before == [("autoNum", "PAGE"), ("pageNum", None), ("autoNum", "TOTAL_PAGE")]
    assert _text(footer) == "대외비 /"


def test_the_page_number_hancom_wrote_stays_in_its_alignment() -> None:
    doc = HwpxDocument.open(FIXTURES / "new_page_number_largest_kept.hwpx")
    paragraph = next(_footer(doc).iter(f"{HP}p"))
    shape = paragraph.get("paraPrIDRef")

    doc.page.set_footer(text="바뀐 꼬리말 ", section=0, keep_page_number=True)

    footer = _footer(_reopened(doc))
    assert _numbers(footer) == [("autoNum", "PAGE"), ("pageNum", None)]
    assert _text(footer) == "바뀐 꼬리말 "
    assert next(footer.iter(f"{HP}p")).get("paraPrIDRef") == shape


def test_a_header_keeps_its_page_number_too() -> None:
    doc = HwpxDocument.new()
    doc.page.set_page_number(target="header")

    doc.page.set_header(text="머리 ", keep_page_number=True)

    (header,) = list(doc.sections[0].element.iter(f"{HP}header"))
    assert _numbers(header)[0] == ("autoNum", "PAGE")
    assert _text(header) == "머리 "


def test_without_a_page_number_it_writes_the_text() -> None:
    doc = HwpxDocument.new()
    doc.page.set_footer(text="첫 문구")

    doc.page.set_footer(text="둘째 문구", keep_page_number=True)

    assert _numbers(_footer(doc)) == []
    assert _text(_footer(doc)) == "둘째 문구"


def test_the_default_still_replaces_the_page_number_and_warns() -> None:
    doc = HwpxDocument.new()
    doc.page.set_page_number()

    with pytest.warns(UserWarning, match="keep_page_number=True"):
        doc.page.set_footer(text="대외비")

    assert _numbers(_footer(doc)) == []


def test_content_with_keep_page_number_is_refused_before_anything_changes() -> None:
    doc = HwpxDocument.new()
    doc.page.set_page_number()
    before = doc.to_bytes()

    with pytest.raises(HwpxValueError) as caught:
        doc.page.set_footer(content=[{"text": "글"}], keep_page_number=True)
    assert caught.value.code == "page-argument-conflict"
    with pytest.raises(HwpxTypeError):
        doc.page.set_footer(text="글", keep_page_number="yes")  # type: ignore[arg-type]

    assert doc.to_bytes() == before
