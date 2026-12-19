"""One check of an HWPX document, graded by what Hancom does with it.

:func:`check` runs the package, schema, reference and table checks this library has and returns
every finding with a stable ``code`` and one of four levels, worst first:

``cannot-open``
    Hancom does not open the document, dies opening it, or never finishes laying it out.
``content-loss``
    Hancom opens the document and part of its content is not shown.
``repaired``
    Hancom opens the document and shows all of it, reading a value other than the one written
    (a reference to a definition that does not exist falls back to a default).
``note``
    Nothing differs in Hancom; of use to whoever wrote the document.

The levels come from measurements on Hancom 2024 (13.0.0.653): documents Hancom saved with one
value changed, and documents Hancom opens.  A finding nobody measured is a ``note``.  A document
passes (``report.ok``) when it has no finding at ``fail_on`` or worse; by default that is
``content-loss``.

``report.checks`` lists every check and whether it ran.  A pass means only that the checks that
ran found nothing at the failing levels: the document is not opened in Hancom here, and its text
is not compared with what its writer meant.

The functions this module calls (``validate_package``, ``validate_document``,
``check_id_integrity``, ``lint_layout``) keep their own results; nothing here changes them.
"""

from __future__ import annotations

import argparse
import json
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, BinaryIO, Literal

from ..errors import HwpxEncryptionError, HwpxValueError

__all__ = ["LEVELS", "CheckFinding", "CheckReport", "CheckRun", "check", "main"]

Level = Literal["cannot-open", "content-loss", "repaired", "note"]

#: The levels, worst first.
LEVELS: tuple[Level, ...] = ("cannot-open", "content-loss", "repaired", "note")
_RANK = {level: index for index, level in enumerate(LEVELS)}


@dataclass(frozen=True)
class CheckFinding:
    """One thing :func:`check` found.

    ``code`` names the kind of finding and does not change between releases; ``message`` is for a
    person and may.  ``where`` holds what locates the finding when the check knows it (a paragraph
    number, a table id, a referring element and attribute); its keys depend on the code.
    """

    code: str
    level: Level
    message: str
    part: str | None = None
    where: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {"code": self.code, "level": self.level, "message": self.message, "part": self.part,
                "where": dict(self.where)}


@dataclass(frozen=True)
class CheckRun:
    """One of the checks :func:`check` knows, and whether it ran on this document.

    A check that did not run found nothing because it did not look: ``reason`` says why.  What no
    check here looks at is listed the same way (``hancom-render``), so a pass is never read as more
    than the checks that ran.
    """

    name: str
    ran: bool
    reason: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {"name": self.name, "ran": self.ran, "reason": self.reason}


#: What :func:`check` does not look at, whatever the document.
_NEVER_RUN: tuple[CheckRun, ...] = (
    CheckRun("hancom-render", False, "the document is not opened or drawn in Hancom; levels come from earlier measurements"),
    CheckRun("content", False, "text, reading order and formatting are not compared with what the writer meant"),
)


@dataclass(frozen=True)
class CheckReport:
    """The findings of one :func:`check`, worst first, the level the document fails at, and the
    checks that ran and did not run (``checks``)."""

    findings: tuple[CheckFinding, ...]
    fail_on: Level = "content-loss"
    checks: tuple[CheckRun, ...] = ()

    @property
    def worst(self) -> Level | None:
        """The worst level among the findings; ``None`` when there are none."""

        return min((finding.level for finding in self.findings), key=_RANK.__getitem__, default=None)

    @property
    def ok(self) -> bool:
        """Whether no finding is at ``fail_on`` or worse."""

        worst = self.worst
        return worst is None or _RANK[worst] > _RANK[self.fail_on]

    def __bool__(self) -> bool:
        return self.ok

    @property
    def complete(self) -> bool:
        """Whether every check that looks at the document ran.  ``ok`` on a report that is not complete
        says only that the checks that did run found nothing failing."""

        return all(run.ran for run in self.checks if run not in _NEVER_RUN)

    def at(self, level: Level) -> tuple[CheckFinding, ...]:
        """The findings at *level*."""

        return tuple(finding for finding in self.findings if finding.level == level)

    def to_dict(self) -> dict[str, Any]:
        return {
            "schemaVersion": 1,
            "ok": self.ok,
            "complete": self.complete,
            "failOn": self.fail_on,
            "worst": self.worst,
            "counts": {level: len(self.at(level)) for level in LEVELS},
            "checks": [run.to_dict() for run in self.checks],
            "findings": [finding.to_dict() for finding in self.findings],
        }


#: A code a message carries in brackets, as ``(table-row-count)``.
#: Words of this library's own reading limits (:mod:`hwpx.opc.security`).  A document past one is not
#: read here; Hancom has no such limit (it opens documents holding a picture past the member limit), so
#: this says nothing about the document: a ``note``, and the checks that did not run are listed.
_SIZE_LIMIT_WORDS = ("size limit", "compression ratio exceeds", "too many entries")

#: Codes of package errors Hancom opens the document with, part of it not drawn.
_CONTENT_LOSS_CODES = frozenset({
    "line-cache-stale", "picture-rect-missing", "picture-rect-empty", "picture-rect-off-image",
})
#: Codes of package errors Hancom 2024 opens the document with and sets right by itself, its PDF the
#: same as the sound document's: a table without its ``hp:sz`` gets one on saving (10 of 10); a
#: reference to a master page the package lacks is dropped on saving (10 of 10).  A line cache whose
#: positions pass the text is not among them: Hancom 2024 for Windows lays it out again, but Hancom
#: for macOS 12.30 refuses the document (31 of 31), so it stays ``cannot-open``.
_REPAIRED_CODES = frozenset({"table-size-missing", "master-page-missing"})


def _package_findings(issues: Any) -> list[CheckFinding]:
    from .package_validator import EDITOR_OPEN_ADVISORY_ERROR_MARKERS

    findings: list[CheckFinding] = []
    for issue in issues:
        code = issue.code
        level: Level
        if any(words in issue.message for words in _SIZE_LIMIT_WORDS):
            code, level = "size-limit", "note"
        elif not issue.is_error:
            level = "note"
        elif code in _CONTENT_LOSS_CODES:
            level = "content-loss"
        elif code in _REPAIRED_CODES:
            level = "repaired"
        elif any(words in issue.message for words in EDITOR_OPEN_ADVISORY_ERROR_MARKERS):
            level = "note"
        else:
            level = "cannot-open"
        findings.append(CheckFinding(
            code=code or ("package-error" if level == "cannot-open" else "package-form"),
            level=level, message=issue.message, part=issue.part_name,
        ))
    return findings


def _document_findings(document: Any) -> list[CheckFinding]:
    from .package_validator import _issue_code
    from .validator import validate_document

    findings: list[CheckFinding] = []
    for issue in validate_document(document).issues:
        named = _issue_code(issue.message)
        if issue.severity == "error":
            code, level = "unreadable", "cannot-open"
        elif named in _CONTENT_LOSS_CODES:
            code, level = named, "content-loss"
        else:
            code, level = named or "schema-deviation", "note"
        where = {"line": issue.line} if issue.line is not None else {}
        findings.append(CheckFinding(code=code, level=level, message=issue.message,  # type: ignore[arg-type]
                                     part=issue.part_name, where=where))
    return findings


def _reference_findings(document: Any) -> list[CheckFinding]:
    from .id_integrity import check_id_integrity

    report = check_id_integrity(document)
    findings = [
        CheckFinding(
            code="reference-dangling", level="repaired", part=item.part,
            message=f"{item.element} {item.attr}={item.value!r} names no definition in {item.table}; "
                    "Hancom opens the document and uses a default",
            where={"element": item.element, "attribute": item.attr, "value": item.value, "table": item.table},
        )
        for item in report.dangling
    ]
    findings.extend(
        CheckFinding(code="bin-data-unused", level="note", message=str(item), part=item.path,
                     where={"item": item.item_id})
        for item in report.orphan_bin_data
    )
    findings.extend(_missing_targets(document))
    return findings


def _missing_targets(document: Any) -> list[CheckFinding]:
    """An explicit removal can leave a link for the author to repair. Do not
    infer a rendering failure, or follow an external URL to check it."""
    from ..oxml.hyperlink_form import bookmark_marks, internal_links
    from ..oxml.namespaces import HP

    holders = [*document.sections, *document.oxml.master_pages]
    links = [(holder.part_name, field, kind, target) for holder in holders
             for field, kind, target in internal_links([holder.element])]
    if not links:
        return []
    roots = [holder.element for holder in holders]
    targets = {"TARGET_BOOKMARK": {name for _, name in bookmark_marks(roots)}}
    for kind, tag in (("TARGET_TABLE", "tbl"), ("TARGET_OUTLINE", "p")):
        if any(link[2] == kind for link in links):
            targets[kind] = {"#" + key for root in roots for node in root.iter(HP + tag)
                             if (key := node.get("id"))}
    findings = []
    for part, node, kind, target in links:
        if target not in targets[kind]:
            field_type, key = node.get("type"), node.get("id")
            findings.append(CheckFinding(
                code="reference-target-missing", level="note", part=part,
                message=f"{field_type} field {key} names a missing {kind} destination {target!r}",
                where={"fieldType": field_type, "fieldId": key, "targetType": kind, "target": target},
            ))
    return findings


#: How near the paper's bottom edge a table's saved height may come before a row was seen to start
#: past it (HWPUNIT, about 7 mm).  Of 217 real tables taller than the page body, measured in Hancom
#: 2024's PDF: with the saved height at or past the edge, 2 of 2 lost their last row; within this
#: distance of it, 2 lost it and 10 did not; farther from it, none of 201 did.
_NEAR_PAPER_EDGE = 2000


def _table_findings(data: bytes) -> list[CheckFinding]:
    """Tables Hancom does not break across pages, taller than the page.

    ``table-past-paper-edge`` (content-loss): the table's saved height reaches the paper's bottom
    edge, rows start past it, or a row that cannot break is taller than the page down to that edge;
    Hancom leaves those rows, or the row's last lines, undrawn.  ``table-near-paper-edge`` (note):
    the saved height ends within 7 mm of the edge, where some tables lose their last row and one
    more line in any row loses it for the rest.  ``table-into-margin`` (note): the table is taller
    than the page body and Hancom draws all of its rows, the last ones over the bottom margin.
    """

    from ..layout.lint import TABLE_TALLER_THAN_PAGE, lint_layout

    findings: list[CheckFinding] = []
    for finding in lint_layout(data, check_overflow=False).findings:
        if finding.code != TABLE_TALLER_THAN_PAGE:
            continue
        detail = finding.detail or {}
        one_row = "row" in detail
        to_edge = detail.get("to_paper_edge") or 0
        saved = detail.get("saved_height")
        slack = None if saved is None or one_row else to_edge - saved
        lost = (bool(detail.get("rows_dropped")) or (one_row and bool(detail.get("rows_cut")))
                or (slack is not None and slack <= 0))
        if lost:
            code = "table-past-paper-edge"
        elif slack is not None and slack <= _NEAR_PAPER_EDGE:
            code = "table-near-paper-edge"
        else:
            code = "table-into-margin"
        findings.append(CheckFinding(
            code=code, level="content-loss" if lost else "note",
            message=finding.message, part=finding.part,
            where={"paragraph": finding.paragraph, **detail},
        ))
    return findings


def _picture_findings(data: bytes) -> list[CheckFinding]:
    """Pictures the document draws whose data is not in the package, or is empty.

    Hancom opens such a document with the same pages and leaves the picture out: 13 of 13 documents
    with the data part gone, 13 of 13 with it empty, 9 of 10 with a reference that names no manifest
    item.  So the reader loses the picture without any message.
    """

    from ..opc.relationships import parse_manifest_relationships
    from ..opc.security import ArchiveReader, parse_xml_stdlib

    findings: list[CheckFinding] = []
    with ArchiveReader(data) as archive:
        sizes = {info.filename: info.file_size for info in archive.infos()}
        places: dict[str, tuple[str, str]] = {}
        for name in sizes:
            if not name.lower().endswith(".hpf"):
                continue
            manifest = parse_xml_stdlib(archive.read(name), part_name=name)
            for item in parse_manifest_relationships(manifest, name, known_parts=sizes).items:
                if item.item_id:
                    places[item.item_id] = (item.href, item.resolved_path)
        seen: set[str] = set()
        for name in sorted(sizes):
            if not (name.startswith("Contents/") and name.endswith(".xml")):
                continue
            root = parse_xml_stdlib(archive.read(name), part_name=name)
            for element in root.iter():
                reference = element.get("binaryItemIDRef")
                if not reference or reference in seen:
                    continue
                seen.add(reference)
                href, place = places.get(reference, ("", ""))
                if reference not in places:
                    state = "names no item of the manifest"
                elif place not in sizes:
                    state = f"({href}) is not in the package"
                elif sizes[place] == 0:
                    state = f"({href}) is empty"
                else:
                    continue
                findings.append(CheckFinding(
                    code="picture-data-missing", level="content-loss", part=name,
                    message=f"the data of picture {reference!r} {state}; Hancom opens the document and does not draw the picture",
                    where={"binaryItemIDRef": reference, "href": href or None},
                ))
    return findings


#: The border widths Hancom keeps (OWPML's list).  Hancom 2024 draws a cell border of any other width
#: measured (0.35, 0.8, 1.1, 1.2 and 1.4 mm) as a 0.1 mm line and saves it as ``0.1 mm``; the listed
#: 0.3, 0.4, 0.7, 1.0 and 1.5 mm are drawn at their width and kept.
_BORDER_WIDTHS = frozenset({
    "0.1", "0.12", "0.15", "0.2", "0.25", "0.3", "0.4", "0.5", "0.6", "0.7", "1.0", "1.5", "2.0", "3.0", "4.0", "5.0",
})
#: A cell narrower than its left and right margins and this much more (HWPUNIT, 1 mm) is widened by
#: Hancom 2024: a 2000 wide cell with 1500 + 1500 margins is drawn 3274 wide and its table ends
#: 4.43 mm past the text's right edge; margins equal to the width put it 0.9 mm past.
_CELL_ROOM = 283
#: The narrowest line Hancom 2024 lays out in a cell (HWPUNIT, 5.08 mm): in a cell whose width less
#: its margins is under this, the saved line is still this wide, so centred text sits right of the
#: cell's middle (1.35 mm in a 6 mm cell with 1.8 mm margins, 1.85 mm in a 5 mm one, past the
#: cell's right line).
_LEAST_LINE = 1440


def _int(node: Any, name: str) -> int:
    try:
        return int(node.get(name, "0"))
    except (TypeError, ValueError):
        return 0


def _form_findings(data: bytes) -> list[CheckFinding]:
    """Forms Hancom 2024 was measured to draw other than they are written, all of the content shown.

    ``border-width-unlisted`` (repaired): a cell border whose width is not in OWPML's list is drawn
    as a 0.1 mm line.  ``cell-narrower-than-margins`` (repaired): a cell with no room between its
    left and right margins is widened, and its table with it.  ``cell-centre-shifted`` (note):
    centred text in a cell with under 5.08 mm between its margins sits right of the middle.  One
    finding for a table, with the number of its cells.
    """

    from ..opc.security import ArchiveReader, parse_xml_stdlib
    from ..oxml.namespaces import HH, HP

    findings: list[CheckFinding] = []
    with ArchiveReader(data) as archive:
        names = sorted(name for name in archive.names()
                       if name.startswith("Contents/") and name.endswith(".xml"))
        centred: set[str] = set()
        for name in names:
            root = parse_xml_stdlib(archive.read(name), part_name=name)
            for fill in root.iter(HH + "borderFill"):
                widths = sorted({
                    width for side in ("leftBorder", "rightBorder", "topBorder", "bottomBorder")
                    for border in fill.findall(HH + side)
                    if border.get("type", "NONE") != "NONE"
                    and (width := (border.get("width") or "").strip())
                    and width.removesuffix("mm").strip() not in _BORDER_WIDTHS
                })
                if widths:
                    findings.append(CheckFinding(
                        code="border-width-unlisted", level="repaired", part=name,
                        message=f"border fill {fill.get('id')} has a border {', '.join(widths)} wide, which is not "
                                "one of OWPML's widths; Hancom draws it as a 0.1 mm line",
                        where={"borderFill": fill.get("id"), "widths": widths},
                    ))
            for para in root.iter(HH + "paraPr"):
                align = para.find(HH + "align")
                if align is not None and align.get("horizontal") == "CENTER" and para.get("id") is not None:
                    centred.add(para.get("id"))
        for name in names:
            root = parse_xml_stdlib(archive.read(name), part_name=name)
            for table in root.iter(HP + "tbl"):
                inner = table.find(HP + "inMargin")
                squeezed: list[int] = []
                shifted: list[int] = []
                for row in table.findall(HP + "tr"):
                    for cell in row.findall(HP + "tc"):
                        size = cell.find(HP + "cellSz")
                        if size is None or size.get("width") is None:
                            continue
                        own = cell.find(HP + "cellMargin")
                        margin = own if cell.get("hasMargin") == "1" and own is not None else inner
                        room = _int(size, "width")
                        if margin is not None:
                            room -= _int(margin, "left") + _int(margin, "right")
                        if room < _CELL_ROOM:
                            squeezed.append(room)
                        elif room < _LEAST_LINE and (texts := cell.find(HP + "subList")) is not None and any(
                            para.get("paraPrIDRef") in centred and any((text.text or "").strip() for text in para.iter(HP + "t"))
                            for para in texts.findall(HP + "p")
                        ):
                            shifted.append(room)
                where = {"table": table.get("id")}
                if squeezed:
                    findings.append(CheckFinding(
                        code="cell-narrower-than-margins", level="repaired", part=name,
                        message=f"table {table.get('id')}: {len(squeezed)} cell(s) have less than 1 mm between their "
                                "left and right margins; Hancom widens them and the table with them",
                        where={**where, "cells": len(squeezed), "least_room": min(squeezed)},
                    ))
                if shifted:
                    findings.append(CheckFinding(
                        code="cell-centre-shifted", level="note", part=name,
                        message=f"table {table.get('id')}: {len(shifted)} cell(s) with centred text have under 5.08 mm "
                                "between their margins; Hancom draws the text right of the cell's middle",
                        where={**where, "cells": len(shifted), "least_room": min(shifted)},
                    ))
    return findings


def _read(source: str | Path | bytes | BinaryIO) -> bytes:
    if isinstance(source, (bytes, bytearray)):
        return bytes(source)
    if isinstance(source, (str, Path)):
        return Path(source).read_bytes()
    return source.read()


def _protection(data: bytes) -> str | None:
    """``"password"`` or ``"distribution"`` for a package whose manifest declares encrypted parts."""

    from ..opc.security import ArchiveReader
    from .package_validator import _declared_protection

    try:
        with ArchiveReader(data) as reader:
            return _declared_protection(reader, list(reader.names()))[1]
    except Exception:  # noqa: BLE001 - the ordinary package check reports unreadable input
        return None


def _decrypted(data: bytes, secret: str) -> bytes:
    """Rebuild *data* with plain parts. The original ZIP is checked separately."""

    from ..hwp5.package import to_hwpx_bytes
    from ..opc._decrypt import decrypt_parts
    from ..opc.security import ArchiveReader

    with ArchiveReader(data) as reader:
        files = {name: reader.read(name) for name in reader.names() if not name.endswith("/")}
    if "mimetype" not in files:
        raise HwpxValueError("the package has no mimetype part, so it was not decrypted")
    return to_hwpx_bytes(decrypt_parts(files, secret))


#: What an encrypted document gets in place of a verdict, by the kind of protection.
_ENCRYPTED_NOTES = {
    "password": (
        "encrypted-password",
        ("the document is protected with a password, so its content was not checked; give the password "
        "to check(..., password=...) to check what is inside"),
    ),
    "distribution": (
        "encrypted-distribution",
        ("the document is a distribution (배포용) document, so its content was not checked; this library "
        "cannot read one"),
    ),
}


def _visible_package_findings(data: bytes) -> list[CheckFinding]:
    """Retain original ZIP diagnostics even if decrypting rebuilds the archive."""
    from .package_validator import _ENCRYPTED_PART_MESSAGE_PREFIX, validate_package

    return _package_findings(
        issue for issue in validate_package(data).issues
        if not issue.message.startswith(_ENCRYPTED_PART_MESSAGE_PREFIX)
    )


def check(
    source: str | Path | bytes | BinaryIO,
    *,
    fail_on: Level = "content-loss",
    password: str | None = None,
) -> CheckReport:
    """Check the HWPX document *source* (a path, bytes or a binary stream) and grade what is found.

    The document is not changed.  A document too damaged to read gives a ``cannot-open`` finding
    with the code ``unreadable``; this function raises only for a *source* that is no file
    (``OSError``) or an unknown *fail_on* (``ValueError``).

    An encrypted document is not a failure: Hancom opens it for whoever holds the password.  Its
    content cannot be read here, so the report carries a note (``encrypted-password`` or
    ``encrypted-distribution``), lists the checks as not run and is not ``complete``.  With the
    right *password* a password-protected document is decrypted in memory and checked like any
    other; a wrong one leaves the note, with the reason.
    """

    if fail_on not in _RANK:
        raise HwpxValueError(
            f"fail_on must be one of {', '.join(LEVELS)}, not {fail_on!r}"
        )
    data = _read(source)
    findings: list[CheckFinding] = []
    runs: list[CheckRun] = []

    original = data
    protection = _protection(data)
    if protection is not None:
        code, message = _ENCRYPTED_NOTES[protection]
        refused: HwpxEncryptionError | None = None
        interrupted: str | None = None
        if protection == "password" and password is not None:
            # An interruption alone does not establish damage. Keep explicit
            # part failures and independent diagnostics from the original ZIP.
            try:
                data = _decrypted(data, password)
                protection = None
            except HwpxEncryptionError as exc:
                refused = exc
            except Exception as exc:  # noqa: BLE001 - keep checking the original package
                interrupted = type(exc).__name__
        if protection is not None:
            return _encrypted_report(data, code, message, refused, interrupted, fail_on)

    def run(name: str, look: Any, *args: Any) -> None:
        try:
            findings.extend(look(*args))
        except Exception as exc:  # noqa: BLE001 - one check failing does not hide the others
            runs.append(CheckRun(name, False, f"{type(exc).__name__}: {exc}"))
        else:
            runs.append(CheckRun(name, True))

    from .package_validator import validate_package

    try:
        if data is not original:
            findings.extend(_visible_package_findings(original))
        findings.extend(_package_findings(validate_package(data).issues))
        runs.append(CheckRun("package", True))
    except Exception as exc:  # noqa: BLE001 - reported as a finding
        findings.append(_unreadable(exc))
        runs.append(CheckRun("package", False, f"{type(exc).__name__}: {exc}"))

    document: Any | None = None
    try:
        from ..document import HwpxDocument

        document = HwpxDocument.open(data)
    except Exception as exc:  # noqa: BLE001 - reported as a finding
        limited = any(words in str(exc) for words in _SIZE_LIMIT_WORDS)
        if limited:
            findings.append(CheckFinding(
                code="size-limit", level="note",
                message=f"the document is past this library's reading limits and was not checked further: {exc}",
            ))
        elif not any(finding.level == "cannot-open" for finding in findings):
            findings.append(_unreadable(exc))
        reason = "the document is past this library's reading limits" if limited else "the document could not be opened"
        runs.extend(CheckRun(name, False, reason) for name in ("schema", "references", "table-layout", "pictures", "measured-forms"))
    if document is not None:
        try:
            run("schema", _document_findings, document)
            run("references", _reference_findings, document)
        finally:
            document.close()
        run("table-layout", _table_findings, data)
        run("pictures", _picture_findings, data)
        run("measured-forms", _form_findings, data)

    unique = list(dict.fromkeys(_finding_key(finding) for finding in findings))
    by_key = {_finding_key(finding): finding for finding in reversed(findings)}
    ordered = sorted((by_key[key] for key in unique), key=lambda finding: _RANK[finding.level])
    return CheckReport(findings=tuple(ordered), fail_on=fail_on, checks=(*runs, *_NEVER_RUN))


def _encrypted_report(
    data: bytes, code: str, message: str, refused: HwpxEncryptionError | None, interrupted: str | None, fail_on: Level
) -> CheckReport:
    """The report of a document whose content stays encrypted: what is readable is graded, the
    rest is listed as not looked at."""

    findings: list[CheckFinding] = []
    runs: list[CheckRun] = []
    try:
        findings.extend(_visible_package_findings(data))
    except Exception as exc:  # noqa: BLE001 - reported as a finding
        findings.append(_unreadable(exc))
        runs.append(CheckRun("package", False, f"{type(exc).__name__}: {exc}"))
    else:
        runs.append(CheckRun("package", False, "only the parts that are not encrypted were looked at"))
    if interrupted is not None:
        message = f"checking the protected content was interrupted ({interrupted})"
    elif refused is not None:
        if refused.context.get("damaged"):
            findings.append(CheckFinding(
                code="unreadable", level="cannot-open", part=refused.context["part"], message=str(refused),
            ))
            message = "the protected content could not be checked because an encrypted part is unreadable"
        elif refused.code == "open-password-wrong":
            message = ("the password given did not open it: incorrect password or damaged encrypted parts; "
                       "the protected content could not be verified")
        else:
            message = f"the protected content could not be checked: {type(refused).__name__}: {refused}"
    findings.append(CheckFinding(code=code, level="note", message=message))
    runs.extend(
        CheckRun(name, False, "the document is encrypted")
        for name in ("schema", "references", "table-layout", "pictures", "measured-forms")
    )
    ordered = sorted(findings, key=lambda finding: _RANK[finding.level])
    return CheckReport(findings=tuple(ordered), fail_on=fail_on, checks=(*runs, *_NEVER_RUN))


def _finding_key(finding: CheckFinding) -> tuple[str, str, str | None, str]:
    return (finding.code, finding.level, finding.part, finding.message)


def _unreadable(exc: BaseException) -> CheckFinding:
    return CheckFinding(code="unreadable", level="cannot-open",
                        message=f"the document cannot be read: {type(exc).__name__}: {exc}")


def main(argv: Sequence[str] | None = None) -> int:
    """``hwpx-check``: print the findings; exit 0 when the document passes, 1 when it fails,
    2 when the file cannot be read as a file."""

    from .archive_cli import _input_file_problem, _printable_stdout

    _printable_stdout()
    parser = argparse.ArgumentParser(
        prog="hwpx-check",
        description="Check whether Hancom opens an HWPX document and shows all of it; each finding is graded by what "
                    "Hancom does with it. (Document style rules are hwpx-check-format, in python-hwpx-automation.)",
    )
    parser.add_argument("source", help="path to the .hwpx file")
    parser.add_argument("--fail-on", choices=LEVELS, default="content-loss",
                        help="the mildest level that fails the document (default: content-loss)")
    parser.add_argument("--json", action="store_true", help="print the result as JSON")
    args = parser.parse_args(argv)

    problem = _input_file_problem(args.source, tool="hwpx-check")
    if problem is not None:
        print(f"ERROR: {problem}")
        return 2
    try:
        report = check(args.source, fail_on=args.fail_on)
    except OSError as exc:
        print(f"ERROR: cannot read {args.source}: {exc}")
        return 2

    if args.json:
        print(json.dumps(report.to_dict(), ensure_ascii=False, indent=2))
    else:
        for finding in report.findings:
            part = f" {finding.part}:" if finding.part else ""
            print(f"[{finding.level}] {finding.code}{part} {finding.message}")
        counts = ", ".join(f"{len(report.at(level))} {level}" for level in LEVELS if report.at(level))
        verdict = ("PASS" if report.complete else "PASS (not every check ran)") if report.ok else "FAIL"
        print(f"{verdict}: {counts or 'nothing found'}")
        print("checked: " + ", ".join(run.name for run in report.checks if run.ran))
        for run in report.checks:
            if not run.ran:
                print(f"not checked: {run.name} ({run.reason})")
    return 0 if report.ok else 1


if __name__ == "__main__":  # pragma: no cover - CLI convenience
    raise SystemExit(main())
