# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import argparse
import io
from dataclasses import dataclass
from pathlib import Path
from typing import IO, Any, Sequence
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile, ZipInfo

from lxml import etree

from ..opc.relationships import is_header_part_name, is_section_part_name
from ..oxml.namespaces import HWPML_COMPAT_ROOT_NAMESPACES
from ..patch import _gate_and_publish, _gate_refusal_returns_the_source, _read_source_bytes, _refuse_hwp_output
from ..quality.report import VisualCompleteReport
from ..quality.save_pipeline import write_bytes_atomically
from .package_validator import MIMETYPE_PATH, validate_editor_open_safety, validate_package
from .recover import recover_entries
from ..opc.security import HwpxSecurityError, guard_zip_file, read_member
from ..opc.xml_utils import parse_untrusted_xml

__all__ = [
    "NamespaceNormalizeResult",
    "RepairResult",
    "normalize_package_namespaces",
    "repair_from_recovered",
    "repair_repack",
    "main",
]


@dataclass(frozen=True)
class RepairResult:
    output_path: Path
    entries: tuple[str, ...]
    reordered: bool
    crc_ok: bool
    open_safety: dict[str, Any]
    recovered: bool = False


@dataclass(frozen=True)
class _BufferedEntry:
    info: ZipInfo
    payload: bytes


def _prepare_output_path(output_path: Path, *, overwrite: bool) -> None:
    """Refuse an output that may not be written, before anything is read or made. The output's folder
    is made only when the repaired archive is written (:func:`write_bytes_atomically`,
    ``make_parents=True``), so a refused or failed call leaves no folder behind."""

    _refuse_hwp_output(output_path)  # overwrite=True (--force) does not lift this
    if output_path.exists() and not overwrite:
        raise FileExistsError(f"output file already exists: {output_path}")


def _clone_info(info: ZipInfo, *, compress_type: int) -> ZipInfo:
    cloned = ZipInfo(filename=info.filename, date_time=info.date_time)
    cloned.comment = info.comment
    cloned.extra = info.extra
    cloned.internal_attr = info.internal_attr
    cloned.external_attr = info.external_attr
    cloned.create_system = info.create_system
    cloned.compress_type = compress_type
    return cloned


def _read_entries(
    source_path: Path | IO[bytes],
    *,
    max_entry_size: int,
    max_total_size: int,
) -> tuple[_BufferedEntry, ...]:
    entries: list[_BufferedEntry] = []
    total_size = 0
    with ZipFile(source_path, "r") as archive:
        # The per-entry/total limits below sum declared sizes, so the archive
        # still needs the ratio, entry-count and member-name checks.
        guard_zip_file(archive)
        for info in archive.infolist():
            if info.is_dir():
                continue
            if info.file_size > max_entry_size:
                raise ValueError(f"entry exceeds max_entry_size={max_entry_size}: {info.filename}")
            remaining = max_total_size - total_size
            member_limit = min(max_entry_size, remaining)
            try:
                payload = read_member(archive, info, limit=member_limit)
            except HwpxSecurityError:
                if remaining >= max_entry_size:
                    raise
                # What ran out is the archive's budget, not this entry's.
                payload = None
            if payload is None or total_size + len(payload) > max_total_size:
                raise ValueError(f"archive exceeds max_total_size={max_total_size}")
            total_size += len(payload)
            entries.append(
                _BufferedEntry(
                    info=info,
                    payload=payload,
                )
            )
    return tuple(entries)


def _ordered_entries(entries: tuple[_BufferedEntry, ...]) -> tuple[_BufferedEntry, ...]:
    mimetype_entries = [entry for entry in entries if entry.info.filename == MIMETYPE_PATH]
    if not mimetype_entries:
        raise FileNotFoundError(f"missing required {MIMETYPE_PATH!r} entry")
    if len(mimetype_entries) > 1:
        raise ValueError(f"duplicate {MIMETYPE_PATH!r} entries are ambiguous")
    mimetype = mimetype_entries[0]
    return (mimetype,) + tuple(entry for entry in entries if entry.info.filename != MIMETYPE_PATH)


def _validation_error_summary(path: Path | bytes) -> str | None:
    report = validate_package(path)
    if report.ok:
        return None
    return "\n".join(f"- {issue}" for issue in report.errors[:10])


def _local_name(element: etree._Element) -> str:
    tag = element.tag
    if not isinstance(tag, str):
        return ""
    if "}" in tag:
        return tag.rsplit("}", 1)[1]
    return tag


def _serialize_hwpml_compat_root(root: etree._Element) -> bytes:
    wrapped = etree.Element(root.tag, nsmap=HWPML_COMPAT_ROOT_NAMESPACES)
    wrapped.attrib.update(root.attrib)
    wrapped.text = root.text
    wrapped.tail = root.tail
    for child in root:
        wrapped.append(child)
    return etree.tostring(
        wrapped,
        encoding="UTF-8",
        xml_declaration=True,
        standalone=True,
    )


def _normalize_hwpml_compat_root(part_name: str, payload: bytes) -> bytes:
    if not (is_section_part_name(part_name) or is_header_part_name(part_name)):
        return payload
    try:
        root = parse_untrusted_xml(payload, part_name=part_name)
    except (etree.XMLSyntaxError, HwpxSecurityError):
        return payload
    if _local_name(root) not in {"sec", "head"}:
        return payload
    return _serialize_hwpml_compat_root(root)


_OPF = "{http://www.idpf.org/2007/opf/}"


def _repair_section_ids(part_name: str, payload: bytes) -> bytes:
    """Give the manifest's section items the ids ``section0``, ``section1``, ... in spine order.

    Hancom finds the sections by these ids. The payload stays as it is when the ids already
    run so, or when another item holds one of them.
    """
    if not part_name.endswith(".hpf"):
        return payload
    try:
        root = parse_untrusted_xml(payload, part_name=part_name)
    except (etree.XMLSyntaxError, HwpxSecurityError):
        return payload
    items: dict[str, Any] = {}
    for item in root.iter(f"{_OPF}item"):
        items.setdefault(item.get("id") or "", item)
    pairs = []
    for itemref in root.iter(f"{_OPF}itemref"):
        item = items.get(itemref.get("idref") or "")
        href = (item.get("href") or "") if item is not None else ""
        if item is not None and is_section_part_name(href if "/" in href else f"Contents/{href}"):
            pairs.append((item, itemref))
    wanted = [f"section{index}" for index in range(len(pairs))]
    if all(item.get("id") == name for (item, _itemref), name in zip(pairs, wanted)):
        return payload
    paired = {id(item) for item, _itemref in pairs}
    if any(item.get("id") in wanted for item in root.iter(f"{_OPF}item") if id(item) not in paired):
        return payload
    for (item, itemref), name in zip(pairs, wanted):
        item.set("id", name)
        itemref.set("idref", name)
    return etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True)


def _move_section_properties_to_first_paragraph(root: etree._Element) -> bool:
    """Move a section's settings into its first paragraph when a later paragraph holds them.

    Hancom reads a section's ``hp:secPr`` only from the first paragraph; in a later one it gives the
    section default paper and margins (``section-properties-not-first``). The ``hp:secPr`` and the
    page-level controls of its paragraph (columns, header, footer, page numbering) move to the front
    of the first paragraph, as ``paragraph.insert_before`` puts them, and both paragraphs lose their
    line layout cache. Returns whether anything moved.
    """

    from ..oxml._paragraph_text_edit import move_section_settings

    paragraphs = [child for child in root if _local_name(child) == "p"]
    if not paragraphs:
        return False

    def holds(paragraph: etree._Element) -> bool:
        return any(_local_name(grand) == "secPr"
                   for run in paragraph if _local_name(run) == "run" for grand in run)

    if holds(paragraphs[0]):
        return False
    holder = next((paragraph for paragraph in paragraphs[1:] if holds(paragraph)), None)
    if holder is None:
        return False
    return move_section_settings(holder, paragraphs[0])


def _add_missing_column_definition(root: etree._Element) -> bool:
    """Write the one-column definition Hancom writes right after a section's ``hp:secPr`` when its first
    paragraph has none (``section-columns-missing``): without it Hancom opens the section with default paper
    and margins. Returns whether anything was added."""

    paragraph = next((child for child in root if _local_name(child) == "p"), None)
    if paragraph is None:
        return False
    runs = [run for run in paragraph if _local_name(run) == "run"]
    if any(_local_name(control) == "colPr" for run in runs for child in run if _local_name(child) == "ctrl"
           for control in child):
        return False
    holder = next(((run, child) for run in runs for child in run if _local_name(child) == "secPr"), None)
    if holder is None:
        return False
    run, section_properties = holder
    namespace = etree.QName(section_properties).namespace
    control = etree.Element(f"{{{namespace}}}ctrl")
    # Hangul 2024's own, saved into a section that had none (out/preview9/colpr/hancom/without-colpr.hwpx)
    etree.SubElement(control, f"{{{namespace}}}colPr", {"id": "", "type": "NEWSPAPER", "layout": "LEFT",
                                                        "colCount": "1", "sameSz": "1", "sameGap": "0"})
    control.tail, section_properties.tail = section_properties.tail, None
    run.insert(list(run).index(section_properties) + 1, control)
    return True


def _repair_section_layout_cache(part_name: str, payload: bytes) -> bytes:
    if not is_section_part_name(part_name):
        return _normalize_hwpml_compat_root(part_name, payload)
    try:
        root = parse_untrusted_xml(payload, part_name=part_name)
    except (etree.XMLSyntaxError, HwpxSecurityError):
        return payload

    changed = _move_section_properties_to_first_paragraph(root)
    changed = _add_missing_column_definition(root) or changed
    for paragraph in root.iter():
        if _local_name(paragraph) != "p":
            continue
        for child in list(paragraph):
            if _local_name(child).lower() != "linesegarray":
                continue
            paragraph.remove(child)
            changed = True

    if changed or _local_name(root) in {"sec", "head"}:
        return _serialize_hwpml_compat_root(root)
    return payload


def _publish_validated_archive(data: bytes, destination: Path) -> tuple[bool, dict[str, Any]]:
    """Check the repaired archive in memory, then write it with the engine's one atomic writer.

    Nothing reaches disk -- no temporary file, no folder -- until the archive passed the ZIP
    integrity check, package validation and the editor-open safety check.
    """

    with ZipFile(io.BytesIO(data), "r") as archive:
        crc_ok = archive.testzip() is None
    if not crc_ok:
        raise ValueError("repaired archive failed ZIP CRC/integrity self-check")

    validation_summary = _validation_error_summary(data)
    if validation_summary is not None:
        raise ValueError(f"repaired archive failed validation:\n{validation_summary}")

    open_safety = validate_editor_open_safety(data)
    if not open_safety.ok:
        raise ValueError(
            "repaired archive failed editor-open safety validation:\n"
            + open_safety.summary
        )
    write_bytes_atomically(destination, data, make_parents=True)
    return crc_ok, open_safety.to_dict()


def repair_repack(
    source: str | Path,
    output_path: str | Path,
    *,
    overwrite: bool = False,
    max_entry_size: int = 64 * 1024 * 1024,
    max_total_size: int = 512 * 1024 * 1024,
) -> RepairResult:
    source_path = Path(source)
    if not source_path.is_file():
        raise FileNotFoundError(f"input file not found: {source_path}")

    destination = Path(output_path)
    _prepare_output_path(destination, overwrite=overwrite)

    entries = _read_entries(
        source_path,
        max_entry_size=max_entry_size,
        max_total_size=max_total_size,
    )
    original_names = tuple(entry.info.filename for entry in entries)
    ordered = _ordered_entries(entries)
    reordered = original_names != tuple(entry.info.filename for entry in ordered)
    mimetype_entry = ordered[0]
    if mimetype_entry.info.compress_type != ZIP_STORED:
        reordered = True

    buffer = io.BytesIO()
    with ZipFile(buffer, "w", compression=ZIP_DEFLATED) as archive:
        for entry in ordered:
            compress_type = ZIP_STORED if entry.info.filename == MIMETYPE_PATH else entry.info.compress_type
            if compress_type != ZIP_STORED:
                compress_type = ZIP_DEFLATED
            payload = _repair_section_ids(
                entry.info.filename,
                _repair_section_layout_cache(entry.info.filename, entry.payload),
            )
            archive.writestr(
                _clone_info(entry.info, compress_type=compress_type),
                payload,
            )

    crc_ok, open_safety = _publish_validated_archive(buffer.getvalue(), destination)

    return RepairResult(
        output_path=destination,
        entries=original_names,
        reordered=reordered,
        crc_ok=crc_ok,
        open_safety=open_safety,
    )


@dataclass(frozen=True)
class NamespaceNormalizeResult:
    """What :func:`normalize_package_namespaces` re-serialized."""

    data: bytes
    #: Every ZIP entry of the package, in order.
    entries: tuple[str, ...]
    xml_parts: tuple[str, ...]
    #: XML parts whose bytes changed.
    normalized_parts: tuple[str, ...]
    #: XML parts kept as they were because they do not parse.
    unparsed_parts: tuple[str, ...]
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
            "xmlParts": list(self.xml_parts),
            "normalizedParts": list(self.normalized_parts),
            "unparsedParts": list(self.unparsed_parts),
            "openSafety": self.open_safety,
            "visualComplete": (
                None if self.visual_complete is None else self.visual_complete.to_dict()
            ),
            "outputPath": self.output_path,
        }


def _normalized_xml_part(part_name: str, payload: bytes) -> bytes | None:
    try:
        root = parse_untrusted_xml(payload, part_name=part_name)
    except (etree.XMLSyntaxError, ValueError):
        return None
    if (is_section_part_name(part_name) or is_header_part_name(part_name)) and _local_name(root) in {
        "sec",
        "head",
    }:
        return _serialize_hwpml_compat_root(root)
    return etree.tostring(root, encoding="utf-8", xml_declaration=True)


@_gate_refusal_returns_the_source
def normalize_package_namespaces(
    source: str | Path | bytes,
    *,
    output_path: str | Path | None = None,
    max_entry_size: int = 64 * 1024 * 1024,
    max_total_size: int = 512 * 1024 * 1024,
) -> NamespaceNormalizeResult:
    """Parse and re-serialize every ``.xml`` part so its namespace declarations are consistent.

    The namespace-only part of :func:`repair_repack`, for packages whose XML
    was edited as text. Section and header roots (``hs:sec``/``hh:head``)
    get the full namespace surface Hancom declares
    (``HWPML_COMPAT_ROOT_NAMESPACES``) and ``standalone="yes"``; other XML
    parts are written back as lxml serializes them. A part that does not
    parse keeps its bytes and is listed in ``unparsed_parts``. Nothing else
    changes: ``.hpf`` and binary entries, entry order, section ids and layout
    caches stay as they are (``repair_repack`` also repairs those), and
    ``mimetype`` is stored uncompressed. The output goes through the
    open-safety gate; *output_path* is written atomically only when the gate
    passes (``ok``), and otherwise left as it was.
    """

    _refuse_hwp_output(output_path)
    # Not a ZIP (an .hwp, say): the coded open-* error, as every byte patch gives it.
    archive_source = io.BytesIO(_read_source_bytes(source))
    entries = _read_entries(archive_source, max_entry_size=max_entry_size, max_total_size=max_total_size)

    xml_parts: list[str] = []
    normalized: list[str] = []
    unparsed: list[str] = []
    buffer = io.BytesIO()
    with ZipFile(buffer, "w", compression=ZIP_DEFLATED) as archive:
        for entry in entries:
            name = entry.info.filename
            payload = entry.payload
            if name.lower().endswith(".xml"):
                xml_parts.append(name)
                rewritten = _normalized_xml_part(name, payload)
                if rewritten is None:
                    unparsed.append(name)
                elif rewritten != payload:
                    normalized.append(name)
                    payload = rewritten
            compress_type = ZIP_STORED if name == MIMETYPE_PATH else entry.info.compress_type
            if compress_type != ZIP_STORED:
                compress_type = ZIP_DEFLATED
            archive.writestr(_clone_info(entry.info, compress_type=compress_type), payload)
    data = buffer.getvalue()

    open_safety, report = _gate_and_publish(
        data, output_path, source=source, source_label="repair.normalize_package_namespaces"
    )
    return NamespaceNormalizeResult(
        data=data,
        entries=tuple(entry.info.filename for entry in entries),
        xml_parts=tuple(xml_parts),
        normalized_parts=tuple(normalized),
        unparsed_parts=tuple(unparsed),
        open_safety=open_safety,
        visual_complete=report,
        output_path=None if report is None else report.output_path,
    )


def repair_from_recovered(
    source: str | Path,
    output_path: str | Path,
    *,
    overwrite: bool = False,
    max_entry_size: int = 64 * 1024 * 1024,
    max_total_size: int = 512 * 1024 * 1024,
    max_source_size: int = 512 * 1024 * 1024,
) -> RepairResult:
    destination = Path(output_path)
    _prepare_output_path(destination, overwrite=overwrite)

    recovered = recover_entries(
        source,
        max_entry_size=max_entry_size,
        max_total_size=max_total_size,
        max_source_size=max_source_size,
    )
    if MIMETYPE_PATH not in recovered:
        raise FileNotFoundError(f"missing required {MIMETYPE_PATH!r} entry")

    original_names = tuple(recovered)
    ordered_names = (MIMETYPE_PATH,) + tuple(name for name in recovered if name != MIMETYPE_PATH)
    reordered = original_names != ordered_names

    buffer = io.BytesIO()
    with ZipFile(buffer, "w", compression=ZIP_DEFLATED) as archive:
        archive.writestr(MIMETYPE_PATH, recovered[MIMETYPE_PATH], compress_type=ZIP_STORED)
        for name in ordered_names:
            if name == MIMETYPE_PATH:
                continue
            payload = _repair_section_layout_cache(name, recovered[name])
            archive.writestr(name, payload, compress_type=ZIP_DEFLATED)

    crc_ok, open_safety = _publish_validated_archive(buffer.getvalue(), destination)

    return RepairResult(
        output_path=destination,
        entries=original_names,
        reordered=reordered,
        crc_ok=crc_ok,
        open_safety=open_safety,
        recovered=True,
    )


def main(argv: Sequence[str] | None = None) -> int:
    from .archive_cli import _printable_stdout
    _printable_stdout()
    parser = argparse.ArgumentParser(description="Repair or recover an HWPX archive")
    parser.add_argument("input", help="Input .hwpx path")
    parser.add_argument("output", help="Output repaired .hwpx path")
    parser.add_argument(
        "--force",
        action="store_true",
        help="Allow replacing an existing output file",
    )
    parser.add_argument(
        "--recover",
        action="store_true",
        help="Recover entries by scanning ZIP Local File Headers before repacking",
    )
    args = parser.parse_args(argv)

    from .archive_cli import _input_file_problem

    problem = _input_file_problem(args.input, tool="hwpx-repair")
    if problem is not None:
        print(f"ERROR: {problem}")
        return 1
    try:
        if args.recover:
            result = repair_from_recovered(args.input, args.output, overwrite=args.force)
        else:
            result = repair_repack(args.input, args.output, overwrite=args.force)
    except Exception as exc:
        print(f"ERROR: {exc}")
        return 1

    print(f"Repaired {args.input} -> {result.output_path}")
    from .archive_cli import _warn_duplicate_entries

    _warn_duplicate_entries(
        result.output_path,
        "not repaired: every entry was kept as it was, since which content is meant cannot be told",
    )
    print(
        " ".join(
            [
                f"reordered={str(result.reordered).lower()}",
                f"crc_ok={str(result.crc_ok).lower()}",
                f"open_safety_ok={str(bool(result.open_safety.get('ok'))).lower()}",
                f"recovered={str(result.recovered).lower()}",
            ]
        )
    )
    return 0


if __name__ == "__main__":  # pragma: no cover - CLI convenience
    raise SystemExit(main())
