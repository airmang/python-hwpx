# SPDX-License-Identifier: Apache-2.0
"""``paragraph.add_auto_number`` -- 쪽 번호·전체 쪽 수를 문단 글 사이에 넣는다.

꼬리말 "(전체 N쪽 중 M쪽)"의 N을 글자로 적으면 쪽수가 정해진 뒤(한/글 렌더)에만 맞는다. 한/글이 스스로
세는 ``hp:autoNum numType="TOTAL_PAGE"``를 글 사이에 두면 어느 쪽에서든 맞다. 한/글이 저장한 시험지 양식
(``tests/fixtures/exam/A_form.hwpx``)의 꼬리말이 쓰는 꼴(``hp:ctrl/hp:autoNum`` + ``hp:autoNumFormat``)과 같다.
"""
from __future__ import annotations

import io
import re
import zipfile
from pathlib import Path

import pytest

from hwpx import HwpxDocument
from hwpx.errors import HwpxValueError

_HP = "{http://www.hancom.co.kr/hwpml/2011/paragraph}"
_EXAM_FORM = Path(__file__).parent / "fixtures" / "exam" / "A_form.hwpx"


def _local(node) -> str:
    return node.tag.rsplit("}", 1)[-1]


def _pieces(paragraph) -> list[tuple[str, str]]:
    """문단의 run 자식 차례: (``t``, 글) 또는 (``autoNum``, numType)."""
    out: list[tuple[str, str]] = []
    for run in paragraph.element.iter(f"{_HP}run"):
        for child in run:
            if _local(child) == "t" and child.text:
                out.append(("t", child.text))
            elif _local(child) == "ctrl":
                for node in child:
                    if _local(node) == "autoNum":
                        out.append(("autoNum", node.get("numType")))
    return out


def _footer_paragraph(document: HwpxDocument):
    document.page.set_footer(text="과목 1학년 (1쪽 중 2쪽)")
    footer = document.page.footers()[0]
    return footer.paragraphs[0]


def test_total_page_in_the_middle_of_text_is_one_run_as_hancom_writes_it() -> None:
    document = HwpxDocument.new()
    paragraph = document.add_paragraph("과목 (쪽 중 쪽)")

    total = paragraph.add_auto_number("TOTAL_PAGE", offset=4)
    page = paragraph.add_auto_number(offset=8)

    assert paragraph.text == "과목 (쪽 중 쪽)"  # 자동 번호는 글자 수에 들지 않는다
    assert _pieces(paragraph) == [
        ("t", "과목 ("), ("autoNum", "TOTAL_PAGE"), ("t", "쪽 중 "), ("autoNum", "PAGE"), ("t", "쪽)"),
    ]
    assert (total.kind, total.format_type, total.paragraph) == ("TOTAL_PAGE", "DIGIT", paragraph)
    assert page.kind == "PAGE"


def test_the_number_takes_the_character_shape_of_the_text_it_lands_in() -> None:
    document = HwpxDocument.new()
    paragraph = document.add_paragraph("앞 ")
    bold = paragraph.add_run("굵은 글", bold=True)

    number = paragraph.add_auto_number("TOTAL_PAGE", offset=4)

    run = next(r for r in paragraph.element.iter(f"{_HP}run") if r.find(f"{_HP}ctrl/{_HP}autoNum") is not None)
    assert run is bold.element  # 새 run을 만들지 않고 그 글의 run 안에 선다
    assert run.get("charPrIDRef") == bold.char_pr_id_ref
    assert number.kind == "TOTAL_PAGE"


def test_matches_the_auto_number_a_hancom_saved_footer_holds() -> None:
    """한/글이 저장한 양식의 TOTAL_PAGE와 같은 요소(``num`` 속성 값은 한/글이 다시 센다)."""
    with zipfile.ZipFile(_EXAM_FORM) as archive:
        xml = archive.read("Contents/section0.xml").decode("utf-8")
    gold = re.search(r'<hp:autoNum num="\d+" numType="TOTAL_PAGE">.*?</hp:autoNum>', xml).group(0)
    gold = re.sub(r'num="\d+"', 'num="1"', gold, count=1)

    document = HwpxDocument.new()
    document.add_paragraph("전체 쪽").add_auto_number("TOTAL_PAGE", offset=3)
    with zipfile.ZipFile(io.BytesIO(document.to_bytes())) as archive:
        ours = archive.read("Contents/section0.xml").decode("utf-8")

    assert gold in ours


def test_in_a_footer_it_reads_back_and_the_file_is_valid(tmp_path) -> None:
    document = HwpxDocument.new()
    paragraph = _footer_paragraph(document)
    start = paragraph.text.index("1쪽 중")

    paragraph.delete_range(start, start + 1)  # 글자로 적힌 전체 쪽수
    paragraph.add_auto_number("TOTAL_PAGE", offset=start)
    path = tmp_path / "footer.hwpx"
    document.save(path)

    back = HwpxDocument.open(path)
    assert back.validate().ok
    kinds = [number.kind for number in back.page.auto_numbers()]
    assert kinds.count("TOTAL_PAGE") == 1
    footer = back.page.footers()[0].paragraphs[0]
    assert footer.text == "과목 1학년 (쪽 중 2쪽)"
    assert ("autoNum", "TOTAL_PAGE") in _pieces(footer)


def test_at_the_end_and_in_an_empty_paragraph() -> None:
    document = HwpxDocument.new()
    paragraph = document.add_paragraph("쪽 ")
    paragraph.add_auto_number()
    empty = document.add_paragraph("")
    empty.add_auto_number("total_page", format_type="ROMAN_SMALL")

    assert _pieces(paragraph)[-1] == ("autoNum", "PAGE")
    assert _pieces(empty) == [("autoNum", "TOTAL_PAGE")]
    fmt = next(empty.element.iter(f"{_HP}autoNumFormat"))
    assert fmt.get("type") == "ROMAN_SMALL"


@pytest.mark.parametrize("kind", ["FOOTNOTE", "TABLE", "", "page/total"])
def test_other_counts_are_refused_and_nothing_is_written(kind: str) -> None:
    document = HwpxDocument.new()
    paragraph = document.add_paragraph("글")
    before = len(list(paragraph.element.iter()))

    with pytest.raises(HwpxValueError) as excinfo:
        paragraph.add_auto_number(kind)

    assert excinfo.value.code == "paragraph-auto-number-kind-invalid"
    assert len(list(paragraph.element.iter())) == before


def test_a_bad_format_or_offset_writes_nothing() -> None:
    document = HwpxDocument.new()
    paragraph = document.add_paragraph("글")
    before = len(list(paragraph.element.iter()))

    with pytest.raises(HwpxValueError) as excinfo:
        paragraph.add_auto_number(format_type="NOT_A_FORMAT")
    assert excinfo.value.code == "style-number-format-invalid"
    with pytest.raises(HwpxValueError):
        paragraph.add_auto_number(offset=99)

    assert len(list(paragraph.element.iter())) == before
