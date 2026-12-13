"""``validate_package`` against what Hancom 2024 does with a defect (measured 2026-12-10/11).

Each case changes one value in a document this library wrote.  A table whose grid does not hold
(row count, a cell past the grid, an address used twice) and a section the manifest does not list
are documents Hancom does not open or never finishes laying out, so they are errors and block the
editor-open check.  A root without the ``hwpunitchar`` declaration is what an older Hancom writes
and Hancom 2024 opens, so it is not reported.
"""

from __future__ import annotations

import io
import re
import zipfile

import pytest

from hwpx import HwpxDocument
from hwpx.tools.package_validator import validate_editor_open_safety, validate_package

SECTION = "Contents/section0.xml"
MANIFEST = "Contents/content.hpf"


def _table_document() -> bytes:
    document = HwpxDocument.new()
    table = document.add_table(3, 3)
    for row in range(3):
        for column in range(3):
            table.cell(row, column).text = f"{row}{column}"
    buffer = io.BytesIO()
    document.save(buffer)
    document.close()
    return buffer.getvalue()


def _with_part(package: bytes, name: str, change) -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(package)) as source, zipfile.ZipFile(out, "w") as target:
        for info in source.infolist():
            payload = source.read(info.filename)
            if info.filename == name:
                changed = change(payload.decode("utf-8"))
                assert changed != payload.decode("utf-8"), "the case changed nothing"
                payload = changed.encode("utf-8")
            target.writestr(info, payload, compress_type=info.compress_type)
    return out.getvalue()


def _once(pattern: str, replacement: str):
    return lambda text: re.sub(pattern, replacement, text, count=1)


def test_the_unchanged_document_passes() -> None:
    report = validate_package(_table_document())
    assert report.ok and not report.issues


@pytest.mark.parametrize(
    ("change", "marker"),
    [
        (_once(r'rowCnt="3"', 'rowCnt="4"'), "(table-row-count)"),
        (_once(r'rowCnt="3"', 'rowCnt="2"'), "(table-row-count)"),
        (_once(r'colCnt="3"', 'colCnt="2"'), "(table-cell-outside-grid)"),
        (_once(r'colCnt="3"', 'colCnt="4"'), "(table-column-count)"),
        (_once(r'colSpan="1"', 'colSpan="4"'), "(table-cell-outside-grid)"),
        (_once(r'rowSpan="1"', 'rowSpan="5"'), "(table-cell-outside-grid)"),
        (_once(r'colAddr="1" rowAddr="0"', 'colAddr="0" rowAddr="0"'), "(table-cell-address-twice)"),
    ],
)
def test_a_table_grid_hancom_does_not_open_is_an_error(change, marker: str) -> None:
    damaged = _with_part(_table_document(), SECTION, change)

    report = validate_package(damaged)

    assert [issue.message for issue in report.errors if marker in issue.message], report.issues
    safety = validate_editor_open_safety(damaged)
    assert not safety.ok
    assert any(marker in issue.message for issue in safety.blocking_package_errors)


def test_a_nested_table_is_counted_on_its_own() -> None:
    document = HwpxDocument.new()
    outer = document.add_table(2, 2)
    outer.cell(0, 0).add_table(4, 5)
    buffer = io.BytesIO()
    document.save(buffer)
    document.close()

    report = validate_package(buffer.getvalue())

    assert not [issue for issue in report.issues if "(table-" in issue.message], report.issues


def test_a_section_the_manifest_does_not_list_is_an_error() -> None:
    damaged = _with_part(
        _table_document(),
        MANIFEST,
        lambda text: re.sub(r'<opf:itemref idref="section0"[^>]*/>', "", re.sub(r'<opf:item id="section0"[^>]*/>', "", text)),
    )

    report = validate_package(damaged)

    assert any("does not resolve any section parts" in issue.message for issue in report.errors), report.issues
    assert not validate_editor_open_safety(damaged).ok


def test_a_manifest_with_no_readable_item_stays_a_warning() -> None:
    # the other spelling of the OPF namespace: this reader finds no item; Hancom was not measured on it
    other = _with_part(_table_document(), MANIFEST, lambda text: text.replace("http://www.idpf.org/2007/opf/", "http://www.idpf.org/2007/opf"))

    report = validate_package(other)

    assert any("does not resolve any section parts" in issue.message for issue in report.warnings), report.issues
    assert not any("does not resolve any section parts" in issue.message for issue in report.errors)


def test_a_root_without_the_hwpunitchar_declaration_is_not_reported() -> None:
    older = _with_part(_table_document(), SECTION, _once(r'\sxmlns:hwpunitchar="[^"]*"', ""))

    report = validate_package(older)

    assert report.ok and not report.issues, report.issues


def test_a_hwpunitchar_declaration_bound_elsewhere_is_still_an_error() -> None:
    wrong = _with_part(
        _table_document(), SECTION, _once(r'xmlns:hwpunitchar="[^"]*"', 'xmlns:hwpunitchar="urn:example:other"')
    )

    report = validate_package(wrong)

    assert any("root namespace declarations: hwpunitchar" in issue.message for issue in report.errors)


def test_a_root_without_another_declaration_is_still_an_error() -> None:
    damaged = _with_part(_table_document(), SECTION, _once(r'\sxmlns:hc="[^"]*"', ""))

    report = validate_package(damaged)

    assert any("root namespace declarations" in issue.message for issue in report.errors)


@pytest.mark.parametrize("version", ["1.0", "1.1", "1.2", "1.3", "1.31"])
def test_a_head_version_older_hancom_wrote_is_not_reported(version: str) -> None:
    older = _with_part(_table_document(), "Contents/header.xml", _once(r'(<hh:head\b[^>]*?\sversion=")[^"]*"', rf'\g<1>{version}"'))

    report = validate_package(older)

    assert report.ok and not report.issues, report.issues


def test_a_document_hancom_marks_as_coming_from_word_is_not_reported() -> None:
    from_word = _with_part(_table_document(), "Contents/header.xml", _once(r'targetProgram="[^"]*"', 'targetProgram="MS_WORD"'))

    report = validate_package(from_word)

    assert report.ok and not report.issues, report.issues


@pytest.mark.parametrize("version", ["1.30", "9.9"])
def test_an_unknown_head_version_is_a_warning(version: str) -> None:
    other = _with_part(_table_document(), "Contents/header.xml", _once(r'(<hh:head\b[^>]*?\sversion=")[^"]*"', rf'\g<1>{version}"'))

    report = validate_package(other)

    assert report.ok
    assert any("hh:head version" in issue.message for issue in report.warnings)


def _text_document(text: str) -> bytes:
    document = HwpxDocument.new()
    document.add_paragraph("the first paragraph holds the section settings and is not judged")
    document.add_paragraph(text)
    buffer = io.BytesIO()
    document.save(buffer)
    document.close()
    return buffer.getvalue()


def _line_cache(*positions: int) -> str:
    segments = "".join(
        f'<hp:lineseg textpos="{position}" vertpos="{index * 1600}" vertsize="1000" textheight="1000" '
        'baseline="850" spacing="600" horzpos="0" horzsize="42520" flags="393216"/>'
        for index, position in enumerate(positions)
    )
    return f"<hp:linesegarray>{segments}</hp:linesegarray>"


def _with_cache_on(text: str, cache: str, body: str | None = None):
    def change(xml: str) -> str:
        pattern = rf"<hp:t>{re.escape(text)}</hp:t></hp:run>(<hp:linesegarray>.*?</hp:linesegarray>)?"
        assert re.search(pattern, xml, flags=re.S)
        return re.sub(pattern, lambda _m: f"<hp:t>{body or text}</hp:t></hp:run>{cache}", xml, count=1, flags=re.S)

    return change


def test_a_line_starting_after_characters_outside_the_bmp_is_not_stale() -> None:
    # four characters Hancom counts twice: the second line starts at position 10 of a text 8 characters long
    text = "\U00020000\U00020001\U00020002\U00020003abcd"
    saved = _with_part(_text_document(text), SECTION, _with_cache_on(text, _line_cache(0, 10)))

    report = validate_package(saved)

    assert not [issue for issue in report.issues if "lineseg" in issue.message], report.issues


def test_a_line_starting_past_the_text_is_still_stale() -> None:
    text = "\U00020000\U00020001\U00020002\U00020003abcd"
    saved = _with_part(_text_document(text), SECTION, _with_cache_on(text, _line_cache(0, 14)))

    report = validate_package(saved)

    assert any("stale lineseg textpos=14 beyond text length 12" in issue.message for issue in report.errors)


@pytest.mark.parametrize(
    "tail",
    [
        "가나다" + " " * 400,  # spaces at the line's end hang past it
        "." * 400,  # a dotted leader: far narrower than letters
        " ※" + " " * 400,
    ],
)
def test_a_tail_of_spaces_or_one_mark_is_not_a_cache_lacking_lines(tail: str) -> None:
    text = "가나다" + tail
    saved = _with_part(_text_document(text), SECTION, _with_cache_on(text, _line_cache(0)))

    report = validate_package(saved)

    assert not [issue for issue in report.issues if "lineseg" in issue.message], report.issues


def test_a_tail_of_letters_wider_than_twice_its_line_still_lacks_lines() -> None:
    text = "가나다라마바사아자차" + "가나다라 마바사 " * 60
    saved = _with_part(_text_document(text), SECTION, _with_cache_on(text, _line_cache(0)))

    report = validate_package(saved)

    assert any("lacks lines for its tail" in issue.message for issue in report.errors), report.issues


def test_a_cache_of_two_lines_short_of_its_text_is_reported() -> None:
    # Hancom for macOS draws from such a cache too (Hancom 2024 for Windows lays it out again)
    text = "가나다라마바사아자차" + "가나다라 마바사 " * 60
    saved = _with_part(_text_document(text), SECTION, _with_cache_on(text, _line_cache(0, 10)))

    report = validate_package(saved)

    assert any("lacks lines for its tail" in issue.message for issue in report.errors), report.issues


def test_a_paragraph_holding_a_tracked_deletion_mark_is_not_judged() -> None:
    # as Hancom saves a tracked deletion: the text is gone from the XML, its lines are still cached
    text = "placeholder"
    marks = '<hp:deleteBegin Id="1" TcId="1" paraend="0"/><hp:deleteEnd Id="1" TcId="1" paraend="0"/>'
    saved = _with_part(_text_document(text), SECTION, _with_cache_on(text, _line_cache(0, 47, 120), marks))

    report = validate_package(saved)

    assert not [issue for issue in report.issues if "lineseg" in issue.message], report.issues


@pytest.mark.parametrize(
    ("part", "pattern", "replacement"),
    [
        # letter spacing and offset of 100: above the schema's maximum, saved by Hancom
        ("Contents/header.xml", r'<hh:spacing hangul="0" latin="0"', '<hh:spacing hangul="100" latin="100"'),
        ("Contents/header.xml", r'(<hh:offset [^>]*?)user="0"', r'\g<1>user="100"'),
        ("Contents/header.xml", r"<hh:layoutCompatibility/>",
         "<hh:layoutCompatibility><hh:adjustMarginFromAdjustLineheight/></hh:layoutCompatibility>"),
        ("Contents/header.xml", r"<hh:paraHead ", '<hh:paraHead xml:space="preserve" '),
        # a note numbering that restarts at 0
        (SECTION, r'(<hp:numbering [^>]*?newNum=")\d+"', r'\g<1>0"'),
        (SECTION, r"(<hp:colPr [^>]*)/>", r'\g<1>><hp:colLine type="SOLID" width="0.12 mm" color="none"/></hp:colPr>'),
    ],
)
def test_what_hancom_writes_outside_the_schema_is_not_a_schema_warning(part: str, pattern: str, replacement: str) -> None:
    from hwpx.tools.validator import validate_document

    changed = _with_part(_table_document(), part, _once(pattern, replacement))

    assert not [issue for issue in validate_document(changed).issues if "OWPML schema" in issue.message]
