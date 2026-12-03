# SPDX-License-Identifier: Apache-2.0
"""`add_heading` 의 개요 스타일 해석과 개요 수준 결합.

## 이 모듈이 닫는 결함

5.x에서 개요 **스타일**과 개요 **수준**은 분리돼 있었다.
`set_paragraph_format(outline_level=1)` 은 새 `paraPr` 에
`<hh:heading type="OUTLINE" level="0">` 을 쓰지만 `styleIDRef` 는 건드리지
않는다. 그래서 "개요 번호는 붙는데 스타일은 바탕글(0)"인 문단이 나왔다.
반대로 스타일만 "개요 1"로 지정하면 스타일 자신의 `paraPr` 에 개요 정보가
있더라도 문단 수준에서는 그것을 선언하지 않는다.

`add_heading` 은 둘을 한 번에 묶는 유일한 경로다 — :func:`resolve_heading_style`
로 스타일을 정하고 :func:`bind_outline_level` 로 개요 수준을 보장한다.

## 스타일 해석 폴백

야생 문서는 스타일 이름이 바뀌어 있을 수 있다. 그래서 이름만 보지 않고,
마지막에 **구조**를 본다 — 스타일의 `paraPr` 가 이미 `hh:heading` 으로 그
수준을 선언하고 있으면 이름이 무엇이든 그 스타일이 그 수준의 개요다.
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

from ..errors import HwpxLookupError, HwpxValueError

if TYPE_CHECKING:
    from ..oxml import HwpxOxmlParagraph, Style
    from ..document import HwpxDocument

__all__ = [
    "MIN_HEADING_LEVEL",
    "MAX_HEADING_LEVEL",
    "resolve_heading_style",
    "ensure_outline_styles",
    "bind_outline_level",
]

#: HWPX 개요는 정확히 10수준이다(Skeleton 의 "개요 1"~"개요 10" = id 2~11).
MIN_HEADING_LEVEL = 1
MAX_HEADING_LEVEL = 10

_OUTLINE_NAME = "개요 {level}"
_OUTLINE_ENG_NAME = re.compile(r"^outline\s*(\d+)$", re.IGNORECASE)


def _check_level(level: int) -> int:
    if not isinstance(level, int) or isinstance(level, bool):
        raise HwpxValueError(
            f"level 은 정수여야 합니다 — {type(level).__name__} 을(를) 받았습니다.",
            code="heading-level-invalid",
            context={"requested": repr(level)},
            suggestion=f"{MIN_HEADING_LEVEL}..{MAX_HEADING_LEVEL} 사이의 정수를 주세요.",
        )
    if not MIN_HEADING_LEVEL <= level <= MAX_HEADING_LEVEL:
        raise HwpxValueError(
            f"개요 수준 {level} 은(는) 범위를 벗어났습니다.",
            code="heading-level-out-of-range",
            context={
                "requested": level,
                "min": MIN_HEADING_LEVEL,
                "max": MAX_HEADING_LEVEL,
            },
            suggestion=(
                "HWPX 개요는 1~10 수준입니다. 문서 제목에는 "
                "style= 로 그 문서에 실재하는 스타일을 지정하세요."
            ),
        )
    return level


def _style_declares_outline_level(
    document: "HwpxDocument", style: "Style", level: int
) -> bool:
    """스타일의 `paraPr` 가 이미 이 개요 수준을 선언하고 있는가.

    이름이 바뀐 야생 문서를 위한 구조 기반 폴백. `ParagraphProperty.heading`
    은 이미 파싱되는 필드라 추가 비용이 없다.
    """

    from ..oxml.formatting import para_pr_outline_level

    return para_pr_outline_level(document.oxml, style.para_pr_id_ref) == level


def resolve_heading_style(
    document: "HwpxDocument",
    *,
    level: int,
    style: "int | str | Style | None" = None,
) -> "Style":
    """개요 수준(또는 명시 *style*)에 해당하는 스타일을 돌려준다.

    폴백 순서:

    1. 명시 ``style`` — 이름·영문명·숫자 id (``doc.styles.resolve`` 위임)
    2. ``name == "개요 {level}"``
    3. ``eng_name == "Outline {level}"``
    4. ``paraPr`` 의 ``hh:heading`` 이 그 수준을 선언하는 스타일 (이름이 바뀐
       야생 문서 대응)
    5. 실패 → ``heading-style-missing``

    Raises:
        HwpxValueError: *level* 이 1~10 밖이다.
        HwpxLookupError: 명시 스타일이 없거나(``style-not-found`` /
            ``style-ambiguous``), 이 문서에 해당 개요 스타일이 없다
            (``heading-style-missing``).
    """

    if style is not None:
        # 명시 지정은 개요 수준과 무관하게 사용자 뜻이 우선이다. 실패 메시지
        # (가장 가까운 이름·모호성 후보)도 스타일 해석기가 만든다.
        return document.styles.resolve(style)

    _check_level(level)
    styles = document.oxml.styles
    wanted = _OUTLINE_NAME.format(level=level)

    for entry in styles.values():
        if (entry.name or "").strip() == wanted:
            return entry
    for entry in styles.values():
        match = _OUTLINE_ENG_NAME.match((entry.eng_name or "").strip())
        if match and int(match.group(1)) == level:
            return entry
    for entry in styles.values():
        if _style_declares_outline_level(document, entry, level):
            return entry

    available = list(document.styles.names)
    raise HwpxLookupError(
        f"level {level} 개요 스타일을 찾을 수 없습니다.",
        code="heading-style-missing",
        context={
            "level": level,
            "tried": [wanted, f"Outline {level}", f"paraPr heading level {level - 1}"],
            "available": available,
            "availableCount": len(available),
        },
        suggestion=(
            "이 문서에는 개요 스타일이 없습니다. "
            "doc.styles.ensure_outline_styles() 로 한/글의 개요 1~10 스타일을 만들거나, "
            'style="<이 문서의 스타일 이름>" 으로 직접 지정하거나, '
            "doc.styles.names 로 목록을 확인하세요."
        ),
    )


def ensure_outline_styles(document: "HwpxDocument") -> "tuple[Style, ...]":
    """개요 1~10 스타일을 보장하고 수준 순서로 돌려준다(``doc.styles.ensure_outline_styles()``).

    :func:`resolve_heading_style` 이 찾는 스타일이 있는 수준은 그대로 두고, 없는 수준만 한/글의
    새 문서(엔진의 기본 문서가 그것을 그대로 담는다)가 정의하는 대로 만든다: 이름 ``개요 N``·영문
    이름 ``Outline N``, 바탕글의 글자 모양, 바탕글의 문단 모양에 개요 N수준
    (``hh:heading type="OUTLINE" level="N-1"``)·왼쪽 여백 N×10pt·한글 줄 나눔 어절(``KEEP_WORD``)·
    자동 왼쪽 탭을 더한 문단 모양, 다음 스타일은 자기 자신. 1~7수준은 공백 최소값 20%다.
    개요 번호 모양(``outlineShapeIDRef``)이 머리에 없는 구역에는 한/글의 기본 번호 정의를 새로
    만들어 준다(``doc.styles.add_numbering()``).
    """

    made = False
    styles: list["Style"] = []
    for level in range(MIN_HEADING_LEVEL, MAX_HEADING_LEVEL + 1):
        try:
            styles.append(resolve_heading_style(document, level=level))
        except HwpxLookupError:
            styles.append(_make_outline_style(document, level))
            made = True
    if made:
        _ensure_outline_numbering(document)
    return tuple(styles)


def _make_outline_style(document: "HwpxDocument", level: int) -> "Style":
    base = document.oxml.styles.get("0") or next(iter(document.oxml.styles.values()), None)
    base_para = base.para_pr_id_ref if base is not None else None
    base_char = base.char_pr_id_ref if base is not None else None
    para_pr = document.styles.ensure_paragraph_format(
        base_para_pr_id_ref=base_para,
        heading={"type": "OUTLINE", "idRef": "0", "level": level - 1},
        margins={"left": 1000 * level},  # hp:case; hp:default holds twice that, as Hancom writes it
        break_setting={"break_non_latin_word": "KEEP_WORD"},
        tab_pr_id_ref=document.styles.ensure_tab_definition(auto_tab_left=True),
        condense=20 if level <= 7 else 0,
    )
    name = _OUTLINE_NAME.format(level=level)
    style_id = document.styles.ensure_style(
        name, style_type="PARA", eng_name=f"Outline {level}", para_pr_id_ref=para_pr,
        char_pr_id_ref=base_char if base_char is not None else 0, lang_id=1042, lock_form=False,
    )
    document.styles.ensure_style(name, next_style_id_ref=style_id)
    return document.styles.resolve(int(style_id))


def _ensure_outline_numbering(document: "HwpxDocument") -> None:
    made = None
    for section in document.sections:
        reference = section.properties.outline_shape_id_ref
        if reference is not None and document.styles.numbering(reference) is not None:
            continue
        if made is None:
            made = document.styles.add_numbering()
        section.properties.outline_shape_id_ref = made


def bind_outline_level(
    document: "HwpxDocument",
    paragraph: "HwpxOxmlParagraph",
    *,
    level: int,
) -> None:
    """문단의 `paraPr` 에 `<hh:heading type="OUTLINE">` 을 보장한다.

    스타일만 붙이면 한컴이 개요 번호를 매기지 않는다 — 5.x에서 개요 스타일과
    개요 수준이 분리돼 있던 결함이 여기서 닫힌다.
    """

    from . import layout as _layout

    _check_level(level)
    # The paragraph itself is the target: looking its index up in the list of every body paragraph,
    # and resolving that index back, made a run of headings quadratic.
    if _layout._body_indexes(document, [paragraph])[0] is not None:
        _layout.set_paragraph_format(document, paragraphs=[paragraph], outline_level=level)
        return
    # 방금 만든 문단이라 항상 찾힌다. 못 찾으면 조용히 넘어가는 대신 말한다 —
    # 개요 수준이 빠진 문단은 "번호가 안 붙는 제목"이라 무음 실패가 가장 나쁘다.
    raise HwpxLookupError(  # pragma: no cover - 방어
        "개요 수준을 붙일 문단을 문서에서 찾지 못했습니다.",
        code="paragraph-not-found",
        context={"level": level},
        suggestion="문단이 이 문서에 속해 있는지 확인하세요.",
    )
