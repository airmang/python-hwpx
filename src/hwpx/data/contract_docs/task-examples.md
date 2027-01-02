# 작업별 최소 예제

자주 하는 작업마다 입력 준비부터 사본 저장, 다시 열어 확인하기까지를 한 벌로 적었습니다. 설치한 패키지에도 같은
글이 들어 있어 인터넷 없이 볼 수 있습니다.

```bash
python -m hwpx help                  # 작업 목록
python -m hwpx help edit-table-cell  # 그 작업의 코드만
python -m hwpx.capabilities --find "column width"   # 공개 이름 찾기
```

예제는 모두 `form.hwpx`를 읽고 다른 이름으로 저장합니다. 맨 위의 대문자 이름만 바꿔 쓰세요. 확인에 실패하면 예외로
멈춥니다. 글과 구조만 확인하며, 화면 모양은 한/글에서 열어 보아야 합니다.

## create-document

- 하는 일: 제목, 본문, 표가 있는 새 문서를 만든다
- 찾는 말: 새 문서, 만들기, 보고서, create, new, document, report, heading
- 입력: 없음
- 공개 이름: HwpxDocument.new, doc.add_heading, doc.add_paragraph, doc.add_table, table.cell, doc.save
- 한계: 서식을 갖춘 보고서·안내문 틀은 python-hwpx-automation에 있다

```python
from hwpx import HwpxDocument

OUTPUT = "report.hwpx"

with HwpxDocument.new() as doc:
    doc.add_heading("2026 운영계획", level=1)
    doc.add_paragraph("추진 배경을 적습니다.")
    table = doc.add_table(2, 2)
    for column, text in enumerate(("항목", "금액")):
        table.cell(0, column).text = text
    doc.save(OUTPUT)

with HwpxDocument.open(OUTPUT) as doc:
    if doc.tables[0].cell(0, 1).text != "금액":
        raise RuntimeError("저장한 문서에 표 내용이 없습니다")
```

## edit-table-cell

- 하는 일: 표 칸의 값을 바꾸고 나머지는 원본 그대로 둔다
- 찾는 말: 표, 셀, 칸, 값 수정, 원본 보존, 서식 유지, table, cell, edit, patch, edit-table, preserve-template
- 입력: 표가 있는 form.hwpx, 표 번호와 행·열(0부터)
- 공개 이름: HwpxDocument.open, doc.tables.map, doc.tables.with_nested, table.cell, doc.save
- 한계: 표 번호는 칸 안의 표까지 센 번호다. 이름표 글자로 칸을 찾는 일은 python-hwpx-automation이 한다(fill-form)

```python
from pathlib import Path

from hwpx import HwpxDocument

SOURCE, OUTPUT = "form.hwpx", "form-filled.hwpx"
TABLE, ROW, COLUMN, VALUE = 0, 0, 1, "홍길동"

original = Path(SOURCE).read_bytes()
with HwpxDocument.open(SOURCE) as doc:
    for cell in doc.tables.map()["tables"][TABLE]["cells"]:  # 자리를 먼저 눈으로 확인한다
        print(cell["row"], cell["col"], cell["text"])
    doc.tables.with_nested[TABLE].cell(ROW, COLUMN).text = VALUE
    # 손대지 않은 파트를 그대로 둘 수 없으면 아무것도 쓰지 않고 실패한다
    doc.save(OUTPUT, mode="patch", fallback="error")

with HwpxDocument.open(OUTPUT) as doc:
    if doc.tables.with_nested[TABLE].cell(ROW, COLUMN).text != VALUE:
        raise RuntimeError("저장한 문서의 칸에 값이 없습니다")
if Path(SOURCE).read_bytes() != original:
    raise RuntimeError("원본이 바뀌었습니다")
```

## replace-text

- 하는 일: 정해진 글을 모두 바꾸고, 기대한 수만큼 바뀌었을 때만 저장한다
- 찾는 말: 본문, 텍스트, 문구, 교체, 치환, 바꾸기, 자리표시자, replace, text, placeholder, token
- 입력: 바꿀 글이 든 form.hwpx, 그 글이 나와야 하는 횟수
- 공개 이름: HwpxDocument.open, doc.text.iter_paragraphs, doc.text.replace, doc.save
- 한계: everywhere=True는 표 칸·머리말·각주도 보고 서식이 다른 런에 걸친 말도 바꾼다. 메모 본문과, 탭·줄 바꿈·책갈피 같은 컨트롤이 가운데 낀 말은 바꾸지 않는다

```python
from pathlib import Path

from hwpx import HwpxDocument

SOURCE, OUTPUT = "form.hwpx", "form-filled.hwpx"
OLD, NEW, EXPECTED = "{{담당자}}", "김서현", 1


def count(doc, text):
    return sum((place.paragraph.text or "").count(text) for place in doc.text.iter_paragraphs())


original = Path(SOURCE).read_bytes()
with HwpxDocument.open(SOURCE) as doc:
    found, already = count(doc, OLD), count(doc, NEW)
    changed = doc.text.replace(OLD, NEW, everywhere=True)
    if not found == changed == EXPECTED:  # 0건이나 일부만 바뀐 사본은 만들지 않는다
        raise RuntimeError(f"기대 {EXPECTED}건, 찾음 {found}건, 바꿈 {changed}건: 저장하지 않았습니다")
    doc.save(OUTPUT)

with HwpxDocument.open(OUTPUT) as doc:
    if count(doc, NEW) != already + EXPECTED:
        raise RuntimeError("저장한 문서에 바꾼 글이 없습니다")
if Path(SOURCE).read_bytes() != original:
    raise RuntimeError("원본이 바뀌었습니다")
```

## insert-image

- 하는 일: 그림을 문서 끝에 넣는다
- 찾는 말: 그림, 사진, 이미지, 삽입, 넣기, image, picture, photo, insert
- 입력: form.hwpx, photo.png(형식은 PNG, JPEG, BMP, GIF 등이며 아래 이름과 맞아야 한다)
- 공개 이름: HwpxDocument.open, doc.add_picture, doc.media.pictures, doc.save
- 한계: 표 칸에 넣으려면 item = doc.media.add_image(data, "png")로 등록한 뒤 cell.paragraphs[0].add_picture(item, width=8504, keep_aspect=True)를 쓴다(1mm는 283.5)

```python
from pathlib import Path

from hwpx import HwpxDocument

SOURCE, IMAGE, OUTPUT = "form.hwpx", "photo.png", "form-photo.hwpx"

original = Path(SOURCE).read_bytes()
with HwpxDocument.open(SOURCE) as doc:
    before = len(doc.media.pictures)
    doc.add_picture(Path(IMAGE).read_bytes(), "png", width_mm=40, height_mm=30)
    doc.save(OUTPUT)

with HwpxDocument.open(OUTPUT) as doc:
    if len(doc.media.pictures) != before + 1:
        raise RuntimeError("저장한 문서에 그림이 없습니다")
if Path(SOURCE).read_bytes() != original:
    raise RuntimeError("원본이 바뀌었습니다")
```

## validate-document

- 하는 일: 파일이 깨지지 않았는지, 한/글이 열 수 있는 구조인지 검사한다
- 찾는 말: 검사, 검증, 확인, 오류, 열기, validate, check, verify, open safety
- 입력: form.hwpx
- 공개 이름: hwpx.validate_package, hwpx.validate_editor_open_safety
- 한계: 구조만 본다. 글이 맞는지, 쪽 모양이 어떤지는 말하지 않는다

```python
from hwpx import validate_editor_open_safety, validate_package

SOURCE = "form.hwpx"

for name, report in (("묶음", validate_package(SOURCE)), ("열기", validate_editor_open_safety(SOURCE))):
    if not report.ok:
        raise RuntimeError(f"{name} 검사 실패: {report}")
print("구조 검사 통과")
```

## fill-form

- 하는 일: 이름표 글자나 누름틀 이름으로 칸을 찾아 양식을 채운다
- 찾는 말: 양식, 서식, 신청서, 채우기, 이름표, 라벨, 누름틀, 자동, form, fill, label, field
- 입력: 양식 파일과 채울 값
- 공개 이름: 이 패키지에 없음. python-hwpx-automation의 hwpx_automation.api.analyze_form_fill, apply_form_fill
- 한계: pip install python-hwpx-automation으로 따로 설치한다. MCP 도구로는 analyze_form_fill, apply_form_fill, verify_form_fill 순서로 쓴다. 칸의 자리를 이미 알면 edit-table-cell로 충분하다
