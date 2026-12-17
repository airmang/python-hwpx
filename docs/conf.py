from __future__ import annotations

import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

project = "python-hwpx"
author = "python-hwpx Maintainers"
current_year = datetime.now().year
copyright = f"{current_year}, {author}"


def _read_version() -> str:
    try:
        from importlib.metadata import version  # type: ignore

        return version("python-hwpx")
    except Exception:
        pyproject = ROOT / "pyproject.toml"
        if pyproject.exists():
            try:
                import tomllib
            except ModuleNotFoundError:  # pragma: no cover
                import tomli as tomllib  # type: ignore
            data = tomllib.loads(pyproject.read_text())
            project_data = data.get("project", {})
            version_value = project_data.get("version")
            if version_value:
                return str(version_value)
        try:
            from hwpx import __version__

            return __version__
        except Exception:
            return "0.0.0"


release = _read_version()
version = release

extensions = [
    "myst_parser",
    "sphinx.ext.autodoc",
    "sphinx.ext.autosummary",
    "sphinx.ext.napoleon",
    "sphinx.ext.intersphinx",
    "sphinx.ext.viewcode",
]

templates_path = ["_templates"]
exclude_patterns: list[str] = ["_build", "Thumbs.db", ".DS_Store"]

language = "ko"

html_theme = "sphinx_rtd_theme"
html_static_path = ["_static"]
# llms.txt(llmstxt.org 관례)는 사이트 루트에 verbatim으로 놓인다.
html_extra_path = ["_extra"]
html_theme_options = {
    "collapse_navigation": False,
    "navigation_depth": 2,
    "style_external_links": True,
}

intersphinx_mapping = {
    "python": ("https://docs.python.org/3", None),
}

autosummary_generate = True
# The reference names each class by its public path in the heading above it (docs/api_reference.md is
# generated from the public surface lock); the implementation module in front of the name only misleads.
add_module_names = False
# A dataclass field named ``object`` (InlineItem.object, ObjectPlace.object) makes every ``object`` type
# hint an ambiguous cross-reference.
suppress_warnings = ["ref.python"]
autodoc_member_order = "bysource"
autodoc_typehints = "description"

myst_enable_extensions = [
    "colon_fence",
    "deflist",
]
myst_heading_anchors = 3
# 이 사이트는 각주 문법을 쓰지 않는다. 변경 내역이 Markdown 각주 꼴(`[^fn]`)을 글자 그대로 적은
# 곳이 있어, 각주로 읽으면 짝 없는 각주 참조로 docutils 오류가 난다.
myst_disable_syntax = ["footnote_ref", "footnote_def"]

nitpicky = False


def _write_llms_full(app, exception):
    """빌드 산출물 루트에 llms-full.txt를 생성한다.

    llms.txt와 매뉴얼(퀵스타트·레시피·의미론·지원 매트릭스·함정 사전·공개 API 색인)을
    이어붙인다 — 저장소에 사본을 두지 않으므로 드리프트가 없다.
    """
    if exception is not None or app.builder.name != "html":
        return
    from pathlib import Path

    docs = Path(__file__).parent
    sources = [
        docs / "_extra" / "llms.txt",
        docs / "quickstart.md",
        docs / "recipes-traversal.md",
        docs / "mutation-semantics.md",
        docs / "support-matrix.md",
        docs / "known-traps.md",
        docs / "api-index.md",
    ]
    parts = []
    for source in sources:
        parts.append(f"\n\n<!-- ===== {source.name} ===== -->\n\n")
        parts.append(source.read_text(encoding="utf-8"))
    out = Path(app.outdir) / "llms-full.txt"
    out.write_text("".join(parts).lstrip(), encoding="utf-8")
    # 공개 이름 전체의 색인을 글 그대로도 둔다(사이트를 렌더링하지 않는 독자용).
    (Path(app.outdir) / "api-index.txt").write_text((docs / "api-index.md").read_text(encoding="utf-8"), encoding="utf-8")


def setup(app):
    app.connect("build-finished", _write_llms_full)
