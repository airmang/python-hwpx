from __future__ import annotations

import io

import pytest

from hwpx.document import HwpxDocument
from hwpx.errors import HwpxValueError
from hwpx.experimental import TailLineChange, estimate_layout, tighten_tail_lines
from hwpx.tools.check import check

HEAD = ("교육지원청은 학교 현장의 행정 부담을 줄이기 위하여 공문서 작성 지원 도구를 단계적으로 보급하고 "
        "그 결과를 분기마다 점검하여 다음 해 계획에 반영하며 학교별 활용 사례를")
FILL = "가나다라마바사아"


def _document() -> HwpxDocument:
    document = HwpxDocument.new()
    for count in range(len(FILL)):
        document.add_paragraph(f"{HEAD} {FILL[:count]} 한다.")
    return document


def _lines(document: HwpxDocument) -> list[int]:
    return [len(placed.lines) for placed in estimate_layout(document).paragraphs]


def test_a_paragraph_ending_in_a_short_line_loses_it_and_the_others_are_left_alone() -> None:
    document = _document()
    before = _lines(document)
    references = [[run.char_pr_id_ref for run in paragraph.runs] for paragraph in document.paragraphs]

    changes = tighten_tail_lines(document)

    assert changes and all(isinstance(change, TailLineChange) for change in changes)
    changed = {change.paragraph: change for change in changes}
    after = _lines(document)
    for index, paragraph in enumerate(document.paragraphs):
        if index in changed:
            change = changed[index]
            assert change.tail == "한다." and 1 <= change.tightened_by <= 5
            assert (change.lines_before, change.lines_after) == (before[index], after[index]) == (3, 2)
            assert {run.letter_spacing for run in paragraph.runs} == {-change.tightened_by}
        else:
            assert after[index] == before[index]
            assert [run.char_pr_id_ref for run in paragraph.runs] == references[index]
    buffer = io.BytesIO()
    document.save(buffer)
    assert check(buffer.getvalue()).findings == ()


def test_a_tail_that_does_not_fit_within_the_limit_leaves_the_paragraph_as_it_was() -> None:
    document = _document()
    loose = {change.paragraph: change.tightened_by for change in tighten_tail_lines(_document())}
    hardest = max(loose, key=loose.__getitem__)
    assert loose[hardest] > 1

    changes = tighten_tail_lines(document, max_tighten=loose[hardest] - 1)

    assert hardest not in {change.paragraph for change in changes}
    assert [run.letter_spacing or 0 for run in document.paragraphs[hardest].runs] == [0]


def test_a_document_without_tails_is_not_changed() -> None:
    document = HwpxDocument.new()
    document.add_paragraph("짧은 문단.")
    buffer = io.BytesIO()
    document.save(buffer)

    assert tighten_tail_lines(document) == ()
    again = io.BytesIO()
    document.save(again)
    assert again.getvalue() == buffer.getvalue()


@pytest.mark.parametrize("arguments", [{"max_tail_chars": 0}, {"max_tighten": 0}, {"max_tighten": 11}, {"max_tail_chars": True}])
def test_arguments_out_of_range_are_refused(arguments: dict[str, int]) -> None:
    with pytest.raises(HwpxValueError) as caught:
        tighten_tail_lines(HwpxDocument.new(), **arguments)
    assert caught.value.code == "tail-lines-argument"
