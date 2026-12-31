# SPDX-License-Identifier: Apache-2.0
"""Save/validate/export domain owner behind the HwpxDocument facade."""

from __future__ import annotations

import functools
import hashlib
from dataclasses import replace as dataclass_replace
from os import PathLike
from typing import TYPE_CHECKING, Any, BinaryIO, Callable, Literal, Sequence, TypeVar, cast

from ..errors import HwpxTypeError, HwpxValueError, SaveError, SaveTargetError
from ..mutation_report import (
    HWP5_OUTPUT,
    Fallback,
    Mode,
    MutationReport,
    PreservationCounts,
    PreservationDowngradeError,
    PreservationMeasurement,
    PreservationSummary,
    VerificationSummary,
    VerificationValue,
    measure_save,
)
from ..opc.security import sharing_archive_reads
from ..opc.package import _UNCHECKED_SAVE_TOKEN
from ..quality import QualityPolicy, SavePipeline
from ..quality.report import OpenSafetyReport
from ..quality.save_pipeline import STREAM_NOT_READ_BACK

#: The file formats a document saves to: HWPX, or HWP 5.0.
SaveFormat = Literal["hwpx", "hwp"]

if TYPE_CHECKING:
    from hwpx.document import HwpxDocument
    from ..hwp5.errors import Hwp5ConversionReport
    from ..quality import VisualCompleteReport
    from ..tools.package_validator import EditorOpenSafetyReport
    from ..tools.validator import ValidationReport


_SaveFunction = TypeVar("_SaveFunction", bound=Callable[..., Any])


def _one_archive_read(save: _SaveFunction) -> _SaveFunction:
    """Run *save* so that its checks share one read of the archive it writes.

    The package check, the reopen, the preservation measurement and the quality
    gate all read the bytes the save has just built; see ``opc.security``.
    """

    @functools.wraps(save)
    def sharing(*args: Any, **kwargs: Any) -> Any:
        with sharing_archive_reads():
            return save(*args, **kwargs)

    return sharing  # type: ignore[return-value]


# The coded target error lives beside the one atomic writer, which every write path uses.
from ..quality.save_pipeline import save_target_error as _save_target_error  # noqa: E402


def _check_save_target(path: str | PathLike[str]) -> None:
    """Refuse a target that cannot be a file before the document is serialized."""

    import os

    if not isinstance(path, (str, bytes, os.PathLike)):
        from ..errors import argument_type_error

        raise argument_type_error(
            "path", path, "a str or os.PathLike path",
            suggestion="Pass a file path, or use save_to_stream/to_bytes for a stream or bytes.",
        )
    target = os.fspath(path)
    if os.path.isdir(target):
        raise _save_target_error(path, IsADirectoryError(21, "Is a directory"))
    parent = os.path.dirname(os.path.abspath(target))
    if not os.path.isdir(parent):
        raise _save_target_error(path, FileNotFoundError(2, "No such file or directory"))


_MODES = ("auto", "patch", "rebuild")
_FALLBACKS = ("error", "rebuild")


def _check_grade_arguments(mode: object, fallback: object) -> None:
    if mode not in _MODES:
        raise HwpxValueError(
            f"Unknown save mode {mode!r}; use 'auto', 'patch' or 'rebuild'.",
            code="save-mode-invalid",
            context={"mode": repr(mode)},
            suggestion="Leave mode out (the default 'auto'), or pass mode='patch' to keep untouched parts byte-identical.",
        )
    if fallback not in _FALLBACKS:
        raise HwpxValueError(
            f"Unknown save fallback {fallback!r}; use 'error' or 'rebuild'.",
            code="save-mode-invalid",
            context={"fallback": repr(fallback)},
            suggestion="Leave fallback out (the default 'error') or pass fallback='rebuild'.",
        )


_hwp5_write_warned = False


def _warn_about_target_format(
    path: str | PathLike[str], format: SaveFormat, name_warnings: Sequence[str] = ()
) -> None:
    """Say what a save to *path* writes when the name does not say it: once for the experimental
    HWP 5.0 writer, and each warning :func:`hwpx.opc.package.judge_document_target` gave for the name
    (HWPX under a name that is not ``.hwpx`` unless the format was stated, HWPX under ``.hwp``, HWP 5.0
    under a name that is not ``.hwp``)."""

    import warnings

    global _hwp5_write_warned
    if format == "hwp" and not _hwp5_write_warned:
        _hwp5_write_warned = True
        warnings.warn(
            "Saving as .hwp uses the experimental HWP 5.0 writer; check the file in Hancom, "
            "and keep an .hwpx copy (doc.save('….hwpx')) of anything that matters.",
            UserWarning,
            stacklevel=5,  # this, save, the archive-read wrapper, HwpxDocument.save
        )
    for message in name_warnings:
        warnings.warn(message, UserWarning, stacklevel=5)


def _check_what_hancom_reads_differently(doc: "HwpxDocument") -> None:
    """Stale line caches and header lists out of order (:mod:`.save_checks`, loaded only when saving)."""

    from . import save_checks

    save_checks.drop_stale_line_caches(doc, stacklevel=6)
    save_checks.warn_about_misplaced_definitions(doc, stacklevel=6)


def _warn_about_tables_cut_at_page_end(doc: "HwpxDocument") -> tuple[str, ...]:
    """Warn about each table of a section edited since the document was read or last saved that
    Hancom will cut at a page end (``table-taller-than-page``). Nothing is changed: a library does not
    rewrite a document it was not asked to. ``doc.tables.fix_page_overflow(scope="edited")``
    lets the tables this session's edits made too tall run across pages, and leaves the ones the
    document was read with already cut; ``doc.tables.fix_page_overflow()`` changes every one.

    Hancom draws a table set as a character, or set not to split, on one page and does not draw the
    rows that start past the paper's bottom edge (Hangul 2024). The edited sections are those with
    pending edits and those a ``to_bytes()`` serialized since the last save, so a preview before saving
    does not hide the warning. ``to_bytes()`` warns the same way: a server that hands the bytes back
    and never calls ``save()`` hears of it too (#1062).
    """

    import warnings

    from . import layout as _layout

    edited = _layout.sections_edited_since_saved(doc)
    if not edited:
        return ()
    notices: list[str] = []
    by_edits, left = _layout.tables_cut_by_edits(doc, edited)
    for element, finding, made_so in [*((e, f, True) for e, f in by_edits), *((e, f, False) for e, f in left)]:
        detail = finding.detail or {}
        height, body = detail.get("min_height", 0), detail.get("page_body", 0)
        how = (
            "Call doc.tables.fix_page_overflow(scope=\"edited\") before saving to let it run across pages"
            if made_so
            else "The document was read with it so, and "
            "doc.tables.fix_page_overflow(scope=\"edited\") leaves it; doc.tables.fix_page_overflow() changes it too"
        )
        notices.append(
            f"table {element.get('id')!r} in {finding.part} (paragraph {finding.paragraph}) is at least "
            f"{height / 7200 * 25.4:.0f} mm tall; Hancom does not split it across pages and cuts what does "
            f"not fit the {body / 7200 * 25.4:.0f} mm page body. {how} (table-taller-than-page)"
        )
        warnings.warn(
            notices[-1], UserWarning,
            stacklevel=5,  # this, save or to_bytes, the archive-read wrapper, the HwpxDocument method
        )
    return tuple(notices)


def _summarize_validation_issues(issues: Sequence[Any], *, limit: int = 5) -> str:
    selected = [str(issue) for issue in issues[:limit]]
    remaining = len(issues) - len(selected)
    summary = "; ".join(selected)
    if remaining > 0:
        summary += f" ... and {remaining} more"
    return summary


def export_text(doc: "HwpxDocument", **kwargs: object) -> str:
    """Export content as plain text.  Keyword args forwarded to :func:`~hwpx.tools.exporter.export_text`."""
    from ..tools.exporter import export_text
    return export_text(doc, **kwargs)  # type: ignore[arg-type]


def validate(doc: "HwpxDocument") -> "ValidationReport":
    """Validate the current document state, as ``hwpx-validate`` does.

    Checks the header and section XML against the schemas and warns about
    manifest drift; see :func:`~hwpx.tools.validator.validate_document`.
    Package structure is checked by
    :func:`~hwpx.tools.package_validator.validate_package`. This does
    **not** require ``validate_on_save`` to be enabled.
    """
    from ..tools.validator import validate_document

    return validate_document(_to_bytes_for_validation(doc))


def _refuse_unlinked_master_pages(doc: "HwpxDocument") -> None:
    """Raise before writing anything when a master page made in this session is linked to no section.

    Hancom drops a master page part no section's ``hp:masterPage`` points at (``masterPageCnt="0"``):
    opened and saved again, the part and its text are gone (Hangul 2024, out/metrics7 ``page-00·03·06``).
    One the document was read with stays as it was read (an unedited save keeps every part).
    """

    master_pages = list(getattr(doc.oxml, "_master_pages", ()) or ())
    created = [page for page in master_pages if getattr(page, "_created_in_session", False)]
    if not created:
        return
    from ..oxml.namespaces import HP

    # Every hp:secPr of the section part: one read from a file may hold several.
    linked = {link.get("idRef") for section in doc.oxml.sections for link in section.element.iter(f"{HP}masterPage")}
    unlinked = [page for page in created if (page.element.get("id") or "") not in linked]
    if not unlinked:
        return
    from ..errors import HwpxValueError

    ids = [page.element.get("id") or page.part_name for page in unlinked]
    raise HwpxValueError(
        f"master page {', '.join(map(repr, ids))} is linked to no section; Hancom drops such a part when it saves",
        code="master-page-unlinked",
        context={"master_pages": ids},
        suggestion=(
            "Link it to a section: doc.page.set_master_page(master_page, section=0) (or create it with "
            "doc.parts.add_master_page(..., section=0)), or remove it: doc.parts.remove_master_page(master_page)."
        ),
    )


def _refuse_unanchored_memos(doc: "HwpxDocument") -> None:
    """Raise before writing anything when a memo made in this session is anchored by no MEMO field.

    Hancom keeps a memo only in its MEMO field (Hangul 2024 saves no ``hp:memogroup``; the public
    and test documents it saved with memos all hold them so), so a memo no field holds has nowhere
    Hancom reads it from. A memo is anchored by ``doc.notes.add_memo(..., paragraph=)`` or
    ``doc.notes.attach(paragraph, memo)``, which move it into the field. Memos the document was read
    with stay as they were read.
    """

    made = getattr(doc.oxml, "_session_memo_ids", None)
    if not made:
        return
    from ..oxml.namespaces import HP as _HP_NS

    pending = [
        memo.get("id") for section in doc.oxml.sections
        for memo in section.element.iter(f"{_HP_NS}memo") if memo.get("id") in made
    ]
    if not pending:
        return
    from ..errors import HwpxValueError

    raise HwpxValueError(
        f"memo {', '.join(map(repr, pending))} is not anchored to a paragraph; Hancom keeps a memo only in its "
        "MEMO field",
        code="note-memo-unanchored",
        context={"memos": pending},
        suggestion=(
            "Anchor it: doc.notes.attach(paragraph, memo) (or make it with doc.notes.add_memo(text, paragraph=...)), "
            "or remove it: doc.notes.remove_memo(memo)."
        ),
    )


def _later_section_settings_notices(doc: "HwpxDocument") -> tuple[str, ...]:
    """Receipt notices for sections whose ``hp:secPr`` sits in a later paragraph than their first.

    Hancom reads such a paragraph as the start of a new section: the paragraphs before it get default
    paper and margins, and that paragraph opens a new page with the settings it holds. Hangul 2024 and
    the Mac Hangul both render it that way and, saving the file, split the part into two sections
    (#912). 7.0.2 through 7.1.x moved the settings to the first paragraph on every save, which changed
    the pages Hancom shows for a file the caller had not edited (2 pages became 1 in the 2026-12
    corpus measurement). The save now leaves the section as it is and only says so here; the engine
    still reads the section as one, with those settings.
    """

    from ..oxml.namespaces import HP as _HP_NS

    notices: list[str] = []
    for section in doc.oxml.sections:
        paragraphs = section.element.findall(f"{_HP_NS}p")
        if not paragraphs or paragraphs[0].find(f"{_HP_NS}run/{_HP_NS}secPr") is not None:
            continue
        holder = next((number for number, paragraph in enumerate(paragraphs[1:], start=1)
                       if paragraph.find(f"{_HP_NS}run/{_HP_NS}secPr") is not None), None)
        if holder is None:
            continue
        notices.append(
            f"section-properties-not-first: {section.part_name} holds its settings (hp:secPr) in paragraph "
            f"{holder}; Hancom starts a new section there (the paragraphs before it get default paper and "
            "margins). The save left it as it is"
        )
    return tuple(notices)


def unsaved_part_names(doc: "HwpxDocument") -> list[str]:
    """The parts the document changed that are not in its package yet (what ``doc.save`` would
    serialize), read from the parts' edit marks without serializing anything."""

    root = doc._root
    names: list[str] = []
    if getattr(root, "_manifest_dirty", False):
        names.append(str(getattr(root, "_manifest_path", "Contents/content.hpf")))
    for group in ("_sections", "_headers", "_master_pages", "_histories"):
        names.extend(part.part_name for part in getattr(root, group, ()) if part.dirty)
    for name in ("_version", "_settings"):
        part = getattr(root, name, None)
        if part is not None and part.dirty:
            names.append(part.part_name)
    return names


def watch_package_saves(doc: "HwpxDocument") -> None:
    """Let ``doc.package.save(...)`` ask *doc* (held weakly) for :func:`unsaved_part_names`: the package
    writes what it holds, so a document edit not yet serialized into it is not in the file, and the
    save warns (through 7.0.3 it wrote such a file without a word)."""

    import weakref

    held = weakref.ref(doc)

    def unsaved() -> list[str]:
        document = held()
        return [] if document is None else unsaved_part_names(document)

    try:
        doc._package._unsaved_document_parts = unsaved
    except AttributeError:  # a package type that takes no attributes: nothing to ask
        pass


def _run_pre_save_validation(doc: "HwpxDocument") -> None:
    """Raise if validate_on_save is enabled and the document is invalid."""
    if not doc.validate_on_save:
        return
    report = doc.validate()
    if not report.ok:
        msgs = _summarize_validation_issues(report.issues)
        raise SaveError(
            f"Document validation failed: {msgs}",
            code="document-validation-failed",
            context={"issueCount": len(report.issues), "issues": msgs},
            suggestion=(
                "Fix the reported schema issues, or disable validate_on_save if "
                "the validation is a false positive for your document."
            ),
        )


def _run_open_safety_validation(doc: "HwpxDocument", archive_bytes: bytes) -> "EditorOpenSafetyReport | None":
    """Raise if generated bytes are unsafe to hand to an HWPX editor; else return the
    report that says they are (``MutationReport.editor_open_safety``).

    The package's own save already ran the same validation when it built
    these exact bytes (``HwpxPackage._build_checked_archive`` records their digest), so
    the check is not repeated then and its report is returned. Bytes it did not
    verify are validated here.
    """

    from ..tools.package_validator import _refuses_save, validate_editor_open_safety

    verified = getattr(doc._package, "_verified_archive_digest", None)
    if verified is not None and verified == hashlib.sha256(archive_bytes).digest():
        return cast("EditorOpenSafetyReport | None", getattr(doc._package, "_verified_archive_report", None))
    report = validate_editor_open_safety(archive_bytes)
    if _refuses_save(report):
        raise SaveError(
            "Generated HWPX package failed open-safety validation: "
            + report.summary,
            code="open-safety-failed",
            context={"summary": report.summary},
            suggestion=(
                "The serialized package would not reopen in an HWPX editor; "
                "inspect validate_editor_open_safety(...) for the failing checks."
            ),
        )
    return report


def _gate_and_write(
    doc: "HwpxDocument",
    archive_bytes: bytes,
    *,
    output_path: str | PathLike[str] | None = None,
    output_stream: BinaryIO | None = None,
    quality: QualityPolicy | None = None,
    source_label: str,
    pipeline: SavePipeline | None = None,
) -> VisualCompleteReport:
    """Funnel a serialized archive through the SavePipeline gate and its single write.

    Without *quality* the gate is transparent: the serialize step already ran
    open-safety and raised on failure, so the gate performs the atomic write and
    returns the uniform report. With a :class:`QualityPolicy` the gate runs that
    policy (reference integrity, layout, the visual oracle when it renders) and
    writes only when it passes. A refused archive is not written and raises
    :class:`SaveError` (``quality-gate-failed``) carrying the report as ``.report``.

    *pipeline* is the gate to run (``doc.save(pipeline=...)``); ``None`` is a plain
    :class:`SavePipeline`, which renders nothing. Its oracle factory is called only
    when *quality* renders.
    """

    gate = pipeline if pipeline is not None else SavePipeline()
    if quality is None:
        report = gate.run(
            archive_bytes,
            output_path=output_path,
            output_stream=output_stream,
            quality=QualityPolicy.transparent(),
            open_safety=OpenSafetyReport.passed("validated during serialize"),
            publish="on_pass",
            source_label=source_label,
        )
    else:
        report = gate.run(
            archive_bytes,
            output_path=output_path,
            output_stream=output_stream,
            quality=quality,
            open_safety=_serialize_open_safety(doc, archive_bytes),
            publish="on_pass",
            reference_document=doc,
            source_label=source_label,
        )
    if not report.ok:
        errors = [str(error) for error in report.errors]
        unverified = not errors and report.visual_complete_status == "unverified"
        if unverified:  # nothing is wrong with the document: the policy asks for a render nobody could make
            detail = "the policy requires a rendered check (require_visual_complete) and none was made — " + (
                "; ".join(str(warning) for warning in report.visual.warnings) or "no render oracle"
            )
            suggestion = (
                "Nothing was written. python-hwpx does not render: pass a policy that does not ask for it, "
                "e.g. quality=QualityPolicy(require_visual_complete=False) (still checks open safety and "
                "references), or give the gate a render oracle (python-hwpx-automation)."
            )
        else:
            detail = "; ".join(errors)
            suggestion = (
                "The SavePipeline quality gate rejected the archive and nothing was written; "
                "read the gate's report (exc.report.errors) before retrying."
            )
        refusal = SaveError(
            f"Document save failed the quality gate: {detail}",
            code="quality-gate-failed",
            context={"errors": errors},
            suggestion=suggestion,
        )
        refusal.report = report
        raise refusal
    return report


def _build_measured(
    doc: "HwpxDocument", *, reset_dirty: bool
) -> tuple[bytes, PreservationMeasurement, "EditorOpenSafetyReport | None"]:
    """Serialize + open-safety validate exactly like ``_to_bytes_raw`` and measure
    the built archive's preservation against the pre-save part payloads. The third
    value is the open-safety report of the built archive.

    The pre-save snapshot is captured *before* the ``serialize()`` updates are
    applied so a per-save normalizer touching a part the editor never declared
    dirty surfaces as an ``unexpected`` change (Safe Write Contract §2).
    """

    package = doc._package
    # Measure against the OPEN-TIME baseline, not the current package state: a
    # low-level ``set_part`` applied before this save already lives in
    # ``_files``, and measuring against it would silently launder that change
    # through a ``mode="patch"`` grade (Safe Write Contract §1, fail-closed).
    source_members = dict(
        getattr(package, "_opened_members", None) or package._files
    )
    source_infos = dict(
        getattr(package, "_opened_zip_infos", None) or package._zip_infos
    )
    source_archive = getattr(package, "_source_archive", None)
    source_bytes = None if source_archive is None else source_archive.data
    updates = _serialize(doc)
    # The parts the document changed since the baseline: this save's own, and those a to_bytes() put
    # in the package without moving the baseline (it hands bytes back; it writes nothing).
    predeclared = set(updates) | set(getattr(package, "_declared_since_baseline", None) or ())
    if updates:
        for part_name, payload in updates.items():
            _set_serialized_part(package, part_name, payload)
    result = package._save_to_bytes(verify_open_safety=True, mark_clean=False)
    if not isinstance(result, bytes):
        raise HwpxTypeError(
            "package.save(None) must return bytes",
            code="save-package-contract-violated",
            suggestion="Check that the custom package implementation honours this contract.",
        )
    open_safety = doc._run_open_safety_validation(result)
    if reset_dirty:
        _mark_save_clean(doc)
    outcome = getattr(package, "_zip_records_outcome", None)
    rewritten = None if outcome is None or outcome.rewritten_reason == "no-source" else outcome.rewritten_reason
    measurement = measure_save(
        source_members,
        source_infos,
        result,
        predeclared,
        source_bytes=source_bytes,
        zip_records_rewritten=rewritten,
    )
    return result, measurement, open_safety


def _resolve_grade(
    mode: Mode,
    fallback: Fallback,
    measurement: PreservationMeasurement,
) -> tuple[Literal["patch", "rebuild"], bool]:
    """Return ``(actual_mode, fallback_used)``; raise before any write when a
    requested ``patch`` grade is unmet and ``fallback="error"`` (§1)."""

    if mode == "patch" and not measurement.patch_grade_ok:
        if fallback == "error":
            raise PreservationDowngradeError(
                requested_mode=mode,
                achieved_grade=measurement.achieved_grade,
                offending_parts=measurement.offending_parts,
                suggestion=(
                    "route these edits through a byte-preserving primitive "
                    "(hwpx.patch/table_patch/body_patch) or pass fallback='rebuild'."
                ),
            )
        return "rebuild", True
    if mode == "auto":
        return measurement.achieved_grade, False
    if mode == "patch":
        return "patch", False
    return "rebuild", False


def _verification_summary(
    report: "VisualCompleteReport",
    *,
    hwp5: bool = False,
    editor_open_safety: "EditorOpenSafetyReport | None" = None,
) -> VerificationSummary:
    """Reflect what the pipeline actually ran; never fabricate a pass (§2).

    *hwp5* is a save that wrote HWP 5.0: the four words are about that file, not about the HWPX
    it was made from. The file was read back with the engine's ``.hwp`` reader before it was
    written (:func:`_hwp5_bytes` raises when it does not read), which is what ``package`` (the
    compound file and its record streams) and ``reopen`` say. No open-safety check and no render
    exist for an HWP 5.0 file here, so those two are ``not_performed``; the ones that ran on the
    HWPX are the receipt's ``editor_open_safety`` and ``quality``.
    """

    if hwp5:
        return VerificationSummary(
            package="passed", open_safety="not_performed", reopen="passed", visual="not_performed"
        )
    # Non-refusing open-safety failures (e.g. picture-rect-missing, #938) allow the save to finish
    # so callers can edit and repair, while still failing EditorOpenSafetyReport.ok; reflect that
    # verdict here rather than letting the transparent quality gate fabricate a pass.
    eos_ok = True if editor_open_safety is None else bool(editor_open_safety.ok)
    eos_reopen_ok = True if editor_open_safety is None else bool(editor_open_safety.reopen_ok)
    package: VerificationValue = "passed" if (report.ok and eos_ok) else "failed"
    open_safety: VerificationValue = "passed" if (report.open_safety.ok and eos_ok) else "failed"
    reopen: VerificationValue = "passed" if eos_reopen_ok else "failed"
    status = report.visual_complete_status
    visual: VerificationValue = (
        "passed"
        if status == "verified"
        else "failed"
        if status == "failed"
        else "not_performed"
    )
    return VerificationSummary(
        package=package, open_safety=open_safety, reopen=reopen, visual=visual
    )


def _compose_mutation_report(
    *,
    path: str | None,
    requested_mode: Mode,
    actual_mode: Literal["patch", "rebuild"],
    fallback_used: bool,
    measurement: PreservationMeasurement,
    report: "VisualCompleteReport",
    quality: "VisualCompleteReport | None" = None,
    editor_open_safety: "EditorOpenSafetyReport | None" = None,
    hwp5: bool = False,
    notices: tuple[str, ...] = (),
    conversion: "Hwp5ConversionReport | None" = None,
) -> MutationReport:
    return MutationReport(
        requested_mode=requested_mode,
        actual_mode=actual_mode,
        fallback_used=fallback_used,
        changed_parts=measurement.changed_parts,
        preservation=measurement.preservation,
        verification=_verification_summary(report, hwp5=hwp5, editor_open_safety=editor_open_safety),
        path=path,
        quality=quality,
        editor_open_safety=editor_open_safety,
        notices=notices + _conversion_notices(conversion),
        conversion_report=conversion,
    )


def _conversion_notices(conversion: "Hwp5ConversionReport | None") -> tuple[str, ...]:
    """The receipt notice for a document whose ``.hwp`` original was not carried over whole: the save
    compares its output with the converted document, so nothing else on the receipt says so."""

    if conversion is None or not conversion.has_loss:
        return ()
    groups = [
        f"{label} " + ", ".join(f"{kind} x{count}" for kind, count in sorted(counts.items()))
        for label, counts in (
            ("not converted:", conversion.unconverted),
            ("no HWPX form:", conversion.dropped),
            ("damage read past:", conversion.damaged),
        )
        if counts
    ]
    return (
        "hwp-conversion-loss: the .hwp file this document was opened from holds content that is "
        "not in the document saved (" + "; ".join(groups) + "). The checks on this receipt compare the "
        "output with the converted document, not with the .hwp file; see conversion_report.",
    )


def _save_target(target: object) -> tuple[str | PathLike[str] | None, BinaryIO | None]:
    """Split a save *target* into ``(path, None)`` or ``(None, stream)``."""

    if isinstance(target, (str, PathLike)):
        return target, None
    if not isinstance(target, (bytes, bytearray)) and callable(getattr(target, "write", None)):
        return None, cast(BinaryIO, target)
    raise HwpxTypeError(
        f"doc.save() needs a path or a writable binary stream, not {type(target).__name__}.",
        code="save-target-invalid-type",
        context={"type": type(target).__name__},
        suggestion='Pass a file path (doc.save("out.hwpx")) or a binary stream (doc.save(io.BytesIO())); '
        "doc.to_bytes() returns the bytes.",
    )


def _target_format(path: str | PathLike[str] | None, format: object) -> SaveFormat:
    """*format*, or for ``None`` the one the name says: ``.hwp`` is HWP 5.0, anything else HWPX."""

    import os

    if format is None:
        if path is not None and os.path.splitext(os.fspath(path))[1].lower() == ".hwp":
            return "hwp"
        return "hwpx"
    _check_format(cast(str, format))
    return cast(SaveFormat, format)


@_one_archive_read
def save(
    doc: "HwpxDocument",
    target: str | PathLike[str] | BinaryIO,
    *,
    format: SaveFormat | None = None,
    mode: Mode = "auto",
    fallback: Fallback = "error",
    quality: QualityPolicy | None = None,
    pipeline: SavePipeline | None = None,
) -> MutationReport:
    """Persist pending changes to *target* (a path or a writable binary stream).

    Returns the :class:`~hwpx.mutation_report.MutationReport` receipt (``report.path``
    is the path written, ``None`` for a stream). ``mode`` and ``fallback`` are the Safe
    Write Contract grade controls — ``mode="patch"`` with ``fallback="error"`` raises
    :class:`PreservationDowngradeError` and writes nothing when the save cannot keep
    every untouched part byte-identical.

    *format* ``None`` writes HWP 5.0 to a path ending in ``.hwp`` and HWPX otherwise
    (a stream included); ``format="hwp"``/``"hwpx"`` says it outright. HWP 5.0 is
    written by the experimental HWP 5.0 writer (a warning says so once per process);
    HWPX to a name that does not end in ``.hwpx`` gets a warning, unless ``format="hwpx"``
    says it outright and the name is not ``.hwp`` (a temporary name such as
    ``out.hwpx.tmp`` then saves quietly; ``.hwp`` still warns), and HWP 5.0 to a name
    that does not end in ``.hwp`` (``save("x.hwpx", format="hwp")``) warns too. Every
    target is judged by :func:`hwpx.opc.package.judge_document_target`. A target that cannot
    be written raises :class:`SaveTargetError`, which is also the :class:`OSError`
    subclass Python raised.

    *quality* (a :class:`~hwpx.quality.QualityPolicy`) runs that quality gate before
    the write; its :class:`~hwpx.quality.VisualCompleteReport` is ``report.quality``.
    Without it the gate is transparent and ``report.quality`` is ``None``. A refused
    archive is not written: :class:`SaveError` (``quality-gate-failed``) carries the
    gate's report as ``.report``.

    *pipeline* (a :class:`~hwpx.quality.SavePipeline`) runs the gate in place of a
    plain one, e.g. one built with an ``oracle_factory`` that renders; anything else
    is refused before the document is serialized (``save-pipeline-invalid-type``).
    """

    if pipeline is not None and not isinstance(pipeline, SavePipeline):
        raise HwpxTypeError(
            f"pipeline must be a hwpx.SavePipeline or None, got {type(pipeline).__name__}",
            code="save-pipeline-invalid-type",
            context={"type": type(pipeline).__name__},
            suggestion="Pass pipeline=SavePipeline(oracle_factory=...), or leave it out for the plain gate.",
        )
    if quality is not None and not isinstance(quality, QualityPolicy):
        # Checked before anything moves into the package: a refused save leaves the document as it was.
        raise HwpxTypeError(
            f"quality must be a hwpx.QualityPolicy or None, got {type(quality).__name__}",
            code="save-quality-invalid-type",
            context={"type": type(quality).__name__},
            suggestion="Pass quality=QualityPolicy.strict() (or another QualityPolicy), or leave it out for the plain gate.",
        )
    path, stream = _save_target(target)
    resolved = _target_format(path, format)
    _check_grade_arguments(mode, fallback)
    if path is not None:
        _check_save_target(path)
    name_warnings = _judge_target(doc, path, resolved, stated=format is not None)
    _refuse_unlinked_master_pages(doc)
    _refuse_unanchored_memos(doc)
    state = _package_state(doc)
    baselines = _save_baselines(doc)
    try:
        _mark_changed_parts(doc._root, doc._package)  # before the checks that look at changed parts only
        _run_pre_save_validation(doc)
        table_notices = _warn_about_tables_cut_at_page_end(doc)
        _check_what_hancom_reads_differently(doc)
        archive_bytes, measurement, open_safety = _build_measured(doc, reset_dirty=False)
        actual_mode, fallback_used = _resolve_grade(mode, fallback, measurement)
        if path is not None:
            _warn_about_target_format(path, resolved, name_warnings)
        if getattr(doc._package, "_opened_with_password", False):
            import warnings

            from ..opc.package import PASSWORD_DROPPED_NOTICE

            # stacklevel: this, the archive-read wrapper, HwpxDocument.save
            warnings.warn(PASSWORD_DROPPED_NOTICE, UserWarning, stacklevel=4)
        # HWP 5.0 is made from the validated HWPX parts the gate checks; it raises before
        # anything is written when the HWP 5.0 writer cannot express the document.
        hwp5 = _hwp5_bytes(archive_bytes) if resolved == "hwp" else None
        try:
            report = _gate_and_write(
                doc,
                archive_bytes,
                output_path=path if hwp5 is None else None,
                output_stream=stream if hwp5 is None else None,
                quality=quality,
                source_label="document.save",
                pipeline=pipeline,
            )
            if hwp5 is not None:  # the gate passed: publish the HWP 5.0 file in its place
                if path is not None:
                    from ..quality.save_pipeline import write_bytes_atomically

                    write_bytes_atomically(path, hwp5)
                    report.output_path = str(path)
                else:
                    assert stream is not None
                    from ..quality.save_pipeline import write_stream_or_rollback

                    # As the .hwpx stream save: a short write is an error and the stream is put back as it
                    # was (stream.write(hwp5) alone returned a receipt for a file cut short).
                    if not write_stream_or_rollback(stream, hwp5):
                        report.warnings.append(STREAM_NOT_READ_BACK)
        except SaveTargetError:
            raise
        except OSError as error:
            if path is None:
                raise
            raise _save_target_error(path, error) from error
    except BaseException:
        # Refused (the gate, the grade, the target, the stream...): nothing was written, so the package
        # holds the parts it held before the call (#902).
        _restore_package_state(doc, state)
        _restore_save_baselines(baselines)
        raise
    _mark_save_clean(doc)
    if hwp5 is not None:
        # The file written is HWP 5.0: it has no parts and no ZIP records to have kept, and it is not
        # the source's bytes. The counts measured on the HWPX it was made from do not describe it.
        measurement = dataclass_replace(
            measurement,
            preservation=PreservationSummary(
                untouched_part_payloads=PreservationCounts(verified=0, changed=0),
                untouched_local_zip_records=PreservationCounts(verified=0, changed=0),
                whole_package_identical=False,
                zip_records_rewritten=HWP5_OUTPUT,
            ),
        )
    if STREAM_NOT_READ_BACK in report.warnings:
        # What the stream holds was not read back: the receipt does not say it is the source file.
        measurement = dataclass_replace(
            measurement,
            preservation=dataclass_replace(
                measurement.preservation, whole_package_identical=False, output_read_back=False
            ),
        )
    return _compose_mutation_report(
        path=None if path is None else str(path),
        requested_mode=mode,
        actual_mode=actual_mode,
        fallback_used=fallback_used,
        measurement=measurement,
        report=report,
        quality=report if quality is not None else None,
        editor_open_safety=open_safety,
        hwp5=hwp5 is not None,
        notices=_later_section_settings_notices(doc) + table_notices,
        conversion=getattr(doc, "_hwp5_report", None),
    )


def _judge_target(
    doc: "HwpxDocument", path: str | PathLike[str] | None, format: SaveFormat, *, stated: bool = False
) -> tuple[str, ...]:
    """Ask :func:`hwpx.opc.package.judge_document_target` about this save before anything is serialized:
    the ``.hwp`` the document was opened from (``hwp5-overwrite-source``) and any other ``.hwp`` already
    there (``hwp5-overwrite-existing``) are not written over in any format, and HWP 5.0 is not made from a
    document that lost content when it was opened (``hwp5-write-lossy-source``). Returns the warnings
    about the name, which the save gives once it is past its other refusals."""

    from ..opc.package import judge_document_target

    return judge_document_target(
        path,
        writes=format,
        opened_from=getattr(doc, "_hwp5_source_path", None),
        conversion_report=getattr(doc, "_hwp5_report", None),
        stated=stated,
        password_source=getattr(doc._package, "_password_source_path", None),
    )


def _hwp5_bytes(archive_bytes: bytes) -> bytes:
    """The HWP 5.0 file for the validated HWPX parts of *archive_bytes*, read back before it is
    handed on.

    The engine's own ``.hwp`` reader reads the bytes the writer made (the compound file, its
    record streams, the conversion to parts): the reopen an ``.hwp`` save's receipt reports
    (``verification.reopen``). A file that does not read is not returned, so it is neither written
    nor given to the caller: :class:`Hwp5Error` (``hwp5-write-unsupported``, ``context["reason"]``
    ``"written-file-unreadable"``). Through 7.0.1 the receipt said ``reopen: passed`` for a file
    nothing had read.
    """

    from ..hwp5 import package as hwp5_reader
    from ..opc.security import ArchiveReader
    from ..hwp5.errors import Hwp5Error
    from ..hwp5.writer import write_hwp5

    with ArchiveReader(archive_bytes) as archive:
        files = archive.read_all()
    data = write_hwp5(files)
    try:
        hwp5_reader.convert(data)
    except Hwp5Error as error:
        raise Hwp5Error(
            "The HWP 5.0 file made for this document does not read back with the engine's .hwp "
            f"reader ({error}); nothing was written.",
            code="hwp5-write-unsupported",
            context={
                "reason": "written-file-unreadable",
                "reader_code": error.code,
                "reader_message": str(error),
            },
            suggestion=(
                "Save as HWPX under a name ending in .hwpx. The experimental HWP 5.0 writer made a file "
                "from this document that would not open; please report the document's shape."
            ),
        ) from error
    return data


def _check_format(format: str) -> None:
    if format not in ("hwpx", "hwp"):
        raise HwpxValueError(
            f"Unknown save format {format!r}; use 'hwpx' or 'hwp'.",
            code="save-format-unsupported",
            context={"format": format},
            suggestion="Pass format='hwpx' (the default) or format='hwp'.",
        )


@_one_archive_read
def to_bytes(
    doc: "HwpxDocument",
    *,
    mode: Mode = "auto",
    fallback: Fallback = "error",
    format: SaveFormat = "hwpx",
) -> bytes:
    """Serialize pending changes and return the HWPX archive as bytes.

    ``mode``/``fallback`` enforce the Safe Write Contract grade the same way as
    :func:`save`: ``mode="patch"`` with ``fallback="error"`` raises
    :class:`PreservationDowngradeError` before returning when the archive is not
    patch-grade. There is no receipt — the enforcement is via the typed
    exception, so the byte return stays unchanged. ``format="hwp"`` returns an
    HWP 5.0 file instead; the document stays unsaved when that cannot be written.
    A table Hancom will cut at a page end gets the ``table-taller-than-page``
    ``UserWarning`` :func:`save` gives, and is not changed.
    """

    _check_format(format)
    _check_grade_arguments(mode, fallback)
    _judge_target(doc, None, format)
    _refuse_unlinked_master_pages(doc)
    _refuse_unanchored_memos(doc)
    state = _package_state(doc)
    baselines = _save_baselines(doc)
    try:
        _mark_changed_parts(doc._root, doc._package)  # before the checks that look at changed parts only
        _run_pre_save_validation(doc)
        _warn_about_tables_cut_at_page_end(doc)
        _check_what_hancom_reads_differently(doc)
        archive_bytes, measurement, _open_safety = _build_measured(doc, reset_dirty=False)
        _resolve_grade(mode, fallback, measurement)
        data = _hwp5_bytes(archive_bytes) if format == "hwp" else archive_bytes
    except BaseException:
        _restore_package_state(doc, state)  # refused: the package holds what it held before the call
        _restore_save_baselines(baselines)
        raise
    # Bytes handed back are not a save: the preservation baseline stays the file last opened or saved,
    # so the next save's receipt still names what changed since then (through 7.0.3 it moved here).
    _mark_save_clean(
        doc, published=False, declared={part.path for part in measurement.changed_parts if part.reason != "unexpected"}
    )
    return data


def _serialize_open_safety(doc: "HwpxDocument", archive_bytes: bytes) -> OpenSafetyReport | None:
    """The open-safety verdict the package's save reached for exactly *archive_bytes*, in the form
    the SavePipeline composes from its own run; ``None`` when the package did not validate these
    bytes (the pipeline then validates them itself).

    The same validation of the same bytes gives the same report, so ``save(quality=...)`` hands
    the pipeline this one instead of running it a second time.
    """

    package = doc._package
    report = getattr(package, "_verified_archive_report", None)
    digest = getattr(package, "_verified_archive_digest", None)
    if report is None or digest is None or not report.ok:
        return None
    if digest != hashlib.sha256(archive_bytes).digest():
        return None
    return OpenSafetyReport(ok=report.ok, summary=report.summary, detail=report.to_dict())


def _to_bytes_raw(
    doc: "HwpxDocument",
    *,
    reset_dirty: bool = True,
) -> bytes:
    """Serialize and run editor-open safety validation.

    When ``reset_dirty`` is ``False``, the document remains marked as
    modified after the archive snapshot is generated.
    """
    updates = _serialize(doc)
    if updates:
        for part_name, payload in updates.items():
            _set_serialized_part(doc._package, part_name, payload)
    result = doc._package._save_to_bytes(
        verify_open_safety=True,
        mark_clean=False,
    )
    if isinstance(result, bytes):
        doc._run_open_safety_validation(result)
        if reset_dirty:
            _mark_save_clean(doc, published=False, declared=set(updates or ()))
        return result
    raise HwpxTypeError(
            "package.save(None) must return bytes",
            code="save-package-contract-violated",
            suggestion="Check that the custom package implementation honours this contract.",
        )


def _to_bytes_for_validation(doc: "HwpxDocument") -> bytes:
    """Serialize current state for document validation without handing bytes to callers."""

    # taken before the serialization, which may write an edited manifest tree into the package
    state = _package_state(doc)
    baselines = _save_baselines(doc)
    try:
        updates = _serialize(doc)
        return doc._package._save_bytes_unchecked(
            updates,
            _unchecked_token=_UNCHECKED_SAVE_TOKEN,
        )
    finally:
        # A validation reads the document: the package keeps the parts it held (#902), and what a
        # save compares the trees with stays as it was, so the next save still finds the edits.
        _restore_package_state(doc, state)
        _restore_save_baselines(baselines)


def _save_baselines(doc: "HwpxDocument") -> list[tuple[Any, str, Any]]:
    """What a save compares the trees with (:func:`_mark_changed_parts`): the digest of each part as
    last written, and of the manifest tree, as they are now."""

    from .._checkpoint import _parts

    held: list[tuple[Any, str, Any]] = [(part, "_written_tree", getattr(part, "_written_tree", None)) for part in _parts(doc._root)]
    held.append((doc._package, "_manifest_tree_written", getattr(doc._package, "_manifest_tree_written", None)))
    return held


def _restore_save_baselines(held: list[tuple[Any, str, Any]]) -> None:
    for owner, name, value in held:
        try:
            setattr(owner, name, value)
        except AttributeError:  # an object that takes no such attribute
            pass


def _package_state(doc: "HwpxDocument") -> Any:
    """What a save or a validation may change in the document's package (``None`` for a package
    without :meth:`~hwpx.opc.package.HwpxPackage._snapshot_state`)."""

    setattr(doc._root, "_master_page_copies", [])  # what this save copies, for _restore_package_state to take back
    snapshot = getattr(doc._package, "_snapshot_state", None)
    return None if snapshot is None else snapshot()


def _restore_package_state(doc: "HwpxDocument", state: Any) -> None:
    from ..oxml.master_page_authoring import share_master_pages_again

    share_master_pages_again(doc._root)
    if state is not None:
        doc._package._restore_state(state)


def _set_serialized_part(package: Any, part_name: str, payload: bytes) -> None:
    """Write a part the document model serialized, keeping the part's own namespace declarations
    (``HwpxPackage._set_serialized_part``); a package without that writes it as given."""

    setter = getattr(package, "_set_serialized_part", None)
    if setter is None:
        package.set_part(part_name, payload)
    else:
        setter(part_name, payload)


def _mark_save_clean(doc: "HwpxDocument", *, published: bool = True, declared: "set[str] | None" = None) -> None:
    """Mark the document clean after its pending edits went into the package.

    A save (*published*) makes the archive it wrote the new preservation baseline for any further
    save on this document instance. Bytes handed back (``to_bytes``, *published* ``False``) leave the
    baseline where it was and remember the parts the document *declared* changed, so the next save
    still reports them as the document's own changes against that baseline.
    """

    doc._root.reset_dirty()
    doc._package.version_info.mark_clean()
    package = doc._package
    if not published:
        pending = set(getattr(package, "_declared_since_baseline", None) or ())
        package._declared_since_baseline = pending | set(declared or ())
        return
    package._declared_since_baseline = set()
    package._opened_members = dict(package._files)
    package._opened_zip_infos = dict(package._zip_infos)
    adopt = getattr(package, "_adopt_last_archive", None)
    if adopt is not None:
        adopt()


def _serialize(doc: "HwpxDocument") -> dict[str, bytes]:
    """``doc._root.serialize()``, after every part whose tree differs from what it was read (or last
    written) as is marked changed: an edit through ``.element`` or any ``lxml`` element of a part is
    saved like one through the API, which marks its part itself. It runs before the save's own
    normalizations, so a part the caller left alone is still not written. What a low-level
    ``package.set_part`` put in the package is not taken for an edit of the tree."""

    _mark_changed_parts(doc._root, doc._package)
    updates = doc._root.serialize()
    from .._checkpoint import _parts
    from lxml import etree  # type: ignore[reportAttributeAccessIssue]  # lxml has no complete bundled typing

    if getattr(doc._root, "_manifest_path", None) in updates:  # the tree as written: no edit of it pending
        package = doc._package
        tree = getattr(package, "_manifest_tree", None)
        if tree is not None:
            package._manifest_tree_written = _tree_digest(tree)
    for part in _parts(doc._root):
        element = getattr(part, "_element", None)
        if getattr(part, "part_name", None) in updates and isinstance(element, etree._Element):
            part._written_tree = _tree_digest(element)
    return updates


def _mark_changed_parts(root: Any, package: Any) -> None:
    from lxml import etree  # type: ignore[reportAttributeAccessIssue]  # lxml has no complete bundled typing

    from .._checkpoint import _parts
    from ..opc.xml_utils import parse_xml

    opened = getattr(package, "_opened_members", None) or {}
    # the manifest: the package writes its tree, with the metadata spliced in, when it was edited
    edited = getattr(package, "_manifest_tree_edited", None)
    if not getattr(root, "_manifest_dirty", False) and edited is not None and edited():
        package._persist_manifest_tree()
    for part in _parts(root):
        element = getattr(part, "_element", None)
        name = getattr(part, "part_name", None)
        if part.dirty or not isinstance(element, etree._Element) or not name:
            continue
        written = getattr(part, "_written_tree", None)
        if written is None:
            data = opened.get(name)
            if not isinstance(data, bytes):
                if not package.has_part(name):
                    continue
                data = package.read(name)
            try:
                written = _tree_digest(parse_xml(data))
            except (etree.XMLSyntaxError, ValueError, KeyError):  # bytes it cannot read: nothing to compare with
                continue
            part._written_tree = written
        if written != _tree_digest(element):
            part.mark_dirty()


def _tree_digest(element: Any) -> bytes:
    from lxml import etree  # type: ignore[reportAttributeAccessIssue]  # lxml has no complete bundled typing

    return hashlib.blake2b(etree.tostring(element), digest_size=16).digest()
