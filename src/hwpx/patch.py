# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import binascii
import functools
import html
import io
import re
import struct
import zlib
from dataclasses import dataclass
from dataclasses import replace as dataclass_replace
from pathlib import Path
from typing import TYPE_CHECKING, Any, Callable, Mapping, Sequence, TypeVar
from zipfile import ZIP_DEFLATED, ZIP_STORED, BadZipFile, ZipFile, is_zipfile

from .opc import security as _security
from .opc.package import duplicate_entry_names, judge_document_target, refuse_duplicate_entry_names
from .opc.security import HwpxSecurityError, guard_zip_file, read_member, read_zip_members
from .mutation_report import MutationReport, project_byte_splice, visual_value_from_status
from .oxml.namespaces import NAMESPACE_URIS
from .quality import QualityPolicy, SavePipeline
from .quality.report import VisualCompleteReport

if TYPE_CHECKING:
    from .opc.zip_records import CentralEntry

_PARAGRAPH_RE = re.compile(
    rb"<(?:[A-Za-z_][\w.-]*:)?p\b[^>]*>.*?</(?:[A-Za-z_][\w.-]*:)?p>",
    re.DOTALL,
)
_TEXT_RE = re.compile(
    rb"<(?P<prefix>(?:[A-Za-z_][\w.-]*:)?)t\b[^>/]*>(?P<text>.*?)</(?:[A-Za-z_][\w.-]*:)?t>",
    re.DOTALL,
)
_SELF_CLOSING_TEXT_RE = re.compile(
    rb"<(?P<prefix>(?:[A-Za-z_][\w.-]*:)?)(?P<tag>t)\b(?P<attrs>[^>]*)/>",
    re.DOTALL,
)
_SELF_CLOSING_RUN_RE = re.compile(
    rb"<(?P<prefix>(?:[A-Za-z_][\w.-]*:)?)(?P<tag>run)\b(?P<attrs>[^>]*)/>",
    re.DOTALL,
)
_RUN_OPEN_RE = re.compile(
    rb"<(?P<prefix>(?:[A-Za-z_][\w.-]*:)?)(?P<tag>run)\b(?P<attrs>[^>]*)>",
    re.DOTALL,
)
# Layout cache Hangul emits as <hp:linesegarray> (with <hp:lineseg> children).
# Splicing new text into a paragraph invalidates its cached line geometry, so the
# byte path must drop the cache; otherwise Hangul renders the new text into the
# stale line slots and overlapping glyphs (글자 겹침) result. Found by
# :func:`_layout_cache_spans`, which walks markup tokens: look-alike text in a
# comment, CDATA or attribute value and a ``linesegarray`` of another namespace stay.
#: Markup between XML character data: comments, CDATA, processing instructions,
#: declarations and tags. A quoted attribute value may hold ``>``.
_MARKUP_PATTERN = r"<!--.*?-->|<!\[CDATA\[.*?\]\]>|<\?.*?\?>|<![^>]*>|<(?:[^>\"']|\"[^\"]*\"|'[^']*')*>"


@dataclass(frozen=True)
class ParagraphTextPatch:
    section_path: str
    paragraph_index: int
    text: str


@dataclass(frozen=True)
class PatchSkipped:
    section_path: str
    paragraph_index: int
    reason: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "sectionPath": self.section_path,
            "paragraphIndex": self.paragraph_index,
            "reason": self.reason,
        }


@dataclass(frozen=True)
class PatchApplied:
    section_path: str
    paragraph_index: int
    original_text: str
    replacement_text: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "sectionPath": self.section_path,
            "paragraphIndex": self.paragraph_index,
            "originalText": self.original_text,
            "replacementText": self.replacement_text,
        }


@dataclass(frozen=True)
class BytePreservingPatchResult:
    data: bytes
    applied: tuple[PatchApplied, ...]
    skipped: tuple[PatchSkipped, ...]
    changed_parts: tuple[str, ...]
    byte_identical: bool
    zip_method: str
    open_safety: dict[str, Any]
    #: Edits that matched but were thrown away because another patch skipped.
    #:
    #: This family is all-or-nothing: one skip discards the whole set. Those
    #: edits used to be reported in ``applied``, which said the operation had
    #: done something it had not. They are reported here instead, so the
    #: diagnostic value survives without the receipt claiming work.
    discarded: tuple[PatchApplied, ...] = ()
    #: True when ``output_path`` received the unmodified source bytes.
    #:
    #: The byte-splice family writes ``output_path`` even when everything was
    #: skipped, so the file exists and opens and is simply not edited. That is
    #: documented behaviour, kept for consistency across the op family; this
    #: flag makes it impossible to mistake the written file for an edited one
    #: without reading prose. ``False`` when nothing was written: no
    #: ``output_path``, or a source that fails the open-safety check.
    output_is_source_copy: bool = False
    # The uniform Phase-B report from the single SavePipeline this byte-path write
    # funnelled through (plan §2 Phase B). Additive and defaulted so existing
    # keyword construction is unaffected.
    visual_complete: VisualCompleteReport | None = None

    @property
    def ok(self) -> bool:
        return bool(self.open_safety.get("ok")) and not self.skipped

    def to_dict(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "applied": [item.to_dict() for item in self.applied],
            "skipped": [item.to_dict() for item in self.skipped],
            "changedParts": list(self.changed_parts),
            "byteIdentical": self.byte_identical,
            "zipMethod": self.zip_method,
            "openSafety": self.open_safety,
            "visualComplete": (
                None if self.visual_complete is None else self.visual_complete.to_dict()
            ),
            "discarded": [item.to_dict() for item in self.discarded],
            "outputIsSourceCopy": self.output_is_source_copy,
        }

    def as_mutation_report(self, *, source: bytes | str | Path | None = None) -> MutationReport:
        """Project this byte-splice result onto the ``hwpx.mutation-report/v1``
        spine (specs/032 §3). Additive — the fields above are untouched.

        Pass the original *source* bytes to get real changed-part ranges and a
        fully measured preservation summary; without it the projection degrades
        honestly (ranges ``None``, untouched counts zero-verified).
        """

        visual = (
            visual_value_from_status(self.visual_complete.visual_complete_status)
            if self.visual_complete is not None
            else "not_performed"
        )
        return project_byte_splice(
            data=self.data,
            changed_part_names=self.changed_parts,
            byte_identical=self.byte_identical,
            open_safety=self.open_safety,
            visual=visual,
            source=source,
        )


_R = TypeVar("_R")


def _gate_refusal_returns_the_source(function: Callable[..., _R]) -> Callable[..., _R]:
    """Wrap a byte patch so a result whose bytes failed the open-safety gate hands back the source.

    Bytes that fail the gate are not written (``_finalize`` publishes only on a pass), and they are
    not handed back either: the result's ``data`` is the source the call was given (as bytes),
    ``byte_identical`` is ``True`` and ``changed_parts`` is empty -- the document as it stands after a
    refused call, which changed nothing -- beside ``open_safety`` with ``ok`` ``False`` (and ``code``
    ``open-safety-failed``). Through 7.0.3 ``data`` held the refused bytes, which
    Hancom would not open, so a caller that took ``.data`` without reading ``ok`` carried a broken
    document on. Every byte patch (:mod:`hwpx.patch`, :mod:`hwpx.table_patch`,
    :mod:`hwpx.body_patch`, :func:`hwpx.tools.repair.normalize_package_namespaces`) returns through
    this.

    The counts say the same as the bytes: nothing was applied. ``applied`` is empty and what it held
    moves to ``discarded``, transcript entries that applied (or would have) say ``"discarded"``,
    ``replacements``/``layout_caches_removed`` are ``0``, ``normalized_parts`` is empty and
    ``zip_method`` is ``"none"``. Before this a refused :func:`replace_package_text` handed back the
    source while it reported ``replacements: 1``, so the caller took the text for replaced (#871).
    """

    @functools.wraps(function)
    def run(*args: Any, **kwargs: Any) -> _R:
        result = function(*args, **kwargs)
        open_safety = getattr(result, "open_safety", None)
        if not isinstance(open_safety, Mapping) or open_safety.get("ok"):
            return result
        if getattr(result, "byte_identical", False):
            return result  # nothing was made: the bytes are already the caller's own source
        source = kwargs["source"] if "source" in kwargs else args[0]
        changes: dict[str, Any] = {"data": _read_source_bytes(source), **_nothing_applied_counts(result)}
        if "code" not in open_safety:
            changes["open_safety"] = {**open_safety, "code": "open-safety-failed"}
        return dataclass_replace(result, **changes)  # type: ignore[type-var]

    return run


def _nothing_applied_counts(result: Any) -> dict[str, Any]:
    """The fields of a refused byte-patch result that must read "nothing changed" (#871)."""

    changes: dict[str, Any] = {}
    if hasattr(result, "byte_identical"):
        changes["byte_identical"] = True
    for name in ("changed_parts", "normalized_parts"):
        if hasattr(result, name):
            changes[name] = ()
    for name in ("replacements", "layout_caches_removed"):
        if hasattr(result, name):
            changes[name] = 0
    if hasattr(result, "zip_method"):
        changes["zip_method"] = "none"
    applied = getattr(result, "applied", ())
    if applied:
        changes["applied"] = ()
        changes["discarded"] = (*getattr(result, "discarded", ()), *applied)
    transcript = getattr(result, "transcript", ())
    if any(isinstance(entry, Mapping) and entry.get("status") in ("applied", "would_apply") for entry in transcript):
        discarded_entries = tuple(
            {**entry, "status": "discarded"}
            for entry in transcript
            if isinstance(entry, Mapping) and entry.get("status") in ("applied", "would_apply")
        )
        changes["transcript"] = tuple(
            {**entry, "status": "discarded"}
            if isinstance(entry, Mapping) and entry.get("status") in ("applied", "would_apply")
            else entry
            for entry in transcript
        )
        if not hasattr(result, "applied") and hasattr(result, "discarded"):
            changes["discarded"] = (*getattr(result, "discarded", ()), *discarded_entries)
    return changes


def _warn_partial_apply(function: str, refused: int) -> None:
    """Say that a call that did not choose ``partial`` applied some ops and refused others."""

    import warnings

    warnings.warn(
        f"{function}: {refused} op(s) were refused and the rest were applied and written. "
        "In 8.0 partial=False (all or nothing) becomes the default; pass partial=True to keep "
        "applying the rest, or partial=False to apply nothing when one op is refused.",
        DeprecationWarning,
        stacklevel=4,  # this, the function, the gate wrapper, the caller
    )


@dataclass(frozen=True)
class _ParagraphSpan:
    index: int
    start: int
    end: int
    payload: bytes


@_gate_refusal_returns_the_source
def paragraph_patch(
    source: str | Path | bytes,
    patches: Sequence[ParagraphTextPatch | Mapping[str, Any]],
    *,
    output_path: str | Path | None = None,
) -> BytePreservingPatchResult:
    """Patch paragraph text through byte-offset splices.

    The supported surface is intentionally narrow: replace the text of existing
    section paragraphs by zero-based paragraph index. Unsupported edits are
    reported in ``skipped`` and never mutate the source bytes.

    Only the paragraph's own text and its own ``hp:linesegarray`` layout cache
    change: a table or text box inside it keeps its paragraphs, their text and
    their caches byte for byte. An archive holding one entry name twice is
    refused before anything is written (``save-duplicate-entry-names``), and so
    is an *output_path* that is an ``.hwp`` file already there
    (``hwp5-overwrite-existing``).
    """

    _refuse_hwp_output(output_path)
    normalized_patches = tuple(_normalize_patch(item) for item in patches)
    _refuse_invalid_text([patch.text for patch in normalized_patches], argument="patches")
    source_bytes = _read_source_bytes(source)
    if not normalized_patches:
        # The early return still hands the source to the save pipeline, so it has
        # to clear the same limits as the patching path below.
        with ZipFile(io.BytesIO(source_bytes), "r") as archive:
            guard_zip_file(archive)
            refuse_duplicate_entry_names(duplicate_entry_names(archive.infolist()))
        open_safety, visual_complete = _finalize(source_bytes, output_path, source=source)
        return BytePreservingPatchResult(
            data=source_bytes,
            applied=(),
            skipped=(),
            changed_parts=(),
            byte_identical=True,
            zip_method="none",
            open_safety=open_safety,
            visual_complete=visual_complete,
        )

    with ZipFile(io.BytesIO(source_bytes), "r") as archive:
        guard_zip_file(archive)
        refuse_duplicate_entry_names(duplicate_entry_names(archive.infolist()))
        parts = read_zip_members(archive)

    changed_parts: dict[str, bytes] = {}
    applied: list[PatchApplied] = []
    skipped: list[PatchSkipped] = []
    by_section: dict[str, list[ParagraphTextPatch]] = {}
    for patch in normalized_patches:
        by_section.setdefault(patch.section_path, []).append(patch)

    for section_path, section_patches in by_section.items():
        original_xml = parts.get(section_path)
        if original_xml is None:
            skipped.extend(
                PatchSkipped(section_path, patch.paragraph_index, "section part not found")
                for patch in section_patches
            )
            continue
        updated_xml, section_applied, section_skipped = _patch_section_xml(
            section_path,
            original_xml,
            section_patches,
        )
        applied.extend(section_applied)
        skipped.extend(section_skipped)
        if updated_xml != original_xml:
            changed_parts[section_path] = updated_xml

    if skipped:
        # All-or-nothing: one skip discards the whole set. Report the matched
        # edits as discarded rather than applied — nothing was applied.
        open_safety, visual_complete = _finalize(source_bytes, output_path, source=source)
        return BytePreservingPatchResult(
            data=source_bytes,
            applied=(),
            skipped=tuple(skipped),
            changed_parts=(),
            byte_identical=True,
            zip_method="skipped",
            open_safety=open_safety,
            visual_complete=visual_complete,
            discarded=tuple(applied),
            output_is_source_copy=visual_complete.output_path is not None,
        )

    if not changed_parts:
        open_safety, visual_complete = _finalize(source_bytes, output_path, source=source)
        return BytePreservingPatchResult(
            data=source_bytes,
            applied=tuple(applied),
            skipped=(),
            changed_parts=(),
            byte_identical=True,
            zip_method="none",
            open_safety=open_safety,
            visual_complete=visual_complete,
        )

    try:
        output = _patch_zip_entries(source_bytes, changed_parts)
        zip_method = "partial-local-record-copy"
    except ValueError:
        output = _rewrite_zip_entries(source_bytes, changed_parts)
        zip_method = "zipfile-rewrite-fallback"

    open_safety, visual_complete = _finalize(output, output_path, source=source)
    return BytePreservingPatchResult(
        data=output,
        applied=tuple(applied),
        skipped=(),
        changed_parts=tuple(changed_parts),
        byte_identical=output == source_bytes,
        zip_method=zip_method,
        open_safety=open_safety,
        visual_complete=visual_complete,
    )


def _refuse_hwp_output(output_path: str | Path | None) -> None:
    """What every byte patch asks of its *output_path* before it reads the source, a dry run included
    (:func:`hwpx.opc.package.judge_document_target`): an ``.hwp`` file already there is not written
    over, and a name that does not end in ``.hwpx`` (``out.txt``, a new ``out.hwp``) gets a warning
    that the file holds HWPX -- the bytes a patch writes are HWPX whatever the name says."""

    if output_path is None:
        return
    import warnings

    for message in judge_document_target(output_path, writes="hwpx"):
        warnings.warn(message, UserWarning, stacklevel=3)


def _read_source_bytes(source: str | Path | bytes) -> bytes:
    """The source's bytes, refused with a coded error when they are not a ZIP archive: an ``.hwp``
    (HWP 5.0) file gives ``open-hwp5-not-package``, an empty or other file its own
    ``open-*`` code (:class:`~hwpx.opc.package.HwpxArchiveError`, still a ``BadZipFile``). Through
    7.0.3 a byte patch of an ``.hwp`` raised ``zipfile``'s bare ``BadZipFile``."""

    data = source if isinstance(source, bytes) else Path(source).read_bytes()
    if not is_zipfile(io.BytesIO(data)):
        from .opc.package import HwpxPackage

        named = source if not isinstance(source, bytes) else io.BytesIO(data)
        raise HwpxPackage._not_an_archive(named, BadZipFile("File is not a zip file"))
    return data


def _written_texts(items: Sequence[object]) -> list[str]:
    """The text values a byte patch would write from *items* (cells, ops): ``text``, ``replace`` and each
    of ``texts``, in a mapping or as attributes."""

    found: list[str] = []
    for item in items:
        get = item.get if isinstance(item, Mapping) else (lambda key, _item=item: getattr(_item, key, None))
        for key in ("text", "replace"):
            value = get(key)
            if isinstance(value, str):
                found.append(value)
        many = get("texts")
        if isinstance(many, (list, tuple)):
            found.extend(value for value in many if isinstance(value, str))
    return found


def _refuse_invalid_text(texts: Sequence[object], *, argument: str) -> None:
    """Refuse, before anything is built, text a byte patch would write that XML cannot hold
    (``text-invalid-xml-character``); through 7.0.3 it surfaced as a bare ``ValueError`` from the gate's
    XML parser."""

    _refuse_invalid_xml_characters([text for text in texts if isinstance(text, str)], argument=argument)


def _finalize(
    payload: bytes,
    output_path: str | Path | None,
    *,
    source: str | Path | bytes,
) -> tuple[dict[str, Any], VisualCompleteReport]:
    """Funnel the produced bytes through the single SavePipeline (byte path).

    The lineseg-stripping ZIP-splice above is untouched; this performs only the
    open-safety gate + the (now atomic) write + the uniform ``VisualCompleteReport``,
    so the byte path no longer bypasses the gate (plan §2 Phase B, "zero bypass").

    *output_path* is written only when the gate passes, as :func:`replace_package_text`
    and the edit plan write theirs. Bytes that fail it are not written: the target keeps
    what it held (the source itself, for a patch in place), no file is made, and the
    ``open_safety`` returned says so -- ``ok`` is ``False`` and ``code`` is
    ``"open-safety-failed"``, beside the summary and detail of
    ``validate_editor_open_safety(...).to_dict()``. Through 7.0.1 the bytes were written
    whatever the verdict, so a patch in place could leave a file Hancom refuses to open.
    """

    # Every byte patch built on this module (body_patch, table_patch) ends here before it writes: an
    # archive holding one name twice is refused, as the document save refuses it. The payload holds the
    # source's names (a patch changes contents, never the entry list), so it answers for the source.
    with ZipFile(io.BytesIO(payload), "r") as archive:
        refuse_duplicate_entry_names(duplicate_entry_names(archive.infolist()))
    before = source if isinstance(source, (str, Path)) else None
    report = SavePipeline().run(
        payload,
        output_path=output_path,
        quality=QualityPolicy.transparent(),
        before=before,
        publish="on_pass",
        source_label="patch.paragraph_patch",
    )
    open_safety = report.open_safety.detail or {
        "ok": report.open_safety.ok,
        "summary": report.open_safety.summary,
    }
    if not report.ok:
        # The same code doc.save raises for the same verdict (SaveError, open-safety-failed).
        open_safety = {**open_safety, "ok": False, "code": "open-safety-failed"}
    return open_safety, report


def _normalize_patch(item: ParagraphTextPatch | Mapping[str, Any]) -> ParagraphTextPatch:
    if isinstance(item, ParagraphTextPatch):
        return item
    section_path = str(item.get("section_path") or item.get("sectionPath") or "Contents/section0.xml")
    paragraph_index = item.get("paragraph_index", item.get("paragraphIndex"))
    if paragraph_index is None:
        raise ValueError("paragraph patch requires paragraph_index/paragraphIndex")
    text = item.get("text")
    if text is None:
        raise ValueError("paragraph patch requires text")
    return ParagraphTextPatch(
        section_path=section_path,
        paragraph_index=int(paragraph_index),
        text=str(text),
    )


def _paragraph_spans(section_xml: bytes) -> list[_ParagraphSpan]:
    return [
        _ParagraphSpan(index=index, start=match.start(), end=match.end(), payload=match.group(0))
        for index, match in enumerate(_PARAGRAPH_RE.finditer(section_xml))
    ]


def _strip_paragraph_layout_cache(paragraph: bytes, scope: Mapping[str, str] | None = None) -> bytes:
    """Remove a paragraph's ``<hp:linesegarray>`` layout cache.

    Run after a text splice: the cached line geometry describes the *old* text, so
    leaving it in place makes Hangul lay the new text onto stale line slots and
    overlap (글자 겹침). Stripping it forces a recompute on open. *scope* is the
    namespace declarations in force where *paragraph* sits (see
    :func:`_layout_cache_spans`); only the paragraph namespace's element goes.
    """

    spans = _layout_cache_spans(paragraph.decode("latin-1"), scope=scope)
    return _apply_edits(paragraph, [(start, end, b"") for start, end in spans]) if spans else paragraph


_MARKUP_BYTES_RE = re.compile(_MARKUP_PATTERN.encode("ascii"), re.DOTALL)
_TAG_NAME_BYTES_RE = re.compile(rb"<(/?)([^\s/>]+)")


def _paragraph_extent(section_xml: bytes, start: int) -> tuple[int, list[tuple[int, int]]] | None:
    """Where the paragraph that opens at *start* ends, and the spans of the paragraphs nested in it
    (table cells, text boxes) -- ``None`` when it never closes.

    ``_PARAGRAPH_RE`` finds a paragraph's start, but its match stops at the first ``</p>``, which for a
    paragraph holding a table is a cell's. The element is followed to its own end here.
    """

    depth = 0
    nested: list[tuple[int, int]] = []
    nested_start: int | None = None
    for markup in _MARKUP_BYTES_RE.finditer(section_xml, start):
        token = markup.group(0)
        if token.startswith((b"<!", b"<?")):
            continue
        name = _TAG_NAME_BYTES_RE.match(token)
        if name is None or name.group(2).rpartition(b":")[2] != b"p":
            continue
        if name.group(1):
            depth -= 1
            if depth == 1 and nested_start is not None:
                nested.append((nested_start, markup.end()))
                nested_start = None
            if depth == 0:
                return markup.end(), nested
        elif token.endswith(b"/>"):
            if depth == 0:
                return markup.end(), nested
            if depth == 1:
                nested.append((markup.start(), markup.end()))
        else:
            depth += 1
            if depth == 2:
                nested_start = markup.start()
    return None


def _own_paragraph_edits(
    paragraph: bytes,
    nested: Sequence[tuple[int, int]],
    replacement_text: str,
    scope: Mapping[str, str] | None = None,
) -> tuple[list[tuple[int, int, bytes]], str] | None:
    """The splices that make *replacement_text* a paragraph's own text and drop its own layout cache.

    *nested* are the spans (relative to *paragraph*) of the paragraphs inside it; their text, runs and
    caches are not the paragraph's and are left as they are. ``None`` when the paragraph has no run of
    its own to hold text. The second value is the paragraph's own text before the edit. *scope* is the
    namespace declarations in force where the paragraph sits.
    """

    def own(match: re.Match[bytes]) -> bool:
        return not any(start <= match.start() < end for start, end in nested)

    edits: list[tuple[int, int, bytes]] = []
    text_matches = [match for match in _TEXT_RE.finditer(paragraph) if own(match)]
    if text_matches:
        original_text = "".join(
            html.unescape(match.group("text").decode("utf-8", "replace"))
            for match in text_matches
        )
        first = text_matches[0]
        edits.append(
            (first.start("text"), first.end("text"), _escaped_text(replacement_text, first.group("prefix")))
        )
        edits.extend((match.start("text"), match.end("text"), b"") for match in text_matches[1:])
    else:
        original_text = ""
        self_closing_text = next((m for m in _SELF_CLOSING_TEXT_RE.finditer(paragraph) if own(m)), None)
        self_closing_run = next((m for m in _SELF_CLOSING_RUN_RE.finditer(paragraph) if own(m)), None)
        run_open = next((m for m in _RUN_OPEN_RE.finditer(paragraph) if own(m)), None)
        if self_closing_text is not None:
            prefix = self_closing_text.group("prefix")
            tag = prefix + b"t"
            edits.append(
                (
                    self_closing_text.start(),
                    self_closing_text.end(),
                    b"<" + tag + self_closing_text.group("attrs").rstrip() + b">"
                    + _escaped_text(replacement_text, prefix) + b"</" + tag + b">",
                )
            )
        elif self_closing_run is not None:
            prefix = self_closing_run.group("prefix")
            run_tag, text_tag = prefix + b"run", prefix + b"t"
            edits.append(
                (
                    self_closing_run.start(),
                    self_closing_run.end(),
                    b"<" + run_tag + self_closing_run.group("attrs").rstrip() + b"><" + text_tag + b">"
                    + _escaped_text(replacement_text, prefix) + b"</" + text_tag + b"></" + run_tag + b">",
                )
            )
        elif run_open is not None:
            prefix = run_open.group("prefix")
            text_tag = prefix + b"t"
            edits.append(
                (
                    run_open.end(),
                    run_open.end(),
                    b"<" + text_tag + b">" + _escaped_text(replacement_text, prefix) + b"</" + text_tag + b">",
                )
            )
        else:
            return None
    # The paragraph's own cache describes its old text (글자 겹침 if kept); a nested paragraph's
    # cache describes text this edit does not touch.
    edits.extend(
        (start, stop, b"")
        for start, stop in _layout_cache_spans(paragraph.decode("latin-1"), scope=scope)
        if not any(low <= start < high for low, high in nested)
    )
    return edits, original_text


def _patch_section_xml(
    section_path: str,
    section_xml: bytes,
    patches: Sequence[ParagraphTextPatch],
) -> tuple[bytes, list[PatchApplied], list[PatchSkipped]]:
    spans = {span.index: span for span in _paragraph_spans(section_xml)}
    scope = _root_namespace_scope(section_xml)
    edits: list[tuple[int, int, bytes]] = []
    applied: list[PatchApplied] = []
    skipped: list[PatchSkipped] = []
    seen_indices: set[int] = set()

    for patch in patches:
        if patch.paragraph_index in seen_indices:
            skipped.append(
                PatchSkipped(section_path, patch.paragraph_index, "duplicate paragraph_index in section")
            )
            continue
        seen_indices.add(patch.paragraph_index)
        span = spans.get(patch.paragraph_index)
        if span is None:
            skipped.append(PatchSkipped(section_path, patch.paragraph_index, "paragraph index not found"))
            continue
        extent = _paragraph_extent(section_xml, span.start)
        if extent is None:
            skipped.append(PatchSkipped(section_path, patch.paragraph_index, "paragraph does not close"))
            continue
        end, nested = extent
        paragraph = section_xml[span.start:end]
        own = _own_paragraph_edits(
            paragraph, [(start - span.start, stop - span.start) for start, stop in nested], patch.text, scope
        )
        if own is None:
            skipped.append(
                PatchSkipped(section_path, patch.paragraph_index, "paragraph has no patchable hp:run")
            )
            continue
        paragraph_edits, original_text = own
        if nested and not original_text:
            # The index's chunk (paragraph_chunks) stops at the first nested paragraph's end, so it shows
            # a cell's text; the paragraph itself only holds the table or text box. Writing here would put
            # new text above the table, not into the cell the caller read (#903).
            skipped.append(
                PatchSkipped(
                    section_path,
                    patch.paragraph_index,
                    "paragraph holds a table or text box and has no text of its own; "
                    "patch its cells with hwpx.table_patch",
                )
            )
            continue
        if original_text == patch.text:
            continue
        # Only the paragraph's own text and its own <hp:linesegarray> change, so Hangul recomputes the
        # line layout for the new text; paragraphs nested in it (table cells) keep their bytes.
        edits.extend((span.start + start, span.start + stop, data) for start, stop, data in paragraph_edits)
        applied.append(
            PatchApplied(
                section_path=section_path,
                paragraph_index=patch.paragraph_index,
                original_text=original_text,
                replacement_text=patch.text,
            )
        )

    if skipped or not edits:
        return section_xml, applied, skipped
    return _apply_edits(section_xml, edits), applied, skipped


#: A tab, or a line break typed as "\n", "\r\n" or "\r".
_TEXT_MARK_SPLIT_RE = re.compile(r"(\t|\r\n|\r|\n)")


def _escaped_text(text: str, prefix: bytes) -> bytes:
    """*text* escaped for ``hp:t``, each tab written as an ``hp:tab`` element and
    each line break as an ``hp:lineBreak``, the way Hancom writes them.

    Hancom reads a tab only as that element; a raw tab character inside
    ``hp:t`` keeps it laying the paragraph out forever.
    """

    tab, line_break = b"<" + prefix + b"tab/>", b"<" + prefix + b"lineBreak/>"
    return b"".join(
        (tab if part == "\t" else line_break) if index % 2 else html.escape(part, quote=False).encode("utf-8")
        for index, part in enumerate(_TEXT_MARK_SPLIT_RE.split(text))
    )


def _text_edit_for_paragraph(paragraph: bytes, replacement_text: str) -> tuple[int, int, bytes, str] | None:
    text_matches = list(_TEXT_RE.finditer(paragraph))
    if text_matches:
        original_text = "".join(
            html.unescape(match.group("text").decode("utf-8", "replace"))
            for match in text_matches
        )
        first = text_matches[0]
        escaped = _escaped_text(replacement_text, first.group("prefix"))
        edits = [(first.start("text"), first.end("text"), escaped)]
        edits.extend((match.start("text"), match.end("text"), b"") for match in text_matches[1:])
        updated = _apply_edits(paragraph, edits)
        return 0, len(paragraph), updated, original_text

    self_closing_text = _SELF_CLOSING_TEXT_RE.search(paragraph)
    if self_closing_text is not None:
        prefix = self_closing_text.group("prefix")
        attrs = self_closing_text.group("attrs").rstrip()
        tag = prefix + b"t"
        escaped = _escaped_text(replacement_text, prefix)
        replacement = b"<" + tag + attrs + b">" + escaped + b"</" + tag + b">"
        return self_closing_text.start(), self_closing_text.end(), replacement, ""

    self_closing_run = _SELF_CLOSING_RUN_RE.search(paragraph)
    if self_closing_run is not None:
        prefix = self_closing_run.group("prefix")
        attrs = self_closing_run.group("attrs").rstrip()
        run_tag = prefix + b"run"
        text_tag = prefix + b"t"
        escaped = _escaped_text(replacement_text, prefix)
        replacement = (
            b"<"
            + run_tag
            + attrs
            + b"><"
            + text_tag
            + b">"
            + escaped
            + b"</"
            + text_tag
            + b"></"
            + run_tag
            + b">"
        )
        return self_closing_run.start(), self_closing_run.end(), replacement, ""

    run_open = _RUN_OPEN_RE.search(paragraph)
    if run_open is None:
        return None
    prefix = run_open.group("prefix")
    text_tag = prefix + b"t"
    insertion = b"<" + text_tag + b">" + _escaped_text(replacement_text, prefix) + b"</" + text_tag + b">"
    return run_open.end(), run_open.end(), insertion, ""


def _apply_edits(payload: bytes, edits: Sequence[tuple[int, int, bytes]]) -> bytes:
    result = bytearray()
    cursor = 0
    for start, end, replacement in sorted(edits, key=lambda item: item[0]):
        if start < cursor:
            raise ValueError("overlapping byte edits are not supported")
        result.extend(payload[cursor:start])
        result.extend(replacement)
        cursor = end
    result.extend(payload[cursor:])
    return bytes(result)


def _rewrite_zip_entries(source: bytes, replacements: Mapping[str, bytes]) -> bytes:
    """Write every entry of *source* again with ``zipfile``, *replacements* in place of their contents.

    The way out for an archive whose records cannot be moved one by one (ZIP64, bytes before the first
    record, ...). What the file says is kept all the same: each entry's ZipInfo (compression ``mimetype``
    included), the central directory's order, the order the records lie in, and the archive comment. An
    archive holding one name twice is refused (``save-duplicate-entry-names``): a replacement by name
    would land on every entry of that name."""

    from .opc.zip_records import ZipRecordsUnsupported, lay_out_records

    buffer = io.BytesIO()
    with ZipFile(io.BytesIO(source), "r") as src:
        # Also reached directly by the public rewrite_package_parts(), so the
        # entry-count, total-size and ratio limits have to be applied here too.
        guard_zip_file(src)
        infos = src.infolist()
        refuse_duplicate_entry_names(duplicate_entry_names(infos))
        # Read before writing: writestr() changes the ZipInfo it is given.
        physical = [info.filename for info in sorted(infos, key=lambda info: info.header_offset)]
        with ZipFile(buffer, "w") as dst:
            total_uncompressed = 0
            for info in infos:
                if info.filename in replacements:
                    payload = replacements[info.filename]
                else:
                    remaining = _security.MAX_ZIP_TOTAL_UNCOMPRESSED_BYTES - total_uncompressed
                    if remaining < 0:
                        raise HwpxSecurityError(
                            "ZIP archive exceeds total uncompressed size limit: "
                            f"{total_uncompressed} > {_security.MAX_ZIP_TOTAL_UNCOMPRESSED_BYTES}"
                        )
                    member_limit = min(_security.MAX_ZIP_MEMBER_BYTES, remaining)
                    try:
                        payload = read_member(src, info, limit=member_limit)
                    except HwpxSecurityError:
                        if remaining < _security.MAX_ZIP_MEMBER_BYTES:
                            raise HwpxSecurityError(
                                "ZIP archive exceeds total uncompressed size limit: "
                                f">{_security.MAX_ZIP_TOTAL_UNCOMPRESSED_BYTES}"
                            ) from None
                        raise
                    total_uncompressed += len(payload)
                    if total_uncompressed > _security.MAX_ZIP_TOTAL_UNCOMPRESSED_BYTES:
                        raise HwpxSecurityError(
                            "ZIP archive exceeds total uncompressed size limit: "
                            f"{total_uncompressed} > {_security.MAX_ZIP_TOTAL_UNCOMPRESSED_BYTES}"
                        )
                dst.writestr(info, payload)
            dst.comment = src.comment
    written = buffer.getvalue()
    try:
        return lay_out_records(written, physical)
    except ZipRecordsUnsupported:
        return written


def paragraph_chunks(section: bytes) -> list[bytes]:
    """Return paragraph XML chunks in document order, including nested cells.

    The list index is the ``paragraph_index`` :func:`paragraph_patch` takes. It is not the body
    paragraph count: a paragraph holding a table or text box has one chunk that runs from its start to
    the end of the first paragraph nested in it (so it shows that paragraph's text too), and each further
    nested paragraph has its own. To address body paragraphs use :mod:`hwpx.body_patch`
    (``direct_paragraph_spans``); to address table cells use :mod:`hwpx.table_patch`.
    """

    return [match.group(0) for match in _PARAGRAPH_RE.finditer(section)]


def rewrite_package_parts(
    source: bytes,
    replacements: Mapping[str, bytes],
) -> bytes:
    """Rewrite selected ZIP members while preserving names and ZipInfo metadata.

    This is the explicit whole-package fallback for callers that already own
    complete replacement member bytes. Prefer higher-level patch APIs when a
    byte-splice contract is available. Every entry is compressed again; the
    entries' ZipInfo, both entry orders and the archive comment stay. An archive
    holding one name twice is refused (``save-duplicate-entry-names``).
    """

    return _rewrite_zip_entries(source, replacements)


_MARKUP_RE = re.compile(_MARKUP_PATTERN, re.DOTALL)
_XML_REFERENCE_RE = re.compile(r"&(#x[0-9A-Fa-f]+|#[0-9]+|lt|gt|amp|quot|apos);")
_XML_ENTITIES = {"lt": "<", "gt": ">", "amp": "&", "quot": '"', "apos": "'"}
_TAG_NAME_RE = re.compile(r"<(/?)([^\s/>]+)")
#: One attribute of a start tag. Walking a tag attribute by attribute keeps an
#: ``xmlns`` that only appears inside another attribute's value from counting.
_ATTRIBUTE_RE = re.compile(r"""\s+([^\s=/>]+)\s*=\s*(?:"([^"]*)"|'([^']*)')""")
_PARAGRAPH_NAMESPACES = frozenset(NAMESPACE_URIS["paragraph"].values())


@dataclass(frozen=True)
class PackageTextReplaceResult:
    """What :func:`replace_package_text` changed, and whether the output may be written."""

    data: bytes
    #: Every ZIP entry of the package, in order.
    entries: tuple[str, ...]
    scanned_parts: tuple[str, ...]
    changed_parts: tuple[str, ...]
    #: Scanned parts left untouched because they are not UTF-8.
    undecodable_parts: tuple[str, ...]
    replacements: int
    layout_caches_removed: int
    byte_identical: bool
    zip_method: str
    open_safety: dict[str, Any]
    visual_complete: VisualCompleteReport | None = None
    #: Where the output was written; ``None`` when no path was given or the gate failed.
    output_path: str | None = None

    @property
    def ok(self) -> bool:
        return bool(self.open_safety.get("ok"))

    def to_dict(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "entries": list(self.entries),
            "scannedParts": list(self.scanned_parts),
            "changedParts": list(self.changed_parts),
            "undecodableParts": list(self.undecodable_parts),
            "replacements": self.replacements,
            "layoutCachesRemoved": self.layout_caches_removed,
            "byteIdentical": self.byte_identical,
            "zipMethod": self.zip_method,
            "openSafety": self.open_safety,
            "visualComplete": (
                None if self.visual_complete is None else self.visual_complete.to_dict()
            ),
            "outputPath": self.output_path,
        }

    def as_mutation_report(self, *, source: bytes | str | Path | None = None) -> MutationReport:
        """Project this result onto the ``hwpx.mutation-report/v1`` spine, as
        :meth:`BytePreservingPatchResult.as_mutation_report` does.

        Pass the original *source* to get real changed-part ranges and a
        measured preservation summary; without it ranges are ``None``.
        """

        visual = (
            visual_value_from_status(self.visual_complete.visual_complete_status)
            if self.visual_complete is not None
            else "not_performed"
        )
        return project_byte_splice(
            data=self.data,
            changed_part_names=self.changed_parts,
            byte_identical=self.byte_identical,
            open_safety=self.open_safety,
            visual=visual,
            source=source,
        )


def _unescape_xml_text(text: str) -> str:
    def resolve(match: re.Match[str]) -> str:
        name = match.group(1)
        if name.startswith("#x"):
            return chr(int(name[2:], 16))
        if name.startswith("#"):
            return chr(int(name[1:]))
        return _XML_ENTITIES[name]

    return _XML_REFERENCE_RE.sub(resolve, text)


def _escape_xml_text(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


#: Stand-ins for a line break and a tab that come from a replacement value while the text is replaced:
#: both are characters XML 1.0 does not allow (values holding them are refused first), so neither can
#: come from the document's own text.
_VALUE_LINE_BREAK = "\x00"
_VALUE_TAB = "\x01"
_VALUE_LINE_BREAK_RE = re.compile(r"\r\n|\r|\n")


def _value_marks(value: str) -> str:
    """*value* with each line break and tab replaced by its stand-in."""

    return _VALUE_LINE_BREAK_RE.sub(_VALUE_LINE_BREAK, value).replace("\t", _VALUE_TAB)


def _replace_in_text_nodes(xml: str, replacements: Mapping[str, str]) -> tuple[str, int, list[int]]:
    """Replace inside character data only; tags, attributes, comments and CDATA stay as they are.

    Returns the new text, the number of replacements, and where in the new text each changed run of
    character data starts (so the caller can tell which paragraph's text changed).

    A line break or a tab in a value goes in as Hancom writes it when the text sits in a paragraph's
    text element (``hp:t``): an ``hp:lineBreak`` or ``hp:tab`` element of that ``t``'s prefix. A raw
    newline inside ``hp:t`` is not a line break to Hancom, and a raw tab keeps it laying the paragraph
    out. Anywhere else (metadata, a field's parameters) there is no element for a line break, so a
    value with one that lands there is refused (``package-text-line-break-outside-paragraph``) before
    anything is written; a tab there stays a tab character, as before.
    """

    marked = {old: _value_marks(new) for old, new in replacements.items()}
    pieces: list[str] = []
    changed_at: list[int] = []
    written = 0
    count = 0
    cursor = 0
    # One entry per open element: its namespace declarations, its prefix and whether it is a paragraph's
    # text element (``t`` in the paragraph namespace).
    open_elements: list[tuple[dict[str, str], str, bool]] = []
    for markup in (*_MARKUP_RE.finditer(xml), None):
        end = len(xml) if markup is None else markup.start()
        segment = xml[cursor:end]
        if segment:
            text = _unescape_xml_text(segment)
            replaced = text
            for old, new in marked.items():
                hits = replaced.count(old)
                if hits:
                    replaced = replaced.replace(old, new)
                    count += hits
            if replaced == text:
                piece = segment
            else:
                piece = _escape_xml_text(replaced)
                in_text = bool(open_elements) and open_elements[-1][2]
                if in_text:
                    prefix = open_elements[-1][1]
                    tag = prefix + ":" if prefix else ""
                    piece = piece.replace(_VALUE_LINE_BREAK, f"<{tag}lineBreak/>").replace(_VALUE_TAB, f"<{tag}tab/>")
                elif _VALUE_LINE_BREAK in piece:
                    _refuse_line_break_outside_paragraph(open_elements[-1][1] if open_elements else "")
                else:
                    piece = piece.replace(_VALUE_TAB, "\t")
            if piece != segment:
                changed_at.append(written)
            pieces.append(piece)
            written += len(piece)
        if markup is None:
            break
        token = markup.group(0)
        pieces.append(token)
        written += len(token)
        cursor = markup.end()
        name = _TAG_NAME_RE.match(token)
        if name is None or token.startswith(("<!", "<?")):
            continue
        if name.group(1):
            if open_elements:
                open_elements.pop()
            continue
        if token.endswith("/>"):
            continue
        declared = _namespace_declarations(token, name.end())
        prefix, _, local = name.group(2).rpartition(":")
        uri = declared.get(prefix)
        if uri is None:
            uri = next((scope[prefix] for scope, _p, _t in reversed(open_elements) if prefix in scope), None)
        if uri is None:
            uri = _FALLBACK_SCOPE.get(prefix)
        open_elements.append((declared, prefix, local == "t" and uri in _PARAGRAPH_NAMESPACES))
    return "".join(pieces), count, changed_at


def _refuse_line_break_outside_paragraph(element: str) -> None:
    from .errors import HwpxValueError

    raise HwpxValueError(
        "a replacement value holds a line break, and the text it replaces is not paragraph text "
        "(there is no line break element there); nothing was written",
        code="package-text-line-break-outside-paragraph",
        context={"elementPrefix": element},
        suggestion=(
            "Give that key a value without line breaks, or replace the paragraph text with "
            "paragraph_patch / doc.text.replace, where a line break becomes an hp:lineBreak."
        ),
    )


def _refuse_invalid_xml_characters(values: Mapping[str, str] | Sequence[str], *, argument: str) -> None:
    """Refuse text holding a character XML 1.0 does not allow (U+0000-U+0008, U+000B, U+000C, U+000E-U+001F,
    U+D800-U+DFFF, U+FFFE, U+FFFF) before anything is built: written into a part it makes the XML unreadable."""

    from .errors import HwpxValueError

    for value in values:
        found = _INVALID_XML_CHARACTER_RE.search(value)
        if found is not None:
            raise HwpxValueError(
                f"{argument} holds the character U+{ord(found.group(0)):04X}, which XML cannot hold; "
                "nothing was written",
                code="text-invalid-xml-character",
                context={"argument": argument, "character": f"U+{ord(found.group(0)):04X}", "at": found.start()},
                suggestion="Remove control characters from the text (a tab and a line break are allowed).",
            )


#: Characters XML 1.0 does not allow in text (a tab, a line feed and a carriage return are allowed).
_INVALID_XML_CHARACTER_RE = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]")


def _namespace_declarations(tag: str, start: int) -> dict[str, str]:
    """The ``xmlns`` / ``xmlns:prefix`` attributes of a start *tag*, read from *start*."""

    declared: dict[str, str] = {}
    attribute = _ATTRIBUTE_RE.match(tag, start)
    while attribute is not None:
        name, double, single = attribute.groups()
        if name == "xmlns" or name.startswith("xmlns:"):
            declared[name[6:]] = _unescape_xml_text(double if double is not None else single)
        attribute = _ATTRIBUTE_RE.match(tag, attribute.end())
    return declared


#: The prefix Hangul writes for the paragraph namespace -- what an undeclared ``hp:`` in a cut-out
#: paragraph means when the caller has no declarations to pass.
_FALLBACK_SCOPE = {"hp": NAMESPACE_URIS["paragraph"]["2011"]}


def _root_namespace_scope(xml: str | bytes) -> dict[str, str]:
    """The namespace declarations of the first element of *xml* (a part's root element).

    Hangul declares every prefix on the root, so this is the scope a paragraph cut out of the part
    sits in.
    """

    text = xml.decode("latin-1") if isinstance(xml, bytes) else xml
    for markup in _MARKUP_RE.finditer(text):
        token = markup.group(0)
        if token.startswith(("<!", "<?", "</")):
            continue
        name = _TAG_NAME_RE.match(token)
        if name is not None:
            return _namespace_declarations(token, name.end())
    return {}


def _layout_cache_spans(
    xml: str, start: int = 0, end: int | None = None, *, scope: Mapping[str, str] | None = None
) -> list[tuple[int, int]]:
    """Where the paragraph namespace's ``linesegarray`` elements sit in ``xml[start:end]``.

    Walks markup tokens, so text that only looks like the element -- inside a comment, CDATA, a
    processing instruction or an attribute value -- is never matched. A prefix resolves through the
    ``xmlns`` declarations inside the span, then *scope* (the declarations in force at *start*), then
    the standard ``hp`` prefix; a ``linesegarray`` of any other namespace stays, and so does one that
    never closes. Byte input is passed decoded as Latin-1, which keeps offsets equal to byte offsets.
    """

    inherited = {**_FALLBACK_SCOPE, **(scope or {})}
    scopes: list[dict[str, str]] = []
    spans: list[tuple[int, int]] = []
    cut_start: int | None = None
    cut_depth = 0
    for markup in _MARKUP_RE.finditer(xml, start, len(xml) if end is None else end):
        token = markup.group(0)
        if token.startswith(("<!", "<?")):
            continue
        name = _TAG_NAME_RE.match(token)
        if name is None:
            continue
        if name.group(1):
            if scopes:
                scopes.pop()
            if cut_start is not None and len(scopes) == cut_depth:
                spans.append((cut_start, markup.end()))
                cut_start = None
            continue
        declared = _namespace_declarations(token, name.end())
        self_closing = token.endswith("/>")
        prefix, _, local = name.group(2).rpartition(":")
        if cut_start is None and local == "linesegarray":
            uri = next((found[prefix] for found in (declared, *reversed(scopes)) if prefix in found), None)
            if (inherited.get(prefix) if uri is None else uri) in _PARAGRAPH_NAMESPACES:
                if self_closing:
                    spans.append((markup.start(), markup.end()))
                    continue
                cut_start, cut_depth = markup.start(), len(scopes)
        if not self_closing:
            scopes.append(declared)
    return spans


def _strip_layout_caches(xml: str, changed_at: Sequence[int]) -> tuple[str, int]:
    """Cut the ``linesegarray`` layout cache of each paragraph whose own text changed.

    *changed_at* are the offsets in *xml* where changed character data starts. Text belongs to the
    innermost paragraph (``p`` in the paragraph namespace) around it, so a paragraph whose words changed
    loses its cache and a table-cell paragraph inside it, whose words did not, keeps its own -- and the
    other way round. Walks the same markup tokens as :func:`_replace_in_text_nodes`, so text that only
    looks like the element -- inside CDATA, a comment, a processing instruction or an attribute value --
    is never matched. Prefixes resolve through the ``xmlns`` declarations in scope. Bytes outside the
    removed elements stay as they are; an element that never closes is left alone.
    """

    # (cache start, cache end, start of the paragraph that holds it)
    caches: list[tuple[int, int, int | None]] = []
    changed_paragraphs: set[int] = set()
    pending = sorted(changed_at)
    next_change = 0
    # One entry per open element: the namespace declarations it adds, and its start when it is a paragraph.
    scopes: list[tuple[dict[str, str], int | None]] = []
    paragraphs: list[int] = []  # starts of the open paragraphs, innermost last
    cut_start: int | None = None
    cut_depth = 0
    cut_owner: int | None = None

    def resolve(prefix: str, declared: dict[str, str]) -> str | None:
        uri = declared.get(prefix)
        if uri is None:
            uri = next((scope[prefix] for scope, _ in reversed(scopes) if prefix in scope), None)
        return uri

    for markup in _MARKUP_RE.finditer(xml):
        # Changed text before this token belongs to the innermost open paragraph.
        while next_change < len(pending) and pending[next_change] < markup.start():
            if paragraphs:
                changed_paragraphs.add(paragraphs[-1])
            next_change += 1
        token = markup.group(0)
        name = _TAG_NAME_RE.match(token)
        if name is None or token.startswith(("<!", "<?")):
            continue
        if name.group(1):
            if scopes:
                _, paragraph_start = scopes.pop()
                if paragraph_start is not None and paragraphs:
                    paragraphs.pop()
            if cut_start is not None and len(scopes) == cut_depth:
                caches.append((cut_start, markup.end(), cut_owner))
                cut_start = None
            continue
        declared = _namespace_declarations(token, name.end())
        self_closing = token.endswith("/>")
        prefix, _, local = name.group(2).rpartition(":")
        in_paragraph_namespace = resolve(prefix, declared) in _PARAGRAPH_NAMESPACES
        if cut_start is None and local.lower() == "linesegarray" and in_paragraph_namespace:
            owner = paragraphs[-1] if paragraphs else None
            if self_closing:
                caches.append((markup.start(), markup.end(), owner))
                continue
            cut_start, cut_depth, cut_owner = markup.start(), len(scopes), owner
        if not self_closing:
            is_paragraph = local == "p" and in_paragraph_namespace
            scopes.append((declared, markup.start() if is_paragraph else None))
            if is_paragraph:
                paragraphs.append(markup.start())

    spans = [(start, end) for start, end, owner in caches if owner is not None and owner in changed_paragraphs]
    if not spans:
        return xml, 0
    pieces: list[str] = []
    cursor = 0
    for start, end in spans:
        pieces.append(xml[cursor:start])
        cursor = end
    pieces.append(xml[cursor:])
    return "".join(pieces), len(spans)


def _gate_and_publish(
    payload: bytes,
    output_path: str | Path | None,
    *,
    source: str | Path | bytes,
    source_label: str,
) -> tuple[dict[str, Any], VisualCompleteReport | None]:
    """Run the open-safety gate and write *output_path* only when it passes.

    A package the gate cannot even parse counts as failing it: nothing is
    written and the reason is the open-safety summary.
    """

    try:
        report = SavePipeline().run(
            payload,
            output_path=output_path,
            quality=QualityPolicy.transparent(),
            before=source if isinstance(source, (str, Path)) else None,
            publish="on_pass",
            source_label=source_label,
        )
    except ValueError as exc:
        return {"ok": False, "summary": str(exc), "code": "open-safety-failed"}, None
    open_safety = report.open_safety.detail or {
        "ok": report.open_safety.ok,
        "summary": report.open_safety.summary,
    }
    if not report.ok:
        # The code _finalize and doc.save give for the same verdict (#871).
        open_safety = {**open_safety, "ok": False, "code": "open-safety-failed"}
    return open_safety, report


@_gate_refusal_returns_the_source
def replace_package_text(
    source: str | Path | bytes,
    replacements: Mapping[str, str],
    *,
    output_path: str | Path | None = None,
    part_suffixes: Sequence[str] = (".xml", ".hpf"),
) -> PackageTextReplaceResult:
    """Replace plain text in the character data of the XML parts of a package.

    For template placeholders that may sit anywhere in the package: body,
    table cells, headers and footers, and ``content.hpf`` metadata. Each part
    whose name ends with one of *part_suffixes* (case-insensitive) is read as
    UTF-8 and only its character data is searched — element and attribute
    names, attribute values, comments and CDATA are not. Keys and values are
    plain text: ``&`` or ``<`` in them is escaped on the way in. A key split
    across elements (two runs, say) is not found. *replacements* apply in
    order, each to the text the previous one left.

    A line break (``"\\n"``, ``"\\r\\n"`` or ``"\\r"``) or a tab in a value goes into a
    paragraph's text (``hp:t``) as an ``hp:lineBreak`` / ``hp:tab`` element, the way
    Hancom writes them (through 7.0.3 it was written as a raw character, which Hancom
    does not break on). A value with a line break that would land anywhere else
    (``content.hpf`` metadata, a field parameter) is refused before anything is
    written: :class:`~hwpx.errors.HwpxValueError`
    ``package-text-line-break-outside-paragraph``. A key or value holding a character
    XML cannot hold (U+0001, say) is refused the same way (``text-invalid-xml-character``).

    Each paragraph whose own text changed loses its ``hp:linesegarray`` layout
    cache, so Hangul lays out the new text again instead of drawing it into
    stale line slots. Text belongs to the innermost paragraph around it: a
    table-cell paragraph inside a changed paragraph keeps its cache when its
    own text did not change, and the other way round. Look-alike text in
    CDATA, comments, processing instructions or attribute values is never
    taken for the element. Everything else -- other paragraphs, other parts,
    ZIP entries -- keeps its bytes. An archive holding one entry name twice
    is refused before anything is written (``save-duplicate-entry-names``):
    a replacement by name would land on every entry of that name. The output goes
    through the open-safety gate; *output_path* is written atomically only
    when the gate passes (``ok``), and otherwise left as it was.
    """

    if any(not old for old in replacements):
        from .errors import HwpxValueError

        raise HwpxValueError(
            "replacement key must not be empty",
            code="package-text-replacement-key-empty",
            suggestion="Drop the empty key; every key is text to find.",
        )
    _refuse_invalid_xml_characters([*replacements, *replacements.values()], argument="replacements")
    _refuse_hwp_output(output_path)
    source_bytes = _read_source_bytes(source)
    suffixes = tuple(suffix.lower() for suffix in part_suffixes)
    with ZipFile(io.BytesIO(source_bytes), "r") as archive:
        guard_zip_file(archive)
        refuse_duplicate_entry_names(duplicate_entry_names(archive.infolist()))
        entries = tuple(info.filename for info in archive.infolist())
        names = [
            info.filename
            for info in archive.infolist()
            if not info.is_dir() and info.filename.lower().endswith(suffixes)
        ]
        parts = read_zip_members(archive, names=names)

    changed: dict[str, bytes] = {}
    undecodable: list[str] = []
    total = 0
    caches_removed = 0
    for name in names:
        try:
            xml = parts[name].decode("utf-8")
        except UnicodeDecodeError:
            undecodable.append(name)
            continue
        replaced, count, changed_at = _replace_in_text_nodes(xml, replacements)
        if not count or replaced == xml:
            continue
        replaced, removed = _strip_layout_caches(replaced, changed_at)
        changed[name] = replaced.encode("utf-8")
        total += count
        caches_removed += removed

    if changed:
        try:
            output = _patch_zip_entries(source_bytes, changed)
            zip_method = "partial-local-record-copy"
        except ValueError:
            output = _rewrite_zip_entries(source_bytes, changed)
            zip_method = "zipfile-rewrite-fallback"
    else:
        output, zip_method = source_bytes, "none"

    open_safety, report = _gate_and_publish(
        output, output_path, source=source, source_label="patch.replace_package_text"
    )
    return PackageTextReplaceResult(
        data=output,
        entries=entries,
        scanned_parts=tuple(names),
        changed_parts=tuple(changed),
        undecodable_parts=tuple(undecodable),
        replacements=total,
        layout_caches_removed=caches_removed,
        byte_identical=output == source_bytes,
        zip_method=zip_method,
        open_safety=open_safety,
        visual_complete=report,
        output_path=None if report is None else report.output_path,
    )


def _patch_zip_entries(source: bytes, replacements: Mapping[str, bytes]) -> bytes:
    """Replace the content of *replacements*' entries; every other entry keeps its local record byte for byte.

    Written through :func:`hwpx.opc.zip_records.assemble`, the engine's one record-keeping ZIP writer. Raises
    ``ValueError`` (:class:`~hwpx.opc.zip_records.ZipRecordsUnsupported`) for an archive it cannot keep
    record by record; the callers then rewrite the whole package."""

    from .opc.zip_records import assemble, read_records

    archive = read_records(source)
    missing = set(replacements) - set(archive.by_name)
    if missing:
        raise ValueError(f"replacement entry not found: {sorted(missing)!r}")

    local_order = sorted(archive.entries, key=lambda entry: entry.header_offset)
    position = {entry.filename: index for index, entry in enumerate(local_order)}
    records: list[tuple[bytes, bytes]] = []
    for entry in local_order:
        replacement = replacements.get(entry.filename)
        if replacement is None:
            records.append((archive.local_record(entry), entry.raw))
            continue
        compressed = _compress_for_entry(replacement, entry.compress_type)
        crc = binascii.crc32(replacement) & 0xFFFFFFFF
        flags = entry.flag_bits & ~0x08
        stats = {"flags": flags, "crc": crc, "compressed_size": len(compressed), "file_size": len(replacement)}
        records.append(
            (
                _local_header(entry, **stats) + compressed,
                _central_header(entry, **stats, header_offset=0),
            )
        )
    central_order = [position[entry.filename] for entry in archive.entries]
    return assemble(records, archive.eocd, central_order=central_order)


def _compress_for_entry(payload: bytes, compress_type: int) -> bytes:
    if compress_type == ZIP_STORED:
        return payload
    if compress_type == ZIP_DEFLATED:
        compressor = zlib.compressobj(level=6, wbits=-15)
        return compressor.compress(payload) + compressor.flush()
    raise ValueError(f"unsupported ZIP compression method: {compress_type}")


def _local_header(
    entry: CentralEntry,
    *,
    flags: int,
    crc: int,
    compressed_size: int,
    file_size: int,
) -> bytes:
    (
        _sig,
        _ver_made,
        ver_needed,
        _flags,
        compress_type,
        mtime,
        mdate,
        _crc,
        _compressed_size,
        _file_size,
        _name_len,
        _extra_len,
        _comment_len,
        _disk_start,
        _internal_attr,
        _external_attr,
        _header_offset,
    ) = entry.fields
    return (
        struct.pack(
            "<IHHHHHIIIHH",
            0x04034B50,
            ver_needed,
            flags,
            compress_type,
            mtime,
            mdate,
            crc,
            compressed_size,
            file_size,
            len(entry.name),
            len(entry.extra),
        )
        + entry.name
        + entry.extra
    )


def _central_header(
    entry: CentralEntry,
    *,
    flags: int,
    crc: int,
    compressed_size: int,
    file_size: int,
    header_offset: int,
) -> bytes:
    (
        _sig,
        ver_made,
        ver_needed,
        _flags,
        compress_type,
        mtime,
        mdate,
        _crc,
        _compressed_size,
        _file_size,
        _name_len,
        _extra_len,
        _comment_len,
        disk_start,
        internal_attr,
        external_attr,
        _header_offset,
    ) = entry.fields
    return (
        struct.pack(
            "<IHHHHHHIIIHHHHHII",
            0x02014B50,
            ver_made,
            ver_needed,
            flags,
            compress_type,
            mtime,
            mdate,
            crc,
            compressed_size,
            file_size,
            len(entry.name),
            len(entry.extra),
            len(entry.comment),
            disk_start,
            internal_attr,
            external_attr,
            header_offset,
        )
        + entry.name
        + entry.extra
        + entry.comment
    )


__all__ = [
    "BytePreservingPatchResult",
    "PackageTextReplaceResult",
    "ParagraphTextPatch",
    "PatchApplied",
    "PatchSkipped",
    "paragraph_chunks",
    "paragraph_patch",
    "replace_package_text",
    "rewrite_package_parts",
]
