from __future__ import annotations

from io import BytesIO
from pathlib import Path

import pytest
from lxml import etree
from PIL import Image

from hwpx import HwpxDocument
from hwpx.errors import HwpxTypeError, HwpxValueError

NS = "http://www.hancom.co.kr/hwpml/2011/paragraph"
HP = f"{{{NS}}}"
FIXTURES = Path(__file__).parent / "fixtures"


def test_issue_962_caption_xml_and_round_trip() -> None:
    doc = HwpxDocument.new()
    table = doc.add_table(2, 2)
    caption = table.set_caption("지역별 방문객 수", number="표 {n}. ")
    run = caption.paragraphs[0].element.find(f"{HP}run")
    assert run is not None
    expected = (
        f'<hp:run xmlns:hp="{NS}" charPrIDRef="0"><hp:t>표 </hp:t>'
        '<hp:ctrl><hp:autoNum num="1" numType="TABLE"><hp:autoNumFormat '
        'type="DIGIT" userChar="" prefixChar="" suffixChar="" supscript="0"/>'
        '</hp:autoNum></hp:ctrl><hp:t>. 지역별 방문객 수</hp:t></hp:run>'
    )
    assert etree.tostring(run, method="c14n", exclusive=True) == etree.tostring(
        etree.fromstring(expected.encode()), method="c14n", exclusive=True
    )

    data = doc.to_bytes()
    reopened = HwpxDocument.open(data)
    caption = reopened.tables.all[0].caption
    assert caption is not None
    assert caption.number == 1
    assert caption.text == "표 . 지역별 방문객 수"
    assert reopened.to_bytes() == data


def test_caption_numbers_follow_the_objects_numbering_type() -> None:
    doc = HwpxDocument.new()
    doc.page.set_start_numbers(picture=3, equation=8)
    image = BytesIO()
    Image.new("RGB", (1, 1)).save(image, format="PNG")
    picture = doc.add_picture(image.getvalue(), "png", width=1000, height=1000)
    paragraph = doc.add_paragraph("")
    equation = paragraph.add_equation("a over b")
    shape = paragraph.add_rectangle(1000, 1000)
    shape.numbering_type = "EQUATION"
    for obj, kind, expected in (
        (picture, "PICTURE", 3), (equation, "EQUATION", 8), (shape, "EQUATION", 9)
    ):
        caption = obj.set_caption("caption", number="{n} ")
        mark = caption.element.find(f".//{HP}autoNum")
        assert mark is not None and mark.get("numType") == kind
        assert caption.number == expected


def test_numbered_tables_added_copied_moved_and_removed() -> None:
    doc = HwpxDocument.new()
    first = doc.add_paragraph("first")
    last = doc.add_paragraph("last")
    later = last.add_table(1, 1)
    later_caption = later.set_caption("later", number="{n}. ")
    earlier = first.add_table(1, 1)
    earlier_caption = earlier.set_caption("earlier", number="{n}. ")
    assert (earlier_caption.number, later_caption.number) == (1, 2)

    copied = later.copy_to(first, offset=0)
    assert copied.caption is not None
    assert (copied.caption.number, earlier_caption.number, later_caption.number) == (1, 2, 3)

    copied.move_to(last)
    assert (earlier_caption.number, later_caption.number, copied.caption.number) == (1, 2, 3)

    earlier.remove()
    assert (later_caption.number, copied.caption.number) == (1, 2)
    assert later.remove_caption()
    assert copied.caption.number == 1


def test_section_starts_and_restarts() -> None:
    doc = HwpxDocument.new()
    first_section = doc.sections[0]
    doc.page.set_start_numbers(table=5)
    first = doc.add_table(1, 1).set_caption("first", number="{n}")
    restart = doc.add_paragraph("restart")
    restart.add_number_restart(kind="TABLE", number=12)
    second = doc.add_table(1, 1).set_caption("second", number="{n}")
    next_section = doc.add_section()
    next_section.properties.set_start_numbers(table=0)
    third = next_section.add_paragraph("third").add_table(1, 1).set_caption("third", number="{n}")
    assert (first.number, second.number, third.number) == (5, 12, 13)

    restart.remove()
    assert (first.number, second.number, third.number) == (5, 6, 7)
    next_section.properties.set_start_numbers(table=20)
    assert (second.number, third.number) == (6, 20)
    next_section.properties.set_start_numbers(table=0)
    assert third.number == 7
    doc.remove_section(first_section)
    assert third.number == 1


@pytest.mark.parametrize("kind", ["table", "picture", "equation"])
def test_inserted_empty_section_restarts_inherited_caption_kind(kind) -> None:
    doc = HwpxDocument.new()
    doc.page.set_start_numbers(**{kind: 5})
    later = doc.add_section()
    later.properties.set_start_numbers(**{kind: 0})
    for section in (doc.sections[0], later):
        shape = section.add_paragraph().add_rectangle(1000, 1000)
        shape.numbering_type = kind.upper()
        caption = shape.set_caption("caption", number="{n}")
    assert caption.number == 6

    doc.add_section(after=0)
    assert caption.number == 5
    assert _caption_marks(HwpxDocument.open(doc.to_bytes()).sections[2].element) == [5]


@pytest.mark.parametrize(
    ("number", "kind", "error", "code"),
    [
        ("plain", "TABLE", HwpxValueError, "shape-caption-number-placeholder"),
        ("{n} {n}", "TABLE", HwpxValueError, "shape-caption-number-placeholder"),
        (42, "TABLE", HwpxTypeError, "shape-caption-number-type"),
        ("{n}\ud800", "TABLE", HwpxValueError, "text-invalid-xml-character"),
        ("{n}", "NONE", HwpxValueError, "shape-caption-numbering-kind"),
    ],
)
def test_refused_number_leaves_document_unchanged(number, kind, error, code) -> None:
    doc = HwpxDocument.new()
    table = doc.add_table(1, 1)
    table.numbering_type = kind
    table.set_caption("existing")
    doc = HwpxDocument.open(doc.to_bytes())
    before = doc.to_bytes()

    with pytest.raises(error) as caught:
        doc.tables.all[0].set_caption("replacement", number=number)
    assert caught.value.code == code
    assert doc.to_bytes() == before


def test_plain_caption_replaces_numbered_caption() -> None:
    doc = HwpxDocument.new()
    first = doc.add_table(1, 1)
    first.set_caption("before", number="{n}. ")
    second = doc.add_table(1, 1).set_caption("after", number="{n}. ")
    assert second.number == 2

    plain = first.set_caption("plain")
    assert plain.text == "plain"
    assert plain.number is None
    run = plain.paragraphs[0].element.find(f"{HP}run")
    assert run is not None
    assert [(child.tag, child.text) for child in run] == [(f"{HP}t", "plain")]
    assert second.number == 1


def test_hancom_saved_picture_caption_read_is_byte_exact() -> None:
    data = (FIXTURES / "hwpxlib_corpus" / "reader_writer__SimpleRectangle.hwpx").read_bytes()
    doc = HwpxDocument.open(data)
    shape = next(shape for paragraph in doc.paragraphs for shape in paragraph.shapes if shape.caption)
    caption = shape.caption
    assert caption is not None
    assert caption.text == "그림  "
    assert caption.number == 1
    assert doc.to_bytes() == data


@pytest.mark.parametrize("story_kind", ["header", "footer"])
def test_legacy_story_caption_is_counted_once_after_round_trip(story_kind) -> None:
    doc = HwpxDocument.new()
    story = getattr(doc.page, f"set_{story_kind}")(text="story")
    story.paragraphs[0].add_table(1, 1).set_caption("story table", number="{n}")
    # 6.x kept the same story in secPr and in a body control.
    section = doc.sections[0]
    section.properties.element.append(etree.fromstring(etree.tostring(story.element)))
    section.mark_dirty()
    doc = HwpxDocument.open(doc.to_bytes())

    doc.add_table(1, 1).set_caption("body table", number="{n}")
    reopened = HwpxDocument.open(doc.to_bytes())
    assert _caption_marks(reopened.sections[0].element) == [1, 1, 2]
    reopened.page.set_start_numbers(table=9)
    assert _caption_marks(reopened.sections[0].element) == [9, 9, 10]
    saved = HwpxDocument.open(reopened.to_bytes())
    assert _caption_marks(saved.sections[0].element) == [9, 9, 10]


@pytest.mark.parametrize("story_kind", ["header", "footer"])
@pytest.mark.parametrize("start_first", [False, True])
def test_caption_count_keeps_legacy_control_story_edit(story_kind, start_first) -> None:
    doc = HwpxDocument.new()
    story = getattr(doc.page, f"set_{story_kind}")(text="story")
    story.paragraphs[0].add_table(1, 1).set_caption("existing", number="{n}")
    doc.sections[0].properties.element.append(etree.fromstring(etree.tostring(story.element)))
    doc.add_table(1, 1).set_caption("body table", number="{n}")
    doc = HwpxDocument.open(doc.to_bytes())

    if start_first:
        doc.page.set_start_numbers(table=9)
    piece = next(p for para in doc.paragraphs for run in para.runs for p in run.content if p.kind == story_kind)
    added = piece.object.paragraphs[0].add_table(1, 1).set_caption("added", number="{n}")
    assert added.number == (10 if start_first else 2)
    if not start_first:
        doc.page.set_start_numbers(table=9)

    saved = HwpxDocument.open(doc.to_bytes())
    assert _caption_marks(saved.sections[0].element) == [9, 10, 9, 10, 11]
    assert added.number == 10


def test_deleting_caption_number_from_range_renumbers_following_caption() -> None:
    doc = HwpxDocument.new()
    first = doc.add_table(1, 1).set_caption("first", number="a{n}b")
    second = doc.add_table(1, 1).set_caption("second", number="{n}")
    assert second.number == 2

    first.paragraphs[0].delete_range(0, 2, objects="remove")
    assert first.number is None
    assert second.number == 1


def _nested_numbered_grid(doc):
    table = doc.add_table(2, 2)
    for row in range(2):
        for col in range(2):
            table.cell(row, col).add_table(1, 1).set_caption(f"{row},{col}", number="{n}")
    return table


def _caption_marks(element):
    return [int(mark.get("num")) for mark in element.iter(f"{HP}autoNum")]


def test_merging_cells_renumbers_nested_captions() -> None:
    doc = HwpxDocument.new()
    table = _nested_numbered_grid(doc)
    table.merge_cells("A1:A2")

    assert [nested.caption.text for nested in doc.tables.with_nested if nested.caption] == [
        "0,0", "1,0", "0,1", "1,1",
    ]
    assert _caption_marks(table.element) == [1, 2, 3, 4]


def test_moving_range_renumbers_nested_captions() -> None:
    doc = HwpxDocument.new()
    table = _nested_numbered_grid(doc)
    source = table.cell(0, 0).add_paragraph("a")
    nested = table.cell(0, 0).tables[0]
    nested.move_to(source)
    source.add_run("b")
    destination = table.cell(1, 1).add_paragraph("destination")

    source.move_range(0, 2, to=destination)
    assert _caption_marks(table.element) == [1, 2, 3, 4]
    assert nested.caption.number == 4
