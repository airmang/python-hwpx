# 본문 추출 규칙과 검증 예시

다른 도구가 만든 HWPX를 python-hwpx로 검증할 때 쓰는 두 가지를 적는다: `TextExtractor`가 글을 어떤 규칙으로 꺼내는지,
그리고 그 글과 `hwpx-check`를 묶어 "구조가 맞는가, 글이 그대로인가, 무엇이 바뀌었나"를 확인하는 예시다.
숫자는 한/글이 여는 문서 5,757개(공공기관 게시 문서 3,595개 포함)와 한/글 2024에서 잰 값이다.

## `TextExtractor.extract_text()`가 꺼내는 것

기본 호출(`extract_text()`)은 문단마다 한 줄을 내고 줄 사이를 `"\n"`으로 잇는다.

| 항목 | 규칙 |
|---|---|
| 범위 | 본문, 표 칸(겹친 표 포함), 글상자, 캡션, 각주·미주, 머리말·꼬리말의 문단을 모두 낸다. |
| 순서 | 구역 순서, 그 안에서는 XML에 적힌 순서다. 표는 그 표가 든 문단의 글 다음에, 칸은 행 순서로 나온다. 각주는 그것이 달린 문단 다음 줄에 나온다. |
| 빈 문단 | 내지 않는다(`skip_empty=False`로 바꾼다). |
| 강제 줄 나눔(`hp:lineBreak`) | `"\n"`으로 낸다. 그래서 한 문단이 여러 줄이 될 수 있다. `preserve_breaks=False`면 지운다. |
| 탭 | `"\t"`으로 낸다. `preserve_breaks=False`면 빈칸 하나다. |
| 고정폭 빈칸(`hp:fwSpace`), 묶음 빈칸(`hp:nbSpace`) | 각각 U+3000, U+00A0으로 낸다. `preserve_breaks=False`면 빈칸 하나다. |
| 글머리표·문단 번호·자동 번호 | 내지 않는다. 파일의 글에 없고 한/글이 그릴 때 붙이는 것이다. |
| 하이퍼링크 | 보이는 글만 낸다. 주소는 `AnnotationOptions(hyperlink="target")`으로 붙인다. |
| 그림·수식 같은 개체 | 자리 표시를 내지 않는다(`object_behavior`, `object_placeholder`로 바꾼다). |
| 변경 추적으로 지운 글 | 가려내지 않고 낸다. 지운 글만 빼는 선택지는 없다. |
| `include_nested=False` | 구역 바로 아래 문단만 낸다. 표 칸, 각주, 머리말이 한꺼번에 빠진다(599개 문서에서 66,799줄 가운데 53,823줄). 일부만 빼는 선택지는 없다. |

문단을 빠뜨리지 않는다: 3,584개 문서에서 본문, 칸, 겹친 칸, 글상자, 캡션, 각주, 머리말의 문단이 모두 나왔다.

## 한/글의 "텍스트로 저장"과 다른 점

한/글 2024가 텍스트로 저장한 결과와 줄 목록이 같은 문서는 59.5%이고, `preserve_breaks=False`로 꺼내 빈칸을 모두 지우고
비교하면 83.0%, 각주·머리말·번호가 없는 문서만 보면 93.5%다. 남는 차이는 빠진 글이 아니라 관례다.

- 한/글은 강제 줄 나눔에서 줄을 나누지 않고, 고정폭·묶음 빈칸을 내지 않는다.
- 한/글은 글머리표와 문단 번호를 글 앞에 붙인다(301개 문서, 이 줄들은 같아질 수 없다).
- 한/글은 각주·머리말·꼬리말을 내지 않는다.
- 순서가 다른 문서가 있다(160개): 여기서는 캡션이 칸보다 먼저, 표가 든 문단의 글이 표보다 먼저 나온다. 한/글은 칸을 먼저 낸다.
- 구역이 여럿인 문서 27개에서 한/글의 저장 결과에 뒤 구역이 통째로 없었다.

그래서 한/글의 텍스트 저장을 정답으로 삼아 줄 단위로 맞추지 말고, 같은 규칙으로 꺼낸 두 결과를 서로 비교한다.

## 검증 예시

만든 문서 하나를 받아 세 가지를 본다.

```python
import difflib

from hwpx.tools.check import check
from hwpx.tools.text_extractor import TextExtractor


def lines(path: str) -> list[str]:
    with TextExtractor(path) as extractor:
        return extractor.extract_text().split("\n")


# 1. 구조: 한/글이 열지 못하거나 내용을 잃는 결함이 있는가, 그리고 무엇을 검사했는가
report = check("made.hwpx")
print(report.ok, [(finding.level, finding.code) for finding in report.findings])
print([(run.name, run.ran) for run in report.checks], report.complete)

# 2. 글 보존: 원본에 있던 줄이 만든 문서에 그대로 있는가
before, after = lines("source.hwpx"), lines("made.hwpx")
kept = set(after)
lost = [line for line in before if line not in kept]

# 3. 바뀐 곳: 줄 단위로 무엇이 달라졌는가
changes = [
    (tag, before[i1:i2], after[j1:j2])
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(a=before, b=after, autojunk=False).get_opcodes()
    if tag != "equal"
]
```

- `report.checks`에 `ran`이 거짓인 항목(한/글 렌더, 글 내용)은 이 점검이 하지 않은 일이다. `report.ok`가 참이어도 그 항목은 판정되지 않았다.
- python-hwpx로 열어 그대로 저장한 문서는 줄 목록이 바뀌지 않는다(3,593개 가운데 3,593개).
- 표 칸 하나의 글을 고친 문서 200개 가운데 199개에서 바뀐 줄이 같은 자리의 한 줄로 나왔다. 나머지 하나는 같은 글이
  되풀이되는 문서라 `difflib`이 다른 줄과 짝지은 것이다. 같은 줄이 여러 번 나오는 문서는 줄 번호가 아니라 `ParagraphInfo.path`로 짝짓는다.
- 번호 글이 필요하거나 표 순서를 한/글과 맞춰야 하는 비교는 이 추출만으로 할 수 없다.
