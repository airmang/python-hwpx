<p align="center">
  <h1 align="center">python-hwpx</h1>
  <p align="center">
    <strong>한컴오피스 없이 한/글 문서(HWPX·HWP)를 읽고, 고치고, 만드는 파이썬 엔진</strong>
  </p>
  <p align="center">
    <a href="https://pypi.org/project/python-hwpx/"><img src="https://img.shields.io/pypi/v/python-hwpx?color=blue&label=PyPI" alt="PyPI"></a>
    <a href="https://pepy.tech/project/python-hwpx"><img src="https://static.pepy.tech/badge/python-hwpx/month" alt="Downloads"></a>
    <a href="https://pypi.org/project/python-hwpx/"><img src="https://img.shields.io/pypi/pyversions/python-hwpx" alt="Python"></a>
    <a href="https://github.com/airmang/python-hwpx/actions/workflows/tests.yml"><img src="https://img.shields.io/github/actions/workflow/status/airmang/python-hwpx/tests.yml?branch=main&label=tests" alt="Tests"></a>
    <a href="https://github.com/airmang/python-hwpx/blob/main/LICENSE"><img src="https://img.shields.io/badge/license-Apache--2.0-blue" alt="License"></a>
  </p>
  <p align="center">
    한국어 | <a href="https://github.com/airmang/python-hwpx/blob/main/README_EN.md">English</a>
    · <a href="https://hwpx-playground.pages.dev/">브라우저 놀이터</a>
    · <a href="https://github.com/airmang/python-hwpx/blob/main/docs/quickstart.md">퀵스타트</a>
    · <a href="https://github.com/airmang/python-hwpx/blob/main/docs/usage.md">사용 가이드</a>
    · <a href="https://airmang.github.io/python-hwpx/">API 레퍼런스</a>
    · <a href="https://github.com/airmang/python-hwpx/blob/main/docs/migration-7.0.md">7.0 이주 가이드</a>
  </p>
</p>

python-docx가 `.docx`를 다루듯, python-hwpx는 한/글 문서를 다룹니다. 한컴오피스 없이 `pip install` 한 줄이면
Windows·macOS·Linux, CI·서버, AI 채팅의 파이썬 환경 어디서나 바로 돌아갑니다. 구버전 HWP 5.0(`.hwp`)도 같은 API로 열어 HWPX로 저장합니다.

- **원본 페이로드는 그대로, 고친 값만 패치** — `mode="patch"`로 저장하면 손대지 않은 본문·자산 페이로드는 원본과 같습니다(ZIP64 등 컨테이너 재기록 여부는 `MutationReport`에 기록됩니다).
- **한/글이 거부할 파일은 쓰지 않습니다** — 한/글이 저장한 파일에서 근거를 찾지 못한 XML 조합은 쓰기 전에 `code`가 붙은 오류로 막고, 바뀐 내역은 `MutationReport`로 돌려줍니다.
- **실제 한/글 2024로 1,352건을 열어 검증했습니다** — `python-hwpx 7.0.3`으로 코퍼스 1,352건(공개·기능별·비공개 복제본)의 첫 낱말을 패치해 저장한 파일을 Windows 한/글 2024가 모두 열었습니다([검증 기록](#한글에서-열리는가)).
- **의존성은 `lxml` 하나, 공개 API는 고정** — 가볍게 설치되고, 다음 major 판까지 공개 API를 바꾸지 않습니다([안정 API 표면](https://github.com/airmang/python-hwpx/blob/main/docs/stable-api.md)).

<p align="center">
  <img src="https://raw.githubusercontent.com/airmang/python-hwpx/main/docs/assets/hancom-7.0-form-fill.png" width="760" alt="빈 방과후학교 참가 신청서와, python-hwpx가 칸에 값만 채운 같은 신청서를 한컴오피스가 그린 쪽">
</p>
<p align="center"><sub>빈 양식(왼쪽)과 <code>mode="patch"</code>로 값만 채운 양식(오른쪽). 둘 다 한컴오피스가 그린 쪽입니다.</sub></p>

## 설치

```bash
pip install -U python-hwpx      # Python 3.10+
```

설치 없이 브라우저에서 코드를 바로 실행하고 `.hwpx` 미리보기까지 확인하려면 **[python-hwpx 놀이터 (Playground)](https://hwpx-playground.pages.dev/)** 를 열어 보세요.

엔진만으로 충분할 때도 있고, 보고서 서식이나 AI 에이전트 연동이 필요할 때도 있습니다. 아래 두 저장소는 이 엔진 위에서 돌아갑니다.

| | 저장소 | 역할 |
|---|---|---|
| 📦 | [`python-hwpx`](https://github.com/airmang/python-hwpx) | 한/글 문서를 읽고·고치고·만드는 엔진 (이 저장소) |
| 🔌 | [`python-hwpx-automation`](https://github.com/airmang/python-hwpx-automation) | 변환·양식 채움·메일 머지·미리보기·보고서 서식, `hwpx` CLI, MCP 서버, Claude Code·Codex 플러그인 |
| 🏫 | [`hwpx-school`](https://github.com/airmang/hwpx-school) | 학교 문서(지필평가 원안지·학습지·수행평가 문제지·보고서)를 학교 서식 그대로 만드는 도구 |

설치 명령과 AI 도구에서 쓰는 법은 [함께 쓰는 패키지](#함께-쓰는-패키지)에 있습니다. 6.x에서 올린다면
[7.0에서 바뀐 것](#70에서-바뀐-것)을 먼저 보세요.

## 빠른 시작

> **코드를 쓰는 AI 에이전트라면 먼저 [공개 API 색인](https://github.com/airmang/python-hwpx/blob/main/docs/api-index.md)을 읽으세요.**
> 공개 이름 전부가 한 줄씩(인자, 돌려주는 것, 하는 일) 적혀 있습니다. 아래 예제는 자주 쓰는 길일 뿐 전부가 아닙니다.
> `.element`로 XML을 직접 고치거나 "지원하지 않는다"고 판단하기 전에 색인에서 찾아보고, 오류 없이 틀리는 실수는
> [알려진 함정](https://github.com/airmang/python-hwpx/blob/main/docs/known-traps.md)에서 확인하세요.
>
> 위 링크는 main 브랜치의 것이라 설치한 판과 다를 수 있습니다. 설치한 판의 색인은 패키지 안에 있고 인터넷 없이 찾습니다.
>
> ```bash
> python -m hwpx.capabilities --find "column width"   # 공개 이름 찾기(한글, XML 속성 이름도 됨)
> python -m hwpx help                                 # 작업별 최소 예제(7.5보다 새 판)
> python -c "from hwpx.capabilities import contract_document as d; print(d('api-index'))"   # 색인 전체
> ```

### 양식에 값만 채우기

기존 문서는 `HwpxDocument.open("보고서.hwpx")`로 엽니다. `.hwp` 파일도 똑같이 열리며, 고친 결과는 HWPX로 저장됩니다.
양식에 값만 채우고 나머지는 원본 그대로 두고 싶다면 `mode="patch"`로 저장하세요.

```python
from hwpx import HwpxDocument

doc = HwpxDocument.open("신청서.hwpx")
for cell in doc.tables.map()["tables"][0]["cells"]:   # 표의 칸마다 행·열과 글
    print(cell["row"], cell["col"], cell["text"])       # 0 0 성  명 / 0 1 (빈 칸) ...
doc.tables[0].cell(0, 1).text = "홍길동"
doc.tables[0].cell(1, 1).text = "플랫폼팀"
report = doc.save("신청서-작성완료.hwpx", mode="patch", fallback="error")
```

무엇이 바뀌었는지는 `save()`가 돌려주는 보고서(`MutationReport`)에서 확인할 수 있습니다.

> **`.hwp`를 열 때는 변환 누락을 먼저 확인하세요.** `.hwp`는 열 때 HWPX로 **변환**됩니다. `mode="patch"`는 변환된
> 문서를 기준으로 보존을 검사하므로, 저장이 성공해도 `.hwp` 원본의 내용이 모두 옮겨졌다는 뜻은 아닙니다. 옮기지 못한
> 내용은 `doc.conversion_report`에 남고, 일부(`dropped`)는 경고도 내지 않습니다.
>
> ```python
> doc = HwpxDocument.open("신청서.hwp")
> lost = doc.conversion_report                    # .hwpx로 연 문서에서는 None
> if lost.unconverted or lost.dropped or lost.damaged:
>     raise RuntimeError(f"원본에서 옮기지 못한 내용이 있습니다: {lost}")   # 또는 사용자에게 그대로 알립니다
> ```

> **중첩 표 주의:** 칸 안에 표가 들어 있는 양식에서는 `doc.tables.map()`의 표 번호(`table_index`)가 안쪽 표까지 함께 셉니다.
> 표를 고를 때는 `doc.tables.with_nested[table_index]`를 쓰세요. 이름표 글자로 칸을 찾아 채우는 기능은
> [python-hwpx-automation](#함께-쓰는-패키지)에 있습니다.

### 새 문서 만들기

스타일은 이름으로 지정하며, 문서에 없는 이름을 쓰면 그 자리에서 오류가 납니다.

<!-- standalone-python-example -->

```python
from hwpx import HwpxDocument

doc = HwpxDocument.new()
doc.add_heading("2026 운영계획", level=1)
doc.add_paragraph("추진 배경", style="개요 2")  # 한/글이 "가." 번호를 붙인다
doc.save("계획.hwpx")
```

글자 크기와 정렬, 표 칸은 바로 읽고 고칠 수 있습니다. 표 칸·머리말·각주에 든 문단까지 위치와 함께 차례로 훑을 수도 있습니다.

<!-- standalone-python-example -->

```python
from hwpx import HwpxDocument

doc = HwpxDocument.new()
title = doc.add_paragraph("2026 운영계획")
title.alignment = "CENTER"
title.runs[-1].size = 16
table = doc.add_table(2, 2)
table.cell(0, 0).text = "기간"
table.cell(0, 1).text = "3월 ~ 7월"
for place in doc.text.iter_paragraphs(where={"cell"}):
    print(place.row, place.col, place.paragraph.text)
doc.save("계획.hwpx")
```

<sub>새 문서 예제 두 개는 그대로 실행됩니다. 양식 채우기처럼 내 문서가 있어야 돌아가는 조각까지, 예제마다의 Python 블록 판정은
[실행 기록](https://github.com/airmang/python-hwpx/blob/main/docs/python-example-ledger.json)에 남겨 둡니다.</sub>

## 할 수 있는 것

| | |
|---|---|
| **읽기** | 한/글의 "텍스트로 저장"과 같은 평문(`doc.text.plain()`), 정해진 글자 수 안의 개요(`doc.text.outline()`), 표 칸·글상자·머리말·각주 속 문단과 그 위치(`doc.text.iter_paragraphs()`) |
| **편집** | 문단과 런, 글자·문단 서식, 머리말·꼬리말, 쪽 설정과 쪽 번호, 그림, 도형, 수식, 메모, 각주·미주 |
| **표** | 칸 읽고 쓰기, 행·열 넣기·지우기·옮기기, 칸 합치기·나누기, 테두리와 채우기, 칸 안의 표 |
| **양식** | 누름틀 읽고 채우기, 값만 넣는 패치 저장, 값이 칸에 들어가도록 줄을 바꾸거나 글자를 줄이는 FormFit |
| **문서 구조** | 차례, 상호 참조, 책갈피, 하이퍼링크, 변경 추적, 문서끼리 복사·병합 |
| **HWP 5.0** | `.hwp`를 같은 API로 읽어 HWPX로 저장. 옮기지 못한 내용은 `doc.conversion_report`에 기록. `.hwp`로 다시 쓰기는 실험 기능 |
| **검사** | 패키지 구조 검사, 저장 전 열림 안전 검사(한/글이 거부한다고 알려진 꼴을 파일에서 찾는 정적 검사이며, 한/글로 열어 보지는 않습니다), 저장 품질 정책(`QualityPolicy`) |
| **배치 추정** (실험) | 한/글 없이 쪽 수와 줄 위치 추정(`estimate_pages`), 확실한 문단에만 줄 배치 정보 쓰기(`write_line_caches`) |

개발 단계는 안정(Production/Stable)입니다. 하위 호환을 약속하는 범위는 [안정 API 표면](https://github.com/airmang/python-hwpx/blob/main/docs/stable-api.md)에
정리해 두었습니다. `hwpx.experimental`과 위 표에서 "실험"으로 표시한 기능은 바뀔 수 있습니다.

## 한/글에서 열리는가

python-hwpx로 만든 파일을 실제 한컴오피스에서 열어 보고, 확인한 판과 날짜를 함께 적습니다.

- **7.0.0** (2026-11-21, macOS 한컴오피스 12.30.0): 7.0.0 휠로 만든 문서 72개가 모두 열렸습니다. 다른 사람이 만든 실제 문서
  27종을 고친 54개, 새로 만든 문서, 문서끼리 복사·병합한 결과가 들어 있습니다.
- **7.0.3과 7.1.0 후보** (2026-12-03, Windows 한/글 2024 13.0.0.653): 기능마다 하나씩 공개 API로 만든 합성 문서(빈 문서·제목·여러 쪽·표·합친 칸·
  그림·수식·각주와 미주·메모·머리말과 쪽 번호·2단·확인란·차례) 7.0.3 13개, 7.1.0 후보 14개가 모두 열렸습니다
  ([영수증](docs/measurements/2026-12-03-windows-hangul-open.json), 만든 스크립트 `scripts/hangul_open_set.py`).
- **7.0.3** (2026-12-04, Windows 한/글 2024 13.0.0.653): 문서 1,381건(공개 79, 엔진으로 만든 기능별 문서 780, 비공개 실제
  문서의 글자 없는 복제본 522)에서 첫 낱말을 같은 길이로 바꿔 `mode="patch"`로 저장한 1,352건이 모두 열렸고, 1,349건은 쪽
  수가 원본과 같았습니다. 나머지 3건은 구역 설정이 중간 문단에 있어 한/글이 그 자리에서 새 쪽을 열던 문서로, 7.0.3이 구역
  설정을 첫 문단으로 옮겨 한 쪽으로 이어졌습니다(이후 판은 옮기지 않습니다, #912). 고치지 않고 저장한 파일은 공개·기능별
  문서 859건 중 856건이 원본과 바이트까지 같았습니다([자세히](https://airmang.github.io/python-hwpx/corpus-metrics.html),
  [영수증](docs/measurements/2026-12-04-windows-hangul-corpus.json)).
- 이전 판의 전체 코퍼스 측정 결과는 [실측 코퍼스 메트릭](https://airmang.github.io/python-hwpx/corpus-metrics.html)에 있습니다.

이 결과는 한/글이 파일을 문제없이 여는지를 확인한 것이며, 화면이 한/글과 똑같다는 뜻은 아닙니다. 엔진은 쪽 배치를 직접 하지
않습니다. 내용이 바뀐 문단은 줄 배치 정보를 지워 두고, 한/글이 파일을 열 때 다시 배치하게 합니다.

## 함께 쓰는 패키지

### 엔진 위에서 만드는 보고서와 AI 자동화

엔진 API로 문단·표·도형을 직접 조합하지 않아도, [python-hwpx-automation](https://github.com/airmang/python-hwpx-automation)을 얹으면
Markdown·JSON 데이터로 바로 보고서를 만들고, 이름표로 양식 칸을 채우고, 메일 머지와 미리보기까지 자동화할 수 있습니다.

<p align="center">
  <a href="https://github.com/airmang/python-hwpx-automation/blob/main/docs/assets/design-showcase.png"><img src="https://raw.githubusercontent.com/airmang/python-hwpx-automation/main/docs/assets/design-showcase.png" width="980" alt="교무문서 표준화 추진계획의 개요와 월별 일정·예산, 운영성과 보고서의 실적 비교를 보여 주는 HWPX 세 쪽"></a>
</p>
<p align="center"><sub>python-hwpx 엔진 위에서 python-hwpx-automation으로 만든 추진계획서·결과보고서 HWPX를 한컴오피스 한글 12.30.0(macOS)으로 렌더한 쪽입니다. 글꼴은 함초롬바탕·함초롬돋움 그대로이며, 기관·수치는 가상 예시입니다.</sub></p>

[계획서 HWPX](https://raw.githubusercontent.com/airmang/python-hwpx-automation/main/examples/design_showcase/samples/annual_plan.hwpx)
· [결과보고서 HWPX](https://raw.githubusercontent.com/airmang/python-hwpx-automation/main/examples/design_showcase/samples/results_report.hwpx)
· [입력 데이터와 생성 코드](https://github.com/airmang/python-hwpx-automation/tree/main/examples/design_showcase)
· [문서 스펙(`design`) 가이드](https://github.com/airmang/python-hwpx-automation/blob/main/docs/design-presets.md)

파이썬 코드에서 자동화 기능까지 쓰려면 `pip install -U python-hwpx-automation` 하나면 됩니다. 엔진도 함께 설치됩니다.

### Claude Code·Codex·ChatGPT에서 쓰기

Claude Code·Codex에서는 python-hwpx-automation 저장소 주소 하나로 플러그인을 설치합니다. 플러그인이 엔진과 자동화 패키지를
검증한 판으로 설치하고 MCP 도구와 작업 안내를 붙입니다([uv](https://docs.astral.sh/uv/)가 필요합니다).
에이전트에게 "https://github.com/airmang/python-hwpx-automation 플러그인을 설치해 줘"라고 부탁해도 되고, 직접 설치하려면 아래와 같습니다.

```bash
claude plugin marketplace add airmang/python-hwpx-automation && claude plugin install hwpx-plugin@hwpx
codex plugin marketplace add airmang/python-hwpx-automation && codex plugin add hwpx-plugin@hwpx
```

일반 ChatGPT 대화에서도 쓸 수 있습니다. 채팅 속 파이썬 환경은 PyPI에 접속할 수 없으므로,
[최신 Release](https://github.com/airmang/python-hwpx/releases/latest)의 `python_hwpx-*.whl` 파일을 문서와 함께 올린 뒤
"첨부한 whl을 pip로 설치하고, 이 .hwpx를 python-hwpx로 열어서 작업해 줘"라고 요청하면 됩니다. 자세한 지시문은
[AI 채팅 환경에서 쓰기](https://github.com/airmang/python-hwpx/blob/main/docs/ai-assistants.md)에 있고, AI 도구가 API를 익히도록 만든
[llms.txt](https://airmang.github.io/python-hwpx/llms.txt)도 있습니다.

### 브라우저에서 설치 없이 쓰기 (hwpx-web)

파이썬이나 플러그인을 설치할 수 없는 환경(학교 PC, 교육청 Google 계정 등)에서는 [hwpx-web](https://github.com/airmang/hwpx-web)을 통해 브라우저 안에서 이 엔진을 바로 실행할 수 있습니다. 문서 처리와 `.hwpx` 생성이 브라우저 안(Pyodide)에서 동작하므로 파일이 외부 서버로 전송되지 않습니다.

<p align="center">
  <a href="https://hwpx-playground.pages.dev/"><img src="https://raw.githubusercontent.com/airmang/python-hwpx/main/docs/assets/playground-preview.png" width="900" alt="브라우저에서 python-hwpx 코드를 실행해 HWPX 문서 미리보기까지 바로 확인하는 python-hwpx 놀이터(Playground) 화면"></a>
</p>
<p align="center"><sub><a href="https://hwpx-playground.pages.dev/">python-hwpx 놀이터 (Playground)</a> — 설치·로그인 없이 브라우저(Pyodide)에서 코드를 실행하고 HWPX 쪽 모양을 바로 미리 볼 수 있습니다.</sub></p>

- **[브라우저 놀이터 (Playground)](https://hwpx-playground.pages.dev/)** — 로그인·설치 없이 브라우저에서 바로 체험
- **[학교 문서 도우미 사용 안내 (Gemini Canvas)](https://airmang.github.io/hwpx-web/landing/)** — 시작 문구 복사 한 번으로 Gemini 채팅에서 가정통신문·학습지·시험지 `.hwpx` 생성·미리보기·내려받기

> 예전 설치 명령과의 호환을 위해 `pip install "python-hwpx[visual]"`도 그대로 동작합니다. 다만 이 extra는 비어 있어
> 렌더·PDF 의존성을 설치하지 않습니다. 그 일은 `python-hwpx-automation[oracle]`이 맡습니다.

## 알려진 제약

- 엔진은 쪽 배치를 하지 않습니다. 차례나 상호 참조에 들어가는 쪽 번호는 한/글이 파일을 열 때 채웁니다.
- 쪽 수 추정과 줄 배치 정보 쓰기는 실험 기능입니다. 처리할 수 없는 요소를 만나면 추정하지 않고 그 이유를 돌려줍니다.
- `.hwp`로 쓰기는 실험 기능입니다. 문서 암호가 걸린 HWPX는 `HwpxDocument.open(path, password="...")`로 엽니다
  (`pip install "python-hwpx[crypto]"`). 저장한 파일에는 암호가 걸리지 않습니다. 배포용 HWPX와 암호·배포용 HWP는
  지원하지 않습니다.
- `doc.shapes.add_raw()`·`add_control()`이나 `.element`로 직접 고친 XML은 엔진의 검사를 거치지 않습니다. 도형은
  `add_line()`·`add_rectangle()` 같은 `doc.shapes` 함수를 쓰세요.

남은 과제와 알려진 결함은 [이슈](https://github.com/airmang/python-hwpx/issues)에서 확인할 수 있습니다.

## 7.0에서 바뀐 것

원칙은 하나입니다. **파일에 적힌 것과 다른 값을 돌려주지 않고, 한/글이 받아들이지 않을 파일을 쓰지 않습니다.**

- 짐작이 필요한 기능(Markdown·HTML 변환, 이름표로 칸 찾기, 메일 머지, 미리보기 등)은 python-hwpx-automation 8.0으로 옮겼습니다.
- 저장은 `doc.save()` 하나로 합쳤고, 언제나 `MutationReport`를 돌려줍니다.
- 공개 이름을 한 가지 규칙(줄이지 않기·단위는 이름에·인자 없는 읽기는 속성)으로 정리해 고정했습니다.
- 한/글이 저장한 파일에 근거가 없는 쓰기는 `code`가 붙은 오류로 거부하고, 거부된 호출은 문서를 바꾸지 않습니다.
- 표 구조·개체 위치·서식·누름틀·각주·차례·변경 추적을 `.element` 없이 공개 API로 다룹니다.
- `HwpxDocument.new()`에서 문단이나 제목을 먼저 넣으면 `doc.paragraphs[0]`이 됩니다(표·개체를 먼저 넣으면 빈 문단 뒤에 붙고, 6.x처럼 빈 줄로 시작하려면 `empty_first_line=True`).

**올리는 법**

1. `pip install -U python-hwpx`로 올리고 테스트를 돌립니다. 지운 이름을 부르면 오류가 새 이름을 알려 줍니다.
2. 옮긴 기능을 쓰고 있다면 `pip install -U "python-hwpx-automation>=8"`도 설치합니다.
3. 오류 없이 결과만 달라지는 경우는 이주 가이드의 표로 확인합니다.

변경 이유와 이름 대응표는 [7.0 이주 가이드](https://github.com/airmang/python-hwpx/blob/main/docs/migration-7.0.md)에, 전체 변경은
[변경 기록](https://github.com/airmang/python-hwpx/blob/main/CHANGELOG.md)에 있습니다.

## 문서

[5분 퀵스타트](https://github.com/airmang/python-hwpx/blob/main/docs/quickstart.md) ·
[사용 가이드](https://github.com/airmang/python-hwpx/blob/main/docs/usage.md) ·
[예제](https://github.com/airmang/python-hwpx/blob/main/docs/examples.md) ·
[API 레퍼런스](https://airmang.github.io/python-hwpx/) ·
[안전한 쓰기 계약](https://github.com/airmang/python-hwpx/blob/main/docs/safe-write-contract.md) ·
[지원 매트릭스](https://github.com/airmang/python-hwpx/blob/main/docs/support-matrix.md) ·
[오류 코드](https://github.com/airmang/python-hwpx/blob/main/docs/error-codes.md) ·
[python-docx와 비교](https://github.com/airmang/python-hwpx/blob/main/docs/comparison-python-docx.md)

## 기여하기

[help wanted](https://github.com/airmang/python-hwpx/issues?q=is%3Aissue+is%3Aopen+label%3A%22help+wanted%22) ·
[로드맵](https://github.com/airmang/python-hwpx/blob/main/ROADMAP.md) ·
[마일스톤](https://github.com/airmang/python-hwpx/milestones) ·
[Discussions](https://github.com/airmang/python-hwpx/discussions) ·
[CONTRIBUTING](https://github.com/airmang/python-hwpx/blob/main/CONTRIBUTING.md) ·
[행동 강령](https://github.com/airmang/python-hwpx/blob/main/CODE_OF_CONDUCT.md)

HWPX 내부 구조가 처음이라면 [내부 실전 가이드](https://github.com/airmang/python-hwpx/tree/main/docs/internals)부터 읽어 보세요.
패키지 사이의 경계는 [제품 경계 문서](https://github.com/airmang/python-hwpx/blob/main/docs/architecture/product-boundary.md)에 정리해 두었습니다.

## 감사의 말

- [OWPML, 개방형 워드프로세서 마크업 언어 (KS X 6101)](https://www.kssn.net/search/stddetail.do?itemNo=K001010119985): HWPX의 바탕이 된 한국 산업 표준
- [hancom-io/hwpx-owpml-model](https://github.com/hancom-io/hwpx-owpml-model): OWPML 요소 구조 참조 모델
- [neolord0/hwpxlib](https://github.com/neolord0/hwpxlib): 견본 코퍼스
- [edwardkim/rhwp](https://github.com/edwardkim/rhwp): 멱등성·검증 게이트 설계에 영감을 주었고, 다른 뷰어와의 호환을 확인할 때 씁니다
- 범정부오피스: 공문서 편집 워크플로 아이디어

## 라이선스

Apache-2.0 ([LICENSE](https://github.com/airmang/python-hwpx/blob/main/LICENSE) · [NOTICE](https://github.com/airmang/python-hwpx/blob/main/NOTICE)) · Kohkyuhyun [@airmang](https://github.com/airmang) · [kokyuhyun@hotmail.com](mailto:kokyuhyun@hotmail.com)
