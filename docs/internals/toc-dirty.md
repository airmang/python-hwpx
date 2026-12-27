# 목차 필드(TABLEOFCONTENTS)와 dirty="1"

한/글의 자동 목차는 `<hp:fieldBegin type="TABLEOFCONTENTS">` 필드로 표현됩니다. `toc.refresh_on_open = True`로 설정하면 라이브러리가 필드에 `dirty="1"`을 기록해 한/글에 갱신을 요청합니다. 한/글 2024는 표·그림만 모으는 차례를 문서를 열 때 채웁니다(아래 실측). 다른 버전은 재지 않았습니다.

## 목차 필드의 구조

이 라이브러리는 한/글이 직접 저장한 문서를 리버스 엔지니어링해 목차 필드 계약을 재현합니다(`src/hwpx/tools/toc_author.py`). 골자는:

- `<hp:fieldBegin type="TABLEOFCONTENTS">`가 `TableOfContents:set:...` Command 문자열과 함께 목차 영역을 엽니다.
- 링크가 있는 제목 항목은 HYPERLINK 필드로, 하나의 `<hp:t>` 안에 "제목텍스트 + 점선(dot-leader) `<hp:tab>` + 쪽번호" 형태를 담습니다. 쪽번호는 중첩된 `hp:tab`의 tail에 들어갑니다.
- 항목의 앵커는 대상 문단의 `id` 속성입니다. 따라서 목차가 가리키는 제목 문단은 **문서 전체에서 유일한 id**를 가져야 합니다(`ensure_paragraph_anchor_id`가 이를 보장). 한/글이 새로 생성한 문단은 상수 id `2147483648`을 공유하는 경우가 있어 앵커로는 쓸 수 없습니다(`src/hwpx/tools/toc_fidelity.py`의 `NON_UNIQUE_PARA_ID`).

## 제목 차례 없이 표·그림 차례 만들기

개요 문단이 없어도 표와 그림의 캡션을 모으는 차례 필드를 넣을 수 있습니다.

| `doc.refs.add_table_of_contents`에 넘길 인자 | `ContentsMake` | 근거와 확인 범위 |
| --- | ---: | --- |
| `lists=("tables",)` | 2 | #961 제보자가 수동으로 ‘차례 새로 고침’을 실행하자 ‘표 차례’ 제목, 표 캡션, 쪽 번호가 나타났습니다. |
| `lists=("pictures",)` | 4 | 기존 한/글 2024 측정 기록(`f1f10f1a`)에서 31을 27로 바꾸자 그림 차례만 빠졌습니다. 이 차이로 그림 단독 값 4를 추론했습니다. |
| `lists=("tables", "pictures")` | 6 | #961 제보자가 한/글로 저장한 필드 명령에 `TableOfContents:set:139:ContentsMake:uint:6`이 기록돼 있었습니다. |

세 경우 모두 제목 차례 비트 1과 개요 비트 16을 빼고 저장합니다. `title`의 기본값은 그대로
`"<제목 차례>"`입니다. 갱신 전에도 표 차례로 보이게 하려면 `title="<표 차례>"`를 함께 넘기세요. 한/글이 차례를 채우면 `title`에
다른 글을 주었어도 `<표 차례>`, `<그림 차례>`로 바뀝니다.

새 차례는 `toc.entries`가 비어 있고 `toc.refresh_on_open`이 `True`입니다. **한/글 2024(13.0.0.653)는
세 경우 모두 문서를 열 때 묻지 않고 항목을 채웠습니다**(2026-12-27, #961). 캡션이 있는 표와 그림이 세 개씩 든
문서에서 2는 표 캡션만, 4는 그림 캡션만, 6은 둘 다 모았고 쪽 번호가 실제 쪽과 같았습니다. 다른 버전에서 항목이
비어 있으면 ‘차례 새로 고침’을 실행하세요.

이미 항목이 있는 표·그림 차례(`ContentsMake` 2·4·6)에서 `toc.rebuild()`를 호출하면 기존 캡션과
쪽 번호를 그대로 두고 `dirty="1"`만 설정합니다. 이때 첫 번째 제목 아래에서 탭으로 글과 쪽 번호를
구분한 문단은 캡션 항목일 수 있습니다. `add_native_toc`에 이 조합과 함께 비어 있지 않은 `headings`를
넘기면 제목 문단을 쓸 곳이 없어 `toc-lists-unmeasured` 오류가 납니다.

## 제목 차례에서 dirty="1"이 하는 일

`doc.refs.add_table_of_contents()`와 `toc.rebuild()`는 개요나 스타일로 모은 제목 항목의 쪽 번호를
비우고 갱신을 요청합니다. 표·그림 차례가 함께 있으면 그 부분은 다시 쓰지 않습니다.
저수준 함수 `add_native_toc()`를 직접 호출하면 제목 항목의 쪽 번호에 추정치가 들어갑니다.

`mark_toc_dirty(doc)`는 문서의 모든 차례에 `dirty="1"`을 설정하고 표시한 필드 수를 돌려줍니다.
쪽 번호가 달라지는 편집 뒤에 문서 전체의 차례를 갱신하도록 요청할 때 씁니다.

## 제목을 직접 준 목차는 기본이 dirty="0"

한/글이 차례를 다시 만들 때는 필드의 수집 규칙에 따라 제목 문단을 새로 모읍니다.
`add_native_toc(headings=[...])`에 직접 준 문단이 이 규칙에 맞지 않으면 갱신 과정에서 항목과 링크가
사라질 수 있습니다. 그래서 `headings`를 직접 주면 `dirty`의 기본값은 `False`입니다.

## 자동화 환경에서의 갱신

기존 제목 차례의 렌더 검증에서는 `hwpx_automation.office.rendering.oracle.refresh_document`가
`dirty="1"`인 문서를 열어 저장하고 닫는 방식으로 갱신했습니다. 표·그림만 모으는 차례는
위의 별도 실측으로 확인했습니다.

한 가지 실측된 함정: **재생성 중인 세션에서 곧바로 PDF export를 시도하면 이 한/글 빌드가 크래시**합니다(잘린 PDF 후 프로세스 사망). 그래서 refresh와 render는 의도적으로 별개의 세션으로 분리됩니다.

## 중요한 한계: dirty는 "신선도 표시"가 아니다

`dirty="1"`은 **갱신 요청**이지, 캐시된 쪽번호가 맞는지 틀린지를 알려주는 **신선도(staleness) 표시가 아닙니다**. `src/hwpx/tools/toc_fidelity.py`가 이 구분을 명확히 합니다:

> the TOC block only recomputes after an explicit 차례 새로 고침 — so `dirty` is NOT a reliable staleness marker and the only honest verdict comes from comparing cached page numbers against rendered ones (Hancom render -> fitz words).

즉:

- 파일 안의 목차 쪽번호를 보고 "dirty가 꺼져 있으니 맞다"고 단정할 수 없습니다. 한/글이 재계산하기 전까지는, 그 숫자는 그저 캐시일 뿐입니다.
- 목차 쪽번호가 정말 맞는지 **정직하게 검증**하려면, 한/글로 렌더한 뒤 실제 렌더된 쪽번호와 캐시 값을 비교해야 합니다(`toc_fidelity`가 하는 일). 오라클이 없으면 이 검사는 구조 검증(`render_checked=False`)으로 낮춰지며, 통과로 위장하지 않습니다.

## CROSSREF는 다르다

같은 필드 계열이지만 페이지 상호참조(`<hp:fieldBegin type="CROSSREF">`)는 동작이 다릅니다. **실제 한/글에서 확인된 동작**: CROSSREF 캐시는 편집/저장 시 **자동으로** 재계산됩니다(`src/hwpx/tools/toc_fidelity.py`·`toc_author.py`에 measured로 기록). 목차 블록처럼 명시적 재생성 트리거가 필요하지 않습니다.

## 실전 요약

- 특정 차례만 갱신하려면 `toc.refresh_on_open = True`로 요청하세요. 표·그림 차례만 있는 경우에는 `toc.rebuild()`도 기존 항목을 보존하고 갱신만 요청합니다.
- `headings`로 개요가 아닌 문단을 제목으로 준 목차는 dirty로 두지 마세요. 한/글이 다시 만들면서 항목과 링크가 사라집니다(그래서 이때 기본값이 `dirty=False`).
- 라이브러리가 채운 쪽번호는 추정치입니다. 최종 값은 한/글이 만듭니다.
- 목차 정합을 **검증**하려면 한/글 렌더와 비교하세요. `dirty` 값만으로 신선도를 판단하지 마세요.
- 목차가 가리키는 제목 문단은 유일한 `id`를 가져야 합니다(상수 id `2147483648`은 앵커로 부적합).
