# SPDX-License-Identifier: Apache-2.0
"""A document Hancom cannot open is an editor-open-safety error.

Each case removes (or garbles) one attribute or element from a document Hancom
saved: ``hancom_saved/open_rules_base.hwpx`` (a hyperlink, a table with a merged
cell, a paragraph of several lines, a rectangle and a picture), or for
``colSpan`` the Hancom-saved ``exam/B_submitted.hwpx``. With that one change
Hancom refuses to open the document, crashes on it, or cannot lay it out, so
``validate_package`` reports an error and the public save paths refuse to write it.
"""
from __future__ import annotations

import io
import zipfile
from collections.abc import Callable
from pathlib import Path

import pytest
from lxml import etree

from hwpx import HwpxDocument
from hwpx.tools.package_validator import validate_package

SECTION = "Contents/section0.xml"
FIXTURES = Path(__file__).parent / "fixtures"
BASE = "hancom_saved/open_rules_base.hwpx"
#: Cases whose change Hancom only fails on in another saved document.
OTHER_BASE = {"cellSpan-colSpan": "exam/B_submitted.hwpx"}
Change = Callable[[etree._Element], None]


def _png() -> bytes:
    from PIL import Image

    buffer = io.BytesIO()
    Image.new("RGB", (8, 8), (40, 120, 200)).save(buffer, format="PNG")
    return buffer.getvalue()


@pytest.fixture(scope="module")
def valid_bytes() -> bytes:
    return (FIXTURES / BASE).read_bytes()


def _mutate(data: bytes, part: str, change: Change) -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(data)) as source, zipfile.ZipFile(out, "w") as target:
        for info in source.infolist():
            payload = source.read(info.filename)
            if info.filename == part:
                root = etree.fromstring(payload)
                change(root)
                payload = etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True)
            method = zipfile.ZIP_STORED if info.filename == "mimetype" else zipfile.ZIP_DEFLATED
            target.writestr(info, payload, compress_type=method)
    return out.getvalue()


def _named(root: etree._Element, tag: str) -> list[etree._Element]:
    return [el for el in root.iter() if isinstance(el.tag, str) and etree.QName(el).localname == tag]


def drop_attribute(tag: str, attribute: str) -> Change:
    def change(root: etree._Element) -> None:
        for element in _named(root, tag):
            element.attrib.pop(attribute, None)
    return change


def drop_element(tag: str) -> Change:
    def change(root: etree._Element) -> None:
        for element in _named(root, tag):
            parent = element.getparent()
            if parent is not None:
                parent.remove(element)
    return change


def set_attributes(tag: str, **values: str) -> Change:
    def change(root: etree._Element) -> None:
        for element in _named(root, tag):
            for attribute, value in values.items():
                element.set(attribute, value)
    return change


HP = "{http://www.hancom.co.kr/hwpml/2011/paragraph}"


def append_to(tag: str, xml: str) -> Change:
    def change(root: etree._Element) -> None:
        for element in _named(root, tag):
            element.append(etree.fromstring(xml))
    return change


def rewrite_hrefs(prefix: str, rewrite: Callable[[str], str]) -> Change:
    def change(root: etree._Element) -> None:
        for element in _named(root, "item"):
            href = element.get("href", "")
            if href.startswith(prefix):
                element.set("href", rewrite(href))
    return change


_BOOLEAN_SET = (
    f'<hp:parameterset xmlns:hp="{HP[1:-1]}" cnt="1" name="539"><hp:listParam cnt="1" name="537">'
    '<hp:booleanParam name="16400">1</hp:booleanParam></hp:listParam></hp:parameterset>'
)


CASES = [
    ("rootfile-media-type", "META-INF/container.xml", drop_attribute("rootfile", "media-type"), "rootfile missing media-type"),
    ("item-media-type", "Contents/content.hpf", drop_attribute("item", "media-type"), "opf:item missing media-type"),
    ("item-id", "Contents/content.hpf", drop_attribute("item", "id"), "opf:item missing id"),
    ("itemref-idref", "Contents/content.hpf", drop_attribute("itemref", "idref"), "opf:itemref missing idref"),
    ("meta-name", "Contents/content.hpf", drop_attribute("meta", "name"), "opf:meta missing name"),
    ("head-secCnt", "Contents/header.xml", drop_attribute("head", "secCnt"), "secCnt is missing"),
    ("version-tagetApplication", "version.xml", drop_attribute("HCFVersion", "tagetApplication"), "tagetApplication"),
    ("tbl-rowCnt", SECTION, drop_attribute("tbl", "rowCnt"), "hp:tbl missing rowCnt"),
    ("tbl-colCnt", SECTION, drop_attribute("tbl", "colCnt"), "hp:tbl missing colCnt"),
    ("tbl-cells", SECTION, drop_element("tc"), "hp:tr or hp:tc"),
    ("cellAddr-rowAddr", SECTION, drop_attribute("cellAddr", "rowAddr"), "hp:cellAddr missing rowAddr"),
    ("cellSpan-colSpan", SECTION, drop_attribute("cellSpan", "colSpan"), "hp:cellSpan missing colSpan"),
    ("secPr-startNum", SECTION, drop_element("startNum"), "hp:secPr missing hp:startNum"),
    ("secPr-visibility", SECTION, drop_element("visibility"), "hp:secPr missing hp:visibility"),
    ("lineseg-textpos", SECTION, drop_attribute("lineseg", "textpos"), "hp:lineseg missing textpos"),
    ("fieldBegin-id", SECTION, drop_attribute("fieldBegin", "id"), "hp:fieldBegin missing id"),
    ("fieldEnd-beginIDRef", SECTION, drop_attribute("fieldEnd", "beginIDRef"), "hp:fieldEnd missing beginIDRef"),
    ("fieldEnd-unpaired", SECTION, set_attributes("fieldEnd", beginIDRef="999999"), "names no hp:fieldBegin"),
    ("fieldBegin-removed", SECTION, lambda root: _drop_control(_named(root, "fieldBegin")[0]), "names no hp:fieldBegin"),
    ("field-type-unknown", SECTION, set_attributes("fieldBegin", type="ClickHere", fieldid="field-x"), "not a Hancom field type"),
    ("renderingInfo", SECTION, drop_element("renderingInfo"), "hp:renderingInfo matrices"),
    ("rect-corner", SECTION, drop_element("pt0"), "corner point"),
    ("pic-img", SECTION, drop_element("img"), "hp:pic missing hc:img"),
    ("parameterset-boolean", SECTION, append_to("secPr", _BOOLEAN_SET), "hp:booleanParam inside hp:parameterset"),
    ("masterPage-without-part", SECTION, append_to("secPr", f'<hp:masterPage xmlns:hp="{HP[1:-1]}" idRef="masterpage9"/>'),
     "a master page the package does not have"),
    ("href-from-manifest-folder", "Contents/content.hpf", rewrite_hrefs("Contents/", lambda href: href[len("Contents/"):]),
     "reads hrefs from the package root"),
    ("href-leading-slash", "Contents/content.hpf", rewrite_hrefs("Contents/", lambda href: "/" + href),
     "reads hrefs from the package root"),
]


@pytest.mark.parametrize("base", [BASE, *sorted(set(OTHER_BASE.values()))])
def test_the_unchanged_documents_pass(base: str) -> None:
    assert validate_package((FIXTURES / base).read_bytes()).ok


def test_a_new_python_hwpx_document_passes() -> None:
    doc = HwpxDocument.new()
    paragraph = doc.add_paragraph("링크 문단")
    doc.refs.add_hyperlink("https://example.com", "링크", paragraph=paragraph)
    doc.add_table(2, 2).set_cell_text(0, 0, "셀")
    doc.shapes.add_rectangle(4000, 2000)
    doc.add_picture(_png(), "png")
    assert validate_package(doc.to_bytes()).ok


@pytest.mark.parametrize(("name", "part", "change", "expected"), CASES, ids=[case[0] for case in CASES])
def test_a_document_hancom_cannot_open_is_an_error(
    valid_bytes: bytes, name: str, part: str, change: Change, expected: str
) -> None:
    source = (FIXTURES / OTHER_BASE[name]).read_bytes() if name in OTHER_BASE else valid_bytes
    report = validate_package(_mutate(source, part, change))

    assert not report.ok
    assert any(expected in issue.message for issue in report.errors), [issue.message for issue in report.errors]


def _drop_control(element: etree._Element) -> None:
    control = element.getparent()
    control.getparent().remove(control)


def _unpaired_end_after(text: str | None) -> Change:
    """The hyperlink's end names no begin and comes after an ``hp:t`` (``text``, or empty) in its run."""

    def change(root: etree._Element) -> None:
        end = _named(root, "fieldEnd")[0]
        end.set("beginIDRef", "999999")
        before = etree.Element(f"{HP}t")
        before.text = text
        end.getparent().addprevious(before)

    return change


def _unpaired_end_after_the_fields_own_end(root: etree._Element) -> None:
    end = _named(root, "fieldEnd")[0]
    control = etree.Element(f"{HP}ctrl")
    etree.SubElement(control, f"{HP}fieldEnd", beginIDRef="999999", fieldid=end.get("fieldid"))
    end.getparent().addnext(control)


@pytest.mark.parametrize(
    "change",
    [_unpaired_end_after("끝"), _unpaired_end_after(None), _unpaired_end_after_the_fields_own_end],
    ids=["after-text", "after-empty-t", "after-the-fields-own-end"],
)
def test_an_unpaired_field_end_that_does_not_start_its_run_is_not_an_error(valid_bytes: bytes, change: Change) -> None:
    # Hancom opens these and drops the end; it refuses only an unpaired end at the start of its run.
    report = validate_package(_mutate(valid_bytes, SECTION, change))

    assert not any("names no hp:fieldBegin" in issue.message for issue in report.errors)


@pytest.mark.parametrize(
    ("field_type", "field_id"),
    [
        ("SUMMERY", "628321650"),  # a date code, %smr
        ("PROOFREADING_MARKS_LINEATTACH", "623192641"),  # %%*A
        ("PROOFREADING_MARKS_ATTACH", "623192673"),  # %%*a
        ("PROOFREADING_MARKS_CLIPPING", "623192643"),  # %%*C
    ],
)
def test_the_date_code_and_proofreading_fields_hancom_writes_are_known(
    valid_bytes: bytes, field_type: str, field_id: str
) -> None:
    # Hancom 2024 saves these type/fieldid pairs and opens them again; each half alone is enough.
    for values in ({"type": field_type, "fieldid": field_id}, {"type": field_type}, {"fieldid": field_id}):
        report = validate_package(_mutate(valid_bytes, SECTION, set_attributes("fieldBegin", **values)))
        assert not any("not a Hancom field type" in issue.message for issue in report.errors), values


def test_a_known_field_type_or_a_known_field_id_is_enough(valid_bytes: bytes) -> None:
    # Hancom opens a field when either its type or its fieldid is one it knows.
    for values in ({"type": "ClickHere"}, {"fieldid": "field-x"}):
        report = validate_package(_mutate(valid_bytes, SECTION, set_attributes("fieldBegin", **values)))
        assert not any("not a Hancom field type" in issue.message for issue in report.errors)


def test_a_boolean_field_parameter_is_fine(valid_bytes: bytes) -> None:
    # Fields keep boolean parameters in hp:parameters, and Hancom opens them.
    boolean = f'<hp:booleanParam xmlns:hp="{HP[1:-1]}" name="Flag">1</hp:booleanParam>'
    report = validate_package(_mutate(valid_bytes, SECTION, append_to("parameters", boolean)))
    assert not any("booleanParam" in issue.message for issue in report.errors)


MASTER_PAGE = "Contents/masterpage0.xml"


def _master_page_bytes() -> bytes:
    doc = HwpxDocument.new()
    doc.add_paragraph("바탕쪽을 쓰는 문서")
    doc.page.set_master_page(doc.parts.add_master_page(text="바탕쪽"))
    return doc.to_bytes()


def test_a_master_page_the_package_has_is_fine() -> None:
    report = validate_package(_master_page_bytes())
    assert report.ok, [i.message for i in report.errors]


@pytest.mark.parametrize(
    ("tag", "expected"),
    [("subList", "masterPage without hp:subList"), ("p", "hp:subList without hp:p")],
    ids=["without-list", "list-without-paragraphs"],
)
def test_a_master_page_without_paragraphs_is_an_error(tag: str, expected: str) -> None:
    report = validate_package(_mutate(_master_page_bytes(), MASTER_PAGE, drop_element(tag)))

    assert any(
        issue.part_name == MASTER_PAGE and expected in issue.message for issue in report.errors
    ), [issue.message for issue in report.errors]


def test_a_picture_href_from_the_manifest_folder_is_a_warning(valid_bytes: bytes) -> None:
    # Hancom opens the document but leaves the picture out.
    changed = _mutate(valid_bytes, "Contents/content.hpf", rewrite_hrefs("BinData/", lambda href: "../" + href))
    report = validate_package(changed)
    assert report.ok
    assert any("leaves the picture out" in issue.message for issue in report.warnings)


def test_a_manifest_outside_contents_with_hrefs_from_the_root_is_fine() -> None:
    out = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(HwpxDocument.new().to_bytes())) as source, zipfile.ZipFile(out, "w") as target:
        for info in source.infolist():
            payload = source.read(info.filename)
            name = "Alt/content.hpf" if info.filename == "Contents/content.hpf" else info.filename
            if name == "META-INF/container.xml":
                payload = payload.replace(b"Contents/content.hpf", b"Alt/content.hpf")
            method = zipfile.ZIP_STORED if name == "mimetype" else zipfile.ZIP_DEFLATED
            target.writestr(name, payload, compress_type=method)

    report = validate_package(out.getvalue())

    assert not any("package root" in issue.message for issue in report.issues), [i.message for i in report.issues]


def _drop_footer_paragraphs(under: str) -> Change:
    def change(root: etree._Element) -> None:
        for holder in _named(root, under):
            for story in _named(holder, "footer"):
                for sublist in _named(story, "subList"):
                    story.remove(sublist)
    return change


def _footer_bytes() -> bytes:
    doc = HwpxDocument.new()
    doc.add_paragraph("본문")
    doc.page.set_footer(text="꼬리말")
    return doc.to_bytes()


def test_a_control_footer_without_paragraphs_is_an_error() -> None:
    report = validate_package(_mutate(_footer_bytes(), SECTION, _drop_footer_paragraphs("ctrl")))
    assert any("hp:footer without hp:subList" in issue.message for issue in report.errors)


def test_an_empty_footer_copy_under_section_properties_is_fine() -> None:
    # Hancom reads the control copy only.
    report = validate_package(_mutate(_footer_bytes(), SECTION, _drop_footer_paragraphs("secPr")))
    assert not any("without hp:subList" in issue.message for issue in report.errors)


def _drop_cell_paragraphs(root: etree._Element) -> None:
    for sublist in _named(root, "subList"):
        if sublist.getparent() is not None and etree.QName(sublist.getparent()).localname == "tc":
            for paragraph in _named(sublist, "p"):
                if paragraph.getparent() is sublist:
                    sublist.remove(paragraph)
            return


def test_a_cell_without_paragraphs_is_an_error(valid_bytes: bytes) -> None:
    report = validate_package(_mutate(valid_bytes, SECTION, _drop_cell_paragraphs))
    assert any("hp:subList without hp:p" in issue.message for issue in report.errors)


def _with_a_field_begin_deleted() -> tuple[HwpxDocument, int]:
    """Hancom's file of fields running over paragraphs, with the paragraph holding the begin of the field
    whose end starts its run deleted; and that end's paragraph's index in the section afterwards."""

    doc = HwpxDocument.open((FIXTURES / "hancom_saved/form_fields_spanning_before.hwpx").read_bytes())
    field = next(
        field for field in doc.fields.all
        if field.end_location is not None and field.end_location.child_index == 0
        and field.end_location.paragraph_index != field.location.paragraph_index
    )
    assert field.paragraph is not None and field.end_location is not None
    # in the tree: paragraph.remove() takes the end with the begin (7.1, see test_paragraph_remove_takes_*)
    element = field.paragraph.element
    element.getparent().remove(element)
    field.paragraph.section.mark_dirty()
    return doc, field.end_location.paragraph_index_in_section - 1


def test_paragraph_remove_takes_the_end_of_the_field_it_began() -> None:
    doc = HwpxDocument.open((FIXTURES / "hancom_saved/form_fields_spanning_before.hwpx").read_bytes())
    begun = [field for field in doc.fields.all
             if field.end_location is not None and field.end_location.paragraph_index != field.location.paragraph_index]
    count = len(doc.fields.all)
    begun[0].paragraph.remove()

    reopened = HwpxDocument.open(doc.to_bytes())  # the save is not refused: no end is left without its begin
    assert len(reopened.fields.all) == count - 1


def test_the_refusal_of_an_unpaired_field_end_says_which_field_and_how_to_save() -> None:
    # #811: deleting the paragraph that holds a field's begin leaves its end at the start of a run, and the save
    # is refused; the refusal names the field's kind and place and the calls that remove a field whole.
    from hwpx.opc.package import HwpxPackageError

    doc, paragraph = _with_a_field_begin_deleted()
    with pytest.raises(HwpxPackageError) as refused:
        doc.to_bytes()
    message = str(refused.value)
    assert "names no hp:fieldBegin and starts its run" in message
    assert f"the end of a CLICK_HERE field in paragraph {paragraph} of the section (its text starts " in message
    assert "field.remove()" in message and "doc.refs.tables_of_contents" in message


def test_removing_the_field_as_the_refusal_says_lets_the_document_save() -> None:
    doc = HwpxDocument.open((FIXTURES / "hancom_saved/form_fields_spanning_before.hwpx").read_bytes())
    field = next(
        field for field in doc.fields.all
        if field.end_location is not None and field.end_location.child_index == 0
        and field.end_location.paragraph_index != field.location.paragraph_index
    )
    field.remove()
    report = validate_package(doc.to_bytes())
    assert not any("names no hp:fieldBegin" in issue.message for issue in report.errors)
