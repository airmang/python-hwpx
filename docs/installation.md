# 설치 가이드

이 문서는 PyPI에서 바로 패키지를 설치하는 방법과 저장소를 클론해 개발 환경을 구성하는 방법을 정리합니다. 대부분의 사용자는 PyPI 패키지를 설치한 뒤 제공되는 템플릿(`hwpx.templates.blank_document_bytes`)으로 바로 실습할 수 있습니다. 저장소에 포함된 예제 HWPX 파일이 필요한 경우에는 깃 클론 후 `examples/` 디렉터리를 활용하세요.

## 요구 사항

- Python 3.10 이상
- `pip`, `venv` 모듈이 포함된 표준 Python 배포판
- Git 2.30 이상 (소스 설치 시)

### 지원 Python 버전

CI가 CPython **3.10 · 3.11 · 3.12 · 3.13 · 3.14** 전 버전에서 전체 테스트
스위트를 실행합니다. 순수 파이썬 구현이며 유일한 필수 의존성 `lxml`도
3.13/3.14용 휠을 제공하므로 별도 빌드 도구 없이 설치됩니다. 새 CPython
마이너 버전은 전체 스위트가 통과하는 시점에 매트릭스와 분류자(classifier)에
추가합니다.

## PyPI에서 설치

```bash
python -m venv .venv
source .venv/bin/activate  # Windows PowerShell: .venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install python-hwpx
```

설치 후 다음 명령으로 기본 모듈과 내장 템플릿이 정상 동작하는지 빠르게 확인할 수 있습니다.

```bash
python - <<'PY'
from io import BytesIO

from hwpx import HwpxDocument
from hwpx.templates import blank_document_bytes

doc = HwpxDocument.open(BytesIO(blank_document_bytes()))
print("sections:", len(doc.sections))
PY
```

## 새 버전 안내

설치된 python-hwpx가 PyPI 최신 버전보다 뒤처졌으면 `import hwpx` 때 표준 오류에 한 줄이 나옵니다.

```text
[python-hwpx] 새 버전이 있습니다: 7.4.0 (설치된 버전 7.3.2). 올리기: pip install -U python-hwpx | 이 안내 끄기: HWPX_NO_UPDATE_CHECK=1
```

이미 깔린 옛 버전으로 일하는 AI 에이전트가 새 버전이 나온 것을 알 수 있게 하려는 것입니다. 이 줄을 보면
`pip install -U python-hwpx`(uv는 `uv pip install -U python-hwpx`, 프로젝트가 버전을 고정했다면 그 고정을 올리기)로
올리세요. 주 버전이 바뀌는 경우에는 줄 끝에 이주 안내를 먼저 보라는 말이 붙습니다.

- import를 늦추지 않습니다. PyPI 조회는 뒤에서 하고 결과는 캐시에 적혀 다음 실행부터 쓰입니다.
- PyPI 공개 JSON(`https://pypi.org/pypi/python-hwpx/json`)을 하루에 한 번만 읽습니다. 그 밖에는 아무것도 보내지
  않습니다. 오프라인이거나 조회가 실패하면 아무 말도 하지 않고 다음 날 다시 시도합니다.
- 파이썬 경고가 아니라서 `-W error`나 pytest의 `filterwarnings = error`에 걸리지 않습니다.
- `HWPX_NO_UPDATE_CHECK=1`로 끕니다. `CI` 환경 변수가 설정된 곳과 개발 설치(버전이 `X.Y.Z` 꼴이 아닌 설치)에서는
  스스로 꺼집니다.
- 캐시는 `~/.cache/python-hwpx/update-check.json`(Windows는 `%LOCALAPPDATA%\python-hwpx`)에 있고,
  `HWPX_UPDATE_CHECK_CACHE_DIR`로 옮길 수 있습니다.

### 웹 서버·봇·MCP 서버·배치 작업에서 끄기

프로세스에서 처음으로 `hwpx`를 가져오기 전에 환경 변수를 설정하세요.

```python
import os

os.environ["HWPX_NO_UPDATE_CHECK"] = "1"
import hwpx

print(hwpx.__version__)
```

CLI를 자식 프로세스로 실행할 때는 기존 환경을 복사하고 이 변수를 더합니다.
`PYTHONIOENCODING`은 Windows에서도 한글 출력을 UTF-8로 받으려고 함께 넣습니다.
예를 들어 아래 함수에 `.hwpx` 파일 경로를 넘기면 `hwpx-text-extract`를 실행합니다.
이 명령은 성공하면 0, 입력 파일을 읽지 못하면 1을 반환합니다.
함수는 표준 오류 전체를 로그에 남기고, 종료 코드가 0이 아니면 `RuntimeError`를 냅니다.
사용자에게는 표준 오류 대신 이 예외의 짧은 문구를 보여 주세요.

```python
import logging
import os
import subprocess
import sys


def extract_text(path):
    result = subprocess.run(
        [sys.executable, "-m", "hwpx.tools.text_extract_cli", "--", str(path)],
        env={**os.environ, "HWPX_NO_UPDATE_CHECK": "1", "PYTHONIOENCODING": "utf-8"},
        capture_output=True,
        encoding="utf-8",
        check=False,
    )
    if result.stderr:
        logging.warning("%s", result.stderr)
    if result.returncode != 0:
        raise RuntimeError("문서에서 글을 읽지 못했습니다.")
    return result.stdout
```

## PyPI 없이 wheel 파일로 설치

ChatGPT 채팅처럼 PyPI 접근이 막힌 파이썬 환경에서는 GitHub Release에 첨부된
`python_hwpx-*.whl`을 업로드한 뒤 로컬 경로로 설치합니다.

```bash
python -m pip install --no-index /path/to/python_hwpx-*.whl
```

wheel은 순수 파이썬(`py3-none-any`)이며 유일한 의존성은 `lxml`(4.9 이상 7 미만)입니다. 실행
환경에 범위에 맞는 lxml이 없으면 PyPI의 lxml wheel(해당 플랫폼·파이썬 버전용)도 함께
올려 같은 명령으로 설치합니다. 채팅 환경별 절차와 에이전트용 지시문은
[AI 채팅 환경에서 쓰기](ai-assistants.md)를 참고하세요.

## 소스 코드에서 개발용 설치

1. 저장소를 클론합니다.
   ```bash
   git clone <repository-url>
   cd python-hwpx
   ```
2. 가상 환경을 만들고 활성화합니다.
   ```bash
   python -m venv .venv
   source .venv/bin/activate  # Windows PowerShell: .venv\Scripts\Activate.ps1
   python -m pip install --upgrade pip
   ```
3. 편집 가능한 설치와 개발 도구를 한 번에 구성합니다.
   ```bash
   python -m pip install -e ".[dev]"
   ```
   `dev`는 CI가 쓰는 `test`·`typecheck` extra를 모두 담고 있습니다.

`pip install -e`를 사용하면 추가적인 `PYTHONPATH` 수정 없이도 `hwpx` 패키지를 바로 가져올 수 있습니다. 저장소 예제(`examples/FormattingShowcase.hwpx`)는 개발용 설치를 진행한 경우에만 사용할 수 있습니다.

## 설치 검증

다음 스니펫을 실행해 핵심 모듈이 정상적으로 로드되는지 확인하세요.

```bash
python - <<'PY'
from hwpx import HwpxPackage
print("Package class loaded:", hasattr(HwpxPackage, "open"))
PY
```

PyPI 패키지에는 예제 HWPX 파일이 포함되지 않으므로, 직접 확보한 문서를 대상으로 테스트하거나 저장소의 `examples/` 디렉터리를 사용하세요.

## 배포한 앱에서 점검하기

`HwpxDocument.new()`와 `hwpx.templates.blank_document_bytes()`는 패키지에 든 빈 문서 틀
`hwpx/data/Skeleton.hwpx`를 읽어 문서를 만듭니다. 정상 wheel에는 이 파일이 들어 있습니다. 엔진은
패키지 자원(`hwpx.data`)을 먼저 찾고, 없으면 개발 체크아웃의 `examples/Skeleton.hwpx`를 찾습니다. 둘 다
없으면 다음 예외를 냅니다.

```text
FileNotFoundError: Could not locate Skeleton.hwpx; ensure the template asset is packaged.
```

이 파일은 `new()`를 부를 때 처음 읽습니다. 그래서 `import hwpx`가 성공해도 빈 문서를 만들 수 있다는 뜻은
아닙니다. 저장소 체크아웃에서 돌리면 `examples/`로 대신 찾아지므로, 점검은 저장소 **밖**에서, 최종 배포
산출물(설치한 환경, 앱 번들, 컨테이너 이미지)로 합니다.

```python
import tempfile
from pathlib import Path

import hwpx
from hwpx import HwpxDocument

doc = HwpxDocument.new()  # 여기서 빈 문서 틀을 읽는다
doc.add_paragraph("배포 점검")
with tempfile.TemporaryDirectory() as tmp:
    path = Path(tmp) / "check.hwpx"
    doc.save(path)
    reopened = HwpxDocument.open(path)
    assert "배포 점검" in reopened.text.plain()
print("python-hwpx", hwpx.__version__, "OK")
```

앱 시작 때 같은 점검을 한 번 돌리면, 문서를 만드는 요청이 처음 들어올 때가 아니라 시작할 때 문제를 알 수
있습니다.

위 예외가 나면 어디서 빠졌는지에 따라 고칩니다.

- **일반 설치(pip, uv)**: 설치가 깨진 것입니다. 같은 버전을 다시 설치합니다.
  `python -m pip install --force-reinstall --no-deps python-hwpx==<버전>`
- **앱 번들**: 번들러가 파이썬 파일만 담고 패키지 데이터를 빠뜨린 것입니다. 패키지 데이터를 담도록 설정하고
  다시 빌드합니다. PyInstaller는 python-hwpx 7.1.0보다 새 판이면 패키지에 든 훅이 이 파일을 담으므로
  기본 설정으로 빌드해도 됩니다. 7.1.0까지는 기본 설정으로 빌드하면 이 파일이 빠져 위 예외가 나고,
  `--collect-data hwpx`를 주면 담깁니다(PyInstaller 6.22.3에서 확인). 다른 번들러는 `hwpx/data/` 아래
  파일이 산출물에 들어가는지 확인합니다.

앱이 따로 보관한 빈 서식으로 문서를 만들고 싶다면 그 파일을 `HwpxDocument.open(...)`으로 열어 편집합니다.
이것은 `new()`와 같지 않습니다. `new()`는 작성자·마지막 저장자를 비우고 만든 날짜·고친 날짜를 지금으로
적지만, `open()`은 서식 파일에 적힌 메타데이터를 그대로 둡니다. 필요하면
`doc.package.set_document_metadata(...)`로 고칩니다. `blank_document_bytes` 같은 엔진 함수를 바꿔 끼우지는
마세요.

## 테스트 실행 (선택 사항)

개발 환경을 준비했다면 단위 테스트로 기본 동작을 검증하세요.

```bash
python -m pytest
```

테스트가 모두 통과하면 라이브러리를 사용할 준비가 완료된 것입니다.
