"""Hancom 2024 crashes on a file whose sections link the same master page part: a save gives each its own."""

from __future__ import annotations

from io import BytesIO
import re
import zipfile

from lxml import etree
import pytest

from hwpx import HwpxDocument
from hwpx.tools.check import check
from hwpx.tools.package_validator import validate_editor_open_safety, validate_package


def _shared(sections: int = 3):
    doc = HwpxDocument.new()
    for _ in range(sections - 1):
        doc.add_section()
    page = doc.parts.add_master_page(text="바탕쪽", page_type="BOTH", section=0)
    doc.page.set_master_page(page, section="all")
    return doc, page


def _links(doc) -> list[tuple[str, ...]]:
    return [doc.page.master_page_refs(section=index) for index in range(len(doc.sections))]


def test_a_save_gives_every_section_its_own_master_page() -> None:
    doc, page = _shared()
    assert _links(doc) == [(page.id,)] * 3  # shared while editing: one edit reaches every section
    page.paragraphs[0].text = "고친 글"

    data = doc.to_bytes()
    reopened = HwpxDocument.open(data)
    assert _links(reopened) == [("masterpage0",), ("masterpage1",), ("masterpage2",)]
    assert [part.id for part in reopened.parts.master_pages] == ["masterpage0", "masterpage1", "masterpage2"]
    assert [part.text for part in reopened.parts.master_pages] == ["고친 글"] * 3
    assert reopened.validate().ok
    assert doc.to_bytes() == data  # nothing left to split
    names = zipfile.ZipFile(BytesIO(data)).namelist()
    assert sorted(name for name in names if "masterpage" in name) == [
        f"Contents/masterpage{index}.xml" for index in range(3)]


def test_separate_master_pages_are_left_alone() -> None:
    doc = HwpxDocument.new()
    doc.add_section()
    for index in range(2):
        doc.parts.add_master_page(text=str(index), page_type="BOTH", section=index)
        doc.parts.add_master_page(text=f"{index} 홀수", page_type="ODD", section=index)
    before = _links(doc)
    doc.to_bytes()
    assert _links(doc) == before
    assert len(doc.parts.master_pages) == 4


def _file_with_shared_links() -> bytes:
    doc, _ = _shared(2)
    out = BytesIO()
    with zipfile.ZipFile(BytesIO(doc.to_bytes())) as old, zipfile.ZipFile(out, "w") as new:
        for item in old.infolist():
            data = old.read(item)
            if re.search(r"section\d+\.xml$", item.filename):
                data = data.replace(b'idRef="masterpage1"', b'idRef="masterpage0"')
            new.writestr(item, data)
    return out.getvalue()


@pytest.mark.parametrize("edited", [False, True])
def test_an_opened_file_with_a_shared_page_is_put_right_by_a_save(edited) -> None:
    doc = HwpxDocument.open(_file_with_shared_links())
    assert _links(doc) == [("masterpage0",), ("masterpage0",)]
    if edited:
        doc.add_paragraph("고침")
    saved = doc.to_bytes()
    links = _links(HwpxDocument.open(saved))
    assert links == [("masterpage0",), ("masterpage2",)]  # masterpage1 is taken by the unlinked part
    assert validate_package(saved).ok


def test_the_validator_reports_a_page_two_section_parts_share() -> None:
    data = _file_with_shared_links()
    report = validate_package(data)
    (issue,) = report.errors
    assert issue.code == "master-page-shared"
    assert issue.part_name == "Contents/section1.xml" and "Contents/section0.xml" in issue.message
    assert not validate_editor_open_safety(data).ok
    (finding,) = [finding for finding in check(data).findings if finding.code == "master-page-shared"]
    assert finding.level == "cannot-open"


def _rewritten(data: bytes, edits: dict[str, list[tuple[str, str]]]) -> bytes:
    out = BytesIO()
    with zipfile.ZipFile(BytesIO(data)) as old, zipfile.ZipFile(out, "w") as new:
        for item in old.infolist():
            text = old.read(item)
            for pattern, replacement in edits.get(item.filename, []):
                text, count = re.subn(pattern.encode(), replacement.encode(), text, count=1, flags=re.S)
                assert count == 1, pattern
            new.writestr(item, text)
    return out.getvalue()


def _other_double_links() -> dict[str, bytes]:
    """The other files Hancom 2024 crashed on: one section part, or one part under two manifest ids."""

    one = _shared(1)[0].to_bytes()
    section = "Contents/section0.xml"
    link = r"(<hp:masterPage [^>]*/>)"
    twice = _rewritten(one, {section: [(link, r"\1\1"), ('masterPageCnt="1"', 'masterPageCnt="2"')]})
    two_sections = _rewritten(one, {section: [(
        r"(<hp:secPr .*?</hp:secPr>)(.*)(</hs:sec>)",
        r'\1\2<hp:p id="9" paraPrIDRef="0" styleIDRef="0"><hp:run charPrIDRef="0">\1</hp:run></hp:p>\3')]})
    two_ids = _rewritten(_file_with_shared_links(), {
        "Contents/section1.xml": [('idRef="masterpage0"', 'idRef="again"')],
        "Contents/content.hpf": [("(</opf:manifest>)", '<opf:item id="again" href="Contents/masterpage0.xml" '
                                  r'media-type="application/xml"/>\1')],
    })
    return {"twice": twice, "two secPr": two_sections, "two ids": two_ids}


@pytest.mark.parametrize(("name", "pages"), [("twice", 1), ("two secPr", 2), ("two ids", 2)])
def test_any_second_link_to_one_page_is_reported_and_put_right(name, pages) -> None:
    data = _other_double_links()[name]
    assert [issue.code for issue in validate_package(data).errors] == ["master-page-shared"]

    doc = HwpxDocument.open(data)
    before = [section.element for section in doc.sections]
    texts = [etree.tostring(element) for element in before]
    doc.validate()
    assert [etree.tostring(section.element) for section in doc.sections] == texts
    saved = doc.to_bytes()
    assert validate_package(saved).ok
    with zipfile.ZipFile(BytesIO(saved)) as archive:
        links = [link for name in archive.namelist() if "/section" in name
                 for link in re.findall(rb'<hp:masterPage [^>]*idRef="([^"]*)"', archive.read(name))]
    assert len(links) == len(set(links)) == pages
    assert doc.to_bytes() == saved


def test_a_page_for_each_section_is_no_finding() -> None:
    doc, _ = _shared()
    saved = doc.to_bytes()
    assert validate_package(saved).ok
    assert not [finding for finding in check(saved).findings if finding.code == "master-page-shared"]


def test_caption_numbers_count_the_page_of_each_section() -> None:
    doc, page = _shared(2)
    page.paragraphs[0].add_table(1, 1)
    captions = [doc.sections[index].add_paragraph("").add_table(1, 1).set_caption("표", number="{n}. ")
                for index in range(2)]
    assert [caption.number for caption in captions] == [2, 4]
    doc.to_bytes()
    assert [caption.number for caption in captions] == [2, 4]


def test_a_validation_leaves_the_pages_shared() -> None:
    for doc in (_shared()[0], HwpxDocument.open(_file_with_shared_links())):
        doc.add_paragraph("고침")
        before, parts = _links(doc), [page.id for page in doc.parts.master_pages]
        assert doc.validate().ok
        assert (_links(doc), [page.id for page in doc.parts.master_pages]) == (before, parts)
        links = _links(HwpxDocument.open(doc.to_bytes()))
        assert len(set(links)) == len(links)
        assert doc.validate().ok


def test_the_pages_are_separate_after_a_save(tmp_path) -> None:
    doc, _ = _shared()
    doc.save(tmp_path / "a.hwpx")
    doc.parts.master_pages[0].paragraphs[0].text = "첫 구역만"
    doc.save(tmp_path / "b.hwpx")
    assert [page.text for page in HwpxDocument.open(tmp_path / "b.hwpx").parts.master_pages] == [
        "첫 구역만", "바탕쪽", "바탕쪽"]


def test_a_failed_save_leaves_the_pages_shared(monkeypatch) -> None:
    doc, page = _shared()
    with monkeypatch.context() as patch:
        def fail(*args, **kwargs):
            raise OSError("disk")

        patch.setattr(type(doc.package), "_save_to_bytes", fail)
        with pytest.raises(OSError):
            doc.to_bytes()
    assert _links(doc) == [(page.id,)] * 3
    assert _links(HwpxDocument.open(doc.to_bytes())) == [("masterpage0",), ("masterpage1",), ("masterpage2",)]
