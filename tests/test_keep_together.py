from __future__ import annotations

import io
import zipfile

import pytest

from hwpx.document import HwpxDocument
from hwpx.experimental import keep_together

NB = "\u00a0"


@pytest.mark.parametrize(
    ("text", "kept"),
    [
        ("2026. 12. 31.까지", f"2026.{NB}12.{NB}31.까지"),
        ("2. 23.(화) 14:00", f"2.{NB}23.(화) 14:00"),
        ("월 100만 원을 지원", f"월 100만{NB}원을 지원"),
        ("1,068백만 원", f"1,068백만{NB}원"),
        ("참가자 18 명, 6 개월", f"참가자 18{NB}명, 6{NB}개월"),
        ("(Kim, 2026) and (Lee, 2025b)", f"(Kim,{NB}2026) and (Lee,{NB}2025b)"),
    ],
)
def test_a_date_an_amount_and_a_citation_are_kept_on_one_line(text: str, kept: str) -> None:
    assert keep_together(text) == kept
    assert keep_together(kept) == kept  # doing it again changes nothing


@pytest.mark.parametrize("text", ["", "회의 개요", "천 원짜리가 아니라 만 명", "1. 개요", "v1.2. 3번", "값 3, 4 또는 5"])
def test_other_text_comes_back_as_it_was(text: str) -> None:
    assert keep_together(text) == text


def test_written_expanded_the_no_break_space_is_an_nbspace_element() -> None:
    # Hancom 2024 draws hp:nbSpace as wide as a space, and a U+00A0 character narrower (issue 1027)
    document = HwpxDocument.new()
    document.add_paragraph("").add_run(keep_together("2026. 12. 31."), expand_special_characters=True)
    buffer = io.BytesIO()
    document.save(buffer)
    document.close()
    section = zipfile.ZipFile(buffer).read("Contents/section0.xml").decode("utf-8")

    assert section.count("nbSpace") == 2 and NB not in section
