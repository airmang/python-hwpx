# SPDX-License-Identifier: Apache-2.0
"""docs/api-index.md 를 공개 표면 락(tests/data/public_surface.json)과 docstring 에서 생성한다.

``docs/api_reference.md`` 는 Sphinx 지시문만 담아서 사이트로 빌드해야 읽힌다. 이 색인은 같은 락의 **모든** 공개
이름을 한 줄씩(시그니처와 docstring 첫 문장) 적은 글 파일이다. 사이트를 열지 않는 독자(코드를 쓰는 에이전트,
설치된 패키지만 가진 환경)가 "무엇이 있는지"를 빠짐없이 한 번에 읽게 하려는 것이다. 패키지에 동봉되고
(``hwpx.capabilities.contract_document("api-index")``), ``llms-full.txt`` 에도 실린다.

    python scripts/generate_api_index.py          # 다시 쓴다
    python scripts/generate_api_index.py --check  # 다르면 비-0 종료
"""

from __future__ import annotations

import argparse
import importlib
import inspect
import json
import pathlib
import re
import sys
import typing

ROOT = pathlib.Path(__file__).resolve().parent.parent
LOCK = ROOT / "tests" / "data" / "public_surface.json"
DOC = ROOT / "docs" / "api-index.md"
#: 설명이 없는 이름 옆에 적는 말. 시험이 이 말을 세어, 설명 없는 공개 이름이 늘지 않게 한다.
UNDOCUMENTED = "(설명 없음)"

HEAD = """# 공개 API 색인

<!-- 이 파일은 scripts/generate_api_index.py 가 tests/data/public_surface.json 과 docstring 에서 만든다. 손으로 고치지 않는다. -->

`python-hwpx` {major}.x 의 공개 이름 **전부**를 한 줄씩 적은 색인이다. 무엇을 하려는데 이름을 모를 때, XML 을 직접
고치기 전에, 여기서 먼저 찾는다. 여기 없는 이름은 약속이 아니다. 자세한 설명은 `help(객체)` 나
[API 참조](api_reference.md)에 있고, 자주 틀리는 것은 [알려진 함정](known-traps.md)에 있다.

읽는 법: `이름(인자)` → 돌려주는 것 — 설명. `*` 뒤의 인자는 이름을 붙여 준다. `= ...` 은 기본값이 있다는 뜻이다.
속성은 `(읽기)` 나 `(읽기·쓰기)` 로 적는다. 패키지 안에서는 `hwpx.capabilities.contract_document("api-index")` 가 이
글을 돌려준다.

- [문서 `HwpxDocument`](#index-doc): 열기, 저장, 문단·표·그림 더하기
- [이름공간 `doc.<이름>`](#index-namespaces): 표, 글, 스타일, 쪽, 각주·메모, 참조, 필드, 도형, 그림, 변경 추적, 부품
- [문서 모델](#index-model): 문단, 런, 표, 칸, 구역, 각주 같은 객체의 속성과 메서드
- [값 객체 `hwpx.objects`](#index-objects): 메서드가 주고받는 값
- [최상위 `hwpx`](#index-top) 와 [하위 모듈](#index-modules): 검증, 추출, 찾기, 패치 함수
"""


def _first_sentence(obj: object) -> str:
    doc = inspect.getdoc(obj) or ""
    paragraph = doc.strip().split("\n\n", 1)[0]
    text = re.sub(r"\s+", " ", paragraph).strip()
    text = re.sub(r":(?:class|meth|func|attr|mod|data|exc):`~?([^`]+)`", r"`\1`", text)
    text = text.replace("``", "`")
    if len(text) > 170:
        cut = text[:170]
        stop = max(cut.rfind(". "), cut.rfind("다. "), cut.rfind("; "))
        text = (cut[: stop + 1] if stop > 80 else cut.rstrip() + "…").strip()
    return text or UNDOCUMENTED


def _params(entry: dict) -> str:
    parts: list[str] = []
    star = False
    for name, kind, has_default in entry.get("params", []):
        if kind == "K" and not star:
            parts.append("*")
            star = True
        if kind == "VP":
            name, star = f"*{name}", True
        elif kind == "VK":
            name = f"**{name}"
        parts.append(f"{name}=..." if has_default and kind in {"P", "K", "PO"} else name)
    return ", ".join(parts)


def _member_line(prefix: str, name: str, entry: dict, owner: object | None) -> str:
    target = inspect.getattr_static(owner, name, None) if owner is not None else None
    if isinstance(target, (staticmethod, classmethod)):
        target = target.__func__
    kind = entry.get("kind")
    returns = entry.get("returns")
    if name.startswith("__") and name.endswith("__"):  # 쓰는 법은 이름이 말한다: 설명을 붙이지 않는다
        return f"- `{prefix}{name}({_params(entry)})`"
    if prefix == "doc." and isinstance(inspect.getattr_static(owner, name, None), (classmethod, staticmethod)):
        prefix = "HwpxDocument."
    if kind == "property":
        head = f"`{prefix}{name}`"
        tail = "(읽기·쓰기)" if entry.get("settable") else "(읽기)"
        tail = f"{tail} → `{returns}`" if returns else tail
        described = target.fget if isinstance(target, property) else target
    elif kind in {"method", "function", "classmethod", "staticmethod"}:
        head = f"`{prefix}{name}({_params(entry)})`"
        tail = f"→ `{returns}`" if returns and returns != "None" else ""
        described = target
    else:
        head = f"`{prefix}{name}`"
        tail = f"(`{entry.get('type', kind)}`)" if entry.get("type") or kind else ""
        described = None
    text = _first_sentence(described) if described is not None else ""
    line = f"- {head}"
    if tail:
        line += f" {tail}"
    if kind in {"property", "method", "function", "classmethod", "staticmethod"}:
        line += f" — {text}"
    return line


def _members(prefix: str, members: dict, owner: object) -> list[str]:
    cls = owner if isinstance(owner, type) else type(owner)
    return [_member_line(prefix, name, entry, cls) for name, entry in members.items()]


def _class_section(title: str, prefix: str, cls: type, entry: dict) -> list[str]:
    out = [f"### `{title}`", "", _first_sentence(cls), ""]
    fields = entry.get("fields", [])
    if fields:
        out += ["필드: " + ", ".join(f"`{name}`" for name, _type in fields), ""]
    values = entry.get("values")
    if values:
        out += ["값: " + ", ".join(f"`{name}`" for name in values), ""]
    members = entry.get("members", {})
    if members:
        out += _members(prefix, members, cls) + [""]
    return out


def _named(module: str, name: str, entry: dict) -> list[str]:
    kind = entry.get("kind")
    if kind == "alias":
        return [f"- `{module}.{name}` — `{entry['of']}` 와 같은 객체.", ""]
    obj = getattr(importlib.import_module(module), name)
    if kind in {"class", "dataclass", "enum"} and isinstance(obj, type):
        return _class_section(f"{module}.{name}", f"{name}.", obj, entry)
    if typing.get_origin(obj) is typing.Literal:
        values = ", ".join(repr(value) for value in typing.get_args(obj))
        return [f"- `{module}.{name}` (형식 별칭) — 다음 값 가운데 하나: {values}", ""]
    if kind == "function":
        tail = f" → `{entry['returns']}`" if entry.get("returns") not in (None, "None") else ""
        return [f"- `{module}.{name}({_params(entry)})`{tail} — {_first_sentence(obj)}", ""]
    return [f"- `{module}.{name}` (상수, `{entry.get('type', type(obj).__name__)}`)", ""]


def render() -> str:
    sys.path.insert(0, str(ROOT / "src"))
    import hwpx

    lock = json.loads(LOCK.read_text(encoding="utf-8"))
    out = [HEAD.format(major=lock["major"])]

    out += ["(index-doc)=", "## 문서 `HwpxDocument`", "", "`from hwpx import HwpxDocument`. "
            "`HwpxDocument.open(path)` 나 `HwpxDocument.new()` 로 얻는다. 아래에서 `doc` 은 그 문서다.", ""]
    out += _members("doc.", lock["root"], hwpx.HwpxDocument) + [""]

    out += ["(index-namespaces)=", "## 이름공간 `doc.<이름>`", ""]
    with hwpx.HwpxDocument.new() as document:
        for name, members in lock["namespaces"].items():
            space = getattr(document, name)
            out += [f"### `doc.{name}`", "", _first_sentence(type(space)), ""]
            out += _members(f"doc.{name}.", members, space) + [""]

    out += ["(index-model)=", "## 문서 모델", "",
            "문단·런·표처럼 문서 안의 것이다. `doc.paragraphs`, `doc.tables[0]`, `table.cell(0, 0)`, `paragraph.runs` 처럼 "
            "문서에서 얻는다. 형식 이름은 `from hwpx.model import Paragraph` 로 가져온다.", ""]
    model = importlib.import_module("hwpx.model")
    for name, entry in lock["model"].items():
        out += _class_section(f"hwpx.model.{name}", f"{name}.", getattr(model, name), entry)

    out += ["(index-objects)=", "## 값 객체 `hwpx.objects`", "", "메서드가 돌려주거나 받는 값이다.", ""]
    for name, entry in lock["objects"].items():
        out += _named("hwpx.objects", name, entry)

    out += ["(index-top)=", "## 최상위 `hwpx`", "", "`from hwpx import ...` 로 가져오는 이름이다.", ""]
    for name, entry in lock["top"].items():
        if name in {"HwpxDocument", "__version__"}:
            continue
        obj = getattr(hwpx, name)
        if entry.get("kind") == "class" or isinstance(obj, type):
            out += [f"- `hwpx.{name}` — {_first_sentence(obj)}"]
        elif callable(obj):
            out += [f"- `hwpx.{name}{_plain_signature(obj)}` — {_first_sentence(obj)}"]
        else:
            out += [f"- `hwpx.{name}` (상수, `{entry.get('type', type(obj).__name__)}`)"]
    out += [""]

    out += ["(index-modules)=", "## 하위 모듈", "", "모듈 경로로 가져오는 이름 가운데 약속인 것이다.", ""]
    for module, names in lock["module"].items():
        out += [f"### 모듈 `{module}`", ""]
        for name, entry in names.items():
            out += _named(module, name, entry)

    text = "\n".join(out)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.rstrip("\n") + "\n"


def _plain_signature(obj: object) -> str:
    try:
        signature = inspect.signature(obj)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return "(...)"
    parts: list[str] = []
    star = False
    for parameter in signature.parameters.values():
        if parameter.kind is parameter.KEYWORD_ONLY and not star:
            parts.append("*")
            star = True
        name = parameter.name
        if parameter.kind is parameter.VAR_POSITIONAL:
            name, star = f"*{name}", True
        elif parameter.kind is parameter.VAR_KEYWORD:
            name = f"**{name}"
        elif parameter.default is not parameter.empty:
            name = f"{name}=..."
        parts.append(name)
    return f"({', '.join(parts)})"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="대조만 한다(다르면 비-0 종료). 쓰지 않는다.")
    args = parser.parse_args()
    text = render()
    if args.check:
        if not DOC.is_file() or DOC.read_text(encoding="utf-8") != text:
            print("docs/api-index.md 가 공개 표면 락·docstring 과 다릅니다: python scripts/generate_api_index.py", file=sys.stderr)
            return 1
        return 0
    DOC.write_text(text, encoding="utf-8")
    entries = sum(1 for line in text.splitlines() if line.startswith("- `"))
    print(f"docs/api-index.md: {entries} entries, {text.count(UNDOCUMENTED)} without a description, {len(text.encode())} bytes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
