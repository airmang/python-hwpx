# SPDX-License-Identifier: Apache-2.0
"""docs/api_reference.md 를 공개 표면 락(tests/data/public_surface.json)에서 생성한다.

참조 문서에 실리는 이름은 락에 있는 이름과 같다: 락에 없는 이름(밑줄 이름, 내부 모듈, 지워진 이름)은
실리지 않고, 락에 이름이 더해지면 이 파일을 다시 돌려야 테스트(tests/test_api_reference_doc.py)가 통과한다.
설명은 Sphinx autodoc 이 빌드할 때 docstring 에서 읽으므로 이 파일에는 이름만 적힌다.

    python scripts/generate_api_reference.py          # 다시 쓴다
    python scripts/generate_api_reference.py --check  # 다르면 비-0 종료
"""

from __future__ import annotations

import argparse
import importlib
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
LOCK = ROOT / "tests" / "data" / "public_surface.json"
DOC = ROOT / "docs" / "api_reference.md"

HEAD = """# API 참조

<!-- 이 파일은 scripts/generate_api_reference.py 가 tests/data/public_surface.json 에서 만든다. 손으로 고치지 않는다. -->

여기 실린 이름이 `python-hwpx` {major}.x 가 지키는 공개 API 다. 이름과 시그니처는 공개 표면 락
(`tests/data/public_surface.json`)에서 오고, 설명은 코드의 docstring 에서 온다. 계약의 강도와 바뀌는 절차는
[안정 API 표면](stable-api.md)에 있다.

여기 없는 이름은 약속이 아니다. 밑줄로 시작하는 이름, `hwpx.oxml` 의 내부 클래스, 이 문서에 실리지 않은 모듈의
이름은 minor 릴리스에서도 바뀔 수 있다.

- [최상위 `hwpx`](#top)
- [`HwpxDocument`](#root)
- [이름공간 `doc.<이름>`](#namespaces)
- [문서 모델 `hwpx.model`](#model)
- [값 객체 `hwpx.objects`](#objects)
- [하위 모듈](#modules)
"""


def _load_lock() -> dict:
    return json.loads(LOCK.read_text(encoding="utf-8"))


def _real_path(obj: object) -> str:
    """Where autodoc finds the class under its own name (an alias is rendered as "alias of ...")."""

    return f"{obj.__module__}.{obj.__qualname__}"  # type: ignore[attr-defined]


def _split_members(names: list[str]) -> tuple[list[str], list[str]]:
    special = [name for name in names if name.startswith("__") and name.endswith("__")]
    return [name for name in names if name not in special], special


def _directive(kind: str, path: str, members: list[str] | None = None, *, value: bool = True) -> list[str]:
    lines = ["```{eval-rst}", f".. {kind}:: {path}"]
    if kind == "autodata" and not value:
        lines.append("   :no-value:")
    if members is not None:
        plain, special = _split_members(members)
        if plain:
            lines.append(f"   :members: {', '.join(plain)}")
        if special:
            lines.append(f"   :special-members: {', '.join(special)}")
        if kind == "autoclass" and (plain or special):
            lines.append("   :undoc-members:")
    lines += ["```", ""]
    return lines


def _class_block(title: str, cls: type, entry: dict, *, level: str = "###") -> list[str]:
    names = [name for name, _type in entry.get("fields", [])]
    names += list(entry.get("values", {}))
    names += [name for name in entry.get("members", {}) if name not in names]
    lines = [f"{level} `{title}`", ""]
    lines += _directive("autoclass", _real_path(cls), names)
    return lines


def _named(module: str, name: str, entry: dict, *, level: str = "###") -> list[str]:
    kind = entry.get("kind")
    if kind == "alias":  # the same object under its implementation path: documented once, at the public path
        return [f"{level} `{module}.{name}`", "", f"`{entry['of']}` 와 같은 객체다. 설명은 그 이름에 있다.", ""]
    obj = getattr(importlib.import_module(module), name)
    if kind in {"class", "dataclass", "enum"} and isinstance(obj, type):
        return _class_block(f"{module}.{name}", obj, entry, level=level)
    lines = [f"{level} `{module}.{name}`", ""]
    if kind == "function":
        lines += _directive("autofunction", _real_path(obj))
    else:  # a constant: its value is long (a table of codes, a namespace map), so the type alone is shown
        lines += [f"상수 (`{entry.get('type', type(obj).__name__)}`).", ""]
    return lines


def render() -> str:
    sys.path.insert(0, str(ROOT / "src"))
    import hwpx

    lock = _load_lock()
    out = [HEAD.format(major=lock["major"])]

    out += ["(top)=", "## 최상위 `hwpx`", "", "`from hwpx import ...` 로 가져오는 이름이다.", ""]
    for name, entry in lock["top"].items():
        if name == "HwpxDocument":
            out += ["### `hwpx.HwpxDocument`", "", "아래 [`HwpxDocument`](#root) 절에 있다.", ""]
        elif name == "__version__":
            out += ["### `hwpx.__version__`", "", "설치된 패키지의 버전 문자열.", ""]
        elif entry.get("kind") == "class":
            cls = getattr(hwpx, name)
            out += [f"### `hwpx.{name}`", ""]
            lines = _directive("autoclass", _real_path(cls))
            lines[2:2] = ["   :members:"]
            out += lines
        else:
            out += _named("hwpx", name, entry)

    out += ["(root)=", "## `HwpxDocument`", "", "문서 하나. `HwpxDocument.open(...)` 이나 `HwpxDocument.new()` 로 얻는다.", ""]
    out += _directive("autoclass", _real_path(hwpx.HwpxDocument), list(lock["root"]))

    out += [
        "(namespaces)=",
        "## 이름공간 `doc.<이름>`",
        "",
        "`HwpxDocument` 의 속성으로 닿는 기능 묶음이다. 클래스를 직접 만들지 않고 `doc.tables` 처럼 쓴다.",
        "",
    ]
    with hwpx.HwpxDocument.new() as document:
        for name, members in lock["namespaces"].items():
            out += [f"### `doc.{name}`", ""]
            out += _directive("autoclass", _real_path(type(getattr(document, name))), list(members))

    out += [
        "(model)=",
        "## 문서 모델 `hwpx.model`",
        "",
        "문단·런·표처럼 문서 안의 것을 나타내는 객체다. `from hwpx.model import Paragraph` 로 가져온다. 구현 클래스의 이름은",
        "다를 수 있고(예: `HwpxOxmlParagraph`), 약속은 `hwpx.model` 의 이름과 아래 멤버다.",
        "",
    ]
    model = importlib.import_module("hwpx.model")
    for name, entry in lock["model"].items():
        out += _class_block(f"hwpx.model.{name}", getattr(model, name), entry)

    out += [
        "(objects)=",
        "## 값 객체 `hwpx.objects`",
        "",
        "메서드가 돌려주거나 받는 값이다. `from hwpx.objects import PageSize` 로 가져온다.",
        "",
    ]
    for name, entry in lock["objects"].items():
        out += _named("hwpx.objects", name, entry)

    out += ["(modules)=", "## 하위 모듈", "", "모듈 경로로 가져오는 이름 가운데 약속인 것이다.", ""]
    for module, names in lock["module"].items():
        out += [f"### 모듈 `{module}`", ""]
        for name, entry in names.items():
            out += _named(module, name, entry, level="####")

    return "\n".join(out).rstrip("\n") + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="대조만 한다(다르면 비-0 종료). 쓰지 않는다.")
    args = parser.parse_args()
    text = render()
    if args.check:
        if DOC.read_text(encoding="utf-8") != text:
            print("docs/api_reference.md 가 공개 표면 락과 다릅니다: python scripts/generate_api_reference.py", file=sys.stderr)
            return 1
        return 0
    DOC.write_text(text, encoding="utf-8")
    print(f"docs/api_reference.md: {text.count('.. auto')} entries")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
