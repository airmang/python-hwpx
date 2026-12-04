# 순회 레시피 — 문서에서 원하는 것 꺼내기

과업 중심으로 정리한 읽기·순회 레시피다. 전부 공개 API만 사용하며, ZIP이나
XML을 직접 열 필요가 없다. 예제의 `input.hwpx`는 여러분의 문서로 바꿔 쓰면
된다.

> **Python 블록 판정:** [실행 분류 ledger](python-example-ledger.json)가 이
> current manual의 모든 Python 블록을 동결합니다. 이 문서의 블록은 모두
> 기존 입력 파일(`input.hwpx`)이 필요한 조각입니다.

## 문단 텍스트를 전부 읽기

가장 단순한 순회다. `document.paragraphs`는 본문 문단 리스트를 준다.

```python
from hwpx import HwpxDocument

document = HwpxDocument.open("input.hwpx")
for paragraph in document.paragraphs:
    print(paragraph.text)
```

## 중첩 표 안까지, 위치 정보와 함께 통독하기

표 셀·각주 속 문단까지 포함해 "이 문단이 어디에 있는지"가 필요하면
`TextExtractor.iter_document_paragraphs()`를 쓴다. `ParagraphInfo.path`는
`sec/p[3]/run/tbl/tr[0]/tc[0]/subList/p`처럼 문단의 구조 경로를 준다.

```python
from hwpx import TextExtractor

extractor = TextExtractor("input.hwpx")
for info in extractor.iter_document_paragraphs(include_nested=True):
    marker = "  (중첩)" if info.is_nested else ""
    print(f"[{info.section.index}:{info.index}] {info.path}{marker}")
    print("   ", info.text())
```

## 각주·미주를 본문과 함께 추출하기

`extract_text()`는 기본으로 각주를 본문 자리에 넣지 않는다(각주 글은 중첩 문단으로 따로 한 줄 나온다).
`AnnotationOptions`로 동작을 고른다 — `"ignore"`(기본), `"placeholder"`(자리표시), `"inline"`(본문에 삽입).
각주 문단은 중첩 문단으로도 잡히므로, 인라인으로 합칠 때는
`include_nested=False`로 중복을 피한다.

```python
from hwpx import TextExtractor
from hwpx.tools.text_extractor import AnnotationOptions

extractor = TextExtractor("input.hwpx")
text = extractor.extract_text(
    include_nested=False,
    annotations=AnnotationOptions(footnote="inline", endnote="inline"),
)
print(text)
```

각주가 있는 문단은 `본문 문단이다[footnote:각주 내용이다]`처럼 나온다.
하이라이트·하이퍼링크·컨트롤도 같은 방식의 옵션이 있다(`highlight`,
`hyperlink`, `control`).

## 표를 찾아 셀 문단 읽기

구조 검색은 `ObjectFinder`가 맡는다. 태그로 요소를 찾고, 각 결과의
`path`·`section`·`text`를 읽는다. `text`는 **속성**이며, 표처럼 텍스트가
직접 없는 컨테이너 요소에서는 `None`이다 — 셀 내용은 위의
`iter_document_paragraphs()` 경로(`.../tc[i]/subList/p`)로 읽는 편이 쉽다.

```python
from hwpx import ObjectFinder

finder = ObjectFinder("input.hwpx")
for table in finder.find_all(tag="tbl"):
    print("표 위치:", table.path, "| 섹션:", table.section.index)

cells = finder.find_all(tag="tc")
print("셀 수:", len(cells))
```

## 런 단위로 서식과 함께 순회하기

굵기·색 같은 서식은 런(run)에 붙는다. 본문 문단의 런을 순회하거나, 특정
서식의 런만 골라낼 수 있다.

```python
from hwpx import HwpxDocument

document = HwpxDocument.open("input.hwpx")
for run in document.text.iter_runs():
    print(repr(run.text), "charPr:", run.char_pr_id_ref)

red_runs = document.text.find_runs(text_color="#FF0000")
print("빨간 런:", len(red_runs))
```

## 병합 셀과 칸 좌표

`table.iter_grid()`는 논리 좌표마다 그 자리를 덮는 실제 칸과 병합의 기준 좌표(`anchor`)·크기(`span`)를
돌려준다. 병합 칸 하나는 기준 좌표에서 한 번(`is_anchor`)만 세고, 그 칸의 오른쪽 이웃은
`column + col_span` 열이다. 라벨 글자로 칸을 찾는 탐색(`find_cell_by_label`)은 7.0에서
python-hwpx-automation(`hwpx_automation.forms`)으로 옮겼다.

## 병합 머리글·중첩 표를 원문 위치와 함께 읽기

검색·RAG용으로 표 값을 뽑을 때는 값마다 "어느 머리글 아래인지"와 "원문의 어디인지"가 함께 있어야 한다.
`cell_map`의 자리마다 병합 시작 칸(`anchor`)·크기(`span`)가 있고, `header_rows`는 위에서부터 제목
칸(`is_header`, 한/글의 제목 셀)만으로 된 행 수다. 이 둘로 열마다 위→아래 머리글 경로를 만들고, 칸 안의
표(`cell.tables`)는 부모 칸의 위치를 달고 내려간다.

```python
from hwpx import HwpxDocument


def header_paths(table):
    """열마다 제목 행의 글을 위에서 아래로. 제목 칸이 없는 표는 빈 경로다."""
    grid = table.cell_map
    paths = []
    for column in range(table.column_count):
        labels, seen = [], set()
        for row in range(table.header_rows):
            position = grid[row][column]
            label = position.cell.text.strip()
            if label and position.anchor not in seen:
                labels.append(label)
            seen.add(position.anchor)
        paths.append(tuple(labels))
    return paths


def read_table(table, where, parent=None):
    caption = table.caption
    yield {"where": where, "caption": caption.text if caption else None, "parent": parent}
    grid = table.cell_map
    headers = header_paths(table)
    for row in range(table.header_rows, table.row_count):
        for column in range(table.column_count):
            position = grid[row][column]
            top, left = position.anchor
            if left != column:  # 가로 병합이 덮은 자리: 시작 열에서 읽었다
                continue
            height, width = position.span
            cell_where = (*where, f"행 {row + 1}", f"열 {column + 1}")
            yield {
                "where": cell_where,
                "text": position.cell.text.strip(),
                "headers": headers[column:column + width],
                "anchor": (top, left),
                "span": (height, width),
                "merged_from_row": top + 1 if top != row else None,
                "parent": parent,
            }
            if top == row:  # 세로 병합 칸 안의 표는 시작 행에서 한 번만
                for number, inner in enumerate(position.cell.tables, 1):
                    yield from read_table(inner, (*cell_where, f"표 {number}"), parent=cell_where)


document = HwpxDocument.open("input.hwpx")
for s, section in enumerate(document.sections, 1):
    for p, paragraph in enumerate(section.paragraphs, 1):
        for t, table in enumerate(paragraph.tables, 1):
            for record in read_table(table, (f"구역 {s}", f"문단 {p}", f"표 {t}")):
                print(record)
```

머리글 `지점`이 `기한`·`금액` 두 열에 가로로 병합된 표라면, 행 `회원`의 `8일`은 `headers`가
`[("지점", "기한")]`, `500원`은 `[("지점", "금액")]`이다. 두 열에 걸친 칸은 두 경로를 다 가진다.

- **세로 병합**: 병합이 덮은 행에도 값이 한 번 더 나오고 `merged_from_row`가 시작 행을 가리킨다. 그
  행에 조건이 걸렸다는 것은 원문의 병합이 말하는 사실이다. 병합되지 않은 빈 칸은 빈 글로 남기고,
  위 행의 값을 채워 넣지 않는다.
- **위치**: `where`의 번호는 1부터 센다. `document.sections[구역-1].paragraphs[문단-1].tables[표-1]`,
  `table.cell(행-1, 열-1)`, `cell.tables[표-1]`로 원문의 그 칸까지 되짚어 갈 수 있다. 번호는 지금 판의
  순서라서, 앞에 문단이나 표를 넣으면 바뀐다.
- **제목 칸**: 제목 칸 표시가 없거나 한 행의 일부에만 있으면 `header_rows`가 0이고 경로도 비어 있다.
  첫 행을 머리글로 볼지는 읽는 쪽이 정한다. 레시피는 이것을 추정하지 않는다.
- **비정상 표**: 칸이 겹치면 `ValueError`, 덮지 않은 자리가 있으면 `IndexError`가 나고, 표를 고쳐
  읽지 않는다.
- **글상자**: 칸 안 글상자의 글은 `cell.text`에 들지 않는다. `paragraph.shapes`의 `draw_text`로 읽는다.

## 메모와 누름틀(필드) 나열하기

```python
from hwpx import HwpxDocument

document = HwpxDocument.open("input.hwpx")
for memo in document.notes.memos:
    print("메모:", memo.id)

for field in document.fields.all:
    print("누름틀:", field)
```

문서에 해당 요소가 없으면 빈 컬렉션이 나온다 — 예외가 아니다.

## 다음 단계

- 편집 호출이 무엇을 돌려주고 어떻게 실패하는지는 {doc}`mutation-semantics`
- 추출 전용 CLI와 더 많은 패턴은 {doc}`usage`
- 요소·속성 이름의 의미는 {doc}`schema-overview`
