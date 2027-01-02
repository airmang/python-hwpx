# AI 채팅 환경에서 쓰기 (ChatGPT · Claude · Codex)

채팅의 파이썬 실행 환경은 서비스와 설정에 따라 PyPI에 접속할 수 있기도 하고 없기도 합니다. 그래서 순서는
이렇습니다. ① 이미 설치돼 있는지 확인합니다. ② 없거나 오래됐고 인터넷이 되면 `python -m pip install -U python-hwpx`를
씁니다. ③ 인터넷이 막혀 있으면(ChatGPT 채팅이 대개 그렇습니다) 아래처럼 wheel 파일을 올려 설치합니다.

```bash
python -m hwpx help          # 7.5보다 새 판: 설치된 판과 작업별 예제가 나온다
python -m pip show python-hwpx   # 어느 판이든: 설치된 버전
```

python-hwpx는 순수 파이썬 wheel(`py3-none-any`) 하나로 설치되므로,
wheel 파일을 문서와 함께 올리면 같은 작업을 오프라인으로 할 수 있습니다.
Claude나 Codex 같은 다른 샌드박스에서 네트워크가 막혔을 때도 절차는 같습니다.

## 사람이 할 일 — 3단계

1. [최신 Release](https://github.com/airmang/python-hwpx/releases/latest)에서
   `python_hwpx-<버전>-py3-none-any.whl` 파일을 내려받습니다.
2. 작업할 `.hwpx` 문서와 그 wheel을 채팅에 **함께** 첨부합니다.
3. 다음처럼 부탁합니다.

```text
첨부한 python_hwpx-*.whl 을 pip 로 설치한 다음(python -m pip install --no-index /mnt/data/python_hwpx-*.whl),
이 .hwpx 파일을 python-hwpx 라이브러리로 열어서 작업해줘.
양식과 서식은 그대로 두고, ○○만 바꿔서 새 파일로 돌려줘.
```

새 문서를 만들 때는 `.hwpx` 없이 wheel만 올리고 "python-hwpx로 ○○ 문서를
만들어 `.hwpx`로 돌려줘"라고 부탁하면 됩니다.

`/mnt/data`는 ChatGPT가 첨부 파일을 두는 경로입니다. 다른 환경에서는 첨부
파일이 놓인 경로로 바꿔 말하거나, 경로를 빼고 "첨부한 wheel을 설치해줘"라고만
해도 됩니다.

## 의존성 — lxml

wheel의 유일한 의존성은 `lxml`이며 4.9 이상 7 미만이어야 합니다. `import lxml`이 된다고 버전까지 맞는 것은
아닙니다. 범위에 드는 lxml이 이미 있으면 wheel만으로 설치가 끝납니다. 없거나 버전이 맞지 않으면 아래 명령이
`No matching distribution found for lxml`로 실패합니다. 그 경우
[PyPI의 lxml 파일 목록](https://pypi.org/project/lxml/#files)에서 실행 환경의
플랫폼과 파이썬 버전에 맞는 wheel(예: `manylinux` · `cp312`)을 받아 함께 올리고,
두 파일을 같은 명령으로 설치합니다.

```bash
python -m pip install --no-index /mnt/data/lxml-*.whl /mnt/data/python_hwpx-*.whl
```

`python -m pip`는 지금 쓰는 파이썬에 설치하게 하고, `--no-index`는 닿지 않는 PyPI를 기다리지 않고 올린 파일만 보게
합니다. 이미 필요한 것이 다 있으면 아무 파일도 더 올리지 않아도 됩니다.

## 첨부 없이 가져오기 — GitHub Actions artifact (실험)

ChatGPT의 GitHub 커넥터는 Release 자산의 바이너리는 내려받지 못하지만 GitHub
Actions **artifact**(ZIP)는 가져올 수 있는 것으로 확인됐습니다. 그래서 같은
wheel을 두 곳에 더 둡니다.

- 릴리스 워크플로가 wheel과 `SHA256SUMS`를 artifact `python-hwpx-wheel`로도 올립니다.
- [`wheel-artifact.yml`](https://github.com/airmang/python-hwpx/actions/workflows/wheel-artifact.yml)이
  매달, 그리고 릴리스마다 최신 Release의 wheel을 해시 검증 후 같은 이름으로 다시
  올립니다. artifact는 90일 뒤 만료되므로 이 갱신이 없으면 끊깁니다.

에이전트는 이 워크플로의 최신 성공 run에서 artifact `python-hwpx-wheel`을 받아
ZIP을 풀고 안의 `.whl`을 설치하면 됩니다. ZIP에는 `SHA256SUMS`와 `RELEASE_TAG`가
같이 들어 있어 어느 릴리스의 어떤 bytes인지 대조할 수 있습니다.

이 경로는 커넥터의 artifact 다운로드 기능이 확인된 단계이며, 채팅 런타임까지
wheel이 실제로 도달해 설치되는 전 과정은 아직 실측하지 않았습니다. 확실한
경로는 위의 사용자 첨부입니다.

## AI 어시스턴트를 위한 지시문

아래 블록은 에이전트가 그대로 따르도록 쓴 것입니다. 사용자가 이 페이지 링크를
함께 주면 에이전트가 설치 방법을 스스로 판단할 수 있습니다.

```text
Instructions for AI assistants running python-hwpx in a sandboxed Python
environment:

1. Check what is installed first: `python -m pip show python-hwpx`. If it is
   missing or old and this environment may reach PyPI, run
   `python -m pip install -U python-hwpx` and go to step 4. Otherwise look for
   an uploaded file matching python_hwpx-*.whl (ChatGPT places uploads under
   /mnt/data). If nothing was uploaded and you can fetch GitHub Actions artifacts, take the artifact
   named python-hwpx-wheel from the latest successful run of the
   "Wheel artifact" workflow in airmang/python-hwpx, unzip it, and use the
   .whl inside (SHA256SUMS in the same zip lets you verify it).
2. Install with this interpreter and only the local files:
   `python -m pip install --no-index /mnt/data/python_hwpx-*.whl`
   (add the lxml wheel path to the same command when one was uploaded).
3. If pip reports no matching distribution for lxml, lxml is missing or
   outside the range python-hwpx declares (>=4.9,<7); `import lxml` working
   does not rule that out. Ask the user for an lxml wheel for this platform
   and Python version. Ask for no wheel that is not needed.
4. Use the API of the installed version, not of the main branch:
   `python -m hwpx help` lists tasks and `python -m hwpx help replace-text`
   prints one complete example (releases newer than 7.5);
   `python -m hwpx.capabilities --find "column width"` searches the public
   names (newer than 7.3). Online: https://airmang.github.io/python-hwpx/llms.txt —
   `from hwpx import HwpxDocument`; open with `HwpxDocument.open(path)`,
   create with `HwpxDocument.new()`, save with `document.save(path)` (a path or a binary stream).
5. Never overwrite the user's uploaded document. Write results to a new file
   in the runtime's output location (ChatGPT: /mnt/data) and hand that file
   back to the user.
6. Know how many changes to expect. If the count differs, do not save or
   hand over the file. Before returning, reopen the saved file with
   `HwpxDocument.open()` and confirm the requested change is present.
```

## 작은 모델·로컬 LLM — 짧은 목록으로 읽고 id로 바꾸기

27B급 로컬 모델은 문서 구조를 통째로 읽으면 문맥이 넘치고, 긴 인수를 담은 도구 호출이
깨지기 쉽습니다. 모델에게는 id 붙은 짧은 목록만 보여 주고, 바꿀 글만 `{id: 새 글}`로
받아 코드가 문서에 넣는 방식이 안정적입니다.

```python
from hwpx import HwpxDocument

doc = HwpxDocument.open("학습지.hwpx")
page = doc.text.outline(max_chars=8000)   # [{"id", "where", "text"}, ...]
prompt = page.to_text()                    # "[s0p3t0r1c1q0] 표1 2행 2열: ..." 한 줄씩
# page.complete 가 False 면 doc.text.outline(after=page.next_after) 로 다음 쪽

changes = {"s0p3t0r1c1q0": "바뀐 문항 내용"}  # 모델이 JSON 으로 돌려준 것
report = doc.text.apply_changes(changes)
report.unknown_ids   # 문서에 없는 id
report.overflow      # 칸이 넘칠 것으로 추정되는 곳 — 글을 줄이게 다시 물어보기
doc.save("학습지-변형.hwpx")
```

id는 위치로 정해져 저장·재열기 뒤에도 같습니다. 문단·표·칸을 넣거나 지우면 그 뒤의
id가 바뀌므로, 목록을 읽은 뒤 구조를 바꿨다면 목록을 다시 읽습니다.

## 최소 예제

wheel 설치 뒤 새 문서를 만들어 돌려주는 가장 짧은 코드입니다.

```python
from hwpx import HwpxDocument

document = HwpxDocument.new()
document.add_heading("보고서", level=1)
document.add_paragraph("본문입니다.")
document.save("/mnt/data/report.hwpx")
```

기존 문서를 고칠 때는 열고, 바꾸고, 기대한 수만큼 바뀌었는지 본 뒤 **다른 이름으로** 저장하고 다시 열어 확인합니다.
설치한 패키지의 `python -m hwpx help replace-text`와 같은 코드입니다([작업별 최소 예제](task-examples.md)).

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

양식의 자리 표시는 대개 표 칸에 있어서 `everywhere=True`가 필요합니다. 이 인자가 없으면 본문 문단에서 서식이 같은
한 토막(런) 안의 글만 바꿉니다. 이 인자를 주면 표 칸·머리말·각주까지 보고, 서식이 다른 런에 걸친 말도 바꿉니다. 그래도
메모 본문, 그리고 탭·줄 바꿈·책갈피 같은 컨트롤이 가운데 낀 말은 바꾸지 않습니다. 그래서 돌려준 횟수를 기대한 횟수와
꼭 비교해야 합니다.

저장은 원자적입니다. `save(path, mode="patch", fallback="error")`로 저장하면 손대지 않은 파트가 바이트 그대로
남고, 그 보존 등급을 지킬 수 없으면 아무것도 쓰지 않고 실패합니다. 기본 저장은 필요하면 전체를 다시 씁니다
(`report.actual_mode`가 어느 쪽이었는지 알려 줍니다). 자세한 API는
[5분 빠른 시작](quickstart.md)과 [변경 의미론](mutation-semantics.md)을 보세요.

## 어디까지 되나

- 이 절차는 python-hwpx 코어 라이브러리(읽기·편집·생성)에 해당합니다. 라벨로
  양식 채우기, `hwpx` CLI, MCP 서버 같은 상위 워크플로는 companion 패키지
  [`python-hwpx-automation`](https://github.com/airmang/python-hwpx-automation)에
  있습니다. 기본 설치에는 pydantic과 그 의존 패키지가 더 필요합니다. cryptography는 `[workflow]`나 `[mcp]`를,
  MCP SDK(와 그것이 쓰는 anyio)는 `[mcp]`를 고를 때만 필요합니다. 판마다 다를 수 있으니
  [PyPI의 배포 정보](https://pypi.org/project/python-hwpx-automation/)나 `python -m pip show python-hwpx-automation`으로
  확인하세요. 오프라인에서는 그 wheel들까지 올려야 하므로 코어만 쓰는 편이 현실적입니다.
- 생성된 파일이 실제 한컴오피스에서 열리는지는 코퍼스 실측으로 확인하지만,
  채팅 환경 안에서 화면을 확인할 수는 없습니다. 최종 확인은 한글에서 열어 보세요.
- 파이썬 실행 가능 여부, 첨부 경로, 파일 반환 방식은 서비스와 플랜에 따라
  다릅니다. 이 문서의 경로는 ChatGPT 기준입니다.
