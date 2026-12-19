"""``hwpx.tools.check``: one check, each finding graded by what Hancom 2024 does with the document."""

from __future__ import annotations

import io
import json
import re
import zipfile
from pathlib import Path

import pytest

from hwpx import HwpxDocument
from hwpx.tools.check import LEVELS, CheckReport, check, main

SECTION = "Contents/section0.xml"
HEADER = "Contents/header.xml"


def _document() -> bytes:
    document = HwpxDocument.new()
    document.add_paragraph("first")
    table = document.add_table(3, 3)
    table.cell(0, 0).text = "cell"
    buffer = io.BytesIO()
    document.save(buffer)
    document.close()
    return buffer.getvalue()


def _with_part(package: bytes, name: str, pattern: str, replacement: str) -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(package)) as source, zipfile.ZipFile(out, "w") as target:
        for info in source.infolist():
            payload = source.read(info.filename)
            if info.filename == name:
                text, count = re.subn(pattern, replacement, payload.decode("utf-8"), count=1)
                assert count, f"{pattern} not in {name}"
                payload = text.encode("utf-8")
            target.writestr(info, payload, compress_type=info.compress_type)
    return out.getvalue()


def _codes(report: CheckReport) -> list[tuple[str, str]]:
    return [(finding.code, finding.level) for finding in report.findings]


def test_a_document_this_library_wrote_has_no_findings() -> None:
    report = check(_document())

    assert report.ok and report.worst is None and report.findings == ()
    assert report.to_dict()["counts"] == {level: 0 for level in LEVELS}


def test_the_report_says_which_checks_ran_and_which_did_not() -> None:
    ran = {run.name: run for run in check(_document()).checks}

    assert [name for name, run in ran.items() if run.ran] == ["package", "schema", "references", "table-layout", "pictures", "measured-forms"]
    # what no check here looks at is listed, so a pass is not read as more than it is
    assert not ran["hancom-render"].ran and ran["hancom-render"].reason
    assert not ran["content"].ran and ran["content"].reason

    broken = {run.name: run for run in check(b"not a zip file").checks}
    assert [name for name, run in broken.items() if run.ran] == ["package"]  # which reports the file as unreadable
    assert broken["schema"].reason == "the document could not be opened"


@pytest.mark.parametrize(
    ("part", "pattern", "replacement", "code", "level", "passes"),
    [
        (SECTION, r'rowCnt="3"', 'rowCnt="5"', "table-row-count", "cannot-open", False),
        (SECTION, r'colSpan="1"', 'colSpan="9"', "table-cell-outside-grid", "cannot-open", False),
        (SECTION, r'colAddr="1" rowAddr="0"', 'colAddr="0" rowAddr="0"', "table-cell-address-twice", "cannot-open", False),
        (SECTION, r'(<hp:run charPrIDRef=")\d+("><hp:t>first)', r"\g<1>987\2", "reference-dangling", "repaired", True),
        (SECTION, r'\sxmlns:hc="[^"]*"', "", "package-form", "note", True),
    ],
)
def test_a_defect_is_graded_by_what_hancom_does(
    part: str, pattern: str, replacement: str, code: str, level: str, passes: bool
) -> None:
    report = check(_with_part(_document(), part, pattern, replacement))

    assert (code, level) in _codes(report)
    assert report.ok is passes
    assert report.worst == level


def test_findings_come_worst_first_and_fail_on_moves_the_line() -> None:
    damaged = _with_part(_document(), SECTION, r'(<hp:run charPrIDRef=")\d+("><hp:t>first)', r"\g<1>987\2")
    damaged = _with_part(damaged, SECTION, r'\sxmlns:hc="[^"]*"', "")

    lenient = check(damaged)
    strict = check(damaged, fail_on="repaired")

    assert [finding.level for finding in lenient.findings] == ["repaired", "note"]
    assert lenient.ok and not strict.ok
    assert check(damaged, fail_on="cannot-open").ok


def test_a_document_that_cannot_be_read_is_a_finding_not_an_exception() -> None:
    truncated = _with_part(_document(), SECTION, r"</hs:sec>\s*$", "")

    report = check(truncated)

    assert not report.ok and report.worst == "cannot-open"
    assert "unreadable" in {finding.code for finding in report.findings}
    assert check(b"not a zip file").worst == "cannot-open"


def test_an_unknown_fail_on_is_refused() -> None:
    with pytest.raises(ValueError, match="fail_on"):
        check(_document(), fail_on="warning")  # type: ignore[arg-type]


def test_the_command_prints_findings_and_exits_by_the_result(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    good = tmp_path / "good.hwpx"
    good.write_bytes(_document())
    bad = tmp_path / "bad.hwpx"
    bad.write_bytes(_with_part(_document(), SECTION, r'rowCnt="3"', 'rowCnt="5"'))

    assert main([str(good)]) == 0
    out = capsys.readouterr().out
    assert "PASS: nothing found" in out
    assert "checked: package, schema, references, table-layout" in out
    assert "not checked: hancom-render" in out

    assert main([str(bad)]) == 1
    out = capsys.readouterr().out
    assert "[cannot-open] table-row-count" in out and "FAIL: 1 cannot-open" in out

    assert main([str(bad), "--json"]) == 1
    result = json.loads(capsys.readouterr().out)
    assert result["ok"] is False and result["worst"] == "cannot-open"
    assert result["findings"][0]["code"] == "table-row-count"

    assert main([str(tmp_path / "missing.hwpx")]) == 2


def test_a_document_past_the_reading_limits_is_not_called_unopenable() -> None:
    """Hancom opens documents holding a picture larger than this library reads; the check says it did
    not look, not that the document cannot be opened."""

    from hwpx.opc import security

    package = _document()
    out = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(package)) as source, zipfile.ZipFile(out, "w") as target:
        for info in source.infolist():
            target.writestr(info, source.read(info.filename), compress_type=info.compress_type)
        target.writestr("BinData/big.bmp", b"\x01\x02\x03\x07" * (security.MAX_ZIP_MEMBER_BYTES // 4 + 8),
                        compress_type=zipfile.ZIP_STORED)

    report = check(out.getvalue())

    assert report.ok and not report.complete
    assert {finding.code for finding in report.findings} == {"size-limit"}
    assert report.worst == "note"
    ran = {run.name: run.ran for run in report.checks}
    assert ran["package"] and not ran["schema"] and not ran["table-layout"]


def _tall_table(rows: int, *, page_split: str = "CELL", lines_in_row: int = 1) -> bytes:
    document = HwpxDocument.new()
    table = document.add_table(rows, 1, treat_as_char=True, page_split=page_split)
    for row in range(rows):
        table.cell(row, 0).text = "\n".join(["line"] * lines_in_row)
    import warnings

    with warnings.catch_warnings():
        warnings.simplefilter("ignore")  # the save warns about this very table
        return document.to_bytes()


def test_a_table_into_the_bottom_margin_is_a_note() -> None:
    """Taller than the page body, every row starting above the paper's edge: Hancom draws them all."""

    report = check(_tall_table(4, lines_in_row=12))

    [finding] = [f for f in report.findings if f.code.startswith("table-")]
    assert (finding.code, finding.level) == ("table-into-margin", "note")
    assert finding.where["min_height"] > finding.where["page_body"]
    assert finding.where["rows_dropped"] == 0
    assert report.ok


def test_rows_starting_past_the_paper_edge_are_content_loss() -> None:
    """Hancom 2024 leaves out, whole, each row whose top is past the paper's bottom edge."""

    report = check(_tall_table(200))

    [finding] = [f for f in report.findings if f.code.startswith("table-")]
    assert (finding.code, finding.level) == ("table-past-paper-edge", "content-loss")
    assert finding.where["rows_dropped"] > 0
    assert not report.ok


def _picture_document(state: str, quote: str = '"') -> bytes:
    saved = (Path(__file__).parent / "fixtures" / "hancom_saved" / "flip_picture_both_ways.hwpx").read_bytes()
    assert check(saved).ok
    out = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(saved)) as source, zipfile.ZipFile(out, "w") as target:
        for info in source.infolist():
            payload = source.read(info)
            if info.filename.startswith("BinData/"):
                if state == "missing":
                    continue
                if state == "empty":
                    payload = b""
            elif info.filename == SECTION:
                text = payload.decode("utf-8")
                if state == "unlisted":
                    text, count = re.subn(r'binaryItemIDRef="[^"]*"', 'binaryItemIDRef="nowhere"', text)
                    assert count
                text, count = re.subn(r'binaryItemIDRef="([^"]*)"', rf"binaryItemIDRef={quote}\1{quote}", text)
                assert count
                payload = text.encode("utf-8")
            target.writestr(info, payload)
    return out.getvalue()


@pytest.mark.parametrize("quote", ['"', "'"])
@pytest.mark.parametrize("state", ["missing", "empty", "unlisted"])
def test_a_picture_without_its_data_is_content_loss(state: str, quote: str) -> None:
    report = check(_picture_document(state, quote))

    assert not report.ok
    assert {finding.code for finding in report.at("content-loss")} == {"picture-data-missing"}
    assert any(run.name == "pictures" and run.ran for run in report.checks)


def test_a_picture_with_its_data_is_not_reported_however_its_attribute_is_quoted() -> None:
    report = check(_picture_document("whole", "'"))

    assert report.ok and report.complete
    assert "picture-data-missing" not in {finding.code for finding in report.findings}


@pytest.mark.parametrize(
    ("fixture", "code", "ok"),
    [
        # Hancom's saved height passes the paper's edge although the saved row heights do not
        ("pages_char_table_taller_than_a_page.hwpx", "table-past-paper-edge", False),
        # the saved height ends a hair above the edge
        ("table_page_filled_rows.hwpx", "table-near-paper-edge", True),
    ],
)
def test_a_table_is_graded_by_its_saved_height_against_the_paper_edge(fixture: str, code: str, ok: bool) -> None:
    report = check(Path(__file__).parent / "fixtures" / "hancom_saved" / fixture)

    assert {finding.code for finding in report.findings if finding.code.startswith("table-")} == {code}
    assert report.ok is ok


def test_a_package_issue_carries_a_code_that_outlives_its_wording() -> None:
    from hwpx.tools.package_validator import PackageValidationIssue, validate_package

    assert PackageValidationIssue("part", "message").code is None  # as built before the field
    assert PackageValidationIssue("part", "message", "warning") == PackageValidationIssue("part", "message", "warning", None)
    assert [issue.code for issue in validate_package(b"not a zip").issues] == ["unreadable"]


def test_a_schema_warning_is_a_note_and_the_schema_check_ran() -> None:
    # an attribute the schema does not have: validate_document warns
    document = _with_part(_document(), SECTION, r'pageBreak="0"', 'pageBreak="0" unheardOf="1"')

    report = check(document)

    assert any(run.name == "schema" and run.ran for run in report.checks), report.checks
    assert "schema-deviation" in {finding.code for finding in report.at("note")}
    assert report.ok


def test_a_table_without_its_size_is_repaired_by_hancom() -> None:
    document = _with_part(_document(), SECTION, r"<hp:sz [^>]*/>", "")

    report = check(document)

    assert "table-size-missing" in {finding.code for finding in report.at("repaired")}, report.findings
    assert not report.at("cannot-open")
    assert report.ok and not check(document, fail_on="repaired").ok


def test_the_extraction_rules_manual_says_what_the_extractor_does(tmp_path: Path) -> None:
    # docs/text-extraction-rules.md: order, breaks, special spaces, notes after their paragraph
    from hwpx.tools.text_extractor import TextExtractor

    document = HwpxDocument.new()
    document.add_paragraph("first")
    table = document.add_table(1, 2)
    table.cell(0, 0).text = "left"
    table.cell(0, 1).text = "right"
    document.add_paragraph("last")
    source = zipfile.ZipFile(io.BytesIO(document.to_bytes()))
    target = tmp_path / "made.hwpx"
    note = (
        '<hp:ctrl><hp:footNote number="1" instId="5"><hp:subList><hp:p id="9" paraPrIDRef="0" styleIDRef="0">'
        '<hp:run charPrIDRef="0"><hp:t>note</hp:t></hp:run></hp:p></hp:subList></hp:footNote></hp:ctrl>'
    )
    with zipfile.ZipFile(target, "w") as made:
        for info in source.infolist():
            data = source.read(info.filename)
            if info.filename == SECTION:
                text = data.decode("utf-8")
                assert "<hp:t>first</hp:t>" in text and "<hp:t>last</hp:t>" in text
                text = text.replace(
                    "<hp:t>first</hp:t>",
                    '<hp:t>a<hp:lineBreak/>b<hp:fwSpace/>c<hp:nbSpace/>d<hp:tab width="1" leader="0" type="1"/>e</hp:t>',
                )
                text = text.replace("<hp:t>last</hp:t>", f"<hp:t>la</hp:t>{note}<hp:t>st</hp:t>")
                data = text.encode("utf-8")
            made.writestr(info, data)

    with TextExtractor(target) as extractor:
        assert extractor.extract_text() == "a\nb　c d\te\nleft\nright\nlast\nnote"
        assert extractor.extract_text(preserve_breaks=False) == "ab c d e\nleft\nright\nlast\nnote"
        assert extractor.extract_text(include_nested=False) == "a\nb　c d\te\nlast"


ENCRYPTED = Path(__file__).parent / "data" / "encrypted"


@pytest.mark.parametrize(
    ("name", "code"),
    [("pw-ascii.hwpx", "encrypted-password"), ("dist.hwpx", "encrypted-distribution")],
)
def test_an_encrypted_document_is_a_note_and_not_judged(name: str, code: str) -> None:
    report = check(ENCRYPTED / name)

    assert [(finding.level, finding.code) for finding in report.findings] == [("note", code)]
    assert report.ok and not report.complete
    looked = {run.name: run for run in report.checks}
    assert not any(looked[check_name].ran for check_name in ("package", "schema", "references", "table-layout", "pictures"))
    assert looked["schema"].reason == "the document is encrypted"


@pytest.mark.parametrize(
    ("name", "password"),
    [("pw-ascii.hwpx", "hwpx-Test-1234"), ("pw-korean.hwpx", "한글암호12"), ("pw-multi.hwpx", "hwpx-Test-1234")],
)
def test_a_password_document_is_checked_like_any_other_with_its_password(name: str, password: str) -> None:
    report = check(ENCRYPTED / name, password=password)

    assert report.ok and report.complete
    assert not [finding for finding in report.findings if finding.code.startswith("encrypted")]


@pytest.mark.parametrize("name", ["pw-ascii.hwpx", "pw-multi.hwpx", "pw-korean.hwpx", "pw-nonkr.hwpx"])
def test_a_wrong_password_leaves_the_note_with_its_reason(name: str) -> None:
    report = check(ENCRYPTED / name, password="not-this-one")

    assert [finding.code for finding in report.findings] == ["encrypted-password"]
    assert "did not open it" in report.findings[0].message
    assert report.ok and not report.complete


def test_a_password_does_not_open_a_distribution_document() -> None:
    report = check(ENCRYPTED / "dist.hwpx", password="dist-1234")

    assert [finding.code for finding in report.findings] == ["encrypted-distribution"]
    assert not report.complete


def test_the_command_passes_an_encrypted_document_and_says_it_was_not_checked(capsys: pytest.CaptureFixture[str]) -> None:
    assert main([str(ENCRYPTED / "pw-ascii.hwpx")]) == 0
    printed = capsys.readouterr().out
    assert "encrypted-password" in printed and "not every check ran" in printed


def _with_a_second_section_the_header_does_not_count(source: Path) -> bytes:
    """The encrypted package plus a sound plain section in the spine; the header still says one."""

    from hwpx.opc._decrypt import decrypt_parts

    with zipfile.ZipFile(source) as archive:
        infos = archive.infolist()
        files = {info.filename: archive.read(info.filename) for info in infos}
    section = decrypt_parts(files, "hwpx-Test-1234")[SECTION]
    package = files["Contents/content.hpf"].decode("utf-8")
    item = '<opf:item id="section0" href="Contents/section0.xml" media-type="application/xml"/>'
    ref = '<opf:itemref idref="section0" linear="yes"/>'
    assert item in package and ref in package
    package = package.replace(item, item + item.replace("section0", "section1"))
    package = package.replace(ref, ref + ref.replace("section0", "section1"))
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as made:
        for info in infos:
            data = package.encode("utf-8") if info.filename == "Contents/content.hpf" else files[info.filename]
            made.writestr(info, data)
        made.writestr("Contents/section1.xml", section)
    return out.getvalue()


def test_what_is_wrong_inside_a_decrypted_document_is_graded_not_called_a_password_problem() -> None:
    damaged = _with_a_second_section_the_header_does_not_count(ENCRYPTED / "pw-ascii.hwpx")

    report = check(damaged, password="hwpx-Test-1234")

    assert not report.ok, report.findings
    assert report.at("cannot-open"), report.findings
    assert not [finding for finding in report.findings if finding.code.startswith("encrypted")]

    without = check(damaged)
    assert [finding.code for finding in without.findings if finding.code.startswith("encrypted")] == ["encrypted-password"]
    assert not without.complete


@pytest.mark.parametrize("part", ["version.xml", SECTION])
def test_a_part_that_cannot_be_read_is_reported_with_or_without_the_password(part: str) -> None:
    # Flip a stored byte in both a plain part and a protected one, leaving the CRC intact.
    source = (ENCRYPTED / "pw-ascii.hwpx").read_bytes()
    with zipfile.ZipFile(io.BytesIO(source)) as archive:
        info = archive.getinfo(part)
        assert info.compress_type == zipfile.ZIP_STORED
        content = archive.read(part)
    at = source.index(content, info.header_offset)
    damaged = source[:at] + bytes([source[at] ^ 0x01]) + source[at + 1:]

    for password in (None, "hwpx-Test-1234"):
        report = check(damaged, password=password)

        assert not report.ok, (password, report.findings)
        assert report.at("cannot-open"), (password, report.findings)
        assert not report.complete


def test_non_korean_password_and_stream_are_checked_in_memory() -> None:
    data = (ENCRYPTED / "pw-nonkr.hwpx").read_bytes()
    stream = io.BytesIO(data)
    report = check(stream, password="pw-😀-é")
    assert report.ok and report.complete
    assert stream.getvalue() == data


@pytest.mark.parametrize("damaged", [False, True])
def test_interrupted_schema_check_keeps_independent_verdict(
    monkeypatch: pytest.MonkeyPatch, damaged: bool,
) -> None:
    def interrupted(document: object) -> None:
        raise RuntimeError("interrupted")

    monkeypatch.setattr("hwpx.tools.check._document_findings", interrupted)
    report = check(_picture_document("missing") if damaged else _document())
    assert not report.complete
    assert report.ok is (not damaged)
    runs = {item.name: item for item in report.checks}
    assert not runs["schema"].ran and runs["schema"].reason == "RuntimeError: interrupted"
    assert runs["references"].ran and runs["pictures"].ran
    if damaged:
        assert report.at("content-loss")


@pytest.mark.parametrize("filename", ["dist.hwpx", "pw-ascii.hwpx"])
def test_cli_incomplete_json_and_strict_exit(filename: str, capsys: pytest.CaptureFixture[str]) -> None:
    path = str(ENCRYPTED / filename)
    for threshold, status in [("content-loss", 0), ("note", 1)]:
        assert main([path, "--fail-on", threshold, "--json"]) == status
        raw = json.loads(capsys.readouterr().out)
        assert raw == check(path, fail_on=threshold).to_dict()
        assert raw["schemaVersion"] == 1 and raw["complete"] is False
        assert raw["ok"] is (status == 0)
    with pytest.raises(SystemExit) as exc:
        main([path, "--password", "dummy"])
    assert exc.value.code == 2


@pytest.mark.parametrize("mode", ["compressed", "last", "missing"])
def test_decryption_preserves_original_package_diagnostics(mode: str) -> None:
    out = io.BytesIO()
    with zipfile.ZipFile(ENCRYPTED / "pw-ascii.hwpx") as source, zipfile.ZipFile(out, "w") as target:
        mimetype = source.read("mimetype")
        if mode == "compressed":
            target.writestr("mimetype", mimetype, compress_type=zipfile.ZIP_DEFLATED)
        for info in source.infolist():
            if info.filename != "mimetype":
                target.writestr(info, source.read(info))
        if mode == "last":
            target.writestr("mimetype", mimetype)
    data = out.getvalue()
    before = [item for item in check(data).findings if item.part == "mimetype"]
    assert before
    report = check(data, password="hwpx-Test-1234", fail_on="note")
    assert [item for item in report.findings if item.part == "mimetype"] == before
    assert not report.ok
    assert report.complete is (mode != "missing")
    assert all("password given did not open" not in item.message for item in report.findings)


@pytest.mark.parametrize("part", ["mimetype", "Contents/header.xml", "Contents/content.hpf"])
def test_missing_part_does_not_ask_for_the_password_again(part: str) -> None:
    out = io.BytesIO()
    with zipfile.ZipFile(ENCRYPTED / "pw-ascii.hwpx") as source, zipfile.ZipFile(out, "w") as target:
        for info in source.infolist():
            if info.filename != part:
                target.writestr(info, source.read(info))
    report = check(out.getvalue(), password="hwpx-Test-1234")
    assert not report.ok and not report.complete
    assert report.at("cannot-open")
    assert all("give the password" not in item.message for item in report.findings)


def test_interrupted_rebuild_is_not_evidence_of_a_broken_file(monkeypatch: pytest.MonkeyPatch) -> None:
    from hwpx.hwp5 import package

    def interrupted(*_args: object) -> bytes:
        raise RuntimeError("private diagnostic")

    monkeypatch.setattr(package, "to_hwpx_bytes", interrupted)
    report = check(ENCRYPTED / "pw-ascii.hwpx", password="hwpx-Test-1234")
    assert report.ok and not report.complete and not report.at("cannot-open")
    assert any("interrupted" in item.message for item in report.findings)
    assert "private diagnostic" not in str(report.to_dict())
    assert "give the password" not in str(report.to_dict())


def test_distribution_uses_the_containers_selected_package_document() -> None:
    out = io.BytesIO()
    with zipfile.ZipFile(ENCRYPTED / "dist.hwpx") as source, zipfile.ZipFile(out, "w") as target:
        for info in source.infolist():
            raw = source.read(info)
            if info.filename == "Contents/content.hpf":
                target.writestr("Contents/selected.hpf", raw)
                raw = raw.replace(b'distribution="1"', b'distribution="0"')
            if info.filename == "META-INF/container.xml":
                raw = raw.replace(b"Contents/content.hpf", b"Contents/selected.hpf")
            target.writestr(info, raw)
    report = check(out.getvalue(), password="irrelevant")
    assert not report.complete
    assert [f.code for f in report.findings if f.code.startswith("encrypted")] == ["encrypted-distribution"]


@pytest.mark.parametrize("part", ["BinData/image1.PNG", SECTION], ids=["first", "later"])
@pytest.mark.parametrize("damage", ["corrupt", "truncated"])
def test_damaged_encrypted_part_with_recomputed_zip_crc(part: str, damage: str) -> None:
    out = io.BytesIO()
    with zipfile.ZipFile(ENCRYPTED / "pw-ascii.hwpx") as source, zipfile.ZipFile(out, "w") as target:
        for info in source.infolist():
            raw = source.read(info)
            if info.filename == part:
                raw = raw[:-1] if damage == "truncated" else bytes([raw[0] ^ 1]) + raw[1:]
            target.writestr(info, raw)
    with zipfile.ZipFile(out) as package:
        assert package.testzip() is None

    report = check(out.getvalue(), password="hwpx-Test-1234")

    assert not report.ok and not report.complete
    assert any(f.part == part for f in report.at("cannot-open"))
    assert all("password given did not open" not in item.message for item in report.findings)


def test_a_border_width_outside_the_list_is_drawn_as_a_hairline() -> None:
    # Hancom 2024: 0.35, 0.8, 1.1, 1.2 and 1.4 mm are drawn 0.24 pt and saved as 0.1 mm (issue 1026)
    package = _with_part(_document(), HEADER, r'(<hh:leftBorder type="SOLID" width=")[^"]*"', r'\g<1>0.8 mm"')

    report = check(package)
    found = [finding for finding in report.findings if finding.code == "border-width-unlisted"]

    assert [finding.level for finding in found] == ["repaired"] and found[0].where["widths"] == ["0.8 mm"]
    assert report.ok and not check(package, fail_on="repaired").ok


def _cell_sized(width: int, margin: int, *, centred: bool = False) -> bytes:
    document = HwpxDocument.new()
    table = document.add_table(1, 2)
    cell = table.cell(0, 0)
    cell.text = "1"
    if centred:
        cell.paragraphs[0].alignment = "CENTER"
    cell.set_margins(left=margin, right=margin)
    buffer = io.BytesIO()
    document.save(buffer)
    document.close()
    return _with_part(buffer.getvalue(), SECTION, r'(<hp:cellSz width=")\d+', rf"\g<1>{width}")


def test_a_cell_with_no_room_between_its_margins_is_widened_by_hancom() -> None:
    # Hancom 2024: width 2000 with 1500 + 1500 margins is drawn 3274 wide (issue 1026)
    report = check(_cell_sized(2000, 1500))

    found = [finding for finding in report.findings if finding.code == "cell-narrower-than-margins"]
    assert [finding.level for finding in found] == ["repaired"]
    assert found[0].where["cells"] == 1 and found[0].where["least_room"] == -1000
    assert "cell-narrower-than-margins" not in dict(_codes(check(_cell_sized(2000, 300))))


def test_centred_text_in_a_cell_under_the_least_line_is_a_note() -> None:
    # Hancom 2024: a line in a cell is never under 1440 wide, so centred text sits right of the middle
    narrow = dict(_codes(check(_cell_sized(1700, 510, centred=True))))
    assert narrow.get("cell-centre-shifted") == "note"
    assert "cell-centre-shifted" not in dict(_codes(check(_cell_sized(1700, 510))))  # not centred
    assert "cell-centre-shifted" not in dict(_codes(check(_cell_sized(3400, 510, centred=True))))  # 12 mm: no shift
