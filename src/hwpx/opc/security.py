# SPDX-License-Identifier: Apache-2.0
"""Input hardening helpers for HWPX OPC/XML readers."""

from __future__ import annotations

import io
import zlib
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from functools import lru_cache
from pathlib import PurePosixPath, PureWindowsPath
from typing import IO, Any, Iterable, Iterator
from xml.etree import ElementTree as ET
from xml.parsers import expat
from zipfile import ZIP_DEFLATED as _ZIP_DEFLATED
from zipfile import ZIP_STORED as _ZIP_STORED
from zipfile import BadZipFile, ZipFile, ZipInfo

from ..errors import HwpxError

#: The contract (docs/stable-api.md, "입력 방어"): what any reader of HWPX bytes uses to
#: open them as safely as the engine does. The archive-sharing helpers below these are
#: the save path's own and are not in it.
__all__ = [
    "ArchiveReader",
    "HwpxSecurityError",
    "ZipGuardLimits",
    "guard_zip_file",
    "read_member",
    "read_zip_members",
    "guard_xml_bytes",
    "guard_xml_depth",
    "parse_xml_stdlib",
    "MAX_XML_BYTES",
    "MAX_XML_DEPTH",
    "MAX_ZIP_ENTRIES",
    "MAX_ZIP_MEMBER_BYTES",
    "MAX_ZIP_TOTAL_UNCOMPRESSED_BYTES",
    "MAX_ZIP_COMPRESSION_RATIO",
    "MAX_ZIP_MIMETYPE_BYTES",
    "MAX_ZIP_SMALL_PART_BYTES",
]

#: ODF package manifest. A protected HWPX declares its encrypted parts here.
_ODF_MANIFEST_PATH = "META-INF/manifest.xml"
_DEFAULT_PACKAGE_DOCUMENT_PATH = "Contents/content.hpf"


def _xml_local_name(tag: object) -> str:
    return tag.rsplit("}", 1)[-1] if isinstance(tag, str) else ""


def _encrypted_part_names(manifest: bytes | None) -> frozenset[str]:
    """Part names that ``META-INF/manifest.xml`` declares encrypted, as written there.

    Hancom saves a protected HWPX with ODF package encryption: each encrypted part gets an
    ``odf:file-entry`` with an ``odf:encryption-data`` child and its bytes are ciphertext. A plain
    document has an empty ``odf:manifest`` or no such part at all. Detection only: an absent or
    unreadable manifest declares nothing, so the ordinary path reports what is wrong."""

    if not manifest:
        return frozenset()
    try:
        root = parse_xml_stdlib(manifest, part_name=_ODF_MANIFEST_PATH)
    except ValueError:  # unreadable, or over a guard
        return frozenset()
    declared: set[str] = set()
    for entry in root.iter():
        if _xml_local_name(entry.tag) != "file-entry":
            continue
        if not any(_xml_local_name(child.tag) == "encryption-data" for child in entry):
            continue
        for key, value in entry.attrib.items():
            if _xml_local_name(key) == "full-path" and value.strip():
                declared.add(value.strip().replace("\\", "/").lstrip("/"))
    return frozenset(declared)


def _declares_distribution(package_document: bytes | None) -> bool:
    """Whether the package document (``Contents/content.hpf``) marks a distribution document.

    A distribution (배포용) HWPX uses the same ODF encryption as a password document, but its key is
    not a password the reader types: Hancom opens it without asking. The mark is
    ``hpf:distribution="1"`` on the root element, which stays plain text."""

    if not package_document:
        return False
    try:
        root = parse_xml_stdlib(package_document, part_name=_DEFAULT_PACKAGE_DOCUMENT_PATH)
    except ValueError:  # unreadable, or over a guard: no mark
        return False
    return any(
        _xml_local_name(key) == "distribution" and value.strip().lower() in {"1", "true"}
        for key, value in root.attrib.items()
    )


def _protection_kind(manifest: bytes | None, package_document: bytes | None) -> str | None:
    """``"password"``, ``"distribution"`` or ``None`` for a package that declares no encryption."""

    if not _encrypted_part_names(manifest):
        return None
    return "distribution" if _declares_distribution(package_document) else "password"


def _encrypted_part_notice(kind: str, part_name: str) -> tuple[str, str]:
    """``(message, suggestion)`` for an encrypted part of a *kind* document; one wording everywhere."""

    if kind == "distribution":
        return (
            "배포용 HWPX 문서는 지원하지 않습니다"
            f"('{part_name}' 파트가 암호화돼 있습니다). "
            "문서 암호가 아니라 배포용 보호로 암호화된 문서라, 한컴오피스에서 배포용 문서 "
            "보호를 해제한 뒤 다시 저장해 사용하세요.",
            "한컴오피스에서 배포용 문서 보호를 해제(만든 사람이 정한 배포용 암호 필요)하고 다시 저장한 뒤 여세요.",
        )
    return (
        "암호가 걸린 HWPX 문서입니다"
        f"('{part_name}' 파트가 암호화돼 있습니다). "
        "HwpxDocument.open(..., password=...)로 암호를 주어 열거나, 한컴오피스에서 문서 암호를 "
        "해제한 뒤 다시 저장해 사용하세요.",
        'HwpxDocument.open(path, password="...")로 여세요(pip install "python-hwpx[crypto]" 필요). '
        "또는 한컴오피스에서 문서 암호를 해제하고 다시 저장한 뒤 여세요.",
    )


def _encrypted_part_error(kind: str, part_name: str) -> ValueError:
    """The ``ValueError`` a stdlib reader raises for an encrypted part (code ``open-encrypted``)."""

    message, suggestion = _encrypted_part_notice(kind, part_name)
    error = ValueError(message)
    error.code = "open-encrypted"  # type: ignore[attr-defined]
    error.suggestion = suggestion  # type: ignore[attr-defined]
    error.context = {"part": part_name, "protection": kind}  # type: ignore[attr-defined]
    return error


def _duplicate_entry_notice(names: Iterable[str]) -> str | None:
    """A sentence saying which names an archive holds more than once and what is read, or ``None``.

    ``zipfile`` (and so the engine, ``hwpx-text-extract`` and the validators) reads the last entry of a
    name; the earlier contents are not read, and an engine save of such a document is refused
    (``save-duplicate-entry-names``). Hangul does not write such archives."""

    counts: dict[str, int] = {}
    for name in names:
        counts[name] = counts.get(name, 0) + 1
    repeated = sorted((name, count) for name, count in counts.items() if count > 1)
    if not repeated:
        return None
    listed = ", ".join(f"{name!r} x{count}" for name, count in repeated[:5])
    more = f" and {len(repeated) - 5} more" if len(repeated) > 5 else ""
    return (
        f"the archive holds more than one entry under one name ({listed}{more}); the last of each is read "
        "and the earlier contents are not, and the engine refuses to save such a document"
    )


MAX_XML_BYTES = 64 * 1024 * 1024
MAX_XML_DEPTH = 256
MAX_ZIP_ENTRIES = 4096
MAX_ZIP_MEMBER_BYTES = 128 * 1024 * 1024
MAX_ZIP_TOTAL_UNCOMPRESSED_BYTES = 512 * 1024 * 1024
#: Above deflate's own ceiling (about 1032:1), so it refuses only a header claiming a ratio deflate
#: cannot produce. 1000 refused real uniform data, such as a large white picture (088 D1); what bounds
#: memory is the member and total limits.
MAX_ZIP_COMPRESSION_RATIO = 1100.0
MAX_ZIP_READ_CHUNK = 64 * 1024
# `mimetype` is a short fixed string in every real package; reading it during
# format sniffing must not be able to cost the full per-member allowance.
MAX_ZIP_MIMETYPE_BYTES = 4 * 1024
# Container/manifest/preview parts are small by construction; reading them
# during discovery should not cost the generic per-member allowance either.
MAX_ZIP_SMALL_PART_BYTES = 4 * 1024 * 1024

# The only methods HWPX uses, and the only ones CPython decompresses under a
# bound: ``ZipExtFile._read1`` passes ``max_length`` to zlib for ZIP_DEFLATED but
# calls ``decompress(data)`` with no limit for every other method, so a bzip2 or
# lzma member inflates in full before the declared size truncates the result.
# Chunked reading cannot bound those, so they are refused outright.
_ALLOWED_METHODS = (_ZIP_STORED, _ZIP_DEFLATED)


class HwpxSecurityError(HwpxError, ValueError):
    """Raised when an HWPX input exceeds safe parsing limits (``code="open-input-unsafe"``).

    A :class:`hwpx.errors.HwpxError` since 7.0, and still a :class:`ValueError`.
    """

    default_code = "open-input-unsafe"


@dataclass(frozen=True)
class ZipGuardLimits:
    max_entries: int = MAX_ZIP_ENTRIES
    max_member_bytes: int = MAX_ZIP_MEMBER_BYTES
    max_total_uncompressed_bytes: int = MAX_ZIP_TOTAL_UNCOMPRESSED_BYTES
    max_compression_ratio: float = MAX_ZIP_COMPRESSION_RATIO


def _current_limits() -> ZipGuardLimits:
    """The limits as the module constants say now (a test, or a caller, may narrow them at run time)."""

    return ZipGuardLimits(
        max_entries=MAX_ZIP_ENTRIES,
        max_member_bytes=MAX_ZIP_MEMBER_BYTES,
        max_total_uncompressed_bytes=MAX_ZIP_TOTAL_UNCOMPRESSED_BYTES,
        max_compression_ratio=MAX_ZIP_COMPRESSION_RATIO,
    )


def _iter_file_infos(zf: ZipFile) -> list[ZipInfo]:
    return [info for info in zf.infolist() if not info.is_dir()]


def _guard_zip_name(name: str) -> None:
    if "\x00" in name:
        raise HwpxSecurityError(f"unsafe ZIP member path: {name!r}")
    normalized = name.replace("\\", "/")
    posix = PurePosixPath(normalized)
    if not posix.parts or normalized in ("", ".") or posix.is_absolute() or ".." in posix.parts:
        raise HwpxSecurityError(f"unsafe ZIP member path: {name!r}")
    # ``PurePosixPath`` reads ``C:/x`` as a relative path, but joining it onto an
    # output directory on Windows discards that directory entirely.
    windows = PureWindowsPath(normalized)
    if windows.drive or windows.is_absolute():
        raise HwpxSecurityError(f"unsafe ZIP member path: {name!r}")


# The longest deflate stream that says "nothing" which a packer is known to write: one final block,
# fixed (``03 00``, zlib at every level) or stored (``01 00 00 ff ff``). The allowance is a little above.
_MAX_EMPTY_DEFLATE_BYTES = 16
_LOCAL_HEADER_BYTES = 30


def _is_empty_deflated_directory(zf: ZipFile, info: ZipInfo) -> bool:
    """Whether a directory entry that declares compressed bytes holds only an empty deflate stream.

    Packers that write every entry with ``ZIP_DEFLATED`` store an empty directory as a zero-length
    payload deflated to a few bytes (``Contents/`` = 0/2, #1006). That is the one directory entry with
    data that is let in, and not on the header's word: the stored bytes themselves are read, at most
    ``_MAX_EMPTY_DEFLATE_BYTES`` of them, and must be one complete deflate stream that inflates to
    nothing. Anything that cannot be shown to be that is refused as before.
    """

    if info.file_size != 0 or info.CRC != 0 or info.flag_bits & 0x1:
        return False
    if info.compress_type != _ZIP_DEFLATED:
        return False
    if not 0 < info.compress_size <= _MAX_EMPTY_DEFLATE_BYTES:
        return False
    handle = zf.fp
    if handle is None:
        return False
    lock = getattr(zf, "_lock", None)
    try:
        if lock is not None:
            lock.acquire()
        try:
            position = handle.tell()
            try:
                handle.seek(info.header_offset)
                header = handle.read(_LOCAL_HEADER_BYTES)
                if len(header) != _LOCAL_HEADER_BYTES or header[:4] != b"PK\x03\x04":
                    return False
                skip = int.from_bytes(header[26:28], "little") + int.from_bytes(header[28:30], "little")
                handle.seek(skip, 1)
                stored = handle.read(info.compress_size)
            finally:
                handle.seek(position)
        finally:
            if lock is not None:
                lock.release()
    except (OSError, ValueError):
        return False
    if len(stored) != info.compress_size:
        return False
    inflater = zlib.decompressobj(-zlib.MAX_WBITS)
    try:
        produced = inflater.decompress(stored, 1)
    except zlib.error:
        return False
    return not produced and inflater.eof and not inflater.unused_data and not inflater.unconsumed_tail


def guard_zip_file(
    zf: ZipFile,
    *,
    limits: ZipGuardLimits | None = None,
) -> None:
    """Validate ZIP metadata before reading member payloads."""

    active_limits = limits or _current_limits()
    all_infos = zf.infolist()
    if len(all_infos) > active_limits.max_entries:
        raise HwpxSecurityError(
            "ZIP archive has too many entries: "
            f"{len(all_infos)} > {active_limits.max_entries}"
        )

    # ``is_dir()`` only tests for a trailing slash in the name, so a member can
    # opt out of the size accounting below just by calling itself a directory
    # while still holding a payload that ``ZipFile.open()`` will read. Check the
    # name of every entry, and require the ones excluded here to be empty.
    for info in all_infos:
        _guard_zip_name(info.filename)
        if (
            info.is_dir()
            and (info.file_size or info.compress_size)
            and not _is_empty_deflated_directory(zf, info)
        ):
            raise HwpxSecurityError(
                "ZIP directory entry carries data: "
                f"{info.filename}={info.file_size}/{info.compress_size}"
            )

    infos = [info for info in all_infos if not info.is_dir()]

    total = 0
    for info in infos:
        if info.file_size > active_limits.max_member_bytes:
            raise HwpxSecurityError(
                "ZIP member exceeds uncompressed size limit: "
                f"{info.filename}={info.file_size} > {active_limits.max_member_bytes}"
            )
        total += info.file_size
        if total > active_limits.max_total_uncompressed_bytes:
            raise HwpxSecurityError(
                "ZIP archive exceeds total uncompressed size limit: "
                f"{total} > {active_limits.max_total_uncompressed_bytes}"
            )
        if info.flag_bits & 0x1:
            # zipfile raises a bare RuntimeError when such a member is read; an HWPX package has none
            # (a protected document encrypts the parts' content, not the ZIP entries).
            raise HwpxSecurityError(f"ZIP member is encrypted with a ZIP password: {info.filename}")
        if info.compress_type not in _ALLOWED_METHODS:
            raise HwpxSecurityError(
                "ZIP member uses an unsupported compression method: "
                f"{info.filename}={info.compress_type}"
            )
        # Must run before the ``file_size <= 0`` skip below: a member declaring 0
        # would otherwise bypass every remaining check.
        if info.compress_size > info.file_size + info.file_size // 1000 + 64:
            raise HwpxSecurityError(
                "ZIP member declares less data than it stores: "
                f"{info.filename}={info.file_size} < {info.compress_size}"
            )
        if info.file_size <= 0:
            continue
        if info.compress_size <= 0:
            raise HwpxSecurityError(f"ZIP member has invalid compressed size: {info.filename}")
        ratio = info.file_size / info.compress_size
        if ratio > active_limits.max_compression_ratio:
            raise HwpxSecurityError(
                "ZIP member compression ratio exceeds limit: "
                f"{info.filename}={ratio:.1f} > {active_limits.max_compression_ratio:.1f}"
            )


def read_member(
    zf: ZipFile,
    member: str | ZipInfo,
    *,
    limit: int = MAX_ZIP_MEMBER_BYTES,
) -> bytes:
    """Read one ZIP member without trusting the size it declares.

    ``ZipFile.read()`` calls ``ZipExtFile.read()`` with no argument, which hands
    zlib a 2 GiB ``max_length`` and inflates the whole stream before truncating
    the result to the declared size. Reading in fixed chunks and counting what
    actually arrives keeps the allocation bounded no matter what the central
    directory claims.
    """

    name = member.filename if isinstance(member, ZipInfo) else member
    if isinstance(zf, _SharedReadZipFile):
        # Inside a save the member was inflated once, in bounded chunks, and is held for every check of
        # that save: hand on that same object instead of copying it chunk by chunk into a new one.
        payload = zf.shared_payload(member)
        if len(payload) > limit:
            raise HwpxSecurityError(
                "ZIP member exceeds uncompressed size limit: "
                f"{name} > {limit}"
            )
        return payload
    chunks: list[bytes] = []
    total = 0
    with zf.open(member) as handle:
        while True:
            block = handle.read(MAX_ZIP_READ_CHUNK)
            if not block:
                break
            total += len(block)
            if total > limit:
                raise HwpxSecurityError(
                    "ZIP member exceeds uncompressed size limit: "
                    f"{name} > {limit}"
                )
            chunks.append(block)
    return b"".join(chunks)


def read_zip_members(
    zf: ZipFile,
    *,
    limits: ZipGuardLimits | None = None,
    names: Iterable[str] | None = None,
) -> dict[str, bytes]:
    """Read members with per-member and cumulative bounds on what is produced.

    ``names`` restricts the read to those members; the cumulative budget still
    applies across everything read. A name held more than once reads its last
    entry, as ``zipfile`` does. This is :meth:`ArchiveReader.read_all` over a
    borrowed ``ZipFile``.
    """

    with ArchiveReader(zf, limits=limits) as reader:
        return reader.read_all(names)


DuplicatePolicy = str  # "last" | "reject"
_DUPLICATE_POLICIES = ("last", "reject")


class ArchiveReader:
    """One ZIP archive from outside, read under one budget.

    Every reader of HWPX bytes it did not write goes through this class, so the
    limits hold in one place instead of being re-counted by each caller:

    * opening runs :func:`guard_zip_file` once (entry count, names, declared
      sizes, methods, encryption, compression ratio);
    * every :meth:`read` streams the member in bounded chunks and counts the
      bytes that actually arrive against one running total for the archive, so
      reading member after member can never inflate more than
      ``max_total_uncompressed_bytes`` whatever the central directory claims;
    * a name the archive holds more than once is either read as ``zipfile``
      reads it, the last entry (``duplicates="last"``, the default), or refused
      on opening (``duplicates="reject"``); :attr:`duplicates` lists such names
      either way, and :meth:`names` lists each name once, where it first appears;
    * a member that does not inflate (``BadZipFile``, ``zlib.error``,
      ``EOFError``) is re-raised with the ``code`` ``HwpxDocument.open`` gives
      it (``open-archive-damaged``); an input that is not a ZIP at all carries
      the code that says what it is instead.

    *source* is bytes, a path, a binary stream or an open ``ZipFile``. A
    ``ZipFile`` passed in is borrowed and left open by :meth:`close`; anything
    else is opened here and closed by :meth:`close` or the ``with`` block.
    Bytes equal to the archive the save in progress wrote share that save's
    member reads (see :func:`sharing_archive_reads`).
    """

    def __init__(
        self,
        source: Any,
        *,
        limits: ZipGuardLimits | None = None,
        duplicates: DuplicatePolicy = "last",
    ) -> None:
        if duplicates not in _DUPLICATE_POLICIES:
            from ..errors import HwpxValueError

            raise HwpxValueError(
                f"duplicates must be one of {_DUPLICATE_POLICIES}, not {duplicates!r}",
                code="package-archive-duplicates-invalid",
                suggestion='Pass duplicates="last" (read the last entry, as zipfile does) or "reject".',
            )
        self._limits = limits or _current_limits()
        self._read_total = 0
        if isinstance(source, ZipFile):
            self._zip = source
            self._owns = False
        else:
            self._zip = _open_source(source)
            self._owns = True
        try:
            guard_zip_file(self._zip, limits=self._limits)
            infos: dict[str, ZipInfo] = {}
            seen: dict[str, int] = {}
            for info in _iter_file_infos(self._zip):
                seen[info.filename] = seen.get(info.filename, 0) + 1
                infos[info.filename] = info  # the last entry of a name wins, as in zipfile
            self.duplicates: tuple[str, ...] = tuple(sorted(name for name, count in seen.items() if count > 1))
            if self.duplicates and duplicates == "reject":
                notice = _duplicate_entry_notice(info.filename for info in _iter_file_infos(self._zip))
                raise HwpxSecurityError(f"ZIP archive is refused: {notice}")
            self._infos = infos
        except BaseException:
            self.close()
            raise

    # -- the archive ---------------------------------------------------
    @property
    def zipfile(self) -> ZipFile:
        """The underlying ``ZipFile``, for metadata (``infolist``) and for copying entries out."""

        return self._zip

    @property
    def limits(self) -> ZipGuardLimits:
        """The size and count limits this reader enforces."""

        return self._limits

    @property
    def bytes_read(self) -> int:
        """Uncompressed bytes read so far, the amount the running total is charged with."""

        return self._read_total

    def names(self) -> list[str]:
        """Member names (directories left out), each once, in the order they first appear."""

        return list(self._infos)

    def infos(self) -> list[ZipInfo]:
        """The ``ZipInfo`` each name reads from (its last entry), in the order of :meth:`names`."""

        return list(self._infos.values())

    def info(self, name: str) -> ZipInfo:
        """The ``ZipInfo`` of the member *name*; a name that is not in the archive raises ``HwpxLookupError`` (a
        ``KeyError``)."""

        try:
            return self._infos[name]
        except KeyError:
            from ..errors import HwpxLookupError

            # A KeyError, as zipfile raises for a missing member, so ``except KeyError`` still holds.
            raise HwpxLookupError(
                f"There is no item named {name!r} in the archive",
                code="package-archive-member-missing",
                context={"name": name},
            ) from None

    def __contains__(self, name: object) -> bool:
        return name in self._infos

    # -- reading -------------------------------------------------------
    def read(self, member: str | ZipInfo, *, limit: int | None = None) -> bytes:
        """Inflate one member, charging what arrives to the archive's running total.

        *limit* narrows the per-member bound for this read (small parts such as
        ``mimetype``); it never widens it.
        """

        info = member if isinstance(member, ZipInfo) else self.info(member)
        max_total = self._limits.max_total_uncompressed_bytes
        max_member = self._limits.max_member_bytes
        if limit is not None:
            max_member = min(max_member, limit)
        remaining = max_total - self._read_total
        if remaining < 0:
            raise HwpxSecurityError(
                f"ZIP archive exceeds total uncompressed size limit: {self._read_total} > {max_total}"
            )
        try:
            data = read_member(self._zip, info, limit=min(max_member, remaining))
        except HwpxSecurityError:
            if remaining < max_member:
                raise HwpxSecurityError(
                    f"ZIP archive exceeds total uncompressed size limit: >{max_total}"
                ) from None
            raise
        except (BadZipFile, zlib.error, EOFError) as error:
            _give_member_code(error)
            raise
        self._read_total += len(data)
        return data

    def verify(self, member: str | ZipInfo) -> None:
        """Inflate one member to its end without keeping it, so ``zipfile`` checks its CRC.

        Charged to the running total like :meth:`read`; memory stays at one chunk.
        """

        info = member if isinstance(member, ZipInfo) else self.info(member)
        if isinstance(self._zip, _SharedReadZipFile):
            self.read(info)  # held for the save's other checks anyway
            return
        max_total = self._limits.max_total_uncompressed_bytes
        max_member = self._limits.max_member_bytes
        member_total = 0
        try:
            with self._zip.open(info) as handle:
                while True:
                    block = handle.read(MAX_ZIP_READ_CHUNK)
                    if not block:
                        break
                    member_total += len(block)
                    self._read_total += len(block)
                    if member_total > max_member:
                        raise HwpxSecurityError(
                            f"ZIP member exceeds uncompressed size limit: {info.filename} > {max_member}"
                        )
                    if self._read_total > max_total:
                        raise HwpxSecurityError(
                            f"ZIP archive exceeds total uncompressed size limit: {self._read_total} > {max_total}"
                        )
        except (BadZipFile, zlib.error, EOFError) as error:
            _give_member_code(error)
            raise

    def read_all(self, names: Iterable[str] | None = None) -> dict[str, bytes]:
        """Read every member (or those of *names* the archive holds), under the one running total."""

        wanted = None if names is None else set(names)
        return {
            name: self.read(info)
            for name, info in self._infos.items()
            if wanted is None or name in wanted
        }

    # -- lifetime ------------------------------------------------------
    def close(self) -> None:
        """Close the ZIP file if this reader opened it; a file handed in open is left open."""

        zf = getattr(self, "_zip", None)
        if zf is not None and getattr(self, "_owns", False):
            zf.close()
        self._owns = False

    def __enter__(self) -> "ArchiveReader":
        return self

    def __exit__(self, *_exc: object) -> None:
        self.close()


def _open_source(source: Any) -> ZipFile:
    """``ZipFile`` over *source*; a non-ZIP input raises ``BadZipFile`` carrying the open code."""

    try:
        if isinstance(source, (bytes, bytearray, memoryview)):
            return open_archive(bytes(source))
        if isinstance(source, io.BytesIO):
            return open_archive(source)
        return ZipFile(source, "r")
    except BadZipFile as error:
        _give_member_code(error, source)
        raise


def _give_member_code(error: BaseException, source: object = None) -> None:
    try:
        from ..tools.text_extractor import give_archive_code
    except ImportError:  # pragma: no cover - the code is a courtesy; the error is raised either way
        return
    give_archive_code(error, source)


def guard_xml_bytes(
    payload: bytes,
    *,
    part_name: str = "XML payload",
    max_xml_bytes: int = MAX_XML_BYTES,
) -> None:
    """Reject XML payloads that should never be parsed from an HWPX package."""

    if len(payload) > max_xml_bytes:
        raise HwpxSecurityError(
            f"{part_name} exceeds XML size limit: {len(payload)} > {max_xml_bytes}"
        )
    if _declares_dtd(payload):
        raise HwpxSecurityError(f"{part_name} contains a disallowed DTD/entity declaration")


def _declares_dtd(payload: bytes) -> bool:
    """Whether *payload* has a document type declaration.

    Only the prolog can hold one, so the prolog is read to the root element however long it is:
    the XML declaration, comments and processing instructions may come first, and a declaration
    pushed past any fixed window is still a declaration. A ``<!`` before the root that is not a
    comment is refused whatever its spelling. One forward pass.
    """

    pos = 0
    while True:
        at = payload.find(b"<", pos)
        if at == -1:
            return False
        if payload.startswith(b"<?", at):
            close = payload.find(b"?>", at + 2)
            pos = close + 2
        elif payload.startswith(b"<!--", at):
            close = payload.find(b"-->", at + 4)
            pos = close + 3
        else:
            return payload.startswith(b"<!", at)  # a DOCTYPE, or the root element
        if close == -1:
            return False  # a prolog that never ends is not XML; the parser says so


class _PrologRead(Exception):
    """Raised inside expat to stop at the end of the prolog."""


def _prolog_has_doctype(payload: bytes) -> bool:
    """Whether expat meets a document type declaration before the root element. The parse stops at
    whichever comes first, so its cost is the prolog's size."""

    found: list[bool] = []

    def doctype(*_declaration: object) -> None:
        found.append(True)
        raise _PrologRead

    def root(*_element: object) -> None:
        raise _PrologRead

    parser = expat.ParserCreate()
    parser.StartDoctypeDeclHandler = doctype
    parser.StartElementHandler = root
    try:
        parser.Parse(payload, True)
    except _PrologRead:
        pass
    except expat.ExpatError:
        return False  # not XML at all: the parse that follows reports it
    return bool(found)


@lru_cache(maxsize=4)
def _deeper_than(max_depth: int) -> Any:
    """Whether an lxml element has a node (not text) more than *max_depth* levels down, itself the first."""

    from lxml import etree

    return etree.XPath("boolean(" + "*/" * (max_depth - 1) + "node()[not(self::text())])")


def guard_xml_depth(
    root: object,
    *,
    part_name: str = "XML payload",
    max_depth: int = MAX_XML_DEPTH,
) -> None:
    """Reject extremely deep XML trees after parsing."""

    if hasattr(root, "getroottree") and max_depth >= 1:  # lxml: the walk stays in C
        try:
            if not _deeper_than(max_depth)(root):
                return
        except Exception:  # noqa: BLE001 - libxml2 would not run it: the walk below decides
            pass
    # One level at a time: the tree is too deep exactly when a level past
    # ``max_depth`` has a node in it.
    level: list[object] = [root]
    depth = 1
    while level:
        if depth > max_depth:
            raise HwpxSecurityError(
                f"{part_name} exceeds XML depth limit: {depth} > {max_depth}"
            )
        level = [child for element in level for child in element]  # type: ignore[attr-defined]
        depth += 1


def guard_parsed_tree(root: object, *, part_name: str = "XML payload") -> None:
    """What every parsed part from outside is checked for: its depth (:func:`guard_xml_depth`) and
    the sizes its tables give (``hwpx.oxml.table_sizes.guard_table_grids``). The parsers of this
    package call it; a reader of their trees needs no check of its own (088 S2)."""

    guard_xml_depth(root, part_name=part_name)
    from ..oxml.table_sizes import guard_table_grids

    guard_table_grids(root)


def parse_xml_stdlib(
    payload: bytes,
    *,
    part_name: str = "XML payload",
) -> ET.Element:
    """Parse XML with stdlib ElementTree after applying HWPX safety guards."""

    return _parse_xml_stdlib(payload, part_name=part_name, parse_error=False)


def _parse_xml_stdlib(payload: bytes, *, part_name: str = "XML payload", parse_error: bool) -> ET.Element:
    """:func:`parse_xml_stdlib`. Malformed XML is a ``ValueError``; with *parse_error* it is
    ElementTree's own ``ParseError``, for the readers that raised that before they came through here."""

    guard_xml_bytes(payload, part_name=part_name)

    # The byte check above reads the prolog as UTF-8. expat reads it in whatever encoding the part
    # declares, so a declaration is refused before the parse that would expand its entities.
    if _prolog_has_doctype(payload):
        raise HwpxSecurityError(f"{part_name} contains a disallowed DTD/entity declaration")
    try:
        root = ET.fromstring(payload)
    except ET.ParseError as exc:
        if parse_error:
            raise
        error = ValueError(f"malformed XML: {exc}")
        # still the ValueError it was, with the code HwpxDocument.open gives the same part (#811)
        error.code = "package-xml-invalid"  # type: ignore[attr-defined]
        error.suggestion = (  # type: ignore[attr-defined]
            f"{part_name} is not well-formed XML: the file is damaged. Open and save it in Hancom Office."
        )
        raise error from exc
    guard_parsed_tree(root, part_name=part_name)
    return root


# --------------------------------------------------------------------------- #
# Reading the archive a save has just written once, for every check of that save
# --------------------------------------------------------------------------- #
# A save writes the archive and then checks it several times over: the ZIP
# integrity test, the package check, the reopen, the preservation measurement
# and the quality gate each open the same bytes and inflate the same members.
# Inside ``sharing_archive_reads`` the save registers the bytes it wrote, and
# every check that opens exactly those bytes through ``open_archive`` is handed
# the members that were already inflated.
#
# Nothing is shared by accident: the bytes must equal the registered ones, byte
# for byte, and the registration ends with the save. Outside a save, and for any
# other bytes, ``open_archive`` is ``ZipFile(io.BytesIO(data))``.

_SHARED_READ_CHUNK = 1 << 20


class _Shared:
    """The archive of the save in progress and the members read from it so far."""

    __slots__ = ("data", "members", "well_formed")

    def __init__(self) -> None:
        self.data: bytes | None = None
        #: Keyed by name *and* where the entry starts: two entries may share a name (:func:`_member_key`).
        self.members: dict[tuple[str, int], bytes] = {}
        #: Members ``parse_xml_stdlib`` has already read without an error.
        self.well_formed: set[tuple[str, int]] = set()


_ACTIVE: ContextVar[_Shared | None] = ContextVar("hwpx_shared_archive_reads", default=None)


class _SharedReadZipFile(ZipFile):
    """A read-only ``ZipFile`` whose members are inflated once per save.

    The first read of a member goes through ``zipfile`` to the end of the
    member, so its CRC is checked exactly as before; a member that fails it
    raises ``BadZipFile`` and is not remembered. Later reads get the same bytes
    from memory.
    """

    def __init__(
        self, data: bytes, members: dict[tuple[str, int], bytes], well_formed: set[tuple[str, int]]
    ) -> None:
        super().__init__(io.BytesIO(data), "r")
        self._shared_members = members
        self._shared_well_formed = well_formed

    def open(  # type: ignore[override]
        self,
        name: str | ZipInfo,
        mode: str = "r",
        pwd: bytes | None = None,
        *,
        force_zip64: bool = False,
    ) -> IO[bytes]:
        if mode != "r" or pwd is not None:
            return super().open(name, mode, pwd, force_zip64=force_zip64)
        return io.BytesIO(self.shared_payload(name))

    def shared_payload(self, name: str | ZipInfo) -> bytes:
        """The member's content: inflated (CRC checked) on its first read, the same bytes object after."""

        info = name if isinstance(name, ZipInfo) else self.getinfo(name)
        filename, key = info.filename, _member_key(info)
        payload = self._shared_members.get(key)
        if payload is None:
            chunks: list[bytes] = []
            total = 0
            cached_total = sum(len(data) for data in self._shared_members.values())
            with super().open(info, "r") as handle:
                while True:
                    block = handle.read(_SHARED_READ_CHUNK)
                    if not block:
                        break
                    total += len(block)
                    if total > MAX_ZIP_MEMBER_BYTES:
                        raise HwpxSecurityError(
                            f"ZIP member exceeds uncompressed size limit: {filename} > {MAX_ZIP_MEMBER_BYTES}"
                        )
                    if cached_total + total > MAX_ZIP_TOTAL_UNCOMPRESSED_BYTES:
                        raise HwpxSecurityError(
                            "ZIP archive exceeds total uncompressed size limit: "
                            f"{cached_total + total} > {MAX_ZIP_TOTAL_UNCOMPRESSED_BYTES}"
                        )
                    chunks.append(block)
            payload = b"".join(chunks)
            self._shared_members[key] = payload
        return payload


def _member_key(info: ZipInfo) -> tuple[str, int]:
    """What a shared read remembers a member by: its name and where its entry starts. Two entries may share a
    name; by name alone the second would be handed the first one's bytes and its parse, which is not what
    ``zipfile`` reads under that name (the last entry)."""

    return info.filename, info.header_offset


def _shared_key(archive: "_SharedReadZipFile", name: str | ZipInfo) -> tuple[str, int] | None:
    if isinstance(name, ZipInfo):
        return _member_key(name)
    try:
        return _member_key(archive.getinfo(name))
    except KeyError:
        return None


@contextmanager
def sharing_archive_reads() -> Iterator[None]:
    """Let the checks of one save share what they read from the archive it wrote.

    Nested uses join the outer one, so a package save inside a document save
    shares with the document's own checks.
    """

    if _ACTIVE.get() is not None:
        yield
        return
    token = _ACTIVE.set(_Shared())
    try:
        yield
    finally:
        _ACTIVE.reset(token)


def register_written_archive(data: bytes) -> None:
    """Name *data* as the archive the save in progress wrote; a no-op outside one."""

    shared = _ACTIVE.get()
    if shared is None:
        return
    if shared.data is not None and _same_bytes(shared.data, data):
        return
    shared.data = data
    shared.members = {}
    shared.well_formed = set()


def open_archive(source: Any) -> ZipFile:
    """Open *source* (bytes, or a ``BytesIO``) for reading.

    Bytes equal to the archive registered by the save in progress share its
    member reads; anything else opens as ``zipfile`` always did.
    """

    stream = source if isinstance(source, io.BytesIO) else None
    shared = _ACTIVE.get()
    if shared is not None and shared.data is not None:
        data = stream.getvalue() if stream is not None else source
        if isinstance(data, bytes) and _same_bytes(shared.data, data):
            return _SharedReadZipFile(shared.data, shared.members, shared.well_formed)
    return ZipFile(stream if stream is not None else io.BytesIO(source), "r")


def note_well_formed(archive: ZipFile, name: str | ZipInfo) -> None:
    """Record that ``parse_xml_stdlib`` read member *name* of *archive* without an error."""

    if isinstance(archive, _SharedReadZipFile) and (key := _shared_key(archive, name)) is not None:
        archive._shared_well_formed.add(key)


def is_known_well_formed(archive: ZipFile, name: str | ZipInfo) -> bool:
    """Whether an earlier check of this save already parsed member *name* with ``parse_xml_stdlib``."""

    if not isinstance(archive, _SharedReadZipFile):
        return False
    key = _shared_key(archive, name)
    return key is not None and key in archive._shared_well_formed


def _same_bytes(left: bytes, right: bytes) -> bool:
    return left is right or (len(left) == len(right) and left == right)
