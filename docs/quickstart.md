# 5분 안에 HWPX 문서 다루기

이 가이드는 `python-hwpx`를 처음 접하는 분을 위한 초간단 튜토리얼입니다. 처음에는 `new/open -> add/edit -> save` 흐름만 익히면 충분합니다. 바이트 스트림, 패키지 조작, XML 심화는 뒤로 미뤄도 된다.

> **Python 블록 판정:** [실행 분류 ledger](python-example-ledger.json)가 이
> current manual의 모든 Python 블록을 동결합니다. **독립 실행 예제** 표시가
> 없는 블록은 기존 입력 파일이나 앞 문맥이 필요한 조각입니다.

## 준비물

```bash
pip install python-hwpx
```

기존 `python-hwpx[visual]` 설치 명령도 호환을 위해 허용하지만
그 extra는 비어 있어 이미지·PDF 렌더링 패키지를 설치하지 않는다. 렌더와
PDF 이미징 실행이 필요하면 companion인 `python-hwpx-automation[oracle]`의
설치·사용 문서를 따른다.

이 문서는 **경로 기반 예제**부터 시작한다. 손에 `.hwpx` 파일이 이미 있다면 바로 열어서 수정하면 되고, 없으면 새 문서를 하나 만들면 된다.

## 1. 새 문서 만들고 저장하기

가장 쉬운 시작은 빈 문서를 만들고 문단 하나를 넣은 뒤 저장하는 것이다.

**독립 실행 예제** — 빈 작업 디렉터리와 core wheel만으로 실행됩니다.
<!-- standalone-python-example -->

```python
from pathlib import Path

from hwpx import HwpxDocument

Path("output").mkdir(parents=True, exist_ok=True)

document = HwpxDocument.new()
document.add_paragraph("python-hwpx로 만든 첫 문서")
document.save("output/hello.hwpx")

print("저장 완료: output/hello.hwpx")
```

`HwpxDocument.new()`는 기본 템플릿이 포함된 새 HWPX 문서를 만든다. `save()`는 원자적 쓰기(임시 파일 → rename)와 ZIP 무결성 검증을 수행한다.

## 2. 기존 문서 열어 수정하기

이미 있는 파일을 고칠 때는 `open()`으로 열고, 수정한 뒤 다른 이름으로 저장하면 된다.
아래는 방금 1번에서 만든 `output/hello.hwpx`를 그대로 이어서 고치므로, 준비된 입력
파일이 따로 없어도 실행된다.

```python
from pathlib import Path

from hwpx import HwpxDocument

Path("output").mkdir(parents=True, exist_ok=True)

with HwpxDocument.open("output/hello.hwpx") as document:
    document.add_paragraph("자동화로 추가한 검토 문단")
    document.save("output/hello-updated.hwpx")

print("저장 완료: output/hello-updated.hwpx")
```

`HwpxDocument.open()`은 파일 경로뿐 아니라 바이트, 파일 객체도 받을 수 있다. 하지만 첫 시작은 경로 기반 예제가 가장 덜 헷갈린다. `with`를 쓰면 블록 종료 시점에 내부 자원 정리도 자동으로 끝난다.

## 3. 문서 읽기 — 텍스트 추출

고치기 전에 무엇이 들어 있는지부터 보고 싶을 때가 많다. 방금 만든 파일의
텍스트를 그대로 꺼내 보자.

```python
from hwpx import TextExtractor

extractor = TextExtractor("output/hello-updated.hwpx")
print(extractor.extract_text())
```

서식·중첩 표·각주까지 함께 다루는 순회 방법은 {doc}`usage`와 API 레퍼런스에서
이어진다.

이미 연 문서라면 `doc.text.plain()`이 한/글의 "텍스트로 저장"과 같은 평문을 돌려준다.
`list_labels=True`는 번호·글머리표 표지를, `notes=True`는 각주·미주를 제자리에 넣는다. 다른 선택 인자는
{doc}`usage`의 "평문 내보내기" 절에, 한/글 없이 줄 배치 정보를 쓰는 실험 기능 `write_line_caches`는 같은
문서의 "줄 배치 정보 쓰기" 절에 있다.

## 4. 첫 성공 다음에 자주 하는 편집

문서를 한 번 저장해봤다면, 그다음은 보통 문단, 표, 메모 순서로 간다. 아래는
2번의 결과 파일을 이어받아 그대로 실행되는 한 덩어리 스크립트다.

```python
from hwpx import HwpxDocument

document = HwpxDocument.open("output/hello-updated.hwpx")

# 문단 추가와 삭제
paragraph = document.add_paragraph("잠시 있다 사라질 문단")
print("추가된 문단:", paragraph.text)
paragraph.remove()

# 표와 메모 추가
section = document.sections[0]
paragraph = document.add_paragraph("검토용 문단", section=section)

table = document.add_table(rows=2, cols=2, section=section)
table.set_cell_text(0, 0, "항목")
table.set_cell_text(0, 1, "값")
table.set_cell_text(1, 0, "상태")
table.set_cell_text(1, 1, "검토 중")

memo = document.notes.add_memo(
    "이 문단을 다시 확인하세요.",
    paragraph=paragraph,
)
print("메모 ID:", memo.id)
print("필드 ID:", memo.field_id)

document.save("output/hello-final.hwpx")
print("저장 완료: output/hello-final.hwpx")
```

```{note}
섹션에는 최소 하나의 단락이 필요합니다. 마지막 단락을 삭제하면 `ValueError`가 발생합니다.
```

메모 모양은 메모마다가 아니라 구역마다다(한/글과 같다). 모양을 바꾸려면 `document.notes.set_memo_shape(document.styles.ensure_memo_shape(...), section=0)`. 더 복잡한 표 편집, 병합 셀, 섹션 추가/삭제는 {doc}`usage`에서 이어서 보면 된다.

## 5. 저장에는 영수증이 따라온다

`save(...)`는 이번 저장이 실제로 무엇을 했는지
기계 판독 가능한 `MutationReport`로 돌려준다 — 어떤 모드로 저장됐는지, 손대지
않은 영역이 바이트 그대로인지까지.

```python
from hwpx import HwpxDocument

document = HwpxDocument.open("output/hello-final.hwpx")
document.add_paragraph("영수증 확인용 문단")

report = document.save("output/hello-receipt.hwpx")
print("저장 모드:", report.actual_mode)
print("미수정 파트 검증:", report.preservation.untouched_part_payloads.to_dict())
```

`mode="patch", fallback="error"`를 명시하면 보존 등급 미달 시 출력하지 않는다.
기본 `auto`는 달성 가능한 등급을 고른다. `report.ok`와 시각 검증 여부는 별개다.
전체 규칙은 {doc}`safe-write-contract` 참고.

## 6. 저장 방식 더 보기

기본은 경로를 주는 `save()`다. 메모리 안에서 계속 다뤄야 하면 스트림(`save(stream)`)이나 바이트 직렬화(`to_bytes()`)도 쓸 수 있다.

```python
from io import BytesIO

buf = BytesIO()
document.save(buf)

raw = document.to_bytes()
print("바이트 길이:", len(raw))
```

## 7. 파일이 없으면 기본 템플릿 바이트로 열기

파일 경로 없이도 바로 문서를 열 수 있다. 다만 이건 첫 성공 다음 단계로 보면 된다.

**독립 실행 예제** — 내장 템플릿 바이트만 사용합니다.
<!-- standalone-python-example -->

```python
from io import BytesIO

from hwpx import HwpxDocument
from hwpx.templates import blank_document_bytes

source = BytesIO(blank_document_bytes())
document = HwpxDocument.open(source)
print("총 섹션 수:", len(document.sections))
```

## 다음 단계

- {doc}`usage`에서 문단, 표, 메모, 섹션, 추출, 검증, 패키지 조작까지 이어서 보기
- {doc}`examples`에 있는 실행 가능한 예제 스크립트로 전체 흐름 익히기
- 양식을 만들거나 채우려면 `document.fields.add`/`document.fields.fill`, 수식을 넣으려면
  `document.shapes.add_equation`+`from hwpx.equation import latex_to_eqedit` (수식 변환은 7.0에서
  `hwpx.equation`의 stable 이름이다. [지원 매트릭스](support-matrix.md)에 등급·근거)
- 기능별 지원 등급이 궁금하면 [지원 매트릭스](support-matrix.md) 참고
- 이전 API 경로를 쓰고 있다면 [6.0 마이그레이션 가이드](migration-6.0.md), 6.x에서 올린다면
  [7.0 이주 가이드](migration-7.0.md) 참고
- XML 구조와 매니페스트가 궁금하면 {doc}`schema-overview` 참고
- 설치 검증이나 개발 환경 점검은 {doc}`installation` 참고
