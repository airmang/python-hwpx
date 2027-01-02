# SPDX-License-Identifier: Apache-2.0
"""``hwpx.capabilities`` — 기계가독 자기서술 (experimental, 5.6.0 신규).

동기(실측 드리프트 사례): 사람 손으로 갱신하는 자기서술 문서는 릴리스 트레인
하루 만에도 실표면과 드리프트한다. 이 모듈이 단일 진실 원천이고, 드리프트
가드 테스트가 다음 세 방향을 강제한다:

1. 여기 등재된 진입점은 전부 실제로 import 가능해야 한다.
2. ``editPlanOps``는 :data:`hwpx.plan.PLAN_OPS`·실행 디스패치·edit-plan JSON
   Schema enum과 일치해야 한다.
3. :data:`_CAPABILITY_AREAS`의 ``authoring_methods``는 라이브
   ``HwpxDocument``의 ``add_*`` 전수와 정확히 일치해야 한다 — **레지스트리를
   코드에 대조하는 방향**이다.
4. 매트릭스 행 제목은 ``docs/support-matrix.md`` 표의 행 제목과 집합 일치해야
   한다.

3번이 있는 이유: 4번만으로는 부족하다. 문서 둘이 서로 맞는다는 사실은 코드에
대해 아무것도 말해주지 않으므로, **양쪽에 다 없는** 능력은 통과한다. 실제로
``add_check_box``가 5.7.0에서 실한컴 수용 게이트까지 통과해 출하됐는데
레지스트리에도 매트릭스에도 없었다 — 이 부류의 드리프트를 "구조적으로
막는다"고 선언한 바로 다음 릴리스에서다. 코드에 대조해야 잡힌다.

**core는 환경 변수를 읽지 않는다** — 렌더 오라클 가용성은 여기 없다(자기서술은
``renderOracle.bundled="none"``으로 그 사실 자체를 말한다). 오라클 탐지·실행은
automation 계층(python-hwpx-automation)이 보고한다.
"""

from __future__ import annotations

import platform
from pathlib import Path
from typing import Any

from .errors import HwpxError

CAPABILITIES_SCHEMA = "hwpx.capabilities/v1"

_DIST_NAME = "python-hwpx"

#: extras 이름 → 그 extra가 끄는 런타임 모듈들. ``visual``은 5.0부터, ``xlsx``·``preview``는
#: 7.0부터(메일 머지·미리보기가 python-hwpx-automation으로 옮겨 갔다) 의도적으로 빈
#: extra(설치 호환 유지용)라 백킹 모듈이 없다. 아무것도 끌어오지 않으니 보고는 거짓이다
#: (6.x~7.0.0은 "백킹 모듈이 없으니 공허하게 참"으로 보고해, 맨 설치에서도 설치된 것으로 읽혔다).
_EXTRA_MODULES: dict[str, tuple[str, ...]] = {
    "visual": (),
    "xlsx": (),
    "preview": (),
}

#: ``extras`` 옆에 싣는 설명. 값이 모두 거짓인 까닭과 그 기능이 있는 곳.
_EXTRAS_NOTE = (
    "visual·xlsx·preview 는 예전 설치 명령(pip install \"python-hwpx[visual]\" 등)이 깨지지 "
    "않도록 이름만 남긴 빈 extra입니다. 설치해도 core에 더해지는 것이 없어 false 로 보고합니다. "
    "그 기능(렌더·시각 검증, xlsx 메일 머지, 미리보기)은 python-hwpx-automation 에 있습니다."
)

#: 능력 영역 레지스트리. ``matrix_row``는 ``docs/support-matrix.md`` 표 1열
#: 제목과 **정확히** 일치해야 한다(가드 테스트가 집합 대조). ``entry_points``는
#: ``"모듈:이름"`` — 전부 import 가능해야 한다(가드 테스트가 해석).
#: Every ``HwpxDocument.add_*`` method must be claimed by exactly one area.
#:
#: ``namespace`` 는 6.0 표면에서 그 영역이 사는 자리다. 표면 분할의 **근거가**
#: 이 레지스트리였으므로(설계서 §1.2 — 경계를 발명하지 않고 여기서 유도했다),
#: 근거와 결과가 어긋나지 않도록 매핑을 여기 박제한다. ``None`` 은 루트에
#: 남았거나(``add_paragraph``·``add_table``·``add_picture``) 파사드 밖 모듈이
#: 소유하는 영역이다.
#:
#: ``entry_points`` names modules, which is too coarse to notice a new
#: authoring method: ten areas all point at ``hwpx.document:HwpxDocument``. So
#: ``authoring_methods`` names the methods, and the guard in
#: ``tests/test_capabilities_surface.py`` compares this registry against the
#: live class.
#:
#: Why the guard runs in that direction: the previous guard compared the
#: registry's row titles against the row titles in ``docs/support-matrix.md``.
#: Two documents agreeing with each other says nothing about the code, so a
#: capability missing from *both* passed. ``add_check_box`` shipped in 5.7.0
#: with a real-Hancom acceptance gate and appeared in neither, one release
#: after the changelog announced that this class of drift was now structurally
#: blocked. Comparing against the class is the direction that can catch it.
_CAPABILITY_AREAS: tuple[dict[str, Any], ...] = (
    {
        "area": "paragraph-table-authoring",
        "namespace": None,
        "matrix_row": "문단·표 저작/편집",
        "entry_points": ("hwpx.document:HwpxDocument", "hwpx.model:Table"),
        "authoring_methods": ("add_heading", "add_paragraph", "add_section"),
    },
    {
        "area": "table-structure",
        "namespace": "doc.tables",
        "matrix_row": "표 구조 변경(행·열·표 삭제/삽입, 열 오토핏)",
        "entry_points": ("hwpx.table_patch:apply_table_ops", "hwpx.model:Table"),
        "authoring_methods": (),
    },
    {
        "area": "table-create",
        "namespace": None,
        "matrix_row": "표 생성(병합·중첩 포함)",
        "entry_points": ("hwpx.document:HwpxDocument",),
        "authoring_methods": ("add_table",),
    },
    {
        "area": "form-fill",
        "namespace": "doc.tables",
        "matrix_row": "양식 채움(byte-splice)",
        "entry_points": (
            "hwpx.patch:paragraph_patch",
            "hwpx.table_patch:fill_cells",
            "hwpx.body_patch:apply_body_ops",
        ),
        "authoring_methods": (),
    },
    {
        "area": "edit-plan",
        "namespace": None,
        "matrix_row": "편집 계획 실행(edit plan)",
        "entry_points": (
            "hwpx.plan:apply_edit_plan",
            "hwpx.plan:validate_edit_plan",
        ),
        "authoring_methods": (),
    },
    {
        "area": "shape-authoring",
        "namespace": "doc.shapes",
        "matrix_row": "도형 저작(선·사각형·타원)",
        "entry_points": ("hwpx.document:HwpxDocument", "hwpx.model:Shape"),
        "authoring_methods": (),
    },
    {
        "area": "shape-escape-hatch",
        "namespace": "doc.shapes",
        "matrix_row": "저수준 도형·컨트롤 탈출구",
        "entry_points": ("hwpx.document:HwpxDocument",),
        "authoring_methods": (),
    },
    {
        "area": "curve-objects",
        "namespace": "doc.shapes",
        "matrix_row": "arc·polygon·curve·connectLine",
        # 6.4: add_polygon() ships as doc.shapes-only by design (no root
        # _legacy shim — that surface only grandfathers pre-6.0 names, see
        # docs/support-matrix.md). It therefore never appears in
        # dir(HwpxDocument), so it cannot go in authoring_methods (the guard
        # in test_capabilities_surface.py compares this list against that
        # dir() and would flag it as phantom). entry_points still updates
        # because the field it drives (the public JSON's entryPoints) is
        # about where the capability starts, and doc.shapes hangs off
        # HwpxDocument regardless of the legacy-shim question.
        "entry_points": ("hwpx.document:HwpxDocument",),
        "authoring_methods": (),
    },
    {
        "area": "container-authoring",
        "namespace": "doc.shapes",
        "matrix_row": "그룹 개체(컨테이너)",
        # 6.5: add_container() ships as doc.shapes-only, same reasoning as
        # add_polygon()/add_arc() above — no root _legacy shim for a
        # post-6.0 capability, so it never appears in dir(HwpxDocument) and
        # cannot go in authoring_methods (see curve-objects' comment).
        "entry_points": ("hwpx.document:HwpxDocument",),
        "authoring_methods": (),
    },
    {
        "area": "picture",
        "namespace": None,
        "matrix_row": "그림 삽입/치환",
        "entry_points": ("hwpx.document:HwpxDocument",),
        "authoring_methods": ("add_picture",),
    },
    {
        "area": "chart",
        "namespace": "doc.shapes",
        "matrix_row": "차트",
        "entry_points": ("hwpx.document:HwpxDocument",),
        "authoring_methods": (),
    },
    {
        "area": "equation",
        "namespace": "doc.shapes",
        "matrix_row": "수식",
        "entry_points": ("hwpx.equation.authoring:latex_to_eqedit",),
        "authoring_methods": (),
    },
    {
        "area": "drop-cap",
        "namespace": "doc.shapes",
        "matrix_row": "문단 첫 글자 장식(드롭캡)",
        "entry_points": ("hwpx.document:HwpxDocument",),
        # 6.0 이후 신규 메서드(add_chart/add_equation과 달리 5.x 표면에
        # 없었다)는 루트 레거시 shim을 받지 않고 doc.shapes에만 산다 --
        # dir(HwpxDocument)에 add_drop_cap이 없으므로(document-metadata의
        # doc.parts-only 선례와 같은 이유로) authoring_methods=().
        "authoring_methods": (),
    },
    {
        "area": "redline",
        "namespace": "doc.tracking",
        "matrix_row": "변경추적(redline)",
        "entry_points": ("hwpx.tools.redline:verify_redline",),
        "authoring_methods": (),
    },
    {
        "area": "highlight",
        "namespace": "doc.text",
        "matrix_row": "형광펜(하이라이트)",
        "entry_points": ("hwpx.document:HwpxDocument",),
        "authoring_methods": (),
    },
    {
        "area": "border-fill-image-gradient",
        "namespace": "doc.styles",
        "matrix_row": "테두리 채우기(이미지·그라데이션)",
        "entry_points": ("hwpx.document:HwpxDocument",),
        "authoring_methods": (),
    },
    {
        "area": "memo",
        "namespace": "doc.notes",
        "matrix_row": "메모(코멘트)",
        "entry_points": ("hwpx.document:HwpxDocument",),
        "authoring_methods": (),
    },
    {
        "area": "footnote-endnote",
        "namespace": "doc.notes",
        "matrix_row": "각주/미주",
        "entry_points": ("hwpx.document:HwpxDocument",),
        "authoring_methods": (),
    },
    {
        "area": "toc-crossref",
        "namespace": "doc.refs",
        # 7.0: doc.refs가 차례(tables_of_contents·add_table_of_contents)와 상호
        # 참조(cross_references·add_cross_reference)를 읽고 만든다. 지원 매트릭스의
        # 실한컴 근거(구조 15/15·페이지 정합 5/5)는 아래 모듈 함수가 쓴 차례라
        # 진입점은 그대로 둔다.
        "matrix_row": "네이티브 목차(TOC)/상호참조",
        "entry_points": ("hwpx.tools.toc_author:add_native_toc",),
        # 6.8 트레인㉚: add_bookmark/add_hyperlink는 여기 있었으나(오귀속),
        # 이 영역의 지원 매트릭스 근거는 TOC 얘기뿐(구조 15/15·페이지 정합
        # 5/5) -- 하이퍼링크·책갈피는 독립 실한컴 검증 이력이 없다. 편집기
        # 표면 인벤토리(트레인㉙)가 찾아낸, 요소 축이 아니라 캐파빌리티
        # 영역 축에서 일어난 "혼합 지원 영역 오염"과 동형인 문제라 별도
        # 영역("hyperlink-bookmark")으로 분리했다.
        "authoring_methods": (),
    },
    {
        "area": "title-mark",
        "namespace": None,
        # 자리: HwpxOxmlParagraph.add_title_mark. doc.refs에는 없어 namespace는
        # None이고 진입점은 문단 클래스다(ENG-33).
        "matrix_row": "차례 숨기기·제목 차례 표시",
        # 6.15 트레인 — DEV-044(hp:titleMark, 스키마는 구조 선언·의미는
        # 미문서화). 6.13/6.14는 캐럿 문단 타겟팅을 실측할 수단이 없어
        # 저작 보류였으나(자동화가 캔버스 클릭·키 입력 둘 다 못 닿음),
        # 6.15 박스 COM `SetPos`+`MarkTitle`/`HideTitle` 3변형이 타겟팅을
        # 확정했다 — 마크는 항상 캐럿 문단에 들어간다. add_title_mark는
        # HwpxOxmlParagraph에만 있다(HwpxDocument 루트에는 없음, dir()로
        # 직접 확인) — master-page/field_marks와 같은 이유로
        # authoring_methods=()(루트 add_* 대조 가드가 phantom으로 잡음).
        # toc-crossref와 네임스페이스는 같으나(둘 다 차례 관련) entry_points가
        # 다른 진입 경로(hwpx.tools.toc_author 모듈 함수 vs 문단 메서드)라
        # 별도 영역으로 분리 — toc-crossref의 "혼합 지원 영역 오염" 방지
        # 원칙과 같은 이유.
        "entry_points": ("hwpx.oxml.paragraph:HwpxOxmlParagraph",),
        "authoring_methods": (),
    },
    {
        "area": "encrypted-hwpx",
        "namespace": None,
        "matrix_row": "암호화 HWPX",
        "entry_points": (),
        "authoring_methods": (),
    },
    {
        "area": "hwp5-binary",
        "namespace": None,
        "matrix_row": "HWP 5.x 바이너리",
        "entry_points": ("hwpx.document:HwpxDocument",),
        "authoring_methods": (),
    },
    {
        "area": "form-field-create",
        "namespace": "doc.fields",
        "matrix_row": "누름틀(form field) 생성",
        "entry_points": ("hwpx.document:HwpxDocument",),
        "authoring_methods": (),
    },
    {
        "area": "check-box",
        "namespace": "doc.fields",
        "matrix_row": "체크박스 양식개체",
        "entry_points": ("hwpx.document:HwpxDocument",),
        "authoring_methods": (),
    },
    {
        "area": "document-options-compatibility",
        "namespace": "doc.parts",
        "matrix_row": "문서 옵션·호환성",
        # 6.6: set_compatible_document_target_program()/set_layout_
        # compatibility_flags()/set_doc_option_link_info()/
        # set_paragraph_auto_spacing() ship as doc.parts-only, same
        # no-root-shim reasoning as container-authoring/curve-objects above
        # — post-6.0 capability, so it never appears in dir(HwpxDocument).
        "entry_points": ("hwpx.document:HwpxDocument",),
        "authoring_methods": (),
    },
    # 6.8 트레인㉚ 이하 7개 -- 편집기 표면 인벤토리(트레인㉙)가 찾은, 실제로
    # 동작하는데 캐파빌리티 추적이 전혀 없던 기능들을 등재한다. authoring_
    # methods를 전부 ()로 비운 것은 의도적이다: test_capabilities_surface.py
    # ::test_registry_covers_every_authoring_method_on_the_facade가 add_*
    # 이름만 대조하는데(코드 확인됨), 이 7개 영역의 실제 진입점(set_*/
    # ensure_*/bullet/replace/fill_by_path 등)은 전부 add_*가 아니라서
    # 여기 넣으면 "존재하지 않는 메서드를 주장"하는 phantom으로 잡힌다 —
    # add_hyperlink/add_bookmark를 옮겨받은 hyperlink-bookmark만 예외.
    {
        "area": "page-layout",
        "namespace": "doc.page",
        "matrix_row": "페이지 레이아웃(용지·여백·머리말/꼬리말·쪽번호·단·줄번호·격자·요소 숨김)",
        "entry_points": ("hwpx.document:HwpxDocument",),
        "authoring_methods": (),
    },
    {
        "area": "character-formatting",
        "namespace": "doc.styles",
        "matrix_row": "문자 서식(굵게·기울임·밑줄·글꼴·크기·색 등)",
        "entry_points": ("hwpx.document:HwpxDocument",),
        "authoring_methods": (),
    },
    {
        "area": "list-formatting",
        "namespace": "doc.styles",
        "matrix_row": "목록 서식(글머리표·번호매기기)",
        "entry_points": ("hwpx.document:HwpxDocument",),
        "authoring_methods": (),
    },
    {
        "area": "font-registration",
        "namespace": "doc.styles",
        "matrix_row": "글꼴 등록",
        "entry_points": ("hwpx.document:HwpxDocument",),
        "authoring_methods": (),
    },
    {
        "area": "find-replace",
        "namespace": "doc.text",
        "matrix_row": "찾아바꾸기",
        "entry_points": ("hwpx.document:HwpxDocument",),
        "authoring_methods": (),
    },
    {
        # id 붙은 글 덩어리: 짧은 목록으로 읽고(outline) id로 일괄 바꾼다(apply_changes).
        # 기존 문단의 글만 바꾸고 새 요소를 만들지 않으므로 원장 라우팅은 없다
        # (find-replace와 같은 원칙).
        "area": "text-blocks",
        "namespace": "doc.text",
        "matrix_row": "id 기반 글 읽기·일괄 바꿈(text blocks)",
        "entry_points": ("hwpx.document:HwpxDocument",),
        "authoring_methods": (),
    },
    {
        "area": "hyperlink-bookmark",
        "namespace": "doc.refs",
        "matrix_row": "하이퍼링크·책갈피",
        "entry_points": ("hwpx.document:HwpxDocument",),
        "authoring_methods": (),
    },
    {
        "area": "document-merge",
        "namespace": None,
        "matrix_row": "문서 끼워 넣기(문서 병합)",
        # 6.9 트레인㉝ — 편집기 표면 인벤토리(트레인㉙)의 macOS 메뉴 전수
        # 스캔이 찾은 신규 갭("입력→문서 끼워 넣기…"). mail-merge와 같은
        # 이유로 namespace=None, 순수 hwpx.tools 모듈 함수(연 문서에 다른
        # 문서의 본문을 헤더 참조 재매핑과 함께 끼워 넣는다 — 새 요소를
        # 만드는 게 아니라 기존 요소를 헤더 공유 자원 재매핑과 함께
        # 복사하는 구조라 coverage_ledger 요소 등록은 없다, mail-merge·
        # table-navigation-fill·find-replace와 같은 원칙).
        "entry_points": (
            "hwpx.tools.document_merge:append_document",
            "hwpx.tools.document_merge:insert_document",
        ),
        "authoring_methods": (),
    },
    {
        "area": "dutmal-compose",
        "namespace": "doc.shapes",
        "matrix_row": "덧말·글자 겹치기",
        # 6.9 트레인㉞ — add_dutmal()/add_composed_character() ship as
        # doc.shapes-only, same reasoning as add_polygon()/add_arc()/
        # add_container() above — no root _legacy shim for a post-6.0
        # capability, so neither appears in dir(HwpxDocument) and cannot go
        # in authoring_methods (see curve-objects' comment).
        "entry_points": ("hwpx.document:HwpxDocument",),
        "authoring_methods": (),
    },
    {
        "area": "document-metadata",
        "namespace": "doc.parts",
        "matrix_row": "문서 정보(메타데이터)",
        # 6.12 트레인㊸ — 편집기 메뉴 표면 역매핑(트레인㊷)이 찾은 신규 갭
        # ("파일→문서 정보…"). doc.parts.metadata(읽기)/.set_document_
        # metadata(쓰기)는 doc.parts-only, document-options-compatibility와
        # 같은 이유로 authoring_methods=()(set_* 이름이라 add_* 대조
        # 가드가 phantom으로 잡음).
        "entry_points": ("hwpx.document:HwpxDocument",),
        "authoring_methods": (),
    },
    {
        "area": "master-page",
        "namespace": "doc.parts",
        "matrix_row": "바탕쪽",
        # 6.13 트레인㊻ — 편집기 메뉴 표면 역매핑(트레인㊷)이 [부분 대응]
        # (읽기만, 쓰기 없음)으로 지목한 갭. doc.parts.add_master_page는
        # add_*로 이름 붙었지만 doc.parts-only(HwpxDocument 루트에는 없음,
        # dir()로 직접 확인) — drop-cap과 같은 이유로
        # authoring_methods=()(루트 add_* 대조 가드가 phantom으로 잡음).
        "entry_points": ("hwpx.document:HwpxDocument",),
        "authoring_methods": (),
    },
    {
        "area": "date-time-proofreading-mark-fields",
        "namespace": None,
        # 자리: HwpxOxmlParagraph.add_date_field·add_proofreading_mark·
        # add_path_field. doc.fields에는 없어 namespace는 None이다(ENG-33).
        "matrix_row": "날짜/시간·교정 부호·파일 이름 필드",
        # 6.13 트레인㊻ — 팀장 실한컴 macOS GUI 프로브①③(2026-08-11)의
        # gold를 직접 역설계. add_date_field/add_proofreading_mark는
        # HwpxOxmlParagraph에만 있다(HwpxDocument 루트에는 없음, dir()로
        # 직접 확인) — master-page/dutmal-compose와 같은 이유로
        # authoring_methods=()(루트 add_* 대조 가드가 phantom으로 잡음).
        # hp:fieldBegin 계열이라 form-field-create/check-box와 같은
        # doc.fields 네임스페이스를 공유(같은 XML 메커니즘, 다른
        # FieldType 값). 6.14 트레인㊽b — add_path_field(type=PATH)도
        # 같은 field_marks.py·같은 hp:fieldBegin 계열이라 별도 영역을
        # 안 만들고 이 영역에 합류(행 제목도 갱신) — 실 코퍼스(트레인㊺가
        # 이미 확보, markdown_export/99_all_in_one_stress.hwpx)만으로
        # 계약이 나와 GUI 프로브 불필요했다.
        "entry_points": ("hwpx.oxml.paragraph:HwpxOxmlParagraph",),
        "authoring_methods": (),
    },
    {
        "area": "index-mark",
        "namespace": None,
        # 자리: HwpxOxmlParagraph.add_index_mark. doc.refs에는 없어 namespace는
        # None이다(ENG-33).
        "matrix_row": "색인 표시",
        # P4 — 팀장 실한컴 GUI 프로브 gold 2건(1키/2키) 역설계.
        # HwpxOxmlParagraph.add_index_mark만 있다(HwpxDocument 루트에는
        # 없음) — title-mark와 같은 이유로 authoring_methods=(). title-mark
        # 와 같은 doc.refs 네임스페이스(둘 다 "본문 문단에 다는 색인/차례
        # 계열 마크")지만 별도 영역이다: 겨냥하는 요소도(hp:indexmark vs
        # hp:titleMark) 편집기 메뉴도 다르고, 한 영역에 묶으면 매트릭스
        # 등급 하나로 두 기능의 검증 상태를 뭉개게 된다(toc-crossref의
        # "혼합 지원 영역 오염" 방지 원칙).
        "entry_points": ("hwpx.oxml.paragraph:HwpxOxmlParagraph",),
        "authoring_methods": (),
    },
    {
        "area": "mail-merge-field",
        "namespace": None,
        # 자리: HwpxOxmlParagraph.add_mail_merge_field. doc.fields에는 없어
        # namespace는 None이다(ENG-33).
        "matrix_row": "메일머지 표시 필드",
        # P4 — 팀장 실한컴 GUI 프로브 gold 역설계. 기존 "mail-merge"
        # 영역에 합치지 않고 새로 만든 이유: 그 영역은 namespace=None ·
        # 진입점이 순수 모듈 함수(hwpx.tools.mail_merge:merge_template_rows) ·
        # 등급이 Edit(기존 hp:t 텍스트 치환, 새 요소를 안 만든다)인 반면
        # 이쪽은 doc.fields 문단 메서드 · Create(hp:fieldBegin
        # type="MAILMERGE"를 새로 만든다)다 — 합치면 한 영역이 두 진입
        # 경로·두 등급을 갖는 "혼합 지원 영역 오염"이 된다(toc-crossref에서
        # 하이퍼링크·책갈피를 떼어낸 것과 같은 판단). 행 제목도 기존 행이
        # "placeholder 템플릿 배치 생성"으로 스코프를 명시하고 있어 이
        # 기능을 담을 수 없다. date-time-proofreading-mark-fields와 같은
        # field_marks.py·같은 hp:fieldBegin 계열이지만 그쪽에 합류시키지
        # 않은 것도 같은 이유다 — 그 행은 "입력 > 필드" 계열 3종이고
        # 메일머지 표시는 "도구 > 메일 머지" 메뉴다. 7.0: 그 "mail-merge" 영역(배치
        # 생성)은 python-hwpx-automation(hwpx_automation.mail_merge)으로 옮겨 이
        # 레지스트리에서 빠졌다. 필드를 만드는 이 영역은 파일에 적는 일이라 엔진에 남는다.
        "entry_points": ("hwpx.oxml.paragraph:HwpxOxmlParagraph",),
        "authoring_methods": (),
    },
    {
        "area": "license-mark",
        "namespace": "doc.parts",
        "matrix_row": "라이선스 표시(CCL)",
        # P4 — 팀장 실한컴 GUI 프로브 gold 역설계. doc.parts.set_license_
        # mark/remove_license_mark는 set_* 이름이라 document-options-
        # compatibility·document-metadata와 같은 이유로
        # authoring_methods=(). 트레인㊺가 "CCL 전용 요소는 없다, 그림+
        # 하이퍼링크 조합일 뿐"이라고 판정했던 자리를 실측이 뒤집었다 —
        # hh:licensemark는 실제로 이 메뉴가 쓰는 전용 문서 수준 레코드다
        # (배지 그림은 그 판정대로 별개의 hp:pic+href).
        "entry_points": ("hwpx.document:HwpxDocument",),
        "authoring_methods": (),
    },
)

#: 패키지에 동봉되는 계약 문서 이름 → 파일. MCP resources 표면의 원천.
_CONTRACT_DOCS: dict[str, str] = {
    "support-matrix": "support-matrix.md",
    "recipes-traversal": "recipes-traversal.md",
    "mutation-semantics": "mutation-semantics.md",
    "known-traps": "known-traps.md",
    "api-index": "api-index.md",
    "task-examples": "task-examples.md",
}

_CONTRACT_DOCS_DIR = Path(__file__).resolve().parent / "data" / "contract_docs"

#: 파사드 계약의 일부로 인정하는 dunder(락 생성기와 같은 규칙).
_PUBLIC_DUNDERS = frozenset({"__init__", "__repr__", "__enter__", "__exit__"})

#: 옛 루트 이름(6.x 위임 shim)이 사라진 major. ``_document._legacy`` 와 같은 값이어야 한다.
_LEGACY_REMOVED_IN = "7.0"


def _extra_installed(extra: str) -> bool:
    """그 extra가 이 설치에 기능을 더했는지.

    7.0의 extras는 전부 의도적으로 빈 extra다(설치 호환 유지 — ``visual``은 5.0부터,
    ``xlsx``·``preview``는 7.0부터). 끌어오는 모듈이 없으니 설치했든 안 했든 core에
    더해지는 것이 없다: 거짓이다(:data:`_EXTRAS_NOTE`). 백킹 모듈이 있는 extra는 지금
    없고, 생기더라도 동적 프로브(find_spec/import_module)는 쓰지 않는다 — core의 importlib
    표면은 boundary ratchet상 ``from importlib import resources`` 한 형태뿐이다.
    """

    return False


def _package_version() -> str:
    from . import __version__

    return str(__version__)


# 진입점 실해석(import_module)은 런타임에 없다 — core의 동적 import 능력은
# __init__의 핀된 lazy 로더뿐(boundary ratchet). 레지스트리 진입점이 전부
# 해석되는지는 tests/test_capabilities_surface.py의 드리프트 가드가 실측한다.


def describe_capabilities() -> dict[str, Any]:
    """설치된 core의 기계가독 자기서술 — ``hwpx.capabilities/v1``.

    전부 실측이다: 버전은 배포 메타데이터, extras는 그 extra가 끌어오는 것(빈 extra는
    거짓, 까닭은 ``extrasNote``), 표면 목록은
    라이브 ``__all__``, op 어휘는 실행기 디스패치와 같은 표. 렌더 오라클은
    core에 없다는 사실 자체를 보고한다(측정 없는 가용성 주장 금지).
    """

    from . import __all__ as stable_names
    from .experimental import __all__ as experimental_names
    from .plan import PLAN_OPS

    return {
        "schemaVersion": CAPABILITIES_SCHEMA,
        "package": {"name": _DIST_NAME, "version": _package_version()},
        "python": platform.python_version(),
        "extras": {name: _extra_installed(name) for name in _EXTRA_MODULES},
        "extrasNote": _EXTRAS_NOTE,
        "renderOracle": {
            "bundled": "none",
            "note": (
                "core는 렌더 백엔드를 동봉하지 않습니다(RenderBackend 주입 seam). "
                "실한컴 오라클 탐지·실행과 그 가용성 보고는 python-hwpx-automation"
                "이 소유합니다."
            ),
        },
        "editPlanOps": sorted(PLAN_OPS),
        "schemas": sorted(_SCHEMA_BUILDERS),
        "surfaces": {
            "stable": sorted(stable_names),
            "experimental": sorted(experimental_names),
        },
        "features": [
            {
                "area": row["area"],
                "matrixRow": row["matrix_row"],
                "namespace": row.get("namespace"),
                "entryPoints": list(row["entry_points"]),
            }
            for row in _CAPABILITY_AREAS
        ],
        "contractDocuments": sorted(_CONTRACT_DOCS),
        "surfaceShape": {
            "root": _root_surface_size(),
            "legacyShimCount": _legacy_shim_count(),
            "legacyShimsRemovedIn": _LEGACY_REMOVED_IN,
            "note": (
                "root 는 파사드의 공개 멤버 수다. legacyShimCount 는 5.x 이름을 "
                "아직 받아 주는 위임 shim 수로, 6.x 는 79였고 7.0에서 0이 됐다 — 옛 "
                "이름을 부르면 새 자리를 알려 주는 오류가 난다."
            ),
        },
    }


def _root_surface_size() -> int:
    """6.0 파사드의 공개 멤버 수 — 클래스 자기 ``__dict__`` 만 센다."""

    from .document import HwpxDocument

    return sum(
        1
        for name in vars(HwpxDocument)
        if not name.startswith("_") or name in _PUBLIC_DUNDERS
    )


def _legacy_shim_count() -> int:
    """5.x 이름을 아직 받아 주는 위임 shim 수(6.x 는 79). 7.0에서 0이다.

    지운 이름 표(``REMOVED_NAMES``) 가운데 ``HwpxDocument`` 에 아직 남은 것을 센다 —
    표가 아니라 클래스를 보므로, 누가 옛 이름을 되살리면 이 수가 말한다.
    """

    import inspect

    from ._document._legacy import REMOVED_NAMES
    from .document import HwpxDocument

    return sum(
        1
        for name in REMOVED_NAMES
        if inspect.getattr_static(HwpxDocument, name, None) is not None
    )


def contract_document(name: str) -> str:
    """패키지에 동봉된 계약 문서(markdown 원문)를 돌려준다.

    이름 어휘는 ``describe_capabilities()["contractDocuments"]``와 같다. 미지 이름은
    typed 거부(fail-closed).
    """

    filename = _CONTRACT_DOCS.get(name)
    if filename is None:
        raise HwpxError(
            f"미지 계약 문서 '{name}'입니다.",
            code="contract-document-unknown",
            suggestion=f"가능한 이름: {', '.join(sorted(_CONTRACT_DOCS))}",
        )
    path = _CONTRACT_DOCS_DIR / filename
    try:
        return path.read_text(encoding="utf-8")
    except OSError as exc:
        raise HwpxError(
            f"계약 문서가 패키지에 없습니다: {name}",
            code="contract-document-missing",
            context={"path": str(path)},
            suggestion=(
                "개발 체크아웃이라면 scripts/sync_contract_docs.py를 실행해 "
                "docs/ 원본을 data/contract_docs/로 동기화하세요."
            ),
        ) from exc


def find_names(query: str, *, limit: int = 20) -> list[str]:
    """Search the public names for *query* and return the matching lines, best first.

    It looks in the bundled API index (every public name with its signature and
    one-line description) and in the "XML → public name" tables of the trap
    list, so a query may be a word (``"footnote"``), part of a name
    (``"column width"``), an XML attribute (``"numberingType"``) or Korean
    (``"표 번호"``). Words are matched without regard to case, and ``camelCase``
    also as ``snake_case``. Lines that hold every word come first; when none
    does, lines that hold the most words. An empty list means nothing matched:
    the feature may not exist as a public name.
    """

    import re

    words = [word.lower() for word in query.split()]
    if not words:
        return []
    forms = [
        {word, re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", original).lower()}
        for word, original in zip(words, query.split())
    ]
    lines: list[str] = []
    for line in contract_document("known-traps").splitlines():
        if line.startswith("| ") and "`" in line and not line.startswith("| ---"):
            lines.append(" | ".join(cell.strip() for cell in line.strip("|").split("|")))
    for line in contract_document("api-index").splitlines():
        if line.startswith("- `"):
            lines.append(line[2:])
    scored: list[tuple[int, int, str]] = []
    for position, line in enumerate(lines):
        low = line.lower()
        hits = sum(1 for alternatives in forms if any(form in low for form in alternatives))
        if hits:
            scored.append((-hits, position, line))
    scored.sort()
    if scored and scored[0][0] == -len(forms):
        scored = [row for row in scored if row[0] == -len(forms)]
    return [line for _, _, line in scored[: max(0, limit)]]


#: ``task-examples`` 문서의 줄 머리말 → :func:`task_example` 이 돌려주는 키.
_TASK_FIELDS = {"하는 일": "summary", "찾는 말": "keywords", "입력": "inputs", "공개 이름": "names", "한계": "limits"}


def _task_sections() -> dict[str, dict[str, str]]:
    tasks: dict[str, dict[str, str]] = {}
    for section in contract_document("task-examples").split("\n## ")[1:]:
        task, _, body = section.partition("\n")
        text, _, rest = body.partition("```python\n")
        entry = {"task": task.strip(), **dict.fromkeys(_TASK_FIELDS.values(), "")}
        for line in text.splitlines():
            label, colon, value = line.removeprefix("- ").partition(": ")
            if colon and label in _TASK_FIELDS:
                entry[_TASK_FIELDS[label]] = value
        entry["code"] = rest.partition("```")[0]
        tasks[entry["task"]] = entry
    return tasks


def task_examples(query: str = "") -> list[str]:
    """Names of the common tasks this install has an example for, e.g. ``"edit-table-cell"``.

    *query* (Korean or English words) keeps the tasks whose description mentions them, best
    first. Pass a name to :func:`task_example` for the code.
    """

    words = query.lower().split()
    scored: list[tuple[int, int, str]] = []
    for position, (task, entry) in enumerate(_task_sections().items()):
        text = " ".join((task, entry["summary"], entry["keywords"])).lower()
        hits = sum(word in text for word in words)
        if hits or not words:
            scored.append((-hits, position, task))
    return [task for _, _, task in sorted(scored)]


def task_example(task: str) -> dict[str, str]:
    """The example for one task: its complete ``code`` and what it needs and does not do.

    Keys: ``task``, ``summary``, ``keywords``, ``inputs``, ``names`` (the public names used),
    ``limits`` and ``code``, which saves a copy and reopens it to check. ``code`` is empty for a
    task another package does; ``names`` and ``limits`` then say which. The text is the bundled
    ``contract_document("task-examples")``, so it fits the installed version.
    """

    tasks = _task_sections()
    found = tasks.get(task)
    if found is None:  # another name of one task, such as "edit-table"
        named = [entry for entry in tasks.values() if task in entry["keywords"].split(", ")]
        found = named[0] if len(named) == 1 else None
    if found is None:
        raise HwpxError(
            f"예제가 없는 작업 '{task}'입니다.",
            code="contract-task-example-unknown",
            suggestion=f"가능한 이름: {', '.join(tasks)}",
        )
    return found


def _mutation_report_json_schema() -> dict[str, Any]:
    """``hwpx.mutation-report/v1``의 JSON Schema.

    형태의 진실 원천은 :mod:`hwpx.mutation_report`의 ``to_dict()``들이다 —
    테스트가 실제 리포트 사영을 이 스키마로 검증해 두 표현의 드리프트를 막는다.
    최상위 필수 키 9개는 automation의 동결 계약(FROZEN_MUTATION_REPORT_KEYS)과
    같다.
    """

    verification_value = {"enum": ["passed", "failed", "not_performed"]}
    counts = {
        "type": "object",
        "required": ["verified", "changed"],
        "properties": {
            "verified": {"type": "integer", "minimum": 0},
            "changed": {"type": "integer", "minimum": 0},
        },
    }
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "$id": "https://airmang.github.io/python-hwpx/schemas/mutation-report-v1.json",
        "title": "hwpx.mutation-report/v1",
        "type": "object",
        "required": [
            "schemaVersion",
            "ok",
            "path",
            "requestedMode",
            "actualMode",
            "fallbackUsed",
            "changedParts",
            "preservation",
            "verification",
        ],
        "properties": {
            "schemaVersion": {"const": "hwpx.mutation-report/v1"},
            "ok": {"type": "boolean"},
            "path": {"type": ["string", "null"]},
            "requestedMode": {"enum": ["patch", "rebuild", "auto"]},
            "actualMode": {"enum": ["patch", "rebuild"]},
            "fallbackUsed": {"type": "boolean"},
            "notices": {"type": "array", "items": {"type": "string"}},
            "hasConversionLoss": {"type": "boolean"},
            "conversionReport": {
                "type": "object",
                "required": ["unconverted", "dropped", "damaged"],
                "properties": {
                    "unconverted": {"type": "object", "additionalProperties": {"type": "integer", "minimum": 0}},
                    "dropped": {"type": "object", "additionalProperties": {"type": "integer", "minimum": 0}},
                    "damaged": {"type": "object", "additionalProperties": {"type": "integer", "minimum": 0}},
                },
            },
            "changedParts": {
                "type": "array",
                "items": {
                    "type": "object",
                    "required": ["path", "reason", "ranges"],
                    "properties": {
                        "path": {"type": "string"},
                        "reason": {"enum": ["dirty-part", "unexpected"]},
                        "ranges": {
                            "type": ["array", "null"],
                            "items": {
                                "type": "object",
                                "required": ["start", "end", "coordinateSpace"],
                                "properties": {
                                    "start": {"type": "integer", "minimum": 0},
                                    "end": {"type": "integer", "minimum": 0},
                                    "coordinateSpace": {
                                        "const": "uncompressed-part-bytes"
                                    },
                                },
                            },
                        },
                    },
                },
            },
            "preservation": {
                "type": "object",
                "required": [
                    "untouchedPartPayloads",
                    "untouchedLocalZipRecords",
                    "wholePackageIdentical",
                ],
                "properties": {
                    "untouchedPartPayloads": counts,
                    "untouchedLocalZipRecords": counts,
                    "wholePackageIdentical": {"type": "boolean"},
                    "zipRecordsRewritten": {"type": "string"},
                    "outputReadBack": {"const": False},
                },
            },
            "verification": {
                "type": "object",
                "required": ["package", "openSafety", "reopen", "visual"],
                "properties": {
                    "package": verification_value,
                    "openSafety": verification_value,
                    "reopen": verification_value,
                    "visual": verification_value,
                },
            },
            # 7.0: doc.save(..., quality=policy) 가 돌린 품질 게이트의 VisualCompleteReport.
            # 선택 키라서 필수 키 9개(동결 계약)는 그대로다.
            "quality": {"type": "object"},
        },
    }


def _capabilities_json_schema() -> dict[str, Any]:
    """``hwpx.capabilities/v1``의 JSON Schema."""

    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "$id": "https://airmang.github.io/python-hwpx/schemas/capabilities-v1.json",
        "title": CAPABILITIES_SCHEMA,
        "type": "object",
        "required": [
            "schemaVersion",
            "package",
            "python",
            "extras",
            "renderOracle",
            "editPlanOps",
            "schemas",
            "surfaces",
            "features",
            "contractDocuments",
        ],
        "properties": {
            "schemaVersion": {"const": CAPABILITIES_SCHEMA},
            "package": {
                "type": "object",
                "required": ["name", "version"],
                "properties": {
                    "name": {"const": _DIST_NAME},
                    "version": {"type": "string"},
                },
            },
            "python": {"type": "string"},
            "extras": {
                "type": "object",
                "additionalProperties": {"type": "boolean"},
            },
            "extrasNote": {"type": "string"},
            "renderOracle": {
                "type": "object",
                "required": ["bundled", "note"],
                "properties": {
                    "bundled": {"const": "none"},
                    "note": {"type": "string"},
                },
            },
            "editPlanOps": {"type": "array", "items": {"type": "string"}},
            "schemas": {"type": "array", "items": {"type": "string"}},
            "surfaces": {
                "type": "object",
                "required": ["stable", "experimental"],
                "properties": {
                    "stable": {"type": "array", "items": {"type": "string"}},
                    "experimental": {"type": "array", "items": {"type": "string"}},
                },
            },
            "features": {
                "type": "array",
                "items": {
                    "type": "object",
                    "required": ["area", "matrixRow", "namespace", "entryPoints"],
                    "properties": {
                        "area": {"type": "string"},
                        "matrixRow": {"type": "string"},
                        "namespace": {"type": ["string", "null"]},
                        "entryPoints": {
                            "type": "array",
                            "items": {"type": "string"},
                        },
                    },
                },
            },
            "contractDocuments": {"type": "array", "items": {"type": "string"}},
            "surfaceShape": {
                "type": "object",
                "required": [
                    "root",
                    "legacyShimCount",
                    "legacyShimsRemovedIn",
                    "note",
                ],
                "properties": {
                    "root": {"type": "integer"},
                    "legacyShimCount": {"type": "integer"},
                    "legacyShimsRemovedIn": {"type": "string"},
                    "note": {"type": "string"},
                },
            },
        },
    }


def _edit_plan_schema() -> dict[str, Any]:
    from .plan import edit_plan_json_schema

    return edit_plan_json_schema()


def _plan_report_schema() -> dict[str, Any]:
    from .plan import plan_report_json_schema

    return plan_report_json_schema()


_SCHEMA_BUILDERS: dict[str, Any] = {
    "hwpx.edit-plan/v1": _edit_plan_schema,
    "hwpx.plan-report/v1": _plan_report_schema,
    "hwpx.mutation-report/v1": _mutation_report_json_schema,
    "hwpx.capabilities/v1": _capabilities_json_schema,
}


def contract_json_schema(name: str) -> dict[str, Any]:
    """계약 스키마를 이름으로 돌려준다(라이브 빌드 — 파일 박제 없음).

    이름 어휘는 ``describe_capabilities()["schemas"]``와 같다. 미지 이름은 typed 거부.
    """

    builder = _SCHEMA_BUILDERS.get(name)
    if builder is None:
        raise HwpxError(
            f"미지 계약 스키마 '{name}'입니다.",
            code="contract-schema-unknown",
            suggestion=f"가능한 이름: {', '.join(sorted(_SCHEMA_BUILDERS))}",
        )
    return builder()


def verify_self_description() -> list[str]:
    """설치된 휠에서 자기서술이 실표면과 맞는지 직접 검사한다.

    왜 라이브러리 안에 있나: 5.6.0의 CHANGELOG는 이 부류의 드리프트를 "이제
    구조적으로 막습니다"라고 **선언**했고, 바로 다음 릴리스에서 같은 드리프트를
    냈다. 두 번째 선언은 신뢰받을 이유가 없다. 그래서 선언 대신 **누구나 자기
    설치본에서 돌려 볼 수 있는 검사**를 동봉한다 —
    ``python -m hwpx.capabilities --verify``.

    저장소의 테스트가 아니라 설치된 패키지에서 도는 것이 요점이다. 사용자가
    받은 휠이 실제로 무엇을 할 수 있는지 그 휠 자신에게 물어볼 수 있다.

    Returns:
        위반 목록. 빈 리스트면 자기서술이 실표면과 일치한다.
    """

    from .document import HwpxDocument

    problems: list[str] = []

    live = {name for name in dir(HwpxDocument) if name.startswith("add_")}
    registered: dict[str, str] = {}
    for row in _CAPABILITY_AREAS:
        for method in row.get("authoring_methods", ()):
            if method in registered:
                problems.append(
                    f"authoring method {method!r} is claimed by both "
                    f"{registered[method]!r} and {row['area']!r}"
                )
            registered[method] = row["area"]

    for method in sorted(live - set(registered)):
        problems.append(
            f"HwpxDocument.{method} exists but no capability area claims it; "
            "the self-description understates what this install can do"
        )
    for method in sorted(set(registered) - live):
        problems.append(
            f"capability registry claims HwpxDocument.{method}, which this "
            "install does not have; the self-description overstates it"
        )

    matrix_rows = {row["matrix_row"] for row in _CAPABILITY_AREAS}
    try:
        text = contract_document("support-matrix")
    except HwpxError as exc:  # pragma: no cover - only when the doc is absent
        problems.append(f"bundled support matrix is unreadable: {exc}")
    else:
        documented = {
            line.split("|")[1].strip()
            for line in text.splitlines()
            if line.startswith("|")
        }
        for row in sorted(matrix_rows - documented):
            problems.append(f"capability area {row!r} has no support-matrix row")

    problems.extend(_verify_surface_shape())
    return problems


def _verify_surface_shape() -> list[str]:
    """6.0 표면 서술이 실제 클래스와 맞는지 검사한다.

    레지스트리가 표면 분할의 근거였으므로, 그것이 가리키는 네임스페이스가
    실재하지 않으면 자기서술이 거짓을 말하는 것이다.
    """

    from .document import HwpxDocument

    problems: list[str] = []
    root_members = {
        name
        for name in vars(HwpxDocument)
        if not name.startswith("_") or name in _PUBLIC_DUNDERS
    }

    for row in _CAPABILITY_AREAS:
        namespace = row.get("namespace")
        if namespace is None:
            continue
        if not namespace.startswith("doc."):
            problems.append(
                f"capability area {row['area']!r} names namespace {namespace!r}, "
                "which is not a doc.* path"
            )
            continue
        attribute = namespace.split(".", 1)[1]
        if attribute not in root_members:
            problems.append(
                f"capability area {row['area']!r} claims namespace {namespace!r}, "
                "which this install does not expose"
            )

    from ._document._legacy import LEGACY_REMOVED_IN

    if LEGACY_REMOVED_IN != _LEGACY_REMOVED_IN:
        problems.append(
            f"legacy shim removal version disagrees: capabilities says "
            f"{_LEGACY_REMOVED_IN!r}, the shim module says {LEGACY_REMOVED_IN!r}"
        )

    return problems


def _safe_output() -> None:
    """한글을 못 찍는 콘솔에서도 도움말이 오류로 끝나지 않게 한다."""

    import sys

    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None:
            reconfigure(errors="backslashreplace")


def _print_tasks(query: str = "") -> int:
    import sys

    _safe_output()
    found = task_examples(query)
    if not found:
        print(f"no task matches {query!r}", file=sys.stderr)
        return 1
    print(f"python-hwpx {_package_version()} 작업별 예제")
    for task in found:
        print(f"  {task:<18} {task_example(task)['summary']}")
    print("코드 보기: python -m hwpx help <작업>")
    print('공개 이름 찾기: python -m hwpx.capabilities --find "column width"')
    return 0


def _print_example(task: str) -> int:
    import sys

    _safe_output()
    try:
        entry = task_example(task)
    except HwpxError as exc:
        print(exc, file=sys.stderr)
        similar = task_examples(task)
        if similar:
            print(f"비슷한 작업: {', '.join(similar)}", file=sys.stderr)
        return 1
    for label, key in _TASK_FIELDS.items():
        if key != "keywords":
            print(f"# {label}: {entry[key]}")
    if entry["code"]:
        print()
        print(entry["code"], end="")
    return 0


def _verify_main(argv: list[str] | None = None) -> int:
    import argparse
    import json as _json
    import sys

    parser = argparse.ArgumentParser(
        prog="python -m hwpx.capabilities",
        description="Report or verify this install's machine-readable self-description.",
    )
    parser.add_argument(
        "--verify",
        action="store_true",
        help="check the self-description against the installed surface",
    )
    parser.add_argument(
        "--find",
        metavar="WORDS",
        help='search the public names, e.g. --find "column width" or --find numberingType',
    )
    parser.add_argument(
        "--tasks",
        nargs="?",
        const="",
        metavar="WORDS",
        help='list the tasks with an example, or those matching WORDS, e.g. --tasks "table cell"',
    )
    parser.add_argument("--example", metavar="TASK", help="print one task's example, e.g. --example edit-table-cell")
    args = parser.parse_args(argv)

    if args.tasks is not None:
        return _print_tasks(args.tasks)
    if args.example is not None:
        return _print_example(args.example)
    if args.find is not None:
        found = find_names(args.find)
        for line in found:
            print(line)
        if not found:
            print(f"no public name matches {args.find!r}", file=sys.stderr)
        return 0 if found else 1

    if not args.verify:
        print(_json.dumps(describe_capabilities(), ensure_ascii=False, indent=2))
        return 0

    problems = verify_self_description()
    for problem in problems:
        print(f"self-description error: {problem}", file=sys.stderr)
    if problems:
        print(
            f"{len(problems)} self-description problem(s) found in "
            f"python-hwpx {_package_version()}",
            file=sys.stderr,
        )
        return 1
    print(
        f"python-hwpx {_package_version()}: self-description matches the "
        f"installed surface ({len(_CAPABILITY_AREAS)} capability areas)"
    )
    return 0


__all__ = [
    "CAPABILITIES_SCHEMA",
    "describe_capabilities",
    "contract_document",
    "contract_json_schema",
    "find_names",
    "task_example",
    "task_examples",
    "verify_self_description",
]


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(_verify_main())
