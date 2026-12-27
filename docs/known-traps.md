# 알려진 함정 사전 (Known Traps)

에이전트·자동화 코드가 python-hwpx로 문서를 다룰 때 실제로 밟아 본 함정들의
사전이다. 각 항목은 "무엇이, 왜, 어떻게 피하나"만 말한다. 이 문서는 패키지에
동봉되어 `hwpx.capabilities.contract_document("known-traps")`와 MCP 리소스로도
제공된다.

## 편집·저장

- **바이트-스플라이스 op의 `output_path`는 skip이 있어도 쓴다(기본값).**
  `paragraph_patch`·`fill_cells`·`apply_table_ops`·`apply_body_ops` 계열은
  결과에 skip이 있어도 `output_path`를 주면 파일을 쓴다(전 op 스킵 시
  원본 바이트 그대로 기록). `fill_cells`·`apply_table_ops`·`apply_body_ops`는
  나머지 op를 적용해 쓰므로 다시 부르면 두 번 적용된다. `partial=False`를 주면
  거부된 op가 하나라도 있을 때 아무것도 적용하지도 쓰지도 않는다(`data`는 원본,
  적용될 뻔한 것은 `discarded`). 8.0에서 `partial=False`가 기본이 된다: `partial`을 주지 않고
  거부된 op가 있어 나머지만 적용되면 `DeprecationWarning`이 난다. 지금 동작을 원하면 `partial=True`.
  결과가 열기 안전 검사에 떨어지면 쓰지 않는다: 대상 파일은 그대로이고
  `open_safety`의 `ok`가 `False`, `code`가 `open-safety-failed`다(7.0.1까지는 그 결과도
  썼다). 그 바이트는 돌려주지도 않는다: `data`는 호출에 들어온 원본 바이트다(7.0.3까지는
  열리지 않는 바이트를 실었다). 합성 실행이 필요하면 `output_path` 없이 부르고 쓰기를 직접 소유하거나,
  처음부터 `hwpx.plan.apply_edit_plan`(all-or-nothing 원자 실행)을 쓰라.
- **`MutationReport.changed_parts`의 기준은 "마지막 저장"이다.** 처음 저장할 때는 연 파일과 견주고, 그 뒤로는
  직전 저장과 견준다. 편집 없이 `save()`를 한 번 더 부르면 다른 경로에 쓰더라도 `changed_parts`가 비어 있다.
  처음 연 파일과의 차이가 필요하면 두 파일을 `hwpx.doc_diff`로 견주라.
- **글에 넣은 제어 문자는 알림 없이 빠진다.** `add_paragraph`·`paragraph.text`·칸 글 등 글을 받는 곳은 HWPX의
  `<hp:t>`에 담을 수 없는 문자(U+0000~U+0008, U+000B, U+000C, U+000E~U+001F, U+FFFE, U+FFFF)를 지우고
  저장한다. 경고도 오류도 없다: `"a\x0bb"`는 `"ab"`가 된다. 탭과 줄 바꿈 `\n`은 남는다. 다른 문서에서 복사한 글의
  세로 탭·쪽 나눔 문자(`\x0b`, `\x0c`)를 줄 나눔으로 살리려면 넣기 전에 `\n`으로 바꾸라.
- **결과 `ok`는 "스킵 0 + open-safety 통과"다.** 스킵은 부분 적용이 아니라
  "그 항목은 건드리지 않았다"는 뜻이다 — `ok=False`인데 산출물을 채택하면
  무음 부분 적용이 된다.
- **`SavePipeline`의 `quality=None` 기본값은 strict다.** 내부 호출은 전부
  `QualityPolicy.transparent()`를 명시한다. 파이프라인을 직접 부를 때 기본값에
  의존하면 의도보다 강한 게이트로 거부될 수 있다.
- **`apply_table_ops`의 `delete_table` 여러 건은 역순으로.** 표 삭제는 후행
  `table_index`를 시프트한다 — 내림차순으로 배열하라(`hwpx.plan`의 정적
  린트가 위반을 경고한다).
- **`apply_body_ops` 인덱스는 실행 시점 문서 순서다.** 문단 삭제/삽입 op를
  섞으면 뒤 op의 인덱스가 밀린다 — 인덱스 기반 op는 문서 끝에서 앞으로.
- **저수준 `doc.shapes.add_raw`(구 `add_shape`)/`doc.shapes.add_control`은 OWPML 필수
  하위 요소를 만들지 않는다.** 그대로 저장하면 실한컴이 문서를 거부한다(경고
  `UserWarning` 하나가 유일한 신호). 도형은 전용 `doc.shapes.add_line`/`add_rectangle`/
  `add_ellipse`를 쓰라.
- **텍스트를 갈아 끼우면 lineseg 캐시가 무효다.** 스플라이스 계열은 편집 문단의
  `<hp:linesegarray>`를 스스로 떨군다(안 떨구면 한컴이 옛 줄 자리에 새 글자를
  그려 겹침이 생긴다). 엔진 밖에서 파일의 XML을 고칠 때도 같은 규칙을 지켜야 한다. 떠 있는 개체를
  돌리거나 늘이거나 옮기거나 지우면 엔진은 개체가 걸린 문단의 캐시만 떨군다. 개체를
  피해 흐르던 주변 문단의 캐시는 남지만, 한/글은 그것을 믿지 않고 다시 배치한다
  (rotate12 check17, 2026-11-17: 어울림·자리 차지 그림 19가지 조작에서 주변 캐시를
  남긴 문서와 구역 캐시를 모두 지운 문서의 쪽 그림이 픽셀까지 같았다).
  직접 XML로 줄바꿈(`<hp:lineBreak/>`)을 넣고 캐시를 남기면 한/글은 줄바꿈을 그리지 않는다
  (2026-12-02 Mac 한/글). 그래서 저장(`save`·`to_bytes`)은 바뀐 구역에서 캐시가 텍스트와 맞지 않음이
  드러난 문단(줄바꿈보다 줄이 적거나, 줄이 텍스트 끝 너머에서 시작)의 캐시를 떨구고 `UserWarning`
  (`stale-line-cache-dropped`)으로 알린다. 7.3.0부터는 연 문서의 `.element`로 텍스트만
  같은 길이로 바꾼 경우에도 저장이 그 문단의 캐시를 떨군다(읽을 때와 내용이 달라진 문단의 캐시는 남기지 않는다).
  캐시를 미리 지우려면 `paragraph.clear_layout_cache()`를 쓴다.
- **한/글은 머리 정의를 id가 아니라 목록 자리로 찾는다.** `charPrIDRef="7"`은 id 7이 아니라
  `hh:charProperties`의 여덟째 정의다(2026-12-02 Mac 한/글: 정의 셋을 id 그대로 목록 앞으로 옮기자
  본문 글자가 빨강으로 나왔다). 한/글 저장본은 늘 id를 자리 순서로 쓴다(1,960개 파일에서 예외 0).
  엔진의 서식 동사는 목록 끝에 다음 id로 붙이므로 안전하다. 정의를 목록 가운데에 직접 끼우면 엔진과
  한/글이 다른 서식을 읽는다. 저장은 바뀐 머리에서 이를 `UserWarning`
  (`header-definition-ids-not-places`)으로 알리고, `doc.styles.put_definitions_in_id_order()`가 고친다.
- **탭 폭(`hp:tab/@width`)도 줄 배치처럼 한/글이 다시 계산한다.** 한/글 저장본은 탭마다 `width`·`leader`·`type`을
  적지만, 폭을 안 적은 탭과 0·4000·20000을 적은 탭이 모두 같은 자리에 그려지고 다시 저장하면 같은 폭으로 고쳐
  쓴다(2026-11-17 확인). 그래서 엔진은 폭 없는 `<hp:tab/>`을 쓰고, 잰 폭을 남기려는 쪽만
  `add_run(tab_widths=)`로 적는다.
- **`section.clear_body()`로 지운 그림의 이미지는 파일에 남는다.** 그 이미지의 `BinData`
  파트·매니페스트 항목·`hh:binItem`은 그대로 저장된다. 화면에는 없지만 파일을 풀면 이미지가
  나온다. 한/글은 저장할 때 아무것도 가리키지 않는 이미지를 지운다. 지운 그림을 파일에서도
  없애려면 저장 전에 `doc.media.remove_unused_images()`를 부르라. 문단 삭제(`paragraph.remove()`)와
  행·열 삭제(`delete_rows`·`delete_columns`)는 `table.remove()`·`obj.remove()`처럼, 지운 것만
  가리키던 이미지를 함께 지운다(7.1).
- **본문에서 지운 차트의 자료도 파일에 남는다.** 차트를 지워도 그 차트의 파트
  (`Chart/chartN.xml`, 항목 이름과 값이 든 차트 XML)는 그대로 저장된다. 한/글은 저장할
  때 아무 차트도 가리키지 않는 차트 파트를 지운다. 파일에서도 없애려면 저장 전에
  `doc.shapes.remove_unused_charts()`를 부르라. 한/글 문서의 차트에는 OLE 대체본
  (`BinData`)도 딸려 있어 `doc.media.remove_unused_images()`도 함께 부른다.

## XML을 직접 고치기 전에

`table.element`, `cell.element`, `paragraph.element`는 lxml 요소라서 `.set()`으로 속성을 바로 바꿀 수 있고,
`doc.save()`는 그렇게 바꾼 것도 저장한다. 그러나 공개 이름이 함께 하는 일(값 검사, 딸린 값 맞추기, 한/글이 옛 줄
배치로 그리지 않게 줄 배치 캐시 지우기)은 빠진다. 아래 표에 있는 것은 공개 이름으로 한다.

| 찾고 있을 XML | 하려는 일 | 공개 이름 |
| --- | --- | --- |
| `hp:tbl/@numberingType` | 표 번호에서 빼기(장식용 표) | `table.numbering_type = "NONE"` |
| `hp:sz/@width` | 표 너비 | `table.set_width(width)` (열 너비가 따라간다), 한 열은 `table.set_column_width(col, width)` |
| 열 너비 | 열 너비 비율 | `table.set_column_widths(weights)`는 비율로 나눈다. 열이 하한보다 좁으면 그만큼 표가 넓어진다. 만들기 전에 `doc.tables.check_column_widths(...)`로 확인한다 |
| `hp:sz/@height` | 표·행 높이 | `table.set_row_heights([...])`, `table.set_row_height(row, height)` (HWPUNIT). `table.height`는 읽기 전용 |
| `hp:pos/@treatAsChar` | 글자처럼 취급 | `table.treat_as_char = False` |
| `hp:pos/@horzAlign` | 표 가운데 놓기 | 글자처럼 취급한 표(새 표의 기본)는 `table.alignment = "CENTER"`. 그렇지 않은 표는 `table.set_position(horizontal_alignment="CENTER")` |
| `hp:tbl/@pageBreak` | 쪽에서 나누기 | `table.page_split = "CELL"` |
| `hp:tbl/@repeatHeader` | 제목 행 반복 | `table.repeat_header = True`, `table.set_header_rows(n)` |
| `hp:inMargin`, `hp:outMargin` | 표의 칸 여백, 바깥 여백 | `table.set_in_margins(...)`, `table.set_out_margins(...)` |
| `hp:tc/@hasMargin`, `hp:cellMargin` | 한 칸의 여백 | `cell.set_margins(left=..., right=..., top=..., bottom=...)` (`hasMargin`도 켠다) |
| `hp:cellSz` | 칸 크기 | `cell.set_size(width=..., height=...)` |
| `hp:tc/@borderFillIDRef` | 칸 테두리·바탕 | `table.set_cell_borders(row, col, ...)`, `table.set_cell_shading(row, col, color)` |
| `hp:subList/@vertAlign` | 칸 안 세로 정렬 | `cell.vertical_alignment = "CENTER"` |
| `hp:p/@paraPrIDRef`, `@styleIDRef` | 문단 모양·스타일 | `paragraph.para_pr_id_ref`, `paragraph.style_id_ref`, `paragraph.alignment`, `paragraph.line_spacing` |
| `hp:p/@pageBreak` | 문단 앞에서 쪽 나누기 | `paragraph.page_break = True` |
| `hp:run/@charPrIDRef` | 글자 모양 | `run.char_pr_id_ref`, `run.bold`, `run.size`, `run.set_format(...)` |
| `hh:charPr` 복제·수정 | 기준 글자 모양에 굵게·첨자·장평·자간만 더하기 | `document.styles.ensure_run(base_char_pr_id_ref=..., bold=True, script="sup", ratio=95, letter_spacing=-3)` (같은 것이 있으면 그 id를 돌려준다) |
| `hh:paraPr` 복제·수정 | 기준 문단 모양에 정렬·여백·줄 간격만 바꾸기 | `document.styles.ensure_paragraph_format(base_para_pr_id_ref=..., alignment=..., margins=..., line_spacing=...)` |
| `hh:bullet`, `hh:tabPr`, `hh:borderFill` | 글머리표, 탭(채움선), 변마다 다른 테두리 | `document.styles.ensure_bullet(char, char_pr_id_ref=...)`, `document.styles.ensure_tab_definition(tab_stops=[...])`, `document.styles.ensure_border_fill(sides={...})` |
| 문단 요소를 다른 구역으로 옮기기 | 앞 구역에 문단 넣기 | `document.add_paragraph(text, section=0)` (`add_table`도 `section=`을 받는다) |
| `hp:ctrl/hp:bookmark` | 책갈피 | `paragraph.add_bookmark(name, offset=0)` |
| `hp:footNote` 안의 `hp:run` | 각주 글에 서식 넣기 | `note = document.notes.add_footnote("", paragraph=p)` 뒤 `note.add_run(text, char_pr_id_ref=...)` |
| `hp:ctrl/hp:pageNum` | 쪽 번호 | `document.page.set_page_number(position="BOTTOM_CENTER", prefix="- ", suffix=" -")` |
| `hp:header`, `hp:footer` | 머리말·꼬리말 | `document.page.set_header(text=...)`, `document.page.set_footer(text=...)`, `document.page.remove_header()` |
| `hp:startNum/@page` | 구역의 시작 쪽 번호 | `document.page.set_start_numbers(page=1, section=1)` |

- **없는 이름에 값을 넣으면 오류 없이 무시된다.** `table.numberingType = "NONE"`이나 `cell.hasMargin = "1"`은
  파이썬 속성만 하나 만들 뿐 파일은 바뀌지 않는다. 다시 읽어도 넣은 값이 나오므로 된 것처럼 보인다. 공개 이름은
  `numbering_type`처럼 밑줄로 쓴다. 7.3 다음 판부터는 이때 `UnknownNameWarning`이 비슷한 공개 이름과 함께 난다.
  이 경고는 오류로 다룬다(`warnings.simplefilter("error", UnknownNameWarning)`). 이름은
  `hwpx.capabilities.find_names("numberingType")`이나 `python -m hwpx.capabilities --find "표 번호"`로 찾는다.
- **XML을 고쳤으면 `doc.save()`나 `doc.to_bytes()`로 저장한다.** `doc.package.save()`는 문서 모델에서 고친 것을
  쓰지 않는다. 공개 이름으로 고친 것은 경고로 알려 주지만 `.element`로 고친 것은 경고도 없다.
- **아직 공개 이름이 없는 것:** 각주 번호를 가리키는 상호 참조(`document.refs.add_cross_reference`는 개요 문단·책갈피·표만
  받는다), 캡션의 표·그림 자동 번호(`hp:autoNum`). 이런 것은 XML로 쓰고 이슈로 알려 달라.
- 표에 없는 것을 XML로 고쳐야 한다면 고친 뒤 `paragraph.clear_layout_cache()`로 그 문단의 줄 배치 캐시를 지운다.

## 고정 폭 표를 만들기 전에

열 너비를 HWPUNIT으로 정했다면 표를 만들기 전에 총폭과 함께 확인한다. 아래 예는 첫 행의 앞 두 칸을 합친다.

```python
from hwpx import HwpxDocument

doc = HwpxDocument.new()
widths = (1600, 3000, 4400)
check = doc.tables.check_column_widths(
    3, width=9000, column_widths=widths, col_spans=((2, 1), (1, 1, 1))
)
if check.fits:
    table = doc.add_table(2, 3, width=9000)
    table.merge_cells("A1:B1")
    table.set_column_widths(widths)
```

`minimum_widths`는 한 열짜리 칸이 요구하는 열별 하한이다. 병합 칸만 걸친 열은 100이다(한/글 2024에서 쟀다).
`span_minimums`의 각 항목은 `(시작 열, 열 수, 최소 합계)`다. 시작 열은 0부터 세며, 병합 칸의 좌우 여백은
합계에 한 번만 들어간다. 이 하한도 한/글 2024에서 잰 값이다. 여백을 바꿀 때는 양쪽 호출에 같은 `in_margins=hwpx.objects.CellMargins(...)`를 준다.

`creation_width`는 새 표가 기본 여백으로 먼저 확보하는 총폭이다. `widths_preserved`는 병합 후
`set_column_widths`까지 적용했을 때 요청한 총폭과 각 열의 너비가 유지되는지를 알려 준다.
`column_widths`를 생략하면 총폭을 고르게 나눈 값으로 검사한다. 예를 들어 좌우 여백이 각각 1,000인
3열 표는 총폭 5,000으로 만들어도 같은 열 너비를 다시 적용하면 6,849로 넓어진다.
모든 행에서 같은 열 경계를 없애면 표에서 그 열이 사라진다.
병합 칸은 합계가 하한에 못 미쳐도 그 너비로 저장될 수 있어서 `spans_fit`으로 따로 확인한다.
두 조건을 모두 만족할 때 `fits`가 참이다. 검사는 너비를 재분배하지 않는다.
칸별 여백, 세로 병합, 중첩 표, 글 배치와 한/글 화면에서 보이는 너비는 판정하지 않는다.

## 검증·오라클

- **렌더 검증 없이 "렌더된다"고 주장하지 말 것.** core는 렌더 백엔드를 동봉하지
  않는다(`RenderBackend` 주입 seam, 기본은 Unavailable). `render_checked=False,
  ok=True`는 "구조만 봤다"는 정직 degrade이지 시각 합격이 아니다. 시각 합격이
  필요하면 `require=True`(fail-closed) + 실한컴 오라클이 있는 환경에서.
- **`visual_complete_status="unverified"`는 합격이 아니다.** 렌더가 돌지 않은
  것이며, 어떤 경로도 이를 pass로 승격하지 않는다.
- **기본 테스트 스위트에서 라이브 한컴 렌더를 켜지 말 것.** 오라클은 환경
  의존이라 flake의 근원이다 — 라이브 렌더는 opt-in 게이트로만.

## 문서 구조

- **새 문서에 표나 개체를 먼저 더하면 빈 줄로 시작한다.** `HwpxDocument.new()`의 첫 문단은
  구역 설정(`hp:secPr`)을 담은 빈 문단이다. 7.0부터 처음 더하는 문단(`add_paragraph`,
  `add_heading`)은 그 빈 줄을 차지하므로 문서가 그 글로 시작한다. 표·그림·수식처럼 개체를
  먼저 더하면 개체는 빈 줄 다음에 온다. 6.x처럼 모든 문단을 빈 줄 뒤에 붙이려면
  `HwpxDocument.new(empty_first_line=True)`로 만든다.
- **목록 기본 모양이 한/글 새 목록과 다르다.** `apply_list_format(kind="bullet")`의
  글머리표는 1수준 `-`, 2수준 `○`이다. 한/글은 새 글머리표 목록에 내장 글머리표
  (`hh:heading type="BULLET" idRef="0"`)를 써서 수준과 상관없이 `●`로 그린다. 번호 목록은
  1수준(`1.`)만 같다. 한/글은 새 번호 목록에 문서의 기본 번호 정의(2수준 `^2.` 가나다,
  3수준 `^3)`)를 써서 2수준을 `가.`, 3수준을 `1)`로 그리고, python-hwpx는 수준을 이어 붙여
  `1.1.`, `1.1.1.`로 그린다. 한/글처럼 보이게 하려면 글머리표는 `bullet_char="●"`를 준다
  (번호 수준의 글자 모양은 아직 고를 수 없다).
- **번호 목록을 문단마다 따로 적용하면 번호가 이어지지 않는다.**
  `apply_list_format(kind="number")`은 부를 때마다 번호 정의를 새로 만들고, 한/글은
  번호 정의마다 번호를 센다. 그래서 세 문단에 하나씩 부르면 한/글에서 셋 다 `1.`이다.
  이어지는 목록은 `paragraphs=[...]`로 한 번에 적용하거나, 뒤의 호출에
  `continue_list=True`를 주어 앞 목록에 이어 붙인다.
- **네이티브 목차는 `dirty="1"`이 재계산 트리거다.** 목차 삽입/문서 변경 후
  `mark_toc_dirty`를 잊으면 한컴이 옛 페이지 번호를 그대로 보여준다. dirty
  재생성 직후 같은 세션에서 export하면 한컴이 크래시할 수 있다(refresh와
  render는 세션 분리).
- **dirty 목차는 한컴이 수집 규칙대로 다시 만든다.** `add_native_toc(headings=...)`로
  개요가 아닌 문단을 제목으로 준 목차에 `dirty="1"`을 두면 한컴이 열면서 항목과
  링크를 버린다. 그래서 `headings`를 직접 주면 `dirty` 기본값은 `False`다.
- **본문 문단이 스타일 0(바탕글)이면 목차에 수집될 수 있다.** 한컴 목차 수집은
  스타일 기반이다 — 본문은 본문 스타일, 제목은 개요 스타일로.
- **메모 필드는 무음 수용 캐비앗이 있다.** `doc.notes.attach`(구 `attach_memo_field`)가 앵커를 못
  찾아도 조용히 넘어가는 경로가 있다(recipes의 mutation-semantics 표 참조) —
  결과 리포트의 실측 필드를 확인하라.
- **암호화 HWPX는 암호 없이는 열리지 않는 게 정상이다.** 파싱 예외로 fail-closed 거부한다.
  문서 암호는 `HwpxDocument.open(path, password=...)`로 주고(`python-hwpx[crypto]`), 그렇게 연 문서를
  저장하면 **암호 없는 파일**이 된다(경고가 나오고, 암호 걸린 원본 경로에는 쓰지 않는다). 배포용 문서는
  암호로 열리지 않는다. 암호 문서와 배포용 문서는 같은 방식으로 암호화돼 있고, 오류의
  `context["protection"]`(`password`/`distribution`)으로 구분한다. `validate_package`의
  `encrypted part: …` 오류는 문서가 깨졌다는 뜻이 아니라 판정하지 못했다는 뜻이다.
- **HWP 5.0(`.hwp`)은 `HwpxDocument.open`으로 연다.** `HwpxPackage.open`은 HWPX 전용이라
  `.hwp`를 `BadZipFile`로 거부한다. 암호·배포용·DRM `.hwp`는 `Hwp5Error`로 거부하고,
  옮기지 못한 내용은 `document.conversion_report`에 남는다.
- **글자처럼 취급한 표는 쪽에서 나뉘지 않는다.** 한컴은 글자처럼 취급한 표
  (`add_table()`의 기본)와 `pageBreak="NONE"` 표를 쪽에서 나누지 않는다. 쪽 본문보다
  높은 표도 한 쪽에 그린다. 쪽 첫머리가 아니면 다음 쪽으로 옮기고, 아래 여백까지
  내려 그리며, 종이 아래 끝을 넘는 행은 그리지 않는다. `add_table()`은 만들 때
  행들만으로 쪽 본문보다 높은 표(행마다 적어도 셀 글 한 줄과 셀 위아래 여백)를
  흐르는 표로 만든다. 만든 뒤 행을 늘리거나 글을 채워 쪽을 넘게 된 표는 글자처럼
  취급 그대로다. **칸을 채운 뒤에는 저장 전에 `doc.tables.fix_page_overflow(scope="edited")`를
  부른다.** 이번 편집으로 잘리게 된 본문 표만 골라 흐르게 고치고 고친 표를 돌려준다. 받은
  문서에서 이미 잘리던 표는 그대로 둔다(문서 전체를 고치려면 `scope` 없이 부른다).
  `doc.save()`와 `doc.to_bytes()`는 표를 바꾸지 않고 고친 구역의 잘릴 표를 경고한다(`table-taller-than-page`).
  채울 줄 알면 `doc.add_table(..., treat_as_char=False)`로 처음부터 흐르는 표로 만든다.
  흐르는 표의 쪽 경계 동작은 `table.page_split`이다(한/글 표 속성 → 쪽 경계에서).
  `"CELL"`(셀 단위로 나눔, 새 표의 기본)은 행 사이와 행 안의 줄 사이에서 나눈다.
  `"TABLE"`(나눔)은 행 사이에서만 나누어, 쪽 본문보다 높은 행은 한 쪽에 그리고 같은
  식으로 잘린다. `"NONE"`(나누지 않음)은 표 전체를 한 쪽에 그린다. 그래서 양식에서
  흔한 "글자처럼 취급 + 나누지 않음" 표를 흐르게 하려면 `treat_as_char = False`와
  `page_split = "CELL"`을 둘 다 바꿔야 한다(Mac 한/글 확인, 2026-11-30).
  `hwpx.layout.lint_layout`이 이런 표와 행을 `TABLE_TALLER_THAN_PAGE`로 알린다.
  행 높이는 칸의 문단과 줄바꿈 수로 센다. 글자 모양이 하나인 문단은 긴 글이 칸 폭에서
  접혀 생긴 줄도 센다. 글자마다 측정 오차만큼 좁게 재므로 한/글이 그리는 줄보다 많이
  세지 않는다. 탭·개체가 있거나 글자 모양이 여럿인 문단은 접힌 줄을 세지 않는다.
- **쪽마다 제목 줄을 되풀이하려면 `table.set_header_rows(n, repeat=True)`.** 위에서 `n`행을
  제목 칸(`cell.is_header`)으로 표시하고 반복(`repeatHeader`)을 켠다. `table.repeat_header = True`만
  켜고 제목 칸이 없으면 한/글은 반복할 행이 없다(Windows 한/글 2024 실측, #862). 반복은 쪽을 넘어
  흐르는 표에서만 보인다. 글자처럼 취급한 표는 위 항목대로 쪽에서 나뉘지 않는다.
- **`set_page_number()`의 번호는 한컴의 쪽 번호 감추기로 숨지 않는다.** 이 번호는
  머리말/꼬리말 안의 자동 번호 글이고, `set_visibility(hide_first_page_num=True)`와
  `add_page_hiding(page_num=True)`는 한컴 쪽 번호 컨트롤("쪽 번호 매기기")만
  감춘다. 첫 쪽에서 감추려면 `set_visibility(hide_first_footer=True)`(머리말이면
  `hide_first_header`), 한 쪽만 감추려면 `add_page_hiding(paragraph, footer=True)`를
  쓴다. `set_page_number()`는 그 머리말/꼬리말의 내용을 번호로 바꾼다.
- **`add_page_hiding()`은 그 쪽만 감춘다.** 한컴의 "현재 쪽만 감추기"와 같아서,
  문단이 있는 쪽에서만 숨고 다음 쪽부터는 다시 보인다.
- **각주·미주 시작 번호는 구역마다 새로 매길 때만 보인다.** `set_footnote_numbering(new_num=)`·
  `set_endnote_numbering(new_num=)`의 시작 번호는 번호 방식이 `ON_SECTION`일 때만 한/글에 보인다.
  `CONTINUOUS`와 `ON_PAGE`에서는 1부터 매기고, 값은 파일에만 남는다.
- **쪽마다 새로 매기는 각주(`ON_PAGE`)의 번호는 엔진이 매기지 않는다.** 그 번호는 쪽 배치에
  달려 있어서, 그런 구역이 하나라도 있으면 각주를 더하거나 지워도 이미 적힌 `number`를 다시
  쓰지 않고(다른 구역도), 새 각주에는 문서 전체에서의 순번을 적는다. `note.number`는 그
  구역에서 파일에 적힌 값을 돌려준다. 한/글은 열 때 쪽마다 번호를 다시 매기고, 저장할 때 쪽별
  번호를 `number`·`autoNum`에 적는다(한/글 2024 확인: 문서 순번 1..6도, 일부러 적은 7도 쪽마다
  1·2로 그리고 1,2,1,2,1,2로 고쳐 적었다). 그래서 엔진이 문서 순번을 적어도 한/글의 그림은 맞다.
- **줄 번호는 `show_line_number=True`일 때만 보인다.** `set_line_numbers()`는 모양
  (재시작·간격·거리·시작 번호)만 정한다. `set_visibility(show_line_number=True)`를
  함께 준다. `restart_type=1`이면 쪽마다 1부터 다시 센다.

## 계획 실행기(hwpx.plan) 자체의 정직 범위

- **저널은 재개(resume) 계약이 아니다.** 진단용 JSONL이다. 부분 재실행은
  지원하지 않는다 — 실패하면 계획을 고쳐 처음부터 다시 실행하라(실패 시 파일
  무접촉이므로 안전하다).
- **`journalPath`는 실패 시에도 쓰이는 유일한 파일 표면이다.** 문서 파일의
  무접촉 보장과 별개다(원하지 않으면 지정하지 말 것). 저널은 그 경로 끝에 JSONL을
  덧붙이므로 문서를 가리키면 안 된다: source나 output과 같은 파일이면(다른 철자·
  대소문자·링크 포함) 검증이 `PlanValidationError`로, 이미 있는 `.hwp` 파일이면
  `hwp5-overwrite-existing`으로 거부한다(`validate_edit_plan`·`dry_run`·실제 실행이
  같은 판정, `apply_edit_plan(journal_path=...)` 인자도 같다). 그 밖의 이미 있는
  파일은 보지 않고 덧붙인다.
- **step `args`의 중첩 op 어휘는 스키마가 깊게 검증하지 않는다.** 실행-시
  해당 op의 fail-closed 검증이 진실 원천이다 — dry_run으로 전체 체인을 미리
  실행해 transcript를 확인하는 것이 가장 확실한 선검증이다.
