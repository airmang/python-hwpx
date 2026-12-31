"""Hancom 2024 crashes on a file whose sections link the same master page part: a save gives each its own."""

from __future__ import annotations

from io import BytesIO
import re
import zipfile

import pytest

from hwpx import HwpxDocument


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


def test_an_opened_file_is_split_when_edited_and_kept_when_not() -> None:
    data = _file_with_shared_links()
    doc = HwpxDocument.open(data)
    assert _links(doc) == [("masterpage0",), ("masterpage0",)]
    assert doc.to_bytes() == data

    doc.add_paragraph("고침")
    links = _links(HwpxDocument.open(doc.to_bytes()))
    assert links == [("masterpage0",), ("masterpage2",)]  # masterpage1 is taken by the unlinked part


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
