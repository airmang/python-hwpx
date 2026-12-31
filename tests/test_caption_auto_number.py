from __future__ import annotations

from io import BytesIO
from pathlib import Path
import zipfile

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
    assert later.remove_caption()  # the table itself still takes a number
    assert copied.caption.number == 2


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
    assert second.number == 2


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
    assert second.number == 2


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
    assert _caption_marks(table.element) == [2, 3, 4, 5]


def test_moving_range_renumbers_nested_captions() -> None:
    doc = HwpxDocument.new()
    table = _nested_numbered_grid(doc)
    source = table.cell(0, 0).add_paragraph("a")
    nested = table.cell(0, 0).tables[0]
    nested.move_to(source)
    source.add_run("b")
    destination = table.cell(1, 1).add_paragraph("destination")

    source.move_range(0, 2, to=destination)
    assert _caption_marks(table.element) == [2, 3, 4, 5]
    assert nested.caption.number == 5


# --------------------------------------------------------------------------
# Hancom 2024 (13.0.0.653), 2026-12-31: each document was written with every caption number stored as 7,
# opened and saved again. The numbers below are the ones Hancom wrote.


def _numbered(obj, text="x", **options):
    return obj.set_caption(text, number="{n}. ", **options)


def _saved_numbers(doc) -> list[int]:
    reopened = HwpxDocument.open(doc.to_bytes())
    return [int(mark.get("num")) for section in reopened.sections for mark in section.element.iter(f"{HP}autoNum")
            if mark.get("numType") in ("TABLE", "PICTURE", "EQUATION")]


def _between(doc):
    _numbered(doc.add_table(2, 2))
    doc.add_table(1, 1)
    _numbered(doc.add_table(2, 2), side="BOTTOM")
    _numbered(doc.add_paragraph("eq").add_equation("a over b"))
    _numbered(doc.add_table(2, 2))


def _two_before(doc):
    doc.add_table(1, 1)
    doc.add_table(1, 1)
    _numbered(doc.add_table(1, 1))


def _plain_caption_between(doc):
    _numbered(doc.add_table(1, 1))
    doc.add_table(1, 1).set_caption("typed")
    _numbered(doc.add_table(1, 1))


def _in_header(doc):
    doc.page.set_header(text="head").paragraphs[0].add_table(1, 1)
    _numbered(doc.add_table(1, 1))


def _outer_without(doc):
    _numbered(doc.add_table(1, 1).cell(0, 0).add_table(1, 1))
    _numbered(doc.add_table(1, 1))


def _inner_without(doc):
    outer = doc.add_table(1, 1)
    outer.cell(0, 0).add_table(1, 1)
    _numbered(outer)
    _numbered(doc.add_table(1, 1))


def _equations(doc):
    doc.add_paragraph("").add_equation("a")
    _numbered(doc.add_paragraph("").add_equation("b"))


def _after_restart(doc):
    doc.add_paragraph("").add_number_restart(kind="TABLE", number=12)
    doc.add_table(1, 1)
    _numbered(doc.add_table(1, 1))


def _not_numbered_between(doc):
    _numbered(doc.add_table(1, 1))
    doc.add_table(1, 1).numbering_type = "NONE"
    _numbered(doc.add_table(1, 1))


@pytest.mark.parametrize(
    ("build", "expected"),
    [
        (_between, [1, 3, 1, 4]),
        (_two_before, [3]),
        (_plain_caption_between, [1, 3]),
        (_in_header, [2]),
        (_outer_without, [2, 3]),
        (_inner_without, [1, 3]),
        (_equations, [2]),
        (_after_restart, [13]),
        (_not_numbered_between, [1, 2]),
    ],
)
def test_objects_without_a_caption_take_a_number_as_in_hancom_2024(build, expected) -> None:
    doc = HwpxDocument.new()
    build(doc)
    assert _saved_numbers(doc) == expected


def test_changing_an_uncaptioned_table_counts_again() -> None:
    doc = HwpxDocument.new()
    place = doc.add_paragraph("place")
    caption = _numbered(doc.add_table(1, 1))
    assert caption.number == 1

    plain = place.add_table(1, 1)
    assert caption.number == 2
    assert _saved_numbers(doc) == [2]

    plain.numbering_type = "NONE"
    assert _saved_numbers(doc) == [1]
    plain.numbering_type = "TABLE"
    assert _saved_numbers(doc) == [2]
    plain.remove()
    assert _saved_numbers(doc) == [1]
    assert caption.number == 1


def test_a_document_nobody_changed_keeps_its_caption_numbers() -> None:
    doc = HwpxDocument.new()
    caption = _numbered(doc.add_table(1, 1))
    doc.to_bytes()
    caption.element.find(f".//{HP}autoNum").set("num", "7")
    data = doc.to_bytes()  # an edit of the tree is an edit: counted again
    assert _saved_numbers(HwpxDocument.open(data)) == [1]

    stale = BytesIO()
    with zipfile.ZipFile(BytesIO(data)) as old, zipfile.ZipFile(stale, "w") as new:
        for item in old.infolist():
            new.writestr(item, old.read(item).replace(b'num="1" numType="TABLE"', b'num="7" numType="TABLE"'))
    opened = HwpxDocument.open(stale.getvalue())
    assert opened.tables.all[0].caption.number == 7
    assert opened.to_bytes() == stale.getvalue()


def test_a_chart_kept_twice_for_older_versions_counts_once() -> None:
    from hwpx.oxml import note_authoring

    root = etree.fromstring(
        f'<r xmlns:hp="{NS}"><hp:switch><hp:case><hp:chart numberingType="PICTURE"/></hp:case>'
        '<hp:default><hp:ole numberingType="PICTURE"/></hp:default></hp:switch><hp:pic numberingType="PICTURE"/></r>'
    )
    nodes = note_authoring._caption_numbering_elements(root, {}, [])
    assert [etree.QName(node).localname for node in nodes] == ["chart", "pic"]


def _png() -> bytes:
    image = BytesIO()
    Image.new("RGB", (1, 1)).save(image, format="PNG")
    return image.getvalue()


def _pictures(doc):
    for captioned in (True, False, True):
        picture = doc.add_picture(_png(), "png", width=1000, height=1000)
        if captioned:
            _numbered(picture)


def _rectangle_counted_as(kind):
    def build(doc):
        doc.add_paragraph("").add_rectangle(1000, 1000).numbering_type = kind
        _numbered(doc.add_picture(_png(), "png", width=1000, height=1000))
    return build


def _counted_as_another_kind(kind):
    def build(doc):
        _numbered(doc.add_table(1, 1))
        _numbered(doc.add_table(1, 1))
        changed = doc.add_table(1, 1)
        _numbered(changed)
        changed.numbering_type = kind
        _numbered(doc.add_table(1, 1))
    return build


def _in_footnote(doc):
    doc.add_paragraph("note").add_footnote("x").paragraphs[0].add_table(1, 1)
    _numbered(doc.add_table(1, 1))


def _table_in_the_caption(doc):
    outer = doc.add_table(1, 1)
    caption = _numbered(outer, side="BOTTOM")
    _numbered(caption.paragraphs[0].add_table(1, 1), "in the caption")
    _numbered(outer.cell(0, 0).add_table(1, 1), "in the cell")
    _numbered(doc.add_table(1, 1), "after")


@pytest.mark.parametrize(
    ("build", "expected"),
    [
        (_pictures, [1, 3]),
        (_rectangle_counted_as("PICTURE"), [2]),
        (_rectangle_counted_as("NONE"), [1]),
        (_counted_as_another_kind("PICTURE"), [1, 2, 1, 3]),
        (_counted_as_another_kind("NONE"), [1, 2, 1, 3]),
        (_in_footnote, [2]),
        (_table_in_the_caption, [1, 3, 2, 4]),  # in file order: hp:caption is written before the cells
    ],
)
def test_other_objects_take_a_number_as_in_hancom_2024(build, expected) -> None:
    doc = HwpxDocument.new()
    build(doc)
    assert _saved_numbers(doc) == expected


def test_a_sections_master_pages_count_before_its_text_as_in_hancom_2024() -> None:
    doc = HwpxDocument.new()
    doc.add_section()
    captions = []
    for index in range(2):
        page = doc.parts.add_master_page(text="", page_type="BOTH", section=index)
        page.add_paragraph("").add_table(1, 1)
        captions.append(_numbered(doc.sections[index].add_paragraph(f"section {index}").add_table(1, 1)))
    assert [caption.number for caption in captions] == [2, 4]
    assert _saved_numbers(doc) == [2, 4]


def test_a_numbered_caption_on_a_master_page() -> None:
    doc = HwpxDocument.new()
    doc.page.set_start_numbers(table=5)
    page = doc.parts.add_master_page(text="", page_type="BOTH", section=0)
    on_page = _numbered(page.add_paragraph("").add_table(1, 1))
    in_header = _numbered(doc.page.set_header(text="head").paragraphs[0].add_table(1, 1))
    in_body = _numbered(doc.add_table(1, 1))
    assert [on_page.number, in_header.number, in_body.number] == [5, 6, 7]
    reopened = HwpxDocument.open(doc.to_bytes())
    assert [int(mark.get("num")) for mark in reopened.parts.master_pages[0].element.iter(f"{HP}autoNum")] == [5]
