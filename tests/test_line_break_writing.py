"""A line break typed into text ("\\n", "\\r\\n" or "\\r") is written as an
``hp:lineBreak`` inside ``hp:t``, the element Hancom writes for it.
"""

from __future__ import annotations

import io
import re
import zipfile
from pathlib import Path

import pytest

from hwpx import HwpxDocument
from hwpx.body_patch import apply_body_ops
from hwpx.errors import HwpxError
from hwpx.patch import paragraph_patch


def _text_nodes(data: bytes) -> list[str]:
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        xml = archive.read("Contents/section0.xml").decode("utf-8")
    return re.findall(r"<hp:t(?:\s[^>]*)?>(.*?)</hp:t>", xml, re.S)


def _assert_no_raw_break(data: bytes) -> None:
    assert not [node for node in _text_nodes(data) if "\n" in node or "\r" in node or "&#13;" in node]


@pytest.mark.parametrize("line_break", ["\n", "\r\n", "\r"])
def test_add_paragraph_writes_a_line_break_as_an_element(line_break: str) -> None:
    doc = HwpxDocument.new(empty_first_line=True)
    doc.add_paragraph(f"첫 줄{line_break}둘째 줄\t끝")
    data = doc.to_bytes()

    _assert_no_raw_break(data)
    assert "첫 줄<hp:lineBreak/>둘째 줄<hp:tab/>끝" in _text_nodes(data)
    assert HwpxDocument.open(data).paragraphs[1].text == "첫 줄\n둘째 줄\t끝"


def test_setting_paragraph_text_writes_a_line_break_as_an_element() -> None:
    doc = HwpxDocument.new(empty_first_line=True)
    paragraph = doc.add_paragraph("원래")
    paragraph.text = "가\n나"
    data = doc.to_bytes()

    _assert_no_raw_break(data)
    assert "가<hp:lineBreak/>나" in _text_nodes(data)


def test_add_run_writes_a_line_break_as_an_element() -> None:
    doc = HwpxDocument.new(empty_first_line=True)
    doc.add_paragraph("").add_run("앞\n뒤")
    data = doc.to_bytes()

    _assert_no_raw_break(data)
    assert "앞<hp:lineBreak/>뒤" in _text_nodes(data)


@pytest.mark.parametrize("line_break", ["\n", "\r\n", "\r"])
def test_cell_text_writes_a_line_break_as_an_element(line_break: str) -> None:
    doc = HwpxDocument.new(empty_first_line=True)
    table = doc.add_table(1, 1)
    table.cell(0, 0).text = f"칸{line_break}둘"
    data = doc.to_bytes()

    _assert_no_raw_break(data)
    assert "칸<hp:lineBreak/>둘" in _text_nodes(data)
    assert HwpxDocument.open(data).tables.all[0].cell(0, 0).text == "칸\n둘"


@pytest.mark.parametrize("line_break", ["\n", "\r\n", "\r"])
def test_set_cell_text_writes_a_line_break_as_an_element(line_break: str) -> None:
    doc = HwpxDocument.new(empty_first_line=True)
    table = doc.add_table(1, 1)
    table.set_cell_text(0, 0, f"칸{line_break}둘")

    assert table.cell(0, 0).text == "칸\n둘"
    assert "칸<hp:lineBreak/>둘" in _text_nodes(doc.to_bytes())


@pytest.mark.parametrize("line_break", ["\n", "\r\n", "\r"])
def test_a_cell_split_into_paragraphs_starts_one_at_each_line_break(line_break: str) -> None:
    doc = HwpxDocument.new(empty_first_line=True)
    cell = doc.add_table(1, 1).cell(0, 0)
    cell.set_text(f"칸{line_break}둘", split_paragraphs=True)

    assert [paragraph.text for paragraph in cell.paragraphs] == ["칸", "둘"]
    _assert_no_raw_break(doc.to_bytes())


@pytest.mark.parametrize("line_break", ["\n", "\r\n", "\r"])
def test_a_paragraph_holding_a_link_writes_a_line_break_as_an_element(line_break: str) -> None:
    # The text of a paragraph that holds a field goes through the same cleaning as a cell's.
    doc = HwpxDocument.new(empty_first_line=True)
    paragraph = doc.add_paragraph("앞 ")
    paragraph.add_hyperlink("https://example.com", "링크")
    paragraph.text = f"가{line_break}나 링크"
    data = doc.to_bytes()

    _assert_no_raw_break(data)
    reopened = HwpxDocument.open(data).paragraphs[1]
    assert reopened.text == "가\n나 링크"
    assert len(reopened.element.findall(".//{*}fieldBegin")) == 1


_HANCOM_TABLE = Path(__file__).parent / "fixtures" / "hancom_saved" / "pages_cell_column_settings.hwpx"


def test_a_lone_carriage_return_in_a_hancom_cell_writes_what_a_newline_writes() -> None:
    # Hancom keeps a line break typed in a cell as hp:lineBreak inside hp:t: this file holds 20.
    source = _HANCOM_TABLE.read_bytes()
    assert sum("<hp:lineBreak/>" in node for node in _text_nodes(source)) == 20

    def written(text: str) -> bytes:
        document = HwpxDocument.open(source, seed=7)
        document.tables.all[0].cell(0, 0).text = text
        return document.to_bytes()

    newline = written("가\n나")
    assert written("가\r나") == newline  # the whole file: nothing else differs from the edit made with "\n"
    assert written("가\r\n나") == newline
    assert "가<hp:lineBreak/>나" in _text_nodes(newline)
    assert HwpxDocument.open(newline).tables.all[0].cell(0, 0).text == "가\n나"


@pytest.mark.parametrize("line_break", ["\n", "\r\n", "\r"])
def test_a_cell_whose_field_cannot_be_split_refuses_each_line_break_form(line_break: str) -> None:
    # A field runs across this Hancom-saved cell, so its text cannot be split into paragraphs. A lone "\r"
    # used to be dropped before the split, and the call went through with the two lines joined.
    document = HwpxDocument.open(_HANCOM_TABLE.with_name("form_fields_spanning_after.hwpx").read_bytes())
    cell = document.tables.all[0].cell(0, 0)
    with pytest.raises(HwpxError) as refused:
        cell.set_text(f"가{line_break}나", split_paragraphs=True)
    assert refused.value.code == "ref-text-range-unsupported"


def _doc_bytes() -> bytes:
    doc = HwpxDocument.new(empty_first_line=True)
    doc.add_paragraph("원래 문단")
    return doc.to_bytes()


def test_paragraph_patch_writes_a_line_break_as_an_element() -> None:
    result = paragraph_patch(_doc_bytes(), [{"paragraph_index": 1, "text": "가\r\n나"}])

    _assert_no_raw_break(result.data)
    assert "가<hp:lineBreak/>나" in _text_nodes(result.data)


def test_body_ops_replace_text_writes_a_line_break_as_an_element() -> None:
    result = apply_body_ops(_doc_bytes(), [{"op": "replace_text", "find": "원래", "replace": "가\n나", "count": 1}])

    _assert_no_raw_break(result.data)
    assert any("가<hp:lineBreak/>나" in node for node in _text_nodes(result.data))


# The same text through both add_run paths (#563): expand_special_characters
# only adds the special-space atoms; tabs and every typed line break stay.
_ADD_RUN_CASES = [
    ("가\t나", "가<hp:tab/>나", "가\t나"),
    ("가\n나", "가<hp:lineBreak/>나", "가\n나"),
    ("가\r\n나", "가<hp:lineBreak/>나", "가\n나"),
    ("가\r나", "가<hp:lineBreak/>나", "가\n나"),
    (
        "가\t나\r\n다\r라\n마",
        "가<hp:tab/>나<hp:lineBreak/>다<hp:lineBreak/>라<hp:lineBreak/>마",
        "가\t나\n다\n라\n마",
    ),
    ("\r\r\n\t", "<hp:lineBreak/><hp:lineBreak/><hp:tab/>", "\n\n\t"),
]


@pytest.mark.parametrize("expand", [False, True], ids=["literal", "expand"])
@pytest.mark.parametrize(("text", "xml", "reopened"), _ADD_RUN_CASES)
def test_add_run_keeps_tabs_and_line_breaks_either_way(text: str, xml: str, reopened: str, expand: bool) -> None:
    doc = HwpxDocument.new(empty_first_line=True)
    doc.add_paragraph("").add_run(text, expand_special_characters=expand)
    data = doc.to_bytes()

    _assert_no_raw_break(data)
    assert xml in _text_nodes(data)
    assert HwpxDocument.open(data).paragraphs[1].text == reopened


@pytest.mark.parametrize(
    ("expand", "xml"),
    [
        (False, "가 나<hp:tab/>다　라<hp:lineBreak/>마"),
        (True, "가<hp:nbSpace/>나<hp:tab/>다<hp:fwSpace/>라<hp:lineBreak/>마"),
    ],
    ids=["literal", "expand"],
)
def test_add_run_special_spaces_beside_tabs_and_line_breaks(expand: bool, xml: str) -> None:
    doc = HwpxDocument.new(empty_first_line=True)
    doc.add_paragraph("").add_run("가 나\t다　라\r마", expand_special_characters=expand)
    data = doc.to_bytes()

    assert xml in _text_nodes(data)
    assert HwpxDocument.open(data).paragraphs[1].text == "가 나\t다　라\n마"


# Find-and-replace and partial edits write the same elements as the setters
# (2026-11 audit ENG-05: they left "\n" as a character inside hp:t, and
# set_text_preserving_runs dropped the tab).
_VALUE = "가\n나\t다"
_WRITTEN = "가<hp:lineBreak/>나<hp:tab/>다"


def _replaced(edit) -> bytes:
    doc = HwpxDocument.new(empty_first_line=True)
    doc.add_paragraph("앞 원래 뒤")
    edit(doc)
    return doc.to_bytes()


def _model_text(doc: HwpxDocument) -> None:
    paragraph = doc.paragraphs[1]
    model = paragraph.to_model()
    model.runs[0].text_spans[0].text = f"앞 {_VALUE} 뒤"
    paragraph.apply_model(model)


def _run_model_text(doc: HwpxDocument) -> None:
    run = doc.paragraphs[1].runs[0]
    model = run.to_model()
    model.text_spans[0].text = f"앞 {_VALUE} 뒤"
    run.apply_model(model)


@pytest.mark.parametrize(
    "edit",
    [
        lambda doc: doc.paragraphs[1].runs[0].replace_text("원래", _VALUE),
        lambda doc: doc.text.replace("원래", _VALUE),
        lambda doc: doc.text.replace("원래", _VALUE, everywhere=True),
        lambda doc: doc.text.replace("원래", _VALUE),
        lambda doc: doc.paragraphs[1].set_text_preserving_runs(f"앞 {_VALUE} 뒤"),
        _model_text,
        _run_model_text,
    ],
    ids=[
        "run.replace_text",
        "text.replace",
        "text.replace-everywhere",
        "replace_text_in_runs",
        "set_text_preserving_runs",
        "paragraph.apply_model",
        "run.apply_model",
    ],
)
def test_replace_and_partial_edits_write_breaks_and_tabs_as_elements(edit, recwarn) -> None:
    data = _replaced(edit)

    _assert_no_raw_break(data)
    assert not [node for node in _text_nodes(data) if "\t" in node]
    assert f"앞 {_WRITTEN} 뒤" in _text_nodes(data)
    assert HwpxDocument.open(data).paragraphs[1].text == f"앞 {_VALUE} 뒤"


def test_replace_keeps_the_marks_around_the_match_in_place() -> None:
    doc = HwpxDocument.new(empty_first_line=True)
    paragraph = doc.add_paragraph("")
    paragraph.add_run("하나\t둘 원래 셋\n넷")

    assert paragraph.runs[-1].replace_text("원래", "A\r\nB") == 1
    data = doc.to_bytes()

    assert "하나<hp:tab/>둘 A<hp:lineBreak/>B 셋<hp:lineBreak/>넷" in _text_nodes(data)


def test_replace_across_runs_writes_a_line_break_where_the_match_ended() -> None:
    doc = HwpxDocument.new(empty_first_line=True)
    paragraph = doc.add_paragraph("")
    paragraph.add_run("앞 원")
    bold = doc.styles.ensure_run(bold=True)
    paragraph.add_run("래 뒤", char_pr_id_ref=bold)

    assert doc.text.replace("원래", "가\n나다", everywhere=True) == 1
    data = doc.to_bytes()

    _assert_no_raw_break(data)
    assert HwpxDocument.open(data).paragraphs[1].text == "앞 가\n나다 뒤"


@pytest.mark.parametrize("replacement", ["", "새", "새 글", "둘\n줄", "탭\t글"])
def test_set_text_preserving_runs_puts_the_new_text_where_the_old_text_was(replacement: str) -> None:
    """A change in the middle of a stretch between two breaks went to the front of the ``hp:t``."""
    before = "첫 줄\n둘째 줄\t끝\n"
    for start in range(len(before) + 1):
        for end in range(start, len(before) + 1):
            doc = HwpxDocument.new(empty_first_line=True)
            paragraph = doc.add_paragraph(before)
            after = before[:start] + replacement + before[end:]
            paragraph.set_text_preserving_runs(after)
            assert paragraph.text == after, (start, end)
    data = doc.to_bytes()
    _assert_no_raw_break(data)
    assert HwpxDocument.open(data).paragraphs[1].text == after


def test_set_text_preserving_runs_keeps_the_breaks_around_a_change_in_the_middle() -> None:
    doc = HwpxDocument.new(empty_first_line=True)
    paragraph = doc.add_paragraph("가\n담당: 학생A 선생님\n나")
    paragraph.set_text_preserving_runs("가\n담당: 정다은 선생님\n나")

    assert "가<hp:lineBreak/>담당: 정다은 선생님<hp:lineBreak/>나" in _text_nodes(doc.to_bytes())
