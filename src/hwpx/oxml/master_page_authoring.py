# SPDX-License-Identifier: Apache-2.0
"""바탕쪽(masterPage) 저작 -- 파트 생성 + 절 참조 배선 (6.13 트레인㊻).

읽기 모델(`oxml/master_page.py`)은 이미 있었으나 쓰기 경로가 전혀 없었다
-- `HwpxOxmlMasterPage`(`simple_parts.py`) 자신의 독스트링이 "읽기
전용... 쓰기 경로는 열지 않는다"고 명시한다(6.4 트레인⑮가 원장
read=none 해소만 목표한 의도적 스코프 축소). 이 모듈이 그 쓰기 경로를
연다 -- 편집기 메뉴 표면 역매핑(트레인㊷)이 [부분 대응]으로 지목한
"바탕쪽…" 메뉴 항목.

**실측(유일한 실 예시, `error__20250808__2015년_12월_재난안전종합상황_
분석_및_전망.hwpx`)**: 파트 파일명·매니페스트 `opf:item id`·`masterPage`
루트 자신의 `id`·절의 `hp:masterPage/@idRef` 넷 다 **같은 문자열**을
쓴다(``"masterpage0"``). 매니페스트에 이 파트는 있으나 spine
`opf:itemref`는 없다(바탕쪽은 읽기 순서가 아니다 -- 절 파트와 다르게
스파인 배선이 필요 없다). `hp:secPr`의 자식 시퀀스에서 `hp:masterPage`는
맨 끝(pageBorderFill들 뒤)에 오고 `masterPageCnt`가 그 개수와 일치한다
(``SectionProperties.add_master_page_reference``, `section_format.py`).
`masterPage`는 `hp:subList` 자식 하나만 갖는다(문단 본문) --
`textWidth`/`textHeight`는 실 예시가 페이지 여백에서 계산한 값을 쓰지만
그 공식을 역산할 근거가 1건으로는 없어 다른 subList 빌더의 정직한
기본값(``"0"``)을 그대로 둔다(curve와 같은 원칙, 무근거 추정 금지).

**여러 절이 바탕쪽 하나를 함께 가리키는 파일은 한/글 2024가 여는 도중
종료된다**(2026-12-31 실측) -- 편집하는 동안에는 함께 쓰되, 저장할 때
:func:`give_each_section_its_master_pages`가 절마다 파트를 하나씩 준다.
"""

from __future__ import annotations

from copy import deepcopy
import re
from typing import TYPE_CHECKING, Any, Callable, Sequence, cast

from lxml import etree as _etree  # type: ignore[reportAttributeAccessIssue]  # lxml has no complete bundled typing

from ._document_primitives import (
    paragraph_attributes,
    _HP,
    _append_child,
    _default_sublist_attributes,
    _paragraph_id,
)
from .simple_parts import HwpxOxmlMasterPage

if TYPE_CHECKING:
    from .document_parts import HwpxOxmlDocument
    from .header import Style
    from .paragraph import HwpxOxmlParagraph
    from .section import HwpxOxmlSection

__all__ = ["add_master_page", "refuse_pages_taken", "remove_master_page"]

_OPF_NS = "http://www.idpf.org/2007/opf/"
_PART_INDEX_RE = re.compile(r"masterpage(\d+)")

#: 스키마가 선언하는 type 열거값 -- 실측은 OPTIONAL_PAGE 1건뿐
#: (`oxml/master_page.py` 참조), 나머지는 스키마 문서화만 신뢰한다(거부
#: 안 함, 그 모듈의 기존 관용 그대로).
_MASTER_PAGE_TYPES = frozenset({"BOTH", "EVEN", "ODD", "LAST_PAGE", "OPTIONAL_PAGE"})


def _manifest_element(document: "HwpxOxmlDocument") -> _etree._Element:
    ns = {"opf": _OPF_NS}
    manifest_el = document._manifest.find("opf:manifest", ns)
    if manifest_el is None:
        from ..errors import HwpxStateError

        raise HwpxStateError(
            "content manifest is missing <opf:manifest>",
            code="master-page-manifest-missing",
            suggestion="Check that this is an intact HWPX package.",
        )
    return manifest_el


def _default_page_number(page_type: str) -> int:
    return 1 if page_type == "OPTIONAL_PAGE" else 0


def _master_page_pages(document: "HwpxOxmlDocument", id_ref: str) -> tuple[str, int] | None:
    """The pages a master page reference covers: its type, and for
    ``OPTIONAL_PAGE`` its page number. None when the part cannot be found."""

    manifest = document._manifest
    if manifest is None:
        return None
    manifest_el = manifest.find("opf:manifest", {"opf": _OPF_NS})
    if manifest_el is None:
        return None
    href = next((item.get("href", "") for item in manifest_el.findall(f"{{{_OPF_NS}}}item") if item.get("id") == id_ref), None)
    if href is None:
        return None
    part_name = href if href.startswith("Contents/") or "/" in href else f"Contents/{href}"
    master_page = next((page for page in document._master_pages if page.part_name == part_name), None)
    if master_page is None:
        return None
    page_type = master_page.element.get("type", "")
    number = 0
    if page_type == "OPTIONAL_PAGE":
        try:
            number = int(master_page.element.get("pageNumber", "0"))
        except ValueError:
            number = 0
    return page_type, number


def refuse_pages_taken(document: "HwpxOxmlDocument", existing: Sequence[str], id_ref: str) -> None:
    """Refuse a second master page for the same pages of one section.

    A section has one master page each for all, odd, even and last pages,
    and one per page number for single pages; a second one for the same
    pages is not something Hancom writes, and saving as ``.hwp`` refuses it.
    """

    wanted = _master_page_pages(document, id_ref)
    if wanted is None:
        return
    _refuse_wanted_pages(document, existing, id_ref, wanted)


def _refuse_wanted_pages(
    document: "HwpxOxmlDocument", existing: Sequence[str], id_ref: str, wanted: tuple[str, int]
) -> None:
    taken = next((ref for ref in existing if _master_page_pages(document, ref) == wanted), None)
    if taken is None:
        return
    from ..errors import HwpxValueError

    page_type, number = wanted
    pages = f"{page_type} page {number}" if page_type == "OPTIONAL_PAGE" else page_type
    raise HwpxValueError(
        f"the section already has a master page for {pages}: {taken!r}",
        code="master-page-pages-taken",
        context={"requested": id_ref, "existing": taken, "page_type": page_type, "page_number": number},
        suggestion=(
            "Give the new master page another page_type (ODD, EVEN, LAST_PAGE, or OPTIONAL_PAGE "
            "with its page_number), or put its content in the existing master page."
        ),
    )


def _next_master_page_id(document: "HwpxOxmlDocument") -> str:
    """A master page id no part and no manifest item has: ``masterpageN`` after the last one."""

    names = [page.part_name for page in document._master_pages]
    names += [item.get("id") or "" for item in _manifest_element(document).findall(f"{{{_OPF_NS}}}item")]
    indices = [int(match.group(1)) for name in names if (match := _PART_INDEX_RE.search(name))]
    return f"masterpage{max(indices, default=-1) + 1}"


def _register_master_page(document: "HwpxOxmlDocument", master_page_id: str, root: _etree._Element) -> None:
    """Add the part *root* to the document and its manifest under *master_page_id*."""

    part_name = f"Contents/{master_page_id}.xml"
    manifest_el = _manifest_element(document)
    item = manifest_el.makeelement(
        f"{{{_OPF_NS}}}item",
        {"id": master_page_id, "href": part_name, "media-type": "application/xml"},
    )
    manifest_el.append(item)
    # add_section's exact idiom (_add_section_to_manifest) -- serialize()
    # only re-writes content.hpf when this flag is set (document_parts.py's
    # save pipeline checks it, not just "was self._manifest mutated").
    document._manifest_dirty = True

    new_master_page = HwpxOxmlMasterPage(part_name, root, document)
    # The save refuses a master page made here that no section is linked to by then (Hancom drops it).
    new_master_page._created_in_session = True  # type: ignore[attr-defined]
    new_master_page.mark_dirty()
    document._master_pages.append(new_master_page)


def _linked_page(document: "HwpxOxmlDocument", id_ref: str) -> HwpxOxmlMasterPage | None:
    """The master page *id_ref* links to: by its manifest item, two of which may name one part."""

    items = document._manifest.iter(f"{{{_OPF_NS}}}item") if document._manifest is not None else ()
    href = next((item.get("href", "") for item in items if item.get("id") == id_ref), "")
    names = {href.lstrip("/"), f"Contents/{href}"}
    pages = document._master_pages
    return next((page for page in pages if page.part_name in names), None) or next(
        (page for page in pages if page.id == id_ref), None)


def give_each_section_its_master_pages(document: "HwpxOxmlDocument") -> None:
    """Before a save, copy a master page linked to more than once, one part for each link after the first.

    Hancom 2024 (13.0.0.653) crashes opening a file that links to one master page part twice, even one
    holding only text: from two sections, from two ``hp:secPr`` of one section part, by two manifest ids,
    or twice from one ``hp:secPr`` (there the second link adds nothing and is dropped). The same pages as
    separate parts open. Until the save the sections share the page, so an edit of it reaches all of
    them. A file read with a shared page is put right too, edited or not.
    :func:`share_master_pages_again` takes it back.
    """

    undo: list[Callable[[], None]] = []
    document._master_page_copies = undo  # type: ignore[attr-defined]

    if not document._master_pages:
        return
    seen: set[str] = set()
    for section in document._sections:
        for properties in list(section.element.iter(f"{_HP}secPr")):
            here: set[str] = set()
            for link in properties.findall(f"{_HP}masterPage"):
                page = _linked_page(document, link.get("idRef", ""))
                if page is None:
                    continue
                name = page.part_name
                if name in here:
                    undo.append(_drop_link(properties, link))
                    section.mark_dirty()
                elif name in seen:
                    undo.append(_copy_for_link(document, page, link))
                    section.mark_dirty()
                here.add(name)
            seen |= here


def _drop_link(properties: Any, link: Any) -> Callable[[], None]:
    index, count = properties.index(link), properties.get("masterPageCnt")
    properties.remove(link)
    if count is not None:
        properties.set("masterPageCnt", str(len(properties.findall(f"{_HP}masterPage"))))

    def undo() -> None:
        properties.insert(index, link)
        if count is not None:
            properties.set("masterPageCnt", count)

    return undo


def _copy_for_link(document: "HwpxOxmlDocument", page: HwpxOxmlMasterPage, link: Any) -> Callable[[], None]:
    id_ref, copy_id = link.get("idRef"), _next_master_page_id(document)
    root = deepcopy(cast(Any, page.element))
    root.set("id", copy_id)
    _register_master_page(document, copy_id, root)
    link.set("idRef", copy_id)

    def undo() -> None:
        link.set("idRef", id_ref)
        document._master_pages[:] = [page for page in document._master_pages if page.id != copy_id]
        manifest_el = _manifest_element(document)
        for item in [item for item in manifest_el if item.get("id") == copy_id]:
            manifest_el.remove(item)

    return undo


def share_master_pages_again(document: "HwpxOxmlDocument") -> None:
    """Undo the last :func:`give_each_section_its_master_pages`: a validation, or a save that
    fails, leaves the document as it was."""

    steps: list[Callable[[], None]] = getattr(document, "_master_page_copies", [])
    document._master_page_copies = []  # type: ignore[attr-defined]
    for step in reversed(steps):
        step()


def settle_before_save(document: "HwpxOxmlDocument") -> None:
    """What a save puts right across parts: a master page for each section, then the caption numbers,
    which count the objects on those pages."""

    from .note_authoring import refresh_caption_numbers

    give_each_section_its_master_pages(document)
    if document._sections:
        refresh_caption_numbers(document._sections[0])


def add_master_page(
    document: "HwpxOxmlDocument",
    *,
    text: str | None = None,
    paragraphs: Sequence[str] | None = None,
    page_type: str = "OPTIONAL_PAGE",
    page_number: int | None = None,
    page_duplicate: bool = False,
    page_front: bool = False,
    section: "HwpxOxmlSection | None" = None,
) -> str:
    """새 바탕쪽 파트를 만들고 매니페스트에 등록한다.

    돌려주는 값은 그 id(``"masterpageN"``) -- 절에서 실제로 쓰려면
    ``section.properties.add_master_page_reference(id)``를 별도로 호출할 것
    (이 함수는 파트를 만들 뿐, 어느 절과도 자동으로 연결하지 않는다).

    *text*/*paragraphs* 중 하나로 본문을 채운다(둘 다 없거나 *paragraphs*가
    비었으면 빈 문단 하나 -- 한/글은 문단 없는 바탕쪽에서 멈춘다). *page_type*은 스키마 선언 열거값만 받는다. *page_number*를
    주지 않으면 ``OPTIONAL_PAGE``는 1쪽, 다른 종류는 0(쪽 번호 없음)을
    쓴다. 한/글도 ``OPTIONAL_PAGE``가 아닌 바탕쪽에는 0을 쓴다.

    *section*을 주면 그 절에 바로 연결한다. 연결이 거부되면
    (``master-page-pages-taken``) 파트도 만들지 않는다.
    """
    from ..errors import HwpxValueError

    if page_type not in _MASTER_PAGE_TYPES:
        raise HwpxValueError(
            f"unsupported master page type: {page_type!r}",
            code="master-page-type-unsupported",
            context={"requested": page_type, "supported": sorted(_MASTER_PAGE_TYPES)},
            suggestion=f"Supported values: {', '.join(sorted(_MASTER_PAGE_TYPES))}",
        )

    body_lines = (list(paragraphs) if paragraphs is not None else [text or ""]) or [""]
    number = max(_default_page_number(page_type) if page_number is None else page_number, 0)

    master_page_id = _next_master_page_id(document)

    if section is not None:
        # Check the link before the part exists, so a refused link leaves nothing behind.
        wanted = (page_type, number if page_type == "OPTIONAL_PAGE" else 0)
        _refuse_wanted_pages(document, section.properties.master_page_refs, master_page_id, wanted)

    root = _etree.Element(
        "masterPage",
        {
            "id": master_page_id,
            "type": page_type,
            "pageNumber": str(number),
            "pageDuplicate": "1" if page_duplicate else "0",
            "pageFront": "1" if page_front else "0",
        },
    )
    sub_list_attrs = _default_sublist_attributes()
    sub_list_attrs["vertAlign"] = "TOP"  # 실 예시 관측값(다른 subList의 CENTER와 다름)
    sub_list = _append_child(root, f"{_HP}subList", sub_list_attrs)
    for line in body_lines:
        para = _append_child(
            sub_list, f"{_HP}p", paragraph_attributes(_paragraph_id(document._id_source))
        )
        run = _append_child(para, f"{_HP}run", {"charPrIDRef": "0"})
        text_el = _append_child(run, f"{_HP}t", {})
        if line:
            text_el.text = line
        _append_child(para, f"{_HP}linesegarray")

    _register_master_page(document, master_page_id, root)

    if section is not None:
        section.properties.add_master_page_reference(master_page_id)
    return master_page_id


def remove_master_page(document: "HwpxOxmlDocument", id_ref: str) -> str:
    """Remove a master page no section references, and return its part name.

    Drops its manifest item and its in-memory part. The caller removes the
    part file from the package (``doc.parts.remove_master_page`` does).
    A master page a section still references is refused, so no section is
    left pointing at a part that is gone.
    """
    from ..errors import HwpxLookupError, HwpxValueError

    manifest_el = _manifest_element(document)
    item = next(
        (item for item in manifest_el.findall(f"{{{_OPF_NS}}}item") if item.get("id") == id_ref),
        None,
    )
    href = item.get("href", "") if item is not None else ""
    part_name = href if href.startswith("Contents/") or "/" in href else f"Contents/{href}"
    master_page = next((page for page in document._master_pages if page.part_name == part_name), None)
    if item is None or master_page is None:
        raise HwpxLookupError(
            f"no master page with id {id_ref!r}",
            code="master-page-not-found",
            context={"requested": id_ref, "available": [page.part_name for page in document._master_pages]},
            suggestion="Pass a master page or its id (doc.parts.master_pages; doc.parts.add_master_page returns one).",
        )
    users = [
        index
        for index, section in enumerate(document.sections)
        if id_ref in section.properties.master_page_refs
    ]
    if users:
        raise HwpxValueError(
            f"master page {id_ref!r} is still referenced by section(s) {users}",
            code="master-page-in-use",
            context={"requested": id_ref, "sections": users},
            suggestion="Only a master page no section references can be removed.",
        )
    manifest_el.remove(item)
    document._manifest_dirty = True
    document._master_pages.remove(master_page)
    return part_name


def _master_page_sublist(master_page: HwpxOxmlMasterPage, *, create: bool = False) -> "_etree._Element | None":
    sub_list = master_page.element.find(f"{_HP}subList")
    if sub_list is None and create:
        sub_list = _append_child(master_page.element, f"{_HP}subList", dict(_default_sublist_attributes()))
        master_page.mark_dirty()
    return sub_list


def master_page_paragraphs(master_page: HwpxOxmlMasterPage) -> "tuple[HwpxOxmlParagraph, ...]":
    """The paragraphs of a master page's ``hp:subList``, as paragraph objects.

    A master page part gives a paragraph what it needs from a section (``mark_dirty``,
    ``document``), so an edit through these objects marks the part to be saved.
    """

    from .paragraph import HwpxOxmlParagraph

    sub_list = _master_page_sublist(master_page)
    if sub_list is None:
        return ()
    part = cast(Any, master_page)
    return tuple(HwpxOxmlParagraph(element, part) for element in sub_list.findall(f"{_HP}p"))


def clear_master_page_layout_cache(master_page: HwpxOxmlMasterPage) -> int:
    """Remove the line layout caches (``hp:linesegarray``) of a master page's paragraphs."""

    removed = 0
    for paragraph in master_page.element.iter(f"{_HP}p"):
        for child in [c for c in paragraph if str(c.tag).endswith("}linesegarray")]:
            paragraph.remove(child)
            removed += 1
    if removed:
        master_page.mark_dirty()
    return removed


def add_master_page_paragraph(
    master_page: HwpxOxmlMasterPage,
    text: str = "",
    *,
    style: "int | str | Style | None" = None,
    para_pr_id_ref: str | int | None = None,
    char_pr_id_ref: str | int | None = None,
) -> "HwpxOxmlParagraph":
    """Append a paragraph with *text* to a master page and return it (``MasterPage.add_paragraph``)."""

    from .paragraph import HwpxOxmlParagraph
    from .section import style_shape_refs

    style_id_ref, para_pr_id_ref, char_pr_id_ref = style_shape_refs(
        master_page.document, style, para_pr_id_ref, char_pr_id_ref
    )
    sub_list = _master_page_sublist(master_page, create=True)
    assert sub_list is not None
    owner = master_page.document
    attributes = paragraph_attributes(_paragraph_id(owner._id_source if owner is not None else None))
    if para_pr_id_ref is not None:
        attributes["paraPrIDRef"] = str(para_pr_id_ref)
    if style_id_ref is not None:
        attributes["styleIDRef"] = str(style_id_ref)
    element = _append_child(sub_list, f"{_HP}p", attributes)
    run = _append_child(element, f"{_HP}run", {"charPrIDRef": str(char_pr_id_ref if char_pr_id_ref is not None else "0")})
    _append_child(run, f"{_HP}t", {})
    paragraph = HwpxOxmlParagraph(element, cast(Any, master_page))
    if text:
        paragraph.text = text
    master_page.mark_dirty()
    return paragraph
