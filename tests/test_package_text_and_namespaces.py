# SPDX-License-Identifier: Apache-2.0
"""Package-wide text replacement and namespace normalization as public core API.

``hwpx-plugins`` used to keep its own ZIP/XML editors for these two jobs
(``zip_replace_all.py`` and ``fix_namespaces.py``). The contracts below are
what those scripts now delegate to.
"""

from __future__ import annotations

import io
import re
import zipfile
from pathlib import Path

import pytest

from hwpx import HwpxDocument
from hwpx.patch import replace_package_text
from hwpx.tools.repair import normalize_package_namespaces

_SECTION = "Contents/section0.xml"


def _document_bytes(*texts: str) -> bytes:
    doc = HwpxDocument.new(empty_first_line=True)
    for text in texts:
        doc.add_paragraph(text)
    table = doc.add_table(1, 1)
    table.cell(0, 0).text = "{CELL}"
    return doc.to_bytes()


def _members(data: bytes) -> dict[str, bytes]:
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        return {info.filename: archive.read(info) for info in archive.infolist()}


def _with_member(data: bytes, name: str, payload: bytes) -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(data)) as src, zipfile.ZipFile(out, "w") as dst:
        for info in src.infolist():
            dst.writestr(info, payload if info.filename == name else src.read(info))
        if name not in src.namelist():
            dst.writestr(name, payload)
    return out.getvalue()


def _minimal_unsafe_package() -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as archive:
        archive.writestr("mimetype", "application/hwp+zip")
        archive.writestr(_SECTION, "<root>OLD</root>")
    return out.getvalue()


def test_replaces_body_cell_and_metadata_text_only() -> None:
    source = _document_bytes("{NAME} 님께", "그대로")
    hpf = _members(source)["Contents/content.hpf"].decode("utf-8")
    source = _with_member(
        source,
        "Contents/content.hpf",
        hpf.replace("<opf:title/>", "<opf:title>{NAME}</opf:title>").encode("utf-8"),
    )

    result = replace_package_text(source, {"{NAME}": "A & <B>", "{CELL}": "칸"})

    assert result.ok, result.open_safety
    assert result.entries == tuple(_members(source))
    assert result.replacements == 3
    assert set(result.changed_parts) == {_SECTION, "Contents/content.hpf"}
    reopened = HwpxDocument.open(result.data)
    text = reopened.text.plain()
    assert "A & <B> 님께" in text and "칸" in text and "{CELL}" not in text
    section = _members(result.data)[_SECTION].decode("utf-8")
    assert "A &amp; &lt;B&gt; 님께" in section
    assert "{NAME}" in _members(result.data)["Contents/content.hpf"].decode("utf-8") or "<opf:title>" not in hpf
    before, after = _members(source), _members(result.data)
    for name in before:
        if name not in result.changed_parts:
            assert after[name] == before[name], name


def test_attributes_comments_and_cdata_are_not_searched() -> None:
    source = _document_bytes("본문")
    section = _members(source)[_SECTION].decode("utf-8")
    marked = section.replace("<hp:t>본문</hp:t>", '<hp:t>본문</hp:t><!-- KEY --><hp:t><![CDATA[KEY]]></hp:t>', 1)
    source = _with_member(source, _SECTION, marked.encode("utf-8"))

    assert 'lang="HANGUL"' in _members(source)["Contents/header.xml"].decode("utf-8")

    result = replace_package_text(source, {"KEY": "X", "HANGUL": "LATIN", "hp:t": "hp:x"})

    # Comments, CDATA, attribute values and element names hold every key; none is touched.
    assert result.replacements == 0 and result.byte_identical


def test_a_changed_paragraph_loses_its_layout_cache_and_others_keep_theirs() -> None:
    source = _document_bytes("{A}")
    section = _members(source)[_SECTION].decode("utf-8")
    cached = section.replace(
        "</hp:run></hp:p>",
        '</hp:run><hp:linesegarray><hp:lineseg textpos="0" vertpos="0" vertsize="1000" textheight="1000" '
        'baseline="850" spacing="600" horzpos="0" horzsize="42520" flags="393216"/></hp:linesegarray></hp:p>',
        1,
    )
    source = _with_member(source, _SECTION, cached.encode("utf-8"))
    assert "linesegarray" in cached

    unchanged = replace_package_text(source, {"{absent}": "x"})
    assert unchanged.layout_caches_removed == 0 and unchanged.byte_identical

    result = replace_package_text(source, {"{A}": "새 글"})
    assert result.layout_caches_removed == 1
    after = _members(result.data)[_SECTION].decode("utf-8")
    # The paragraph whose text changed has no cache; the untouched first paragraph keeps its own.
    assert "<hp:t>새 글</hp:t></hp:run></hp:p>" in after
    assert after.count("<hp:linesegarray>") == cached.count("<hp:linesegarray>") - 1


def test_layout_cache_lookalike_text_in_cdata_survives() -> None:
    # #568 review: the cache strip ran a regex over the whole part and emptied this CDATA.
    source = _document_bytes("KEY")
    section = _members(source)[_SECTION].decode("utf-8")
    literal = "<hp:linesegarray>literal user text</hp:linesegarray>"
    marked = section.replace("<hp:t>KEY</hp:t>", f"<hp:t>KEY<![CDATA[{literal}]]></hp:t>", 1)
    source = _with_member(source, _SECTION, marked.encode("utf-8"))
    assert f"KEY{literal}" in HwpxDocument.open(source).text.plain()

    result = replace_package_text(source, {"KEY": "NEW"})

    assert result.ok, result.open_safety
    assert f"<hp:t>NEW<![CDATA[{literal}]]></hp:t>" in _members(result.data)[_SECTION].decode("utf-8")
    assert f"NEW{literal}" in HwpxDocument.open(result.data).text.plain()


def test_only_real_paragraph_namespace_caches_are_cut() -> None:
    source = _document_bytes("{A}", "그대로")
    section = _members(source)[_SECTION].decode("utf-8")
    generated_cache = re.search(r"<hp:linesegarray>.*?</hp:linesegarray>", section).group(0)
    lineseg = (
        '<hp:lineseg textpos="0" vertpos="0" vertsize="1000" textheight="1000" '
        'baseline="850" spacing="600" horzpos="0" horzsize="42520" flags="393216"/>'
    )
    real_container = f"<hp:linesegarray>{lineseg}</hp:linesegarray>"
    real_self_closing = "<hp:linesegarray/>"
    real_rebound = (
        '<p:linesegarray xmlns:p="http://www.hancom.co.kr/hwpml/2011/paragraph">'
        f"{lineseg.replace('hp:', 'p:')}</p:linesegarray>"
    )
    lookalikes = (
        "<!-- <hp:linesegarray>comment</hp:linesegarray> -->"
        "<?note <hp:linesegarray/> ?>"
        '<x:linesegarray xmlns:x="urn:example:other"/>'
    )
    marked = section.replace(
        "<hp:t>{A}</hp:t></hp:run></hp:p>",
        "<hp:t>{A}<![CDATA[<hp:linesegarray/>cdata]]></hp:t></hp:run>"
        f"{lookalikes}{real_container}{real_self_closing}{real_rebound}</hp:p>",
        1,
    ).replace(
        "<hp:t>그대로</hp:t></hp:run></hp:p>",
        f"<hp:t>그대로</hp:t></hp:run>{real_self_closing}</hp:p>",
        1,
    )
    source = _with_member(source, _SECTION, marked.encode("utf-8"))

    result = replace_package_text(source, {"{A}": "새 글"})

    assert result.ok, result.open_safety
    assert result.layout_caches_removed == 3
    expected = marked.replace("{A}", "새 글", 1).replace(
        f"{lookalikes}{real_container}{real_self_closing}{real_rebound}", lookalikes, 1
    )
    assert generated_cache in expected and f"그대로</hp:t></hp:run>{real_self_closing}" in expected
    # Everything but the changed paragraph's three real caches keeps its bytes: CDATA, comment, PI,
    # foreign element, and the caches of the paragraphs whose text did not change.
    assert _members(result.data)[_SECTION].decode("utf-8") == expected


def test_an_xmlns_inside_another_attribute_value_declares_nothing() -> None:
    # #630 review: declarations were read from the whole tag, value text included.
    source = _document_bytes("{A}", "그대로")
    section = _members(source)[_SECTION].decode("utf-8")
    generated_cache = re.search(r"<hp:linesegarray>.*?</hp:linesegarray>", section).group(0)
    paragraph_uri = "http://www.hancom.co.kr/hwpml/2011/paragraph"
    foreign = (
        f"""<x:linesegarray xmlns:x="urn:foreign" hint=" xmlns:x='{paragraph_uri}'">"""
        "KEEP FOREIGN TEXT</x:linesegarray>"
    )
    real = (
        f"""<hp:linesegarray xmlns:hp="{paragraph_uri}" hint=" xmlns:hp='urn:foreign'">"""
        '<hp:lineseg textpos="0"/></hp:linesegarray>'
    )
    marked = section.replace(
        "<hp:t>{A}</hp:t></hp:run></hp:p>", f"<hp:t>{{A}}</hp:t></hp:run>{foreign}{real}</hp:p>", 1
    )
    source = _with_member(source, _SECTION, marked.encode("utf-8"))

    result = replace_package_text(source, {"{A}": "새 글"})

    assert result.ok, result.open_safety
    assert result.layout_caches_removed == 1
    expected = marked.replace("{A}", "새 글", 1).replace(real, "", 1)
    assert generated_cache in expected
    assert _members(result.data)[_SECTION].decode("utf-8") == expected
    assert foreign in expected


def test_output_path_is_written_only_when_the_gate_passes(tmp_path: Path) -> None:
    target = tmp_path / "out.hwpx"
    target.write_bytes(b"existing output")

    rejected = replace_package_text(_minimal_unsafe_package(), {"OLD": "NEW"}, output_path=target)
    assert not rejected.ok and rejected.output_path is None
    assert target.read_bytes() == b"existing output"

    accepted = replace_package_text(_document_bytes("{A}"), {"{A}": "B"}, output_path=target)
    assert accepted.ok and accepted.output_path == str(target)
    assert target.read_bytes() == accepted.data
    with zipfile.ZipFile(target) as archive:
        first = archive.infolist()[0]
        assert first.filename == "mimetype" and first.compress_type == zipfile.ZIP_STORED


def test_the_result_projects_onto_the_mutation_report() -> None:
    source = _document_bytes("{A} 님께", "그대로")
    result = replace_package_text(source, {"{A}": "홍길동"})

    payload = result.as_mutation_report(source=source).to_dict()
    assert payload["actualMode"] == "patch"
    assert [part["path"] for part in payload["changedParts"]] == list(result.changed_parts)
    assert payload["preservation"]["untouchedPartPayloads"]["changed"] == 0

    unmeasured = result.as_mutation_report().to_dict()
    assert all(part["ranges"] is None for part in unmeasured["changedParts"])


def test_an_empty_key_is_refused() -> None:
    with pytest.raises(ValueError):
        replace_package_text(_document_bytes(), {"": "x"})


def test_normalize_namespaces_gives_section_and_header_roots_the_hancom_surface() -> None:
    source = _document_bytes("본문")
    section = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<hs:sec xmlns:hs="http://www.hancom.co.kr/hwpml/2011/section" '
        'xmlns:hp="http://www.hancom.co.kr/hwpml/2011/paragraph">'
        + _members(source)[_SECTION].decode("utf-8").split(">", 2)[2].rsplit("</hs:sec>", 1)[0]
        + "</hs:sec>"
    )
    stripped = _with_member(source, _SECTION, section.encode("utf-8"))
    hpf_before = _members(stripped)["Contents/content.hpf"]

    result = normalize_package_namespaces(stripped)

    assert result.ok, result.open_safety
    members = _members(result.data)
    assert result.entries == tuple(members)
    assert _SECTION in result.normalized_parts and not result.unparsed_parts
    assert members["Contents/content.hpf"] == hpf_before
    for name in (_SECTION, "Contents/header.xml"):
        payload = members[name]
        assert b"xmlns:ha=" in payload and b"xmlns:hp10=" in payload
        assert b"standalone='yes'" in payload or b'standalone="yes"' in payload
    assert HwpxDocument.open(result.data).text.plain() == HwpxDocument.open(source).text.plain()


def test_normalize_namespaces_keeps_a_part_that_does_not_parse() -> None:
    broken = _with_member(_document_bytes("본문"), "Contents/broken.xml", b"<not-closed>")
    result = normalize_package_namespaces(broken)
    assert result.unparsed_parts == ("Contents/broken.xml",)
    assert not result.ok  # the gate still refuses malformed XML
    assert result.data == broken  # bytes it refused are not handed back: the source is (issue 826)


def test_normalize_namespaces_withholds_an_unsafe_output(tmp_path: Path) -> None:
    target = tmp_path / "out.hwpx"
    target.write_bytes(b"existing output")
    result = normalize_package_namespaces(_minimal_unsafe_package(), output_path=target)
    assert not result.ok and result.output_path is None
    assert target.read_bytes() == b"existing output"

    source = tmp_path / "in.hwpx"
    source.write_bytes(_document_bytes("본문"))
    written = normalize_package_namespaces(source, output_path=target)
    assert written.ok and target.read_bytes() == written.data
