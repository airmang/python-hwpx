# 사용 가이드

python-hwpx는 HWPX 컨테이너를 검증하고 편집하기 위한 여러 계층의 API를 제공합니다. 이 문서에서는 패키지 수준에서 문서를 여는 방법부터 문단과 주석을 다루는 고수준 도구까지 핵심 사용 패턴을 소개합니다.

> **Python 블록 판정:** [실행 분류 ledger](python-example-ledger.json)가 이
> current manual의 모든 Python 블록을 동결합니다. **독립 실행 예제** 표시가
> 없는 블록은 기존 입력 파일이나 앞 문맥이 필요한 조각입니다.

> **예제 관례** — 아래 예제는 대부분 `HwpxDocument.new()` 로 시작한다. 붙여넣어
> 그대로 실행되게 하기 위해서다(문서 예제는 CI 가 설치된 휠에서 실행한다).
> 자기 파일에 쓰려면 그 줄을 `HwpxDocument.open("your-document.hwpx")` 로 바꾸면
> 된다 — 나머지는 같다.

## CLI 워크플로

라이브러리 API 외에도 템플릿 보존형 작업 흐름을 위한 CLI를 제공합니다.

```bash
# 한/글에서 열리는지, 내용이 빠지는지 한 번에 점검 (종료 코드 0 통과, 1 실패, 2 파일 없음)
hwpx-check sample.hwpx
hwpx-check sample.hwpx --json
hwpx-check sample.hwpx --fail-on repaired

# 패키지 구조 점검
hwpx-validate-package sample.hwpx

# XML-first 편집용 unpack / pack (기본값: XML/HWPF 바이트 보존)
hwpx-unpack sample.hwpx ./sample-unpacked
hwpx-unpack sample.hwpx ./sample-pretty --pretty-xml
hwpx-pack ./sample-unpacked ./sample-repacked.hwpx

# 템플릿 분석과 작업 디렉터리 추출
hwpx-analyze-template sample.hwpx --extract-dir ./template-parts --json
hwpx-pack ./template-parts ./template-roundtrip.hwpx
hwpx-validate-package ./template-roundtrip.hwpx

# 텍스트 추출
hwpx-text-extract sample.hwpx --output sample.txt

# 문서 구조 변화 징후 점검
hwpx-page-guard --reference sample.hwpx --output edited.hwpx
```

7.0에서 Markdown 추출(`hwpx-text-extract --format markdown`)과 서식 규칙 점검(`hwpx-check-format`)은
[`python-hwpx-automation`](https://github.com/airmang/python-hwpx-automation)으로 옮겼습니다
(`pip install -U python-hwpx-automation`). 이 패키지의 CLI는 파일에 적힌 내용을 읽고 쓰는 일만 합니다.

`hwpx-check`는 패키지·스키마·참조·표 배치 검사를 한 번에 돌리고, 항목마다 한/글 2024에서 실제로 벌어지는 일로 등급을 붙입니다: `cannot-open`(열지 못함), `content-loss`(열리지만 내용 일부가 보이지 않음), `repaired`(한/글이 고쳐 읽음), `note`(차이 없음). 앞의 둘이 없으면 통과입니다. 한/글로 문서를 열어 보지는 않으며, 돌리지 못한 검사는 `not checked:` 줄에 사유와 함께 나옵니다. 파이썬에서는 `from hwpx.tools.check import check`로 같은 결과(`report.ok`, `report.findings`, `report.checks`, `report.to_dict()`)를 받습니다. 다른 도구가 만든 HWPX를 검증할 때는 이 명령을 쓰십시오. 문서 서식 규칙 점검은 python-hwpx-automation의 `hwpx-check-format`입니다.

암호 걸린 문서와 배포용 문서는 실패가 아니라 참고 항목(`encrypted-password`, `encrypted-distribution`)으로 나오고 `report.complete`가 거짓입니다. 내용까지 점검하려면 `check(path, password="...")`로 암호를 줍니다. 배포용 문서는 풀 수 없습니다. 명령줄에 암호를 남기지 않도록 `hwpx-check`는 암호 인자를 받지 않습니다. 기본 종료 코드 0이라도 `--json`의 `complete`가 거짓이면 일부 검사를 수행하지 못한 것입니다.

첫 암호화 파트에서 암호를 확인할 수 없으면 두 번째와 마지막 파트가 있을 때 추가로 대조합니다. 다른 파트에서 암호가 확인되면 읽지 못한 파트를 `cannot-open`으로 보고합니다. 어느 쪽에서도 암호를 확인하지 못하면 암호 오류와 손상을 구분할 수 없습니다. 이때 `ok=True`여도 `complete=False`이므로 원본과 암호를 확인하세요.

`hwpx-page-guard`는 실제 렌더러의 쪽수를 계산하지 않고, 구조 및 텍스트 통계를 비교해 편집 전후 변화 징후를 점검하는 도구입니다.

`hwpx-validate-package`는 고정 기본 경로를 전제로 두지 않고 `container.xml`과 실제 rootfile/manifest 관계를 따라가며 검사합니다. 엔진이 열 수 있는 비표준 패키지는 에러 대신 경고로 분리해 볼 수 있습니다.

`hwpx-analyze-template --extract-dir`는 `mimetype`, `META-INF/container.xml`, rootfile, manifest 관련 파일, 중요 자산, `.hwpx-pack-metadata.json`을 포함한 작업 디렉터리를 만듭니다. 다시 묶고 구조를 점검하는 흐름을 돕기 위한 것이며, 렌더링 결과까지 보장하지는 않습니다.

## 대량 보고서를 한 번에 쓰기

표가 수천 개인 보고서를 데이터에서 찍어 낼 때는 `WriteOnlyDocument`를 쓴다. 칸을 객체로 남기지 않아 빠르다.
쓴 것은 다시 읽거나 고칠 수 없다. 고쳐야 하면 저장한 파일을 `HwpxDocument.open`으로 연다.

<!-- standalone-python-example -->
```python
from hwpx.write_only import WriteOnlyCell, WriteOnlyDocument

doc = WriteOnlyDocument()
bold = doc.base.styles.ensure_run(bold=True)
gray = doc.base.styles.ensure_border_fill(fill_color="#EEEEEE")

def title(text):
    return WriteOnlyCell(text, char_pr_id_ref=bold, border_fill_id_ref=gray)

doc.add_heading("점검 보고서", level=1)
for number in range(1, 4):
    doc.add_paragraph(f"자산 {number}")
    rows = [[title("항목"), title("결과")], ["전원", "정상"], ["온도", "24도"]]
    doc.add_table(rows, column_widths=[12000, 30000], header_rows=1)
doc.save("write-only-report.hwpx")
```

- 서식, 용지, 머리말은 `doc.base`(보통의 `HwpxDocument`)에서 만든다. 표지가 있는 양식 뒤에 이어 쓰려면
  `WriteOnlyDocument(HwpxDocument.open("template.hwpx"))`처럼 넘긴다.
- `rows`에는 제너레이터를 줘도 된다. 한 번만 읽고, 도중에 실패하면 그 표는 들어가지 않는다.
- 칸을 합치려면 `WriteOnlyCell(..., col_span=2, row_span=2)`로 쓰고, 덮인 자리는 행에서 뺀다.
- 칸 값은 글(`str`)만 받는다. 숫자는 `str()`이나 서식 문자열로 바꿔 넣는다.
- 표는 쪽을 넘어 이어진다(`treat_as_char=False`). `HwpxDocument.add_table`의 기본값과 다르다.
- 문단, 제목, 표만 쓴다. 그림이나 각주가 필요하면 `doc.base`에 먼저 넣는다.
- 저장할 때 파일 검사는 `HwpxDocument.save`와 같이 한다. 큰 문서에서는 이 검사가 쓰기보다 오래 걸린다.

## 빠른 예제 모음

### 예제 1: 문단 수 세기

<!-- standalone-python-example -->

```python
from hwpx import HwpxDocument

document = HwpxDocument.new()
print("paragraphs:", len(document.paragraphs))
```

### 예제 2: 빈 템플릿으로 새 문서 생성

**독립 실행 예제** — 빈 작업 디렉터리와 core wheel만으로 실행됩니다.
<!-- standalone-python-example -->

```python
from hwpx import HwpxDocument

document = HwpxDocument.new()
document.add_paragraph("첫 문단입니다.")
document.save("new-document.hwpx")
```

### 예제 3: 특정 단어 일괄 교체

<!-- standalone-python-example -->

```python
from hwpx import HwpxDocument

document = HwpxDocument.new()
document.text.replace("TODO", "DONE", text_color="#FF0000")
document.save("my-document-updated.hwpx")
```

### 예제 4: 문서 전체 메모 확인

<!-- standalone-python-example -->

```python
from hwpx import HwpxDocument

document = HwpxDocument.new()
for memo in document.notes.memos:
    print(memo.id, memo.text)
```

### 예제 5: 매니페스트에서 섹션 경로 추출

<!-- standalone-python-example -->

```python
from hwpx import HwpxDocument

document = HwpxDocument.new()
print(document.package.section_paths())
```


### 예제 6: 메모리 버퍼로 저장하기

<!-- standalone-python-example -->

```python
from io import BytesIO

from hwpx import HwpxDocument

document = HwpxDocument.new()
buffer = BytesIO()
document.save(buffer)
raw_bytes = buffer.getvalue()
print("bytes:", len(raw_bytes))
```

### 예제 7: 다른 파일명으로 저장하기

<!-- standalone-python-example -->

```python
from pathlib import Path

from hwpx import HwpxDocument

Path("output").mkdir(parents=True, exist_ok=True)

document = HwpxDocument.new()
document.save("output/copy.hwpx")
```

품질 관문에 렌더러를 주려면 `pipeline=`에 `SavePipeline(oracle_factory=...)`를 넘깁니다. 렌더러는 정책이 렌더링할
때만 만들어집니다(python-hwpx-automation은 여기에 한/글 백엔드를 줍니다). 아래 공장은 렌더러가 없다고 답합니다.

<!-- standalone-python-example -->

```python
from pathlib import Path

from hwpx import HwpxDocument, QualityPolicy, SavePipeline

Path("output").mkdir(parents=True, exist_ok=True)


def no_renderer(**options):
    print("renderer asked:", options)
    return None


policy = QualityPolicy(render_check="auto", require_visual_complete=False)
document = HwpxDocument.new()
document.add_paragraph("렌더러를 준 저장")
report = document.save("output/checked.hwpx", quality=policy, pipeline=SavePipeline(oracle_factory=no_renderer))
print(report.quality.visual_complete_status, report.quality.render_checked)  # unverified False
```

### 예제 8: 바이트 스트림에서 열기

```python
from io import BytesIO
from pathlib import Path

from hwpx import HwpxDocument

raw = Path("my-document.hwpx").read_bytes()
document = HwpxDocument.open(BytesIO(raw))
```

### 예제 9: 페이지 크기 확인

<!-- standalone-python-example -->

```python
from hwpx import HwpxDocument

document = HwpxDocument.new()
section = document.sections[0]
size = section.properties.page_size
print(size.width, size.height, size.orientation)
```

### 예제 10: 가로 방향 페이지로 전환

<!-- standalone-python-example -->

```python
from hwpx import HwpxDocument

document = HwpxDocument.new()
document.page.setup(paper_size="A4", orientation="LANDSCAPE")
```

`section.properties.set_page_size(width=, height=)`로 치수를 직접 줄 때의 단위는 mm가 아니라 HWPUNIT(1/7200인치)입니다.
A4는 59528×84186입니다. 가로 방향은 용지 치수를 바꾸지 않고 방향만 바꿉니다.

### 예제 11: 여백 조정하기

<!-- standalone-python-example -->

```python
from hwpx import HwpxDocument

document = HwpxDocument.new()
section = document.sections[0]
section.properties.set_page_margins(left=1800, right=1800, top=2000, bottom=2000)
```

### 예제 12: 번호 매기기 시작값 읽기

<!-- standalone-python-example -->

```python
from hwpx import HwpxDocument

document = HwpxDocument.new()
section = document.sections[0]
start = section.properties.start_numbers
print(start.page_starts_on, start.page)
```

### 예제 13: 번호 매기기 시작값 변경

<!-- standalone-python-example -->

```python
from hwpx import HwpxDocument

document = HwpxDocument.new()
section = document.sections[0]
section.properties.set_start_numbers(page=3, table=1)
```

### 예제 14: 머리말 텍스트 설정

<!-- standalone-python-example -->

```python
from hwpx import HwpxDocument

document = HwpxDocument.new()
section = document.sections[0]
header = section.properties.set_header_text("Confidential", page_type="BOTH")
print(header.page_type)
```

`set_header_text()`과 `set_footer_text()`는 새 헤더/꼬리말 파트를 만들거나 기존 텍스트를 교체할 뿐 아니라, 같은 구역의 `<hp:headerApply>`/`<hp:footerApply>` 노드와 연결된 마스터 페이지 참조까지 일관되게 유지합니다. 위 예제의 `page_type` 속성은 방금 요청한 페이지 유형(`BOTH`)으로 자동 설정됩니다.

### 예제 15: 머리말 제거

<!-- standalone-python-example -->

```python
from hwpx import HwpxDocument

document = HwpxDocument.new()
section = document.sections[0]
section.properties.remove_header()
```

헤더나 꼬리말을 제거하면 `<hp:headerApply>`/`<hp:footerApply>` 노드와 마스터 페이지 링크도 함께 정리되므로, 편집기에서 더 이상 이전 머리말이 표시되지 않습니다.

### 예제 16: 홀수 페이지 꼬리말 넣기

<!-- standalone-python-example -->

```python
from hwpx import HwpxDocument

document = HwpxDocument.new()
section = document.sections[0]
section.properties.set_footer_text("© Company", page_type="ODD")
```

페이지 유형을 변경할 때마다 구역의 `<hp:footerApply>` 노드가 동일한 유형으로 갱신되고, 필요한 경우 마스터 페이지 목록에 새로운 참조가 생성됩니다.

### 예제 17: 헤더 파트 이름 나열

<!-- standalone-python-example -->

```python
from hwpx import HwpxDocument

document = HwpxDocument.new()
print([header.part_name for header in document.parts.headers])
```

### 예제 18: 메모 모양 ID 확인

<!-- standalone-python-example -->

```python
from hwpx import HwpxDocument

document = HwpxDocument.new()
print(sorted(document.styles.memo_shapes.keys()))
```

### 예제 19: 특정 메모 모양 살펴보기

<!-- standalone-python-example -->

```python
from hwpx import HwpxDocument

document = HwpxDocument.new()
shape = document.styles.memo_shape("0")
if shape:
    print(shape.memo_type, shape.line_color)
```

### 예제 20: 특정 섹션에 메모 추가

<!-- standalone-python-example -->

```python
from hwpx import HwpxDocument

document = HwpxDocument.new()
memo = document.notes.add_memo("검토 메모", section=0)
document.notes.attach(document.add_paragraph("검토할 문단"), memo)
print(memo.text)
```

문단에 걸지 않은 메모는 저장되지 않습니다(`note-memo-unanchored`로 거절). `add_memo(..., paragraph=문단)`으로 만들면서
걸거나, 위처럼 `attach`로 겁니다.

`section=`은 섹션 번호(`0`)와 섹션 객체(`document.sections[0]`)를 모두 받습니다. 옛 이름 `section_index=` 대신
`section=`을 쓰세요.

### 예제 21: 메모를 필드와 함께 앵커링

<!-- standalone-python-example -->

```python
from datetime import datetime

from hwpx import HwpxDocument

document = HwpxDocument.new()
paragraph = document.add_paragraph("앵커 단락", section=0)
memo = document.notes.add_memo(
    "승인 필요",
    paragraph=paragraph,
    author="PM",
    created=datetime.now(),
)
print(memo.field_id)
```

### 예제 22: 조건에 맞는 메모 삭제

<!-- standalone-python-example -->

```python
from hwpx import HwpxDocument

document = HwpxDocument.new()
for memo in list(document.notes.memos):
    if memo.text.startswith("임시"):
        document.notes.remove_memo(memo)
```

### 예제 23: 새 문자 서식 확보

<!-- standalone-python-example -->

```python
from hwpx import HwpxDocument

document = HwpxDocument.new()
style_id = document.styles.ensure_run(bold=True, underline=True)
print("style id:", style_id)
```

### 예제 24: 굵고 밑줄 친 런 추가

<!-- standalone-python-example -->

```python
from hwpx import HwpxDocument

document = HwpxDocument.new()
section = document.sections[0]
paragraph = document.add_paragraph("기본 문단", section=section)
paragraph.add_run("강조 텍스트", bold=True, underline=True)
```

### 예제 25: 기존 런을 기울임 처리

<!-- standalone-python-example -->

```python
from hwpx import HwpxDocument

document = HwpxDocument.new()
paragraph = document.add_paragraph("기울일 문장")
for run in paragraph.runs:
    if run.text:  # 글이 든 런만. 문서 첫 문단의 첫 런은 구역 설정을 담은 빈 런이다
        run.italic = True
```

문서의 첫 문단은 구역 설정(`hp:secPr`, 용지·여백·단)을 담은 빈 런으로 시작합니다. 7.0부터 `new()`로 만든
문서에서는 처음 더한 문단이 그 첫 문단이 되므로, `paragraph.runs[0]`이 방금 쓴 글이 아니라 이 빈 런일 수 있습니다.
런을 고를 때는 번호 대신 글로 고르세요.

### 예제 26: 특정 서식 ID로 런 찾기

<!-- standalone-python-example -->

```python
from hwpx import HwpxDocument

document = HwpxDocument.new()
style_id = document.styles.ensure_run(bold=True)
matches = document.text.find_runs(char_pr_id_ref=style_id)
print("bold runs:", len(matches))
```

### 예제 27: TODO 한 건만 치환하기

<!-- standalone-python-example -->

```python
from hwpx import HwpxDocument

document = HwpxDocument.new()
changed = document.text.replace("TODO", "DONE", limit=1)
print("replaced:", changed)
```

### 예제 28: 모든 런 텍스트 이어 붙이기

<!-- standalone-python-example -->

```python
from hwpx import HwpxDocument

document = HwpxDocument.new()
all_text = "".join(run.text for run in document.text.iter_runs())
print(all_text[:80])
```

### 예제 29: 첫 문단 텍스트 교체

<!-- standalone-python-example -->

```python
from hwpx import HwpxDocument

document = HwpxDocument.new()
document.add_paragraph("옛 첫 문단")
document.paragraphs[0].text = "새로운 첫 문단"  # 구역 설정은 그대로 남는다
```

### 예제 30: 문단의 런과 글 읽기

<!-- standalone-python-example -->

```python
from hwpx import HwpxDocument

document = HwpxDocument.new()
document.add_paragraph("첫 문단")
first = document.paragraphs[0]
print(first.text)                                  # "첫 문단"
print([run.text for run in first.runs if run.text])  # 글이 든 런만
```

### 예제 31: 글로 골라 런 삭제

<!-- standalone-python-example -->

```python
from hwpx import HwpxDocument

document = HwpxDocument.new()
paragraph = document.add_paragraph("지울 글")
paragraph.add_run(" 남길 글")
for run in list(paragraph.runs):
    if run.text == "지울 글":
        run.remove()
print(paragraph.text)  # " 남길 글"
```

`runs[0].remove()`처럼 번호로 지우지 마세요. 문서 첫 문단의 첫 런은 구역 설정(용지·여백·단)을 담고 있어서, 7.0은 그 런을
지우는 호출을 거부합니다(`paragraph-run-section-settings`). 새 문서에서 빈 첫 줄을 지울 필요도 없습니다. 7.0부터 `new()`로 만든 문서는
처음 더한 문단으로 시작합니다.

### 예제 32: 고정 폭 표 만들기

<!-- standalone-python-example -->

```python
from hwpx import HwpxDocument

document = HwpxDocument.new()
section = document.sections[0]
table = document.add_table(rows=3, cols=3, section=section, width=54000)
```

`add_table()`은 문서에 등록된 테두리 채우기가 없으면 헤더 참조 목록에 기본 실선 `borderFill`을 자동으로 추가하고 표 전체에 그 ID를 연결합니다. 생성된 항목은 `document.styles.border_fills` 또는 `document.styles.border_fill("0")`으로 확인할 수 있습니다.

### 예제 33: 표 헤더 병합

<!-- standalone-python-example -->

```python
from hwpx import HwpxDocument

document = HwpxDocument.new()
section = document.sections[0]
table = document.add_table(rows=2, cols=3, section=section)
table.merge_cells(0, 0, 0, 2)
```

병합된 표의 상태를 점검하려면 `iter_grid()` 또는 `cell_map`으로 논리 좌표와 실제 셀을 매핑할 수 있습니다. `logical=True` 옵션을 사용하면 논리 좌표 기준으로 텍스트를 갱신하고, `split_merged=True`를 추가하면 병합을 해제한 뒤 값을 기록합니다.

```python
header_map = table.cell_map[0]
for entry in header_map:
    print(entry.column, "=>", entry.anchor, "span", entry.span)

table.set_cell_text(0, 1, "실적", logical=True)
table.set_cell_text(0, 2, "예상", logical=True, split_merged=True)
```

#### 병합하면 뒤 좌표가 당겨집니다

`merge_cells()`는 한/글처럼 병합으로 쓸모가 없어진 경계를 정리합니다. 어떤 칸도 시작하지 않는 열과, 칸이 하나도 남지 않은 행이
없어지고 그 뒤의 좌표가 앞으로 당겨집니다. 그래서 `cell()`·`merge_cells()`·`set_cell_text()`가 받는 좌표는 언제나 **지금 표**의
좌표이고, PDF나 엑셀에서 읽어 온 **원본 격자**의 좌표와는 병합을 한 번 하고 나면 달라질 수 있습니다.

1×3 표에서 앞 두 칸을 병합하면 표는 1×2가 되고, 원본의 세 번째 칸 `(0, 2)`는 `(0, 1)`이 됩니다.

<!-- standalone-python-example -->

```python
from io import BytesIO

from hwpx import HwpxDocument

document = HwpxDocument.new()
table = document.add_table(rows=1, cols=3)
last = table.cell(0, 2)                  # 원본 격자의 세 번째 칸

merged = table.merge_cells(0, 0, 0, 1)   # 병합한 칸을 돌려줍니다
assert (table.row_count, table.column_count) == (1, 2)
assert last.address == (0, 1)            # 같은 칸이 한 칸 앞으로 왔습니다

merged.text = "구분"
last.text = "비고"                       # table.cell(0, 1).text = "비고" 와 같습니다

buffer = BytesIO()
document.save(buffer)
buffer.seek(0)
reopened = HwpxDocument.open(buffer).tables[0]
assert [(cell.address, cell.text) for cell in reopened.rows[0].cells] == [
    ((0, 0), "구분"),
    ((0, 1), "비고"),
]
```

세로 병합도 같습니다. 병합이 행 전체를 덮으면(3×2 표에서 `merge_cells(0, 0, 1, 1)`) 두 행이 한 행으로 합쳐져 표는 2×2가 되고
원본의 셋째 행은 `1`행이 됩니다. 행의 일부만 덮는 병합(`merge_cells(0, 0, 1, 0)`)은 옆 칸이 그 행에 남으므로 행 수가 그대로입니다.
줄어드는지는 그 병합만이 아니라 표의 다른 칸들에도 달려 있으므로, 원본 좌표로 짠 병합 목록을 미리 고정해 두고 차례로 부르면 뒤의
병합이 엉뚱한 칸을 묶거나 표 범위를 벗어납니다.

병합이 여러 개면 병합하기 전에 원본 좌표로 칸을 잡아 두고, 쓸 때마다 그 칸의 `address`로 지금 좌표를 읽으세요. 병합에 가려져
없어지는 칸은 더 쓸 수 없으니, 병합한 칸은 `merge_cells()`가 돌려준 칸이나 왼쪽 위 칸으로 다룹니다.

<!-- standalone-python-example -->

```python
from hwpx import HwpxDocument

document = HwpxDocument.new()
table = document.add_table(rows=3, cols=4)
origin = {(row, col): table.cell(row, col) for row in range(3) for col in range(4)}


def merge(top, left, bottom, right):
    """원본 격자 좌표로 받은 영역을 지금 좌표로 바꿔 병합합니다."""
    return table.merge_cells(*origin[top, left].address, *origin[bottom, right].address)


merge(0, 0, 1, 3).text = "제목"   # 두 행 전체를 덮어 표가 2×4가 됩니다
merge(2, 0, 2, 1).text = "항목"   # 원본 2행은 이제 1행이고, 열도 하나 줄어 2×3이 됩니다
origin[2, 2].text = "수량"
origin[2, 3].text = "금액"

assert (table.row_count, table.column_count) == (2, 3)
assert origin[2, 3].address == (1, 2)
assert [cell.text for cell in table.rows[1].cells] == ["항목", "수량", "금액"]
```

### 예제 34: 셀 너비 조정

<!-- standalone-python-example -->

```python
from hwpx import HwpxDocument

document = HwpxDocument.new()
section = document.sections[0]
table = document.add_table(rows=2, cols=2, section=section)
cell = table.cell(1, 0)
cell.set_size(width=7200)
```

### 예제 35: 표 행·열 수 확인

<!-- standalone-python-example -->

```python
from hwpx import HwpxDocument

document = HwpxDocument.new()
section = document.sections[0]
table = document.add_table(rows=4, cols=2, section=section)
print(table.row_count, table.column_count)
```

### 예제 36: 도형 삽입

선·사각형·타원은 전용 헬퍼로 만듭니다. 좌표와 크기는 HWPUNIT(1인치 = 7200)이며,
한컴이 요구하는 하위 요소를 헬퍼가 모두 채우므로 결과가 그대로 열립니다.

<!-- standalone-python-example -->

```python
from hwpx import HwpxDocument

document = HwpxDocument.new()
section = document.sections[0]
line = document.shapes.add_line(0, 0, 14400, 0, line_color="#333333", section=section)
rectangle = document.shapes.add_rectangle(14400, 7200, fill_color="#FFD9CC", section=section)
ellipse = document.shapes.add_ellipse(9000, 4500, section=section)
```

### 예제 37: 도형 크기 변경

<!-- standalone-python-example -->

```python
from hwpx import HwpxDocument

document = HwpxDocument.new()
shape = document.shapes.add_rectangle(14400, 7200, section=document.sections[0])
shape.resize(9000, 4500)
print(shape.shape_type, shape.width, shape.height)
```

### 예제 38: 책갈피·하이퍼링크 컨트롤 추가

컨트롤은 한컴이 요구하는 하위 요소까지 만드는 전용 헬퍼로 넣습니다.

<!-- standalone-python-example -->

```python
from hwpx import HwpxDocument

document = HwpxDocument.new()
paragraph = document.add_paragraph("요약")
document.refs.add_bookmark("summary", paragraph=paragraph)
document.refs.add_hyperlink("https://example.com", "예시 사이트", paragraph=paragraph)
document.save("controls.hwpx")
```

`doc.shapes.add_control()`은 저수준 탈출구입니다. 건네준 요소와 속성만 쓰고 한컴이 요구하는 나머지 하위
요소는 만들지 않으므로, 호출자가 채우지 않은 채 저장하면 저장이 거부되거나 한컴에서 열리지 않습니다. 그래서
호출 시 `UserWarning`이 나며, 경고 메시지가 대신 쓸 전용 헬퍼를 알려 줍니다.

### 예제 39: 문단에서 다단 시작하기

단 정의 컨트롤도 전용 헬퍼가 만듭니다. 지정한 문단부터 두 단으로 나뉩니다.

<!-- standalone-python-example -->

```python
from hwpx import HwpxDocument

document = HwpxDocument.new()
document.add_paragraph("한 단으로 쓰는 머리글")
start = document.add_paragraph("여기부터 두 단")
document.page.set_columns(2, same_gap=1200, paragraph=start)
document.save("columns.hwpx")
```

### 예제 40: 섹션 파트 이름 확인

<!-- standalone-python-example -->

```python
from hwpx import HwpxDocument

document = HwpxDocument.new()
print([section.part_name for section in document.sections])
```

### 예제 41: 헤더 경로 목록 확인

<!-- standalone-python-example -->

```python
from hwpx import HwpxDocument

document = HwpxDocument.new()
print(document.package.header_paths())
```

### 예제 42: 섹션 경로 목록 확인

<!-- standalone-python-example -->

```python
from hwpx import HwpxDocument

document = HwpxDocument.new()
print(document.package.section_paths())
```

### 예제 43: 패키지 파트 이름 나열

<!-- standalone-python-example -->

```python
from hwpx import HwpxDocument

document = HwpxDocument.new()
print(document.package.part_names())
```

### 예제 44: 헤더 파트 바이트 길이 확인

<!-- standalone-python-example -->

```python
from hwpx import HwpxDocument

document = HwpxDocument.new()
header_paths = document.package.header_paths()
if header_paths:
    data = document.package.get_part(header_paths[0])
    print("header bytes:", len(data))
```

### 예제 45: version.xml 텍스트 읽기

<!-- standalone-python-example -->

```python
from hwpx import HwpxDocument

document = HwpxDocument.new()
version_text = document.package.get_text("version.xml")
print(version_text.splitlines()[0])
```

### 예제 46: version.xml 속성 수정

<!-- standalone-python-example -->

```python
from hwpx import HwpxDocument

document = HwpxDocument.new()
version_xml = document.package.get_xml("version.xml")
version_xml.set("writer", "python-hwpx")
document.package.set_xml("version.xml", version_xml)
```

### 예제 47: 새 파트 추가하기

<!-- standalone-python-example -->

```python
from hwpx import HwpxDocument

document = HwpxDocument.new()
document.package.set_part("META-INF/notes.txt", "Generated with python-hwpx")
```

### 예제 48: 문자 서식 ID 나열

<!-- standalone-python-example -->

```python
from hwpx import HwpxDocument

document = HwpxDocument.new()
for style_id in sorted(document.styles.char_properties.keys()):
    print("style:", style_id)
```

### 예제 49: 문자 서식 세부 정보 조회

<!-- standalone-python-example -->

```python
from hwpx import HwpxDocument

document = HwpxDocument.new()
style_id = document.styles.ensure_run(bold=True)
style = document.styles.char_property(style_id)
if style:
    print(style.color, style.underline_type)
```

### 예제 50: TODO 문단 찾아 출력

<!-- standalone-python-example -->

```python
from hwpx import HwpxDocument

document = HwpxDocument.new()
for paragraph in document.paragraphs:
    if "TODO" in paragraph.text:
        print(paragraph.text)
```

### 예제 51: 섹션별 문단 수 계산

<!-- standalone-python-example -->

```python
from hwpx import HwpxDocument

document = HwpxDocument.new()
counts = [len(section.paragraphs) for section in document.sections]
print(counts)
```

### 예제 52: 현재 여백 값 읽기

<!-- standalone-python-example -->

```python
from hwpx import HwpxDocument

document = HwpxDocument.new()
section = document.sections[0]
margins = section.properties.page_margins
print(margins.left, margins.right)
```

### 예제 53: 전체 번호 초기값 설정

<!-- standalone-python-example -->

```python
from hwpx import HwpxDocument

document = HwpxDocument.new()
section = document.sections[0]
section.properties.set_start_numbers(page=1, table=1)
```

### 예제 54: 헤더 번호 초기값 읽기

<!-- standalone-python-example -->

```python
from hwpx import HwpxDocument

document = HwpxDocument.new()
if document.parts.headers:
    begin = document.parts.headers[0].begin_numbering
    print(begin.page, begin.table)
```

### 예제 55: 헤더 번호 초기값 조정

<!-- standalone-python-example -->

```python
from hwpx import HwpxDocument

document = HwpxDocument.new()
if document.parts.headers:
    document.parts.headers[0].set_begin_numbering(page=1, table=1)
```

### 예제 56: 헤더 글머리표 정의 나열

<!-- standalone-python-example -->

```python
from hwpx import HwpxDocument

document = HwpxDocument.new()
for bullet_id, bullet in sorted(document.styles.bullets.items()):
    print(bullet_id, bullet.char, bullet.para_head.alignment)
```

### 예제 57: 문단/스타일 참조 살펴보기

<!-- standalone-python-example -->

```python
from hwpx import HwpxDocument

document = HwpxDocument.new()
para_pr = document.styles.paragraph_property("1")
style = document.styles.get("0")
if para_pr and style:
    print(para_pr.alignment.horizontal, para_pr.tab_pr_id_ref, style.name)
```

### 예제 58: 변경 추적과 작성자 정보 확인

<!-- standalone-python-example -->

```python
from hwpx import HwpxDocument

document = HwpxDocument.new()
paragraph = document.add_paragraph("검토할 문장")
document.tracking.insert(paragraph, " 덧붙인 글", author="검토자")
for change in document.tracking.changes:  # 문서 순서의 TrackedChange
    print(change.change_id, change.kind, change.author, change.date)
change = document.tracking.change(1)
if change:
    print(change.paragraph.text)
for author in document.tracking.authors.values():
    print(author.name, author.color)
```

### 예제 59: 바탕쪽 이름 수정하기

<!-- standalone-python-example -->

```python
from hwpx import HwpxDocument

HM = "{http://www.hancom.co.kr/hwpml/2011/master-page}"

document = HwpxDocument.new()
if document.parts.master_pages:
    master = document.parts.master_pages[0]
    item = master.element.find(f"{HM}masterPageItem")
    if item is not None:
        item.set("name", "보고서 바탕쪽")
        master.mark_dirty()
document.save("my-document.hwpx")
```

### 예제 60: 문서 이력 주석 갱신

<!-- standalone-python-example -->

```python
from hwpx import HwpxDocument

HHS = "{http://www.hancom.co.kr/hwpml/2011/history}"

document = HwpxDocument.new()
for history in document.parts.histories:
    comment = history.element.find(f"{HHS}historyEntry/{HHS}comment")
    if comment is not None:
        comment.text = "QA 점검 완료"
        history.mark_dirty()
document.save("my-document.hwpx")
```

### 예제 61: 버전 메타데이터 업데이트

<!-- standalone-python-example -->

```python
from hwpx import HwpxDocument

document = HwpxDocument.new()
if document.parts.version:
    document.parts.version.element.set("appVersion", "15.0.0.100 WIN32")
    document.parts.version.mark_dirty()
    document.save("my-document.hwpx")
```

### 예제 62: 단락 삭제하기

<!-- standalone-python-example -->

```python
from hwpx import HwpxDocument

document = HwpxDocument.new()
document.add_paragraph("남길 문단")
document.add_paragraph("지울 문단")
# 마지막 단락 삭제
document.paragraphs[-1].remove()
document.save("my-document.hwpx")
```

### 예제 63: 섹션 내 인덱스로 단락 삭제

<!-- standalone-python-example -->

```python
from hwpx import HwpxDocument

document = HwpxDocument.new()
document.add_paragraph("머리 문단")
document.add_paragraph("지울 문단")
section = document.sections[0]
section.remove_paragraph(1)
print([paragraph.text for paragraph in section.paragraphs])  # ['머리 문단']
```

구역의 첫 문단(번호 0)은 구역 설정(용지·여백·단)을 담고 있습니다. 첫 문단의 글을 바꾸려면 지우지 말고
`paragraph.text = ...`로 고치세요.

### 예제 64: 새 섹션 추가

<!-- standalone-python-example -->

```python
from hwpx import HwpxDocument

document = HwpxDocument.new()
new_section = document.add_section()
new_section.add_paragraph("새 섹션의 내용")
document.save("my-document.hwpx")
```

### 예제 65: 특정 위치에 섹션 삽입

<!-- standalone-python-example -->

```python
from hwpx import HwpxDocument

document = HwpxDocument.new()
mid = document.add_section(after=0)
mid.add_paragraph("중간에 삽입")
print("섹션 수:", len(document.sections))
```

### 예제 66: 섹션 삭제

<!-- standalone-python-example -->

```python
from hwpx import HwpxDocument

document = HwpxDocument.new()
if len(document.sections) > 1:
    document.remove_section(len(document.sections) - 1)
```

## 있는 문서 고치기

받은 양식을 열어 글을 바꾸고 빈 칸을 채우는 흐름입니다. 아래 예제는 실습용 양식을 먼저 만들어 메모리에서
다시 엽니다. 실제로는 `doc = HwpxDocument.open("신청서.hwpx")`부터 시작하면 됩니다.

<!-- standalone-python-example -->

```python
from io import BytesIO

from hwpx import HwpxDocument

# 실습용 양식
form = HwpxDocument.new()
form.page.set_header(text="2025학년도 ○○고등학교")
form.add_paragraph("2025학년도 현장체험학습 신청서")
table = form.add_table(2, 2)
table.cell(0, 0).text = "성  명"
table.cell(1, 0).text = "학  년"
form.add_paragraph("참석 여부: □ 예  □ 아니오")
form.fields.add("연락처", prompt="연락처를 적으세요", paragraph=form.add_paragraph("보호자 연락처: "))

doc = HwpxDocument.open(BytesIO(form.to_bytes()))   # 실제로는 HwpxDocument.open("신청서.hwpx")

# 1. 글 바꾸기. everywhere=True면 표 칸·머리말·꼬리말·글상자의 글까지 바꾼다.
doc.text.replace("2025학년도", "2026학년도", everywhere=True)

# 2. 표 지도로 칸의 글과 위치를 읽고, 칸을 번호로 고치기
for cell in doc.tables.map()["tables"][0]["cells"]:
    print(cell["row"], cell["col"], cell["text"])   # 0 0 성  명 / 1 0 학  년 ...
doc.tables[0].cell(0, 1).text = "홍길동"
doc.tables[0].cell(1, 1).text = "2학년"

# 3. 누름틀(양식 필드) 채우기
doc.fields.fill("010-1234-5678", name="연락처")

doc.save("신청서-작성.hwpx")
```

- `doc.text.replace()`는 기본으로 본문 문단의 런 하나 안에서만 바꿉니다. 표 칸이나 머리말 등 기본 범위 밖에
  찾는 글이 남으면 `ReplaceScopeWarning`으로 바꾼 횟수와 남은 문단 수를 알리고 `everywhere=True`를 안내합니다.
  서식 조건을 주거나 `limit`만큼 바꾼 경우에는 경고하지 않습니다.
- `doc.tables.map()`은 파일에 적힌 표와 칸의 글을 문서 순서로 보고합니다(칸 안의 표 포함). 어느 칸을 채울지는
  호출하는 쪽이 정합니다. 표 번호(`table_index`)는 칸 안의 표까지 센 `doc.tables.with_nested`의 번호입니다.
  `doc.tables`는 칸 안의 표를 세지 않으므로, 칸 안에 표가 있는 양식에서는 `doc.tables.with_nested[table_index]`로
  고르세요. 합친 칸은 덮는 자리(행·열)마다 같은 글로 한 번씩 나옵니다.
- 칸 안의 표는 `parent`에 그 표가 든 칸(`{"table_index", "row", "col", "cell_paragraph_index"}`)이 있고, 본문의 표는
  `None`입니다. `location`·`paragraph_index`는 표가 걸린 본문 문단이라 칸 안의 표는 가장 바깥 표의 문단을 가리킵니다.
  표 캡션은 `caption`(없으면 `None`)이고, `caption_text`는 캡션이 아니라 같은 문단에서 표 앞에 있는 글입니다.
- 이름표 옆 칸을 찾아 채우기(`find_cell_by_label`·`form_slots`·`fill_by_path`, 공백을 무시한 이름표 비교)와 글자로
  적힌 선택 칸(`□ 예 □ 아니오`) 고르기는 양식의 뜻을 짐작하는 일이라 7.0에서
  [`python-hwpx-automation`](https://github.com/airmang/python-hwpx-automation)의 `hwpx_automation.forms`로
  옮겼습니다(`fill_by_path(doc, {"성명 > right": "홍길동"})`, `choose(doc, {"참석 여부": "예"})`).

## 시험지·학습지

2단 편집, 수식, 탭으로 맞춘 선택지, 보기 상자를 쓰는 문항지입니다. 수식은 LaTeX로 적어 한/글 수식 문자열로
바꿔 넣습니다.

<!-- standalone-python-example -->

```python
from hwpx import HwpxDocument
from hwpx.equation import latex_to_eqedit

doc = HwpxDocument.new()
doc.page.setup(paper_size="A4", columns=2, column_gap_mm=8)   # 2단

# 수식 문항: 문단 끝에 수식을 붙인다
question = doc.add_paragraph("1. 다음 식의 값을 구하시오. ")
doc.shapes.add_equation(latex_to_eqedit(r"\frac{1}{2} + \frac{1}{3}"), paragraph=question)

# 선택지: 탭으로 나누고 탭 위치를 mm로 준다
choices = doc.add_paragraph("① 1/6\t② 2/5\t③ 5/6\t④ 1\t⑤ 7/6")
doc.styles.apply_paragraph_format(
    paragraphs=[choices],
    tab_stops=[{"pos_mm": 16}, {"pos_mm": 32}, {"pos_mm": 48}, {"pos_mm": 64}],
)

# 보기 상자: 연속한 문단에 같은 테두리를 주고 connect=True로 한 상자로 잇는다
doc.add_paragraph("2. <보기>에서 옳은 것만을 있는 대로 고른 것은?")
box = [
    doc.add_paragraph("<보기>"),
    doc.add_paragraph("ㄱ. 물은 1기압에서 100 ℃에 끓는다."),
    doc.add_paragraph("ㄴ. 얼음은 물에 가라앉는다."),
]
doc.styles.apply_paragraph_format(
    paragraphs=box,
    border={"color": "#000000", "offset_mm": 1.5, "connect": True},
)

doc.save("문항지.hwpx")
```

그림에는 캡션을 붙일 수 있습니다. `add_picture()`는 그림을 담은 새 문단을 문서 끝에 더하고 그림 개체를
돌려줍니다.

```python
from pathlib import Path

picture = doc.add_picture(Path("figure.png").read_bytes(), "png", width_mm=40, height_mm=30)
picture.set_caption("실험 장치", number="[그림 {n}] ", side="BOTTOM")
doc.save("문항지.hwpx")
```

`number="표 {n}. "`처럼 본문 앞에 붙일 서식에 `{n}`을 한 번 쓰면 표·그림·수식의 종류별로 문서 순서대로
번호를 매깁니다. 한/글처럼 **캡션이 없는 표·그림·수식도 번호를 하나 차지합니다**. 표 셋 중 가운데에 캡션이 없으면
1, 3입니다. 세지 않으려면 `table.numbering_type = "NONE"`으로 둡니다. 문서를 고치면 저장할 때 다시 셉니다.
캡션 안의 번호만 고치고 본문에 직접 넣은 표·그림 번호는 그대로 둡니다. 바이트를 바로 고치는
`apply_table_ops`·`apply_body_ops`는 다시 세지 않습니다. `caption.number`는 이렇게 센 번호(없으면 `None`)이고,
`caption.text`는 자동 번호를 뺀 글을 돌려줍니다. 위 예에서는 `"[그림 ] 실험 장치"`입니다. `number`를 생략해 캡션을 다시 쓰면 일반
텍스트 캡션으로 바뀝니다. `add_table_of_contents(lists=("tables", "pictures"))`는 빈 차례 필드를 만들고
새로 고침을 요청합니다. 캡션 목록은 Python에서 채우지 않습니다.

- `latex_to_eqedit`는 한/글에서 그려 보고 확인한 표기만 바꾸고, 그 밖의 명령은 `UnsupportedLatexError`로
  거부합니다. 지원 범위는 [지원 매트릭스](support-matrix.md)에 있습니다.
- 수식 글꼴은 7.0부터 `HancomEQN`입니다. 6.x 모양은 `add_equation(..., font="HYhwpEQ")`.

한/글에서 잰 수식 상자의 너비·높이(HWPUNIT)와 기준선(상자 위에서부터의 백분율)을 함께 줄 수 있습니다.

```python
question.add_equation(
    "{a} over {b}", width=5700, height=3180, base_line=72, font_size=11.0, font="HYhwpEQ",
)
```

`doc.shapes.add_equation()`에도 같은 인자를 줄 수 있습니다. 기준선은 0~100의 정수이며, 생략하면 수식으로 잰 값을
씁니다. 너비나 높이 중 하나만 주면 나머지 쪽을 재고, 기준선은 따로 지정할 수 있습니다. 나중에 `script`나
`font_size`를 바꾸면 상자와 기준선을 다시 잽니다. `font`만 바꾸면 기준선은 유지됩니다.

### 표의 칸에 그림 넣기

`doc.add_picture()`는 문서 끝에 새 문단을 만들어 그림을 놓습니다. 이미 있는 문단이나 표의 칸에 놓으려면 두 단계로
합니다. `doc.media.add_image()`가 이미지를 문서에 등록하고, 문단의 `add_picture()`가 등록한 이미지를 그 자리에 놓습니다.

```python
from pathlib import Path

from hwpx import HwpxDocument
from hwpx.errors import HwpxValueError

doc = HwpxDocument.new()
table = doc.add_table(2, 2)
data = Path("figure.png").read_bytes()

try:
    item = doc.media.add_image(data, "png")
except HwpxValueError as error:
    detected = error.context.get("detected")   # 확장자가 틀렸으면 실제 형식("jpeg" 등), 그림이 아니면 None
    if detected is None:
        raise
    item = doc.media.add_image(data, detected)

paragraph = table.cell(1, 0).paragraphs[0]
paragraph.add_picture(item, width=8504, keep_aspect=True)   # 8504 HWPUNIT = 30 mm
doc.save("그림표.hwpx")

reopened = HwpxDocument.open("그림표.hwpx")
(picture,) = reopened.media.pictures
assert picture.item_id in [image.item_id for image in reopened.media.images]
```

- 문단의 `add_picture()`는 크기를 HWPUNIT(1 mm = 7200 / 25.4, 약 283.5)로만 받습니다. `width_mm`·`height_mm`는
  `doc.add_picture()`에만 있습니다. `keep_aspect=True`면 너비와 높이 가운데 하나만 줍니다.
- 칸에 있던 글과 다른 칸은 그대로입니다. 그림은 그 문단의 글 뒤에 놓입니다. 칸 안에 든 표의 칸도 같은 방법으로 씁니다.
- 같은 이미지를 여러 칸에 놓을 때는 `add_image()`를 한 번만 부르고 돌려받은 `item`을 다시 씁니다.
- 데이터의 첫 바이트가 형식 이름과 다르면 `media-image-invalid`로 거부하고 문서를 바꾸지 않습니다. 한/글은 그런
  그림을 빈 틀로 보여 줍니다.

## 패키지 열기와 기본 점검

`hwpx.opc.package.HwpxPackage`는 OPC 컨테이너 전체를 메모리에 적재하면서 필수 파트 존재 여부를 확인합니다. 루트 파일 목록과 `version.xml`에 기록된 메타데이터는 구조 검증과 후속 편집 단계에서 활용할 수 있습니다.

```python
from hwpx import HwpxPackage

package = HwpxPackage.open("sample.hwpx")
print("MIME type:", package.mimetype)
print("Declared root files:")
for rootfile in package.iter_rootfiles():
    print(f"- {rootfile.full_path} ({rootfile.media_type})")

main = package.main_content
print("Main document:", main.full_path)
```

패키지 객체는 임의의 파트를 가져오거나 수정하는 도우미 메서드도 제공합니다.

```python
manifest = package.get_xml("Contents/content.hpf")
print("Spine items:", [item.get("href") for item in manifest.findall(".//{*}item")])
```

## HwpxDocument로 문서 편집하기

고수준 `hwpx.document.HwpxDocument`는 섹션, 문단, 헤더 파트를 파이썬 객체로 노출하며, 새 문단/표/개체를 생성하는 편의 메서드를 제공합니다.

```python
from hwpx import HwpxDocument

document = HwpxDocument.open("sample.hwpx")
section = document.sections[0]

paragraph = document.add_paragraph(
    "자동 생성된 문단",
    section=section,
    para_pr_id_ref=3,
    char_pr_id_ref=5,
)
paragraph.element.set("outlineLevel", "1")

# 표를 추가하고 헤더 행을 병합합니다. border_fill_id_ref를 생략하면 기본 실선 채우기가 자동 생성됩니다.
# 글이 든 칸을 병합하면 가려지는 칸의 글도 병합 칸에 줄로 남으므로(한/글과 같음), 병합한 뒤 글을 넣습니다.
table = document.add_table(2, 3, section=section, border_fill_id_ref="2")
table.merge_cells(0, 0, 0, 2)
table.set_cell_text(0, 0, "Quarter")
table.cell(1, 0).text = "Q1"
table.set_cell_text(1, 1, "Actual")
table.set_cell_text(1, 2, "Forecast")

# 개체도 문서 또는 문단 수준에서 추가할 수 있습니다.
rectangle = document.shapes.add_rectangle(9000, 4500, fill_color="#FFD9CC", section=section)

# 컨트롤은 전용 헬퍼로 넣습니다. 저수준 doc.shapes.add_control은 필수 하위 요소를
# 만들지 않아, 호출자가 채우지 않으면 저장이 거부되거나 한컴이 열지 못하는 문서가 됩니다.
bookmark = document.refs.add_bookmark("generated", paragraph=paragraph)
```

`HwpxDocument.sections`, `HwpxDocument.paragraphs`, `doc.parts.headers` 속성은 각각 구역, 모든 문단, 헤더 파트를 리스트로 반환합니다. 섹션 속성(`section.properties`)을 사용하면 페이지 크기, 여백, 바탕쪽 연결과 같은 레이아웃 설정도 쉽게 변경할 수 있습니다. 매니페스트에 등록된 바탕쪽(`document.parts.master_pages`), 문서 이력(`document.parts.histories`), 버전(`document.parts.version`) 파트도 동일한 방식으로 노출되므로 XML 트리를 직접 수정한 뒤 `mark_dirty()`만 호출하면 저장 시 함께 반영됩니다.

```python
options = section.properties
options.set_page_size(width=72000, height=43200, orientation="LANDSCAPE")
options.set_page_margins(left=2000, right=2000, header=1500, footer=1500)

document.parts.headers[0].set_begin_numbering(page=1)
```

## Markdown·HTML — python-hwpx-automation으로 이동(7.0)

Markdown으로 문서를 만들거나(`from_markdown`, `append_markdown`, 보고서 모양 `MarkdownStyle`) 문서를
Markdown·HTML로 내보내는 변환은 7.0에서
[`python-hwpx-automation`](https://github.com/airmang/python-hwpx-automation)의 `hwpx_automation.markdown`으로
옮겼습니다. 인자와 결과는 6.x와 같고, 문서를 첫 인자로 받습니다.

```text
pip install -U python-hwpx-automation

from hwpx_automation.markdown import from_markdown, append_markdown, to_markdown, to_html
doc = from_markdown("# 운영 보고\n\n- 참여 학생 120명\n")   # 6.x hwpx.tools.markdown_import.from_markdown
append_markdown(doc, "## 맺음\n\n다음 학기에도 이어 간다.")  # 6.x doc.text.append_markdown(...)
md = to_markdown(doc)              # 6.x doc.text.markdown(); rich=True도 같다
html = to_html(doc)                # 6.x doc.text.html()
```

옛 이름(`doc.text.markdown` 등)을 부르면 새 자리와 설치 명령을 알려 주는 오류가 납니다. 전체 대응표는
[7.0 이주 가이드](migration-7.0.md#옮겨-간-기능)에 있습니다. 이 패키지에 남은 글 읽기는 파일에 적힌 글을 그대로
내놓는 `doc.text.plain()`·`outline()`·`paragraphs()`입니다.

직접 `add_paragraph`로 문서를 쌓을 때 제목(`add_heading`)과 목록 문단의 모양은 뒤 문단이 물려받지 않고, 본문
문단의 모양만 다음 문단이 따릅니다. 그것도 물려받지 않게 하려면 `HwpxDocument.new(inherit_style=False)`로 문서를
만듭니다.

## 단락 삭제

문단 객체의 `remove()` 메서드를 호출하거나, 섹션/문서 수준에서 인덱스 또는 인스턴스로 단락을 삭제할 수 있습니다.

```python
# 인스턴스로 삭제
paragraph = document.paragraphs[-1]
paragraph.remove()

# 섹션 내 인덱스로 삭제
section = document.sections[0]
section.remove_paragraph(2)

# 단락 객체에서 직접 삭제
section.paragraphs[1].remove()
```

```{warning}
섹션에는 최소 하나의 단락이 필요합니다. 마지막 단락을 삭제하려고 하면 `ValueError`가 발생합니다.
```

## 섹션 추가·삭제

문서에 새 섹션을 추가하거나 기존 섹션을 삭제할 수 있습니다. 섹션 추가 시 manifest/spine에 자동 등록되므로 별도의 매니페스트 조작이 필요 없습니다.

```python
# 문서 끝에 새 섹션 추가
new_section = document.add_section()
new_section.add_paragraph("새 섹션의 첫 문단")

# 특정 위치에 삽입 (섹션 0 뒤)
mid_section = document.add_section(after=0)
mid_section.add_paragraph("중간에 삽입된 섹션")

# 인스턴스로 삭제
document.remove_section(mid_section)

# 인덱스로 삭제
document.remove_section(1)
```

```{warning}
문서에는 최소 하나의 섹션이 필요합니다. 마지막 섹션을 삭제하려고 하면 `ValueError`가 발생합니다.
```

## 메모 다루기

7.0은 메모를 한/글 2024가 저장하는 모양 그대로 씁니다. 메모 글은 본문 문단에 걸린 MEMO 필드
(`hp:fieldBegin type="MEMO"`)의 `hp:subList` 안에 들어가고, `<hp:memogroup>`은 쓰지 않습니다.
`doc.notes.memos`는 모든 섹션의 메모를 돌려주고, `doc.notes.add_memo()`/`doc.notes.remove_memo()`로
메모를 달거나 지웁니다. 메모는 문단에 걸어야 합니다(`paragraph=`). 어디에도 걸리지 않은 메모가 남아 있으면
저장이 `note-memo-unanchored`로 거절됩니다.

```python
todo = document.add_paragraph("TODO: QA 서명", section=section)

memo = document.notes.add_memo(
    "배포 전 QA 서명을 확인하세요.",
    paragraph=todo,
    author="QA",
)
memo.text = "표 1은 최신 수치로 업데이트가 필요합니다."

for existing in document.notes.memos:
    print(existing.id, existing.text)

document.notes.remove_memo(memo)
```

메모를 문단 일부 글자에만 걸려면 `match=`를 줍니다. 그 글이 문단에 여러 번 나오면 `index=`로 몇 번째(0부터) 것에
걸지 고릅니다(한 런 안에 온전히 든 곳만 셉니다). 메모 본문을 문단 여러 개로 쓰려면 첫 문단 뒤에 문단을 잇습니다.
`text`의 `"\n"`은 문단이 아니라 줄 바꿈이 됩니다.

```python
line = document.add_paragraph("답: 3, 답: 5", section=section)
memo = document.notes.add_memo("첫째 설명", paragraph=line, match="답", index=1)  # 둘째 "답"에
last = memo.paragraphs[0]
for text in ("둘째 설명", "셋째 설명"):
    last = last.insert_after(text)
```

메모 필드의 매개변수는 한/글과 같은 일곱 개를 같은 순서로 씁니다: `Prop`, `Command`(`MEMO/65535/번호/작성 시각/작성자/…`),
`ID`(`memo<번호>`), `Number`, `Author`, `MemoShapeIDRef`(늘 `65535`), `CreateDateTime`.
`CreateDateTime`은 한/글처럼 그 컴퓨터의 시각으로 적고(끝에 `Z`가 붙지만 UTC가 아닙니다), `Command`의 작성 시각은 같은 순간을 UTC로 적습니다.

### 메모 모양은 구역마다

한/글은 메모 모양(테두리 선·채움색·폭)을 메모 하나가 아니라 구역에 둡니다. 구역 속성 `hp:secPr`의 `memoShapeIDRef`가 헤더의
`hh:memoPr` 하나를 가리키고, 그 구역의 메모는 모두 그 모양으로 그려집니다. 메모 필드에는 늘 `65535`(구역 모양을 따름)를 씁니다.

```python
# 모양 정의는 document.styles.memo_shapes로 조회합니다. ensure_memo_shape()는 같은 모양이 있으면 그 ID를 돌려줍니다.
shape_id = document.styles.ensure_memo_shape(line_width_mm=0.5, line_color="#C00000", fill_color="#FDE9E9")

document.notes.set_memo_shape(shape_id, section=0)      # 한 구역
document.notes.set_memo_shape(shape_id, section="all")  # 모든 구역
print(document.sections[0].properties.memo_shape_id_ref)  # 기본 모양("0")이면 None

document.notes.set_memo_shape(None, section=0)          # 기본 모양으로 되돌림
```

없는 모양 ID를 주면 `note-memo-shape-not-found`로 거절합니다. 6.x의 `add_memo(memo_shape_id_ref=)` 인자와
`memo.memo_shape_id_ref` 속성은 7.0에서 없어졌고, 쓰면 새 자리를 알려 주는 오류가 납니다.

### 6.x 문서의 메모

6.x로 만든 문서는 메모 글을 `<hp:memogroup>`에도 적었습니다. 이런 문서는 예전처럼 읽히며, `hp:memogroup`은 읽기 전용입니다.
메모를 고치면 그 메모를 필드 안으로 옮기고 `hp:memogroup` 쪽 사본은 지웁니다. 6.x 문서가 필드에 `65535`가 아닌 모양 ID를
적어 두었으면 그 값은 읽은 그대로 둡니다. 필드 메모는 `memo.attributes["MemoShapeIDRef"]`, `hp:memogroup` 메모는
`memo.attributes["memoShapeIDRef"]`로 볼 수 있습니다. 구역의 모양은 위와 같이
`document.sections[i].properties.memo_shape_id_ref`로 읽습니다.

`examples/build_release_checklist.py`는 이러한 과정을 자동화하여 QA 점검용 문서를 생성하는 스크립트입니다.

## 스타일 기반 텍스트 변환

런(`HwpxOxmlRun`)은 `charPrIDRef`를 통해 헤더의 문자 서식(`charPr`)과 연결됩니다. `doc.text.find_runs()`는 색상, 밑줄 종류, 문자 속성 ID 등의 조건으로 런을 필터링하고, `doc.text.replace()`는 선택된 런 내부의 부분 문자열만 치환하거나 삭제합니다.

```python
# 빨간색 텍스트에만 TODO 태그가 남아 있는지 검사합니다.
for run in document.text.find_runs(text_color="#FF0000"):
    if "TODO" in run.text:
        print("검토 필요:", run.text)

# 빨간색 텍스트에서 TODO를 DONE으로 교체하고, 최대 두 번만 수행합니다.
document.text.replace(
    "TODO",
    "DONE",
    text_color="#FF0000",
    limit=2,
)

# 밑줄이 그어진 텍스트에서 임시 주석을 제거합니다.
document.text.replace(
    "(draft)",
    "",
    underline_type="BOTTOM",
)
```

반환된 `RunStyle` 객체(`run.style`)를 사용하면 문자 색상, 밑줄 색상 등 서식 속성을 직접 확인할 수 있습니다. 치환기는 하이라이트 마커(`<hp:markpenBegin>`/`<hp:markpenEnd>`)나 태그로 나뉜 토큰도 순회하며 기존 서식 구조를 유지한 채 교체합니다.

서식을 고치는 길은 셋입니다. `run.set_format(...)`은 그 런만 바뀌도록 글자 모양 정의의 사본을 만들고,
`doc.styles.set_style_format(style, ...)`은 한/글의 스타일 고치기처럼 그 스타일을 쓰는 문단만 바꿉니다.
`doc.styles.set_char_property(id, ...)`는 정의 자체를 제자리에서 고치므로 그 id를 가리키는 **모든** 런·스타일·문단 번호가
함께 바뀝니다(그 문단들의 줄 배치 캐시를 지우고 지운 문단 수를 돌려줍니다).
`run.set_format`으로 시험값 사본을 여럿 만들었다가 런을 원래 id로 되돌렸다면 `doc.styles.remove_unused_definitions()`로
목록 끝의 쓰지 않는 사본을 걷어 냅니다(남은 정의의 id는 바뀌지 않습니다).

```python
run = paragraph.runs[0]
document.styles.set_char_property(run.char_pr_id_ref, letter_spacing=-5, ratio=95)
```

## 본문 데이터 모델 살펴보기

`hwpx.oxml.body` 모듈은 `<hp:p>`와 `<hp:run>`을 데이터 클래스(표·컨트롤·인라인 도형·변경 추적 태그 등)로 역직렬화합니다. `HwpxOxmlParagraph.model`과 `HwpxOxmlRun.model` 속성은 이러한 구조화된 모델을 즉시 반환하며, 수정 후 `apply_model()`을 호출하면 변경 사항이 원본 XML에 반영됩니다.

<!-- standalone-python-example -->

```python
from hwpx import HwpxDocument
from hwpx.oxml.body import TrackChangeMark

document = HwpxDocument.new()
paragraph = document.add_paragraph("모델로 고칠 문장")
model = paragraph.model

for run_model in model.runs:
    # 글 조각(TextSpan)을 글로 찾아 고칩니다. 문서 첫 문단의 첫 런은 구역 설정 컨트롤을 담은
    # 빈 런이므로 runs[0]·controls[0] 같은 번호로 고르지 않습니다.
    for span in run_model.text_spans:
        if span.leading_text == "모델로 고칠 문장":
            span.leading_text = "모델로 고친 문장"
        # 변경 추적 태그도 타입으로 구분해 읽을 수 있습니다.
        for mark in span.marks:
            if isinstance(mark.element, TrackChangeMark):
                print(mark.element.change_type, mark.element.is_begin)

# 수정한 모델을 문단에 적용합니다.
paragraph.apply_model(model)
print(paragraph.text)  # "모델로 고친 문장"
```

모델로 문단의 글이나 런을 바꾸면 `apply_model()`이 그 문단의 줄 배치 캐시(`hp:linesegarray`)를 지웁니다. 한/글은 캐시의 줄 수를 믿고 글을 그 안에 눌러 담으므로, 바뀐 내용 위에 옛 캐시를 남기지 않습니다. 런 텍스트에 넣은 `"\n"`과 탭은 `hp:lineBreak`·`hp:tab`으로 기록됩니다.

## 런 서식 지정

헤더의 `<hh:charPr>` 정의는 여러 런이 공유하는 문자 서식을 담고 있습니다. `doc.styles.ensure_run()`은 굵게/기울임/밑줄 조합에 맞는 `charPr` 항목을 찾아 ID를 반환하고, 필요한 경우 새 항목을 생성합니다. 문단 객체는 `add_run()` 메서드를 통해 해당 서식을 즉시 사용하는 런을 만들 수 있습니다.

```python
section = document.sections[0]
paragraph = section.paragraphs[0]

# 굵은 밑줄 서식을 확보하고, 동일한 서식을 가진 런을 추가합니다.
style_id = document.styles.ensure_run(bold=True, underline=True)
run = paragraph.add_run("강조된 텍스트", bold=True, underline=True)

# 반환된 런은 즉시 서식 토글 속성을 제공합니다.
run.italic = True  # 새로운 charPr가 생성되고 참조가 갱신됩니다.
assert run.bold is True and run.underline is True
```

런의 `bold`, `italic`, `underline` 속성은 문서와 연결된 상태에서만 동작하며, 속성을 변경하면 헤더의 `charProperties` 목록과 관련 캐시가 자동으로 업데이트됩니다.

편집이 끝나면 `save()`에 경로나 스트림을 주어 변경 사항을 파일이나 스트림에 기록합니다.

```python
document.save("edited.hwpx")
```

## 평문 내보내기 (`doc.text.plain`)

`doc.text.plain()`은 본문을 한/글의 "텍스트로 저장"과 같은 평문으로 돌려줍니다. 문단의 표·글상자·캡션은
문단 글 안 그 자리에 나옵니다. 선택 인자는 모두 키워드로만 받습니다.

- `list_labels=True`: 번호·개요·글머리표 문단 앞에 한/글이 그리는 표지(`1.`, `가.`, `●` 등)와 빈칸 하나를 붙입니다.
- `notes=True`: 각주·미주를 그것이 있는 자리에 넣습니다(주 번호 `1)`, 주의 문단 글, 줄바꿈).
- `tracked_deletions="drop"`: 변경 추적으로 지운 글을 뺍니다(기본 `"keep"`은 다른 글처럼 씁니다).
- `include_tables=False`: 표 칸의 글을 뺍니다.
- `paragraph_separator`·`section_separator`·`tab_token`: 문단 사이(기본 `"\n"`), 구역 사이(기본 `"\n\n"`),
  탭 자리(기본 `"\t"`)에 넣는 글입니다.
- `masking_policy`: 문단 글마다 불러 그 결과를 내는 함수입니다(개인정보 가리기 등).

이 밖의 이름을 주면 `HwpxTypeError`(`text-plain-argument-unknown`)가 납니다. 같은 기능을 함수로 쓰려면
`hwpx.tools.exporter.export_text(doc, ...)`입니다.

## 줄 배치 정보 쓰기 (실험, `write_line_caches`)

한/글은 문단마다 줄 배치 정보(`hp:linesegarray`)를 함께 저장합니다. python-hwpx가 새로 쓴 문단에는 이 정보가
없고, 한/글은 문서를 열 때 그 문단을 다시 배치합니다. 실험 기능
`hwpx.layout.line_cache.write_line_caches(doc)`는 한/글 없이 줄 위치를 확실히 알 수 있는 본문·표 칸 문단에만
이 정보를 써 넣고, 쓴 문단·남긴 문단·원래 있던 문단의 수를 `LineCacheReport`(`written`, `skipped`, `kept`,
`unsupported`)로 돌려줍니다. 확실하지 않은 문단은 비워 두어 한/글이 배치하게 하고, 추정이 따르지 못하는 문서에는
아무것도 쓰지 않습니다. 문서는 메모리에서만 바뀌니 평소처럼 저장합니다. 어떤 문단이 대상인지는 그 모듈의 설명에
있습니다. 쪽 수만 알고 싶으면 `from hwpx.experimental import estimate_pages`입니다(지원 범위는 {doc}`stable-api`).

## 텍스트 추출과 주석 표현

`hwpx.tools.text_extractor.TextExtractor`는 섹션과 문단을 순회하며 텍스트를 문자열로 변환합니다. `AnnotationOptions`를 통해 하이라이트, 각주, 하이퍼링크, 컨트롤 등 주석 요소의 표현 방식을 제어할 수 있습니다.

```python
from hwpx.tools.text_extractor import AnnotationOptions, TextExtractor

options = AnnotationOptions(
    highlight="markers",
    footnote="inline",
    endnote="placeholder",
    note_inline_format="[{kind}:{text}]",
    note_placeholder="[{kind}:{inst_id}]",
    hyperlink="target",
    hyperlink_target_format="[LINK:{target}]",
    control="placeholder",
    control_placeholder="[CTRL {name} {type}]",
)

with TextExtractor("sample.hwpx") as extractor:
    for paragraph in extractor.iter_document_paragraphs():
        text = paragraph.text(annotations=options)
        if text.strip():
            print(text)
```

`hp:tab` 또는 `ctrl id="tab"`이 들어 있는 문단도 같은 방식으로 처리됩니다. 예를 들어 `left<tab>right` 형태의 런은 `paragraph.text()`에서 `"left\tright"`로 보이며, `HwpxDocument`로 다시 저장한 뒤 다시 열어도 탭 의미가 유지됩니다.

문단 객체(`ParagraphInfo`)의 `text()` 메서드에는 추가로 다음과 같은 인자를 전달할 수 있습니다.

- `object_behavior`: 표, 도형 등 인라인 개체를 `"skip"`, `"placeholder"`, `"nested"` 중 하나로 처리합니다.
- `object_placeholder`: 자리표시자 모드를 사용할 때 형식을 지정합니다.
- `preserve_breaks`: 줄바꿈과 탭을 유지할지 여부를 결정합니다. 기본값은 `True`이며, `hp:tab`과 `ctrl id="tab"`은 `\t`로 렌더링됩니다. `False`로 주면 탭/줄바꿈을 공백 기반으로 평탄화할 수 있습니다.

`iter_sections()`와 `iter_paragraphs()` 메서드를 사용하면 원하는 구역에만 접근하거나 중첩 문단을 제외하는 등 탐색 범위를 세밀하게 조정할 수 있습니다.

## ObjectFinder로 요소 검색하기

`hwpx.tools.object_finder.ObjectFinder`는 XPath, 태그/속성 필터를 기반으로 XML 요소를 찾아내는 고수준 API입니다. 텍스트 추출 옵션과 동일한 주석 렌더링 설정을 재사용할 수 있습니다.

```python
from hwpx.tools.object_finder import ObjectFinder
from hwpx.tools.text_extractor import AnnotationOptions

finder = ObjectFinder("sample.hwpx")
options = AnnotationOptions(hyperlink="target", control="placeholder")

for match in finder.iter_annotations(options=options):
    print(match.kind, match.value, match.element.path)
```

특정 태그나 속성을 찾고 싶다면 `find_all()`/`find_first()` 메서드를 사용할 수 있습니다.

```python
paragraphs_with_bookmark = finder.find_all(
    tag=("hp:p", "hp:run"),
    attrs={"id": lambda value: value.startswith("bookmark")},
)
for element in paragraphs_with_bookmark:
    print(element.section.name, element.path)
```

## 변경 사항 저장과 결과물 확인

`HwpxDocument`는 세 가지 저장 방법을 제공합니다.

| 메서드 | 설명 |
|--------|------|
| `save(path)` | 원자적 쓰기 + ZIP 무결성 + editor-open safety 검증 후 파일 저장, `MutationReport` 반환 |
| `save(stream)` | 검증된 HWPX만 `BinaryIO` 스트림에 기록 |
| `to_bytes()` | 검증된 HWPX를 `bytes`로 직렬화 |

세 방법의 기본 검사가 보는 범위는 다음과 같습니다.

- 보는 것: ZIP과 각 XML 파트가 읽히는지, 한/글이 열지 못하는 구조(필수 자식이 없는 표·도형·글맵시·OLE·동영상, 빈 컨트롤, 필수 파트·속성 누락), 글보다 뒤를 가리키거나 줄 수가 크게 모자란 줄 배치 캐시.
- 보지 않는 것: **참조 무결성**. 본문이 가리키는 글자 모양(`charPrIDRef`)·문단 모양(`paraPrIDRef`)·스타일·테두리·그림 자료가 `header.xml`과 패키지에 실제로 있는지는 기본 저장에서 확인하지 않습니다. 없는 id를 가리키는 문서도 기본 검사를 통과해 저장됩니다.

참조까지 확인하려면 `save(path, quality=QualityPolicy(require_visual_complete=False))`를 쓰거나(게이트가 막으면 `SaveError`의 `.report`에 `REFERENCE_INTEGRITY_FAILED`), `hwpx.tools.id_integrity.check_id_integrity(document)`를 직접 부릅니다. 이 검사는 문서를 여는 시간의 0.7배쯤 더 걸리고, 한/글이 저장한 문서 가운데에도 걸리는 것이 있어(정의되지 않은 글머리표 `idRef="0"`) 기본 저장에는 넣지 않았습니다.

```python
# 파일로 저장
document.save("result.hwpx")

# 스트림으로 저장
from io import BytesIO
buf = BytesIO()
document.save(buf)

# 바이트로 직렬화
raw = document.to_bytes()
with open("result.hwpx", "wb") as fp:
    fp.write(raw)
```

### 파일로 저장하지 않고 바이트로 돌려주기 (웹 서버)

내려받기 응답처럼 `save()` 없이 `to_bytes()`만 쓰는 코드도 순서는 같습니다. 칸을 다 채운 뒤
`doc.tables.fix_page_overflow(scope="edited")`를 부르고 바이트를 받습니다. 채운 글이나 늘린 행 때문에 쪽보다 높아진
표를 한/글이 쪽 끝에서 잘라 그리지 않고 다음 쪽으로 이어 그립니다.

<!-- standalone-python-example -->
```python
from hwpx import HwpxDocument

doc = HwpxDocument.new()
doc.add_paragraph("반응 목록")
table = doc.add_table(2, 2)
table.insert_rows(1, 80)                               # 채우다 보니 쪽을 넘게 된 표
for row in range(1, 82):
    table.cell(row, 0).text = f"{row}번 반응"

fixed = doc.tables.fix_page_overflow(scope="edited")   # 이번에 쪽을 넘게 된 표만 고친다
body = doc.to_bytes()                                  # 응답 본문. 형식은 application/hwp+zip
print(len(fixed), table.treat_as_char)                 # 1 False
```

길어질 표인 줄 처음부터 알면 `doc.add_table(..., treat_as_char=False)`로 만들어도 됩니다. 고치지 않은 채 부르면
`to_bytes()`도 `save()`처럼 그 표를 `UserWarning`(`table-taller-than-page`)으로 알리고 표는 그대로 둡니다. 기관에서 받은
양식에 원래 있던 잘리는 표는 `scope="edited"`가 건드리지 않습니다.

서로 다른 문서는 여러 스레드에서 동시에 만들고 고치고 저장해도 됩니다. 문서 하나를 여러 스레드가 함께 고치는 것은
지원하지 않습니다.

저장 API는 결과 HWPX를 편집기에서 열 수 있는지 확인하기 위해 패키지 검증, document validation, 재오픈 검증을 수행합니다. 별도 pack/repack 파이프라인에서 같은 증거가 필요하면 `hwpx.validate_editor_open_safety(path)` 또는 `hwpx.tools.validate_editor_open_safety(path)`를 호출해 `EditorOpenSafetyReport`를 확인하세요.

패키지 수준에서 바로 작업하고 싶다면 `HwpxPackage.set_part()`/`save()`를 사용해 XML 조각을 교체할 수도 있습니다. 이 경우에도 최종 출력은 반드시 `HwpxPackage.save()`를 거쳐야 합니다. `_write_archive()`나 `_write_zip_entry()` 같은 raw ZIP writer는 내부 구현 세부사항이며, safety 검증을 건너뛴 산출물을 만들 수 있으므로 직접 호출하지 마세요.

## AI 파이프라인에서 읽기

검색·요약 파이프라인에 넣을 글은 이 패키지에서 파일에 적힌 그대로 읽습니다. `doc.text.outline()`은 글이 있는
덩어리를 id와 함께 글자 예산 안에서 돌려주고, `doc.text.iter_paragraphs()`는 표 칸·글상자·머리말·각주까지 모든 문단을
자리와 함께 내놓습니다.

<!-- standalone-python-example -->
```python
from hwpx import HwpxDocument

doc = HwpxDocument.new()
doc.add_paragraph("운영 보고")
doc.add_table(1, 2).cell(0, 0).text = "참여 학생"
outline = doc.text.outline(max_chars=2000)
print(outline.to_text())                      # [s0p0] 본문 1문단: 운영 보고 ...
for place in doc.text.iter_paragraphs(where={"cell"}):
    print(place.row, place.col, place.paragraph.text)   # 0 0 참여 학생 ...
```

다른 형식을 Markdown으로 바꿔 들이는 `hwpx.ingest`(`DocumentIngestor`, `HwpxMarkdownConverter`)와 LangChain
로더·LlamaIndex 리더(`hwpx.integrations`)는 7.0에서
[`python-hwpx-automation`](https://github.com/airmang/python-hwpx-automation)의 `hwpx_automation.ingest`·
`hwpx_automation.integrations`로 옮겼습니다(`pip install -U python-hwpx-automation`). 옛 이름을 가져오면 새 자리를
알려 주는 `ImportError`가 납니다.

## 제안서 프리셋 — 5.0에서 이동

제안서·기획안 생성은 `hwpx_automation.office.authoring`이 소유합니다. 5.0의
`python-hwpx`는 그 프리셋이 사용하던 재료(문단·표·런 스타일·페이지 설정)를
제공하고, 장르 판단은 하지 않습니다. 이동 내역은
[5.0 마이그레이션 가이드](migration-5.0.md)를 보세요.

## 응용 워크플로 — automation 문서로 이동

선언형 document plan, 운영계획서 품질 프로필, template form-fit처럼 장르
판단·정책·렌더 검증이 결합된 워크플로는 5.0부터 이 core 패키지의 사용
예제가 아닙니다. 해당 API와 실행 예제의 정식 소유자는
[`python-hwpx-automation` 사용 사례](https://github.com/airmang/python-hwpx-automation/blob/main/docs/use-cases.md)입니다.

이 문서에서는 `HwpxDocument`와 `HwpxPackage`의 포맷 수준 읽기·편집·저장
계약만 다룹니다. 4.x 코드의 이관 경로는
[5.0 마이그레이션 가이드](migration-5.0.md)를 참고하세요.
