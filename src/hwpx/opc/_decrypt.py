# SPDX-License-Identifier: Apache-2.0
"""Decrypt the parts of a password-protected HWPX (ODF package encryption).

What Hancom Office Hangul 2024 (13.0.0.653) writes for a document password, measured on
2026-12-11 against the same document saved without one (``docs/encrypted-hwpx-feasibility.md``):

* ``META-INF/manifest.xml`` carries one ``odf:file-entry`` with ``odf:encryption-data`` per
  encrypted part; those parts are stored (not deflated) in the ZIP and their bytes are ciphertext.
* start key = SHA-256 of the password's **CP949** bytes (``?`` for each UTF-16 unit of a character
  CP949 cannot spell); key = PBKDF2-HMAC-SHA1(start key, salt,
  iteration count, key size); cipher = AES-256-CBC with the manifest's IV.
* the plaintext of the cipher is the raw-deflated part followed by 0x00 bytes up to the block
  size (no PKCS#7 padding); ``size`` is the inflated length and the ``sha256-1k`` checksum is the
  SHA-256 of the first 1024 bytes of the **inflated** part.

Anything that declares other algorithms is refused, not guessed at. A distribution (배포용) document
uses the same container with a key that is not the reader's password; it is not handled here.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import zlib
from dataclasses import dataclass
from typing import Mapping

from ..errors import HwpxEncryptionError
from .security import _ODF_MANIFEST_PATH, _current_limits, _xml_local_name, parse_xml_stdlib

__all__ = ["decrypt_parts", "PLAIN_ODF_MANIFEST"]

#: The ``META-INF/manifest.xml`` Hancom writes for a document that is not encrypted.
PLAIN_ODF_MANIFEST = (
    b'<?xml version="1.0" encoding="UTF-8" standalone="yes" ?>'
    b'<odf:manifest xmlns:odf="urn:oasis:names:tc:opendocument:xmlns:manifest:1.0"/>'
)

_AES256_CBC = "http://www.w3.org/2001/04/xmlenc#aes256-cbc"
_PBKDF2 = "urn:oasis:names:tc:opendocument:xmlns:manifest:1.0#pbkdf2"
_SHA256_START_KEYS = frozenset(
    {
        "http://www.w3.org/2000/09/xmldsig#sha256",
        "http://www.w3.org/2001/04/xmlenc#sha256",
    }
)
_SHA256_1K = "urn:oasis:names:tc:opendocument:xmlns:manifest:1.0#sha256-1k"
_CHECKSUM_SPAN = 1024
_AES_BLOCK = 16
#: Hancom writes 1024. The bound keeps a crafted manifest from buying minutes of key derivation.
MAX_PBKDF2_ITERATIONS = 1_000_000
MAX_ENCRYPTED_PARTS = 10_000


@dataclass(frozen=True)
class _PartEncryption:
    part: str
    size: int
    checksum: bytes
    iv: bytes
    salt: bytes
    iterations: int
    key_size: int


def _unsupported(message: str, **context: object) -> HwpxEncryptionError:
    return HwpxEncryptionError(
        message,
        code="open-encryption-unsupported",
        context=dict(context),
        suggestion="한컴오피스에서 문서 암호를 해제하고 다시 저장한 뒤 여세요.",
    )


def _attributes(element: object) -> dict[str, str]:
    return {_xml_local_name(key): value for key, value in element.attrib.items()}  # type: ignore[attr-defined]


def _b64(value: str | None, what: str, part: str) -> bytes:
    try:
        return base64.b64decode(value or "", validate=True)
    except (binascii.Error, ValueError):
        raise _unsupported(
            f"암호화 선언의 {what} 값을 읽을 수 없습니다('{part}').", part=part, field=what
        ) from None


def _integer(value: str | None, what: str, part: str) -> int:
    try:
        number = int(value or "")
    except ValueError:
        number = -1
    if number < 0:
        raise _unsupported(
            f"암호화 선언의 {what} 값을 읽을 수 없습니다('{part}').", part=part, field=what
        )
    return number


def _declarations(manifest: bytes) -> list[_PartEncryption]:
    """Every encrypted part's declaration, each checked against what this module reads."""

    try:
        root = parse_xml_stdlib(manifest, part_name=_ODF_MANIFEST_PATH)
    except ValueError as exc:
        raise _unsupported("암호화 선언(META-INF/manifest.xml)을 읽을 수 없습니다.") from exc
    found: list[_PartEncryption] = []
    for entry in root.iter():
        if _xml_local_name(entry.tag) != "file-entry":
            continue
        data = next((c for c in entry if _xml_local_name(c.tag) == "encryption-data"), None)
        if data is None:
            continue
        entry_attrs = _attributes(entry)
        part = (entry_attrs.get("full-path") or "").strip().replace("\\", "/").lstrip("/")
        if not part:
            raise _unsupported("암호화 선언에 파트 이름이 없습니다.")
        children = {_xml_local_name(child.tag): _attributes(child) for child in data}
        data_attrs = _attributes(data)
        algorithm = children.get("algorithm", {})
        derivation = children.get("key-derivation", {})
        start_key = children.get("start-key-generation", {})
        declared = {
            "algorithm": algorithm.get("algorithm-name"),
            "key-derivation": derivation.get("key-derivation-name"),
            "start-key-generation": start_key.get("start-key-generation-name"),
            "checksum-type": data_attrs.get("checksum-type"),
        }
        key_size = _integer(derivation.get("key-size"), "key-size", part)
        if (
            declared["algorithm"] != _AES256_CBC
            or declared["key-derivation"] != _PBKDF2
            or declared["start-key-generation"] not in _SHA256_START_KEYS
            or declared["checksum-type"] != _SHA256_1K
            or key_size != 32
            or _integer(start_key.get("key-size") or "32", "start-key-size", part) != 32
        ):
            raise _unsupported(
                f"이 문서의 암호화 방식은 지원하지 않습니다('{part}').",
                part=part,
                declared={key: value for key, value in declared.items() if value is not None},
            )
        iterations = _integer(derivation.get("iteration-count"), "iteration-count", part)
        if not 1 <= iterations <= MAX_PBKDF2_ITERATIONS:
            raise _unsupported(
                f"암호화 선언의 반복 횟수가 허용 범위를 벗어납니다('{part}': {iterations}).",
                part=part,
                iterations=iterations,
            )
        iv = _b64(algorithm.get("initialisation-vector"), "initialisation-vector", part)
        if len(iv) != _AES_BLOCK:
            raise _unsupported(
                f"암호화 선언의 IV 길이가 맞지 않습니다('{part}').", part=part, field="initialisation-vector"
            )
        found.append(
            _PartEncryption(
                part=part,
                size=_integer(entry_attrs.get("size"), "size", part),
                checksum=_b64(data_attrs.get("checksum"), "checksum", part),
                iv=iv,
                salt=_b64(derivation.get("salt"), "salt", part),
                iterations=iterations,
                key_size=key_size,
            )
        )
        if len(found) > MAX_ENCRYPTED_PARTS:
            raise _unsupported("암호화 선언의 파트 수가 너무 많습니다.")
    return found


def _hancom_password_bytes(password: str) -> bytes:
    """*password* as Hancom hashes it: CP949, with ``?`` for what CP949 cannot spell.

    Measured on Hancom 2024: a Korean password opens only as its CP949 bytes, and a character
    outside CP949 becomes one ``?`` per UTF-16 code unit (an emoji is ``??``, ``é`` is ``?``)."""

    out = bytearray()
    for character in password:
        try:
            out += character.encode("cp949")
        except UnicodeEncodeError:
            out += b"?" * (len(character.encode("utf-16-le")) // 2)
    return bytes(out)


def _start_key(password_bytes: bytes) -> bytes:
    """The start key the manifest names (``start-key-generation`` = SHA-256) for *password_bytes*.

    The file format prescribes this single SHA-256; it is not how the password is protected.
    The key that decrypts a part is PBKDF2-HMAC-SHA1 over this digest with the manifest's salt
    and iteration count, and nothing here is stored. A file Hancom wrote cannot be read with a
    slower hash in this place."""

    return hashlib.sha256(password_bytes).digest()


def _password_encodings(password: str) -> list[bytes]:
    """The byte spellings of *password* to try, Hancom's own first.

    UTF-8 is tried after it for a file another writer made; the part checksum decides."""

    candidates = [_hancom_password_bytes(password)]
    try:
        utf8 = password.encode("utf-8")
    except UnicodeEncodeError:  # a lone surrogate
        return candidates
    if utf8 not in candidates:
        candidates.append(utf8)
    return candidates


def _aes_cbc_decrypt(key: bytes, iv: bytes, ciphertext: bytes) -> bytes:
    try:
        from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
    except ImportError:
        raise HwpxEncryptionError(
            "암호가 걸린 HWPX를 열려면 cryptography 패키지가 필요합니다.",
            code="open-crypto-missing",
            suggestion='pip install "python-hwpx[crypto]" 로 설치한 뒤 다시 여세요.',
        ) from None
    decryptor = Cipher(algorithms.AES(key), modes.CBC(iv)).decryptor()
    return decryptor.update(ciphertext) + decryptor.finalize()


def _inflate(data: bytes, declared_size: int, limit: int) -> bytes | None:
    """The raw-deflated part in *data* (zero bytes may follow it), or ``None`` when it is not one."""

    inflater = zlib.decompressobj(-zlib.MAX_WBITS)
    try:
        plain = inflater.decompress(data, min(declared_size, limit) + 1)
    except zlib.error:
        return None
    if not inflater.eof or len(plain) != declared_size:
        return None
    if inflater.unused_data.strip(b"\x00"):
        return None  # what follows the stream is only the zero fill
    return plain


def _decrypt_part(
    declaration: _PartEncryption, ciphertext: bytes, start_key: bytes, limit: int
) -> bytes | None:
    """The part's plain bytes, or ``None`` when *start_key* does not open it."""

    if not ciphertext or len(ciphertext) % _AES_BLOCK:
        raise _unsupported(
            f"암호화된 파트의 길이가 블록 크기의 배수가 아닙니다('{declaration.part}').",
            part=declaration.part, damaged=True,
        )
    key = hashlib.pbkdf2_hmac(
        "sha1", start_key, declaration.salt, declaration.iterations, declaration.key_size
    )
    plain = _inflate(_aes_cbc_decrypt(key, declaration.iv, ciphertext), declaration.size, limit)
    if plain is None:
        return None
    digest = hashlib.sha256(plain[:_CHECKSUM_SPAN]).digest()
    return plain if hmac.compare_digest(digest, declaration.checksum) else None


def _unreadable_part(part: str) -> HwpxEncryptionError:
    return _unsupported(
        f"암호는 맞지만 파트를 풀지 못했습니다('{part}'): 파일이 손상됐을 수 있습니다.",
        part=part, damaged=True,
    )


def decrypt_parts(files: Mapping[str, bytes], password: str) -> dict[str, bytes]:
    """*files* with every part the ODF manifest declares encrypted replaced by its plain bytes.

    The manifest itself becomes the empty one of an unprotected document, so the result is the
    package as Hancom would have saved it without a password. *files* is not changed. Raises
    :class:`HwpxEncryptionError`; a package that declares no encryption is returned as a copy.
    """

    manifest = files.get(_ODF_MANIFEST_PATH)
    declarations = _declarations(manifest) if manifest else []
    result = dict(files)
    if not declarations:
        return result
    limits = _current_limits()
    for declaration in declarations:
        if declaration.part not in files:
            raise _unsupported(
                f"암호화 선언이 가리키는 파트가 없습니다('{declaration.part}').", part=declaration.part
            )
        if declaration.size > limits.max_member_bytes:
            raise _unsupported(
                f"암호화된 파트의 선언 크기가 읽기 상한을 넘습니다('{declaration.part}').",
                part=declaration.part,
                size=declaration.size,
            )
    total = sum(declaration.size for declaration in declarations)
    if total > limits.max_total_uncompressed_bytes:
        raise _unsupported("암호화된 파트의 선언 크기 합이 읽기 상한을 넘습니다.", size=total)

    start_keys = [_start_key(encoded) for encoded in _password_encodings(password)]
    first = declarations[0]
    opened: tuple[bytes, bytes] | None = None
    for start_key in start_keys:
        plain = _decrypt_part(first, files[first.part], start_key, limits.max_member_bytes)
        if plain is not None:
            opened = (start_key, plain)
            break
    if opened is None:
        # Adjacent parts can both be damaged. Probe the second and last
        # declarations, keeping the cost of a wrong password bounded.
        probes = declarations[1:2]
        if len(declarations) > 2:
            probes.append(declarations[-1])
        for other in probes:
            for start_key in start_keys:
                if _decrypt_part(other, files[other.part], start_key, limits.max_member_bytes) is not None:
                    raise _unreadable_part(first.part)
        raise HwpxEncryptionError(
            "암호를 확인하지 못했습니다. 암호가 다르거나 암호화된 파트가 손상됐을 수 있습니다.",
            code="open-password-wrong",
            context={"part": first.part},
            suggestion="암호를 확인하세요. 암호가 맞다면 손상되지 않은 원본으로 다시 시도하세요.",
        )
    start_key, result[first.part] = opened
    for declaration in declarations[1:]:
        plain = _decrypt_part(
            declaration, files[declaration.part], start_key, limits.max_member_bytes
        )
        if plain is None:
            raise _unreadable_part(declaration.part)
        result[declaration.part] = plain
    result[_ODF_MANIFEST_PATH] = PLAIN_ODF_MANIFEST
    return result
