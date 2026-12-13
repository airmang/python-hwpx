# SPDX-License-Identifier: Apache-2.0
"""A password-protected HWPX opens with ``password=``; what it saves is not encrypted.

Two kinds of input. ``tests/data/encrypted`` holds what Hancom Office Hangul 2024
(13.0.0.653) saved with a document password and as a distribution document, plus the part hashes
of the same documents saved without protection. The packages built here follow the same scheme
(``docs/encrypted-hwpx-feasibility.md``) for the cases Hancom gave no sample of.
"""
from __future__ import annotations

import base64
import builtins
import hashlib
import io
import json
import warnings
import zipfile
import zlib
from pathlib import Path

import pytest
from lxml import etree

from hwpx import HwpxDocument
from hwpx.errors import HwpxEncryptionError, HwpxTypeError, SaveError
from hwpx.opc._decrypt import _start_key
from hwpx.opc.package import HwpxPackage

pytest.importorskip("cryptography")
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes  # noqa: E402

FIXTURES = Path(__file__).parent / "data" / "encrypted"
ODF = "urn:oasis:names:tc:opendocument:xmlns:manifest:1.0"
AES = "http://www.w3.org/2001/04/xmlenc#aes256-cbc"
_ENCRYPTED_PREFIXES = ("Contents/header", "Contents/section", "BinData/", "Preview/PrvText")


def _b64(data: bytes) -> str:
    return base64.b64encode(data).decode()


def _encrypt(
    plain: bytes,
    password: str,
    *,
    encoding: str = "cp949",
    algorithm: str = AES,
    iterations: int = 1024,
) -> bytes:
    """*plain* (an HWPX archive) protected the way Hancom protects a document with a password."""

    iv = bytes(range(16))
    start_key = _start_key(password.encode(encoding))
    key = hashlib.pbkdf2_hmac("sha1", start_key, iv, min(iterations, 4096), 32)
    out = io.BytesIO()
    entries = []
    with zipfile.ZipFile(io.BytesIO(plain)) as source, zipfile.ZipFile(out, "w") as target:
        for info in source.infolist():
            data = source.read(info)
            name = info.filename
            if name == "META-INF/manifest.xml":
                continue
            if not (name.startswith(_ENCRYPTED_PREFIXES) or name == "settings.xml"):
                target.writestr(info, data)
                continue
            deflater = zlib.compressobj(9, zlib.DEFLATED, -15)
            deflated = deflater.compress(data) + deflater.flush()
            deflated += b"\x00" * (-len(deflated) % 16)
            encryptor = Cipher(algorithms.AES(key), modes.CBC(iv)).encryptor()
            target.writestr(
                zipfile.ZipInfo(name),
                encryptor.update(deflated) + encryptor.finalize(),
                compress_type=zipfile.ZIP_STORED,
            )
            entries.append(
                f'<odf:file-entry full-path="{name}" media-type="application/xml" size="{len(data)}">'
                f'<odf:encryption-data checksum-type="{ODF}#sha256-1k"'
                f' checksum="{_b64(hashlib.sha256(data[:1024]).digest())}">'
                f'<odf:algorithm algorithm-name="{algorithm}" initialisation-vector="{_b64(iv)}"/>'
                f'<odf:key-derivation key-derivation-name="{ODF}#pbkdf2" key-size="32"'
                f' iteration-count="{iterations}" salt="{_b64(iv)}"/>'
                '<odf:start-key-generation'
                ' start-key-generation-name="http://www.w3.org/2000/09/xmldsig#sha256" key-size="32"/>'
                "</odf:encryption-data></odf:file-entry>"
            )
        target.writestr(
            "META-INF/manifest.xml",
            '<?xml version="1.0" encoding="UTF-8" standalone="yes" ?>'
            f'<odf:manifest xmlns:odf="{ODF}">{"".join(entries)}</odf:manifest>',
        )
    return out.getvalue()


def _plain(text: str = "암호 시험 abc") -> bytes:
    document = HwpxDocument.new()
    document.add_paragraph(text)
    return document.to_bytes()


def _parts(archive: bytes | Path) -> dict[str, bytes]:
    source = io.BytesIO(archive) if isinstance(archive, bytes) else archive
    with zipfile.ZipFile(source) as zf:
        return {info.filename: zf.read(info) for info in zf.infolist()}


def _texts(document: HwpxDocument) -> list[str]:
    return [paragraph.text for paragraph in document.paragraphs]


# --------------------------------------------------------------------------
# 한/글 2024 저장본
# --------------------------------------------------------------------------


def _twin(name: str) -> dict:
    return json.loads((FIXTURES / "unprotected-twins.json").read_text(encoding="utf-8"))[name]


def _assert_parts_equal_the_twin(package: HwpxPackage, twin: dict) -> None:
    # Hancom renames a picture (image1.png -> image1.PNG) and drops the preview image when it
    # protects a document; every part it encrypts is byte for byte the unprotected one.
    expected = {part.lower(): tuple(fact) for part, fact in twin["parts"].items()}
    seen = set()
    for part in package.part_names():
        if part.lower() in expected:
            data = package.read(part)
            assert (hashlib.sha256(data).hexdigest(), len(data)) == expected[part.lower()], part
            seen.add(part.lower())
    assert seen == set(expected)


def _text(document: HwpxDocument) -> str:
    return "\n".join(text for text in _texts(document) if text)


@pytest.mark.parametrize(
    ("name", "password"),
    [("pw-ascii.hwpx", "hwpx-Test-1234"), ("pw-korean.hwpx", "한글암호12")],
)
def test_a_hancom_password_document_decrypts_to_the_unprotected_save(name: str, password: str) -> None:
    twin = _twin("plain.hwpx")
    _assert_parts_equal_the_twin(HwpxPackage.open(FIXTURES / name, password=password), twin)
    document = HwpxDocument.open(FIXTURES / name, password=password)
    assert twin["text"].split("\n")[0] in _text(document)


def test_a_hancom_password_document_refuses_a_wrong_password() -> None:
    with pytest.raises(HwpxEncryptionError) as excinfo:
        HwpxDocument.open(FIXTURES / "pw-korean.hwpx", password="hwpx-Test-1234")
    assert excinfo.value.code == "open-password-wrong"


def test_a_hancom_distribution_document_does_not_open_with_its_password() -> None:
    with pytest.raises(etree.XMLSyntaxError) as excinfo:
        HwpxDocument.open(FIXTURES / "dist.hwpx", password="dist-1234")
    error = excinfo.value
    assert error.code == "open-encrypted"  # type: ignore[attr-defined]
    assert error.context["protection"] == "distribution"  # type: ignore[attr-defined]


def test_hancom_documents_say_which_protection_they_carry() -> None:
    for name, protection in (("pw-ascii.hwpx", "password"), ("dist.hwpx", "distribution")):
        with pytest.raises(etree.XMLSyntaxError) as excinfo:
            HwpxDocument.open(FIXTURES / name)
        assert excinfo.value.context["protection"] == protection  # type: ignore[attr-defined]


# --------------------------------------------------------------------------
# 같은 방식으로 만든 패키지
# --------------------------------------------------------------------------


def test_path_bytes_and_stream_open_with_the_password(tmp_path: Path) -> None:
    protected = _encrypt(_plain(), "한글암호12")
    path = tmp_path / "pw.hwpx"
    path.write_bytes(protected)

    for source in (path, str(path), protected, io.BytesIO(protected)):
        assert _texts(HwpxDocument.open(source, password="한글암호12"))[-1] == "암호 시험 abc"


def test_without_a_password_the_error_names_the_argument(tmp_path: Path) -> None:
    with pytest.raises(etree.XMLSyntaxError) as excinfo:
        HwpxDocument.open(_encrypt(_plain(), "pw"))
    assert excinfo.value.code == "open-encrypted"  # type: ignore[attr-defined]
    assert "password=" in str(excinfo.value)


def test_a_wrong_password_says_so_and_keeps_the_password_out_of_the_error() -> None:
    with pytest.raises(HwpxEncryptionError) as excinfo:
        HwpxDocument.open(_encrypt(_plain(), "right-password"), password="wrong-secret")
    error = excinfo.value
    assert isinstance(error, ValueError) and error.code == "open-password-wrong"
    assert "wrong-secret" not in f"{error} {error.context} {error.suggestion}"


def test_a_hancom_password_outside_cp949_opens_as_typed_and_as_hancom_hashes_it() -> None:
    # Hancom hashes one "?" per UTF-16 unit of a character CP949 cannot spell.
    for password in ("pw-😀-é", "pw-??-?"):
        package = HwpxPackage.open(FIXTURES / "pw-nonkr.hwpx", password=password)
        _assert_parts_equal_the_twin(package, _twin("plain.hwpx"))
    with pytest.raises(HwpxEncryptionError):
        HwpxDocument.open(FIXTURES / "pw-nonkr.hwpx", password="pw-?-?")


def test_a_hancom_document_with_two_sections_and_three_pictures_decrypts() -> None:
    twin = _twin("plain-multi.hwpx")
    assert len(twin["parts"]) == 7  # header, two sections, PNG/JPG/BMP, preview text
    _assert_parts_equal_the_twin(HwpxPackage.open(FIXTURES / "pw-multi.hwpx", password="hwpx-Test-1234"), twin)
    document = HwpxDocument.open(FIXTURES / "pw-multi.hwpx", password="hwpx-Test-1234")
    assert len(document.sections) == 2
    for line in twin["text"].split("\n"):
        assert line in _text(document)


def test_a_password_another_writer_hashed_as_utf8_opens_too() -> None:
    protected = _encrypt(_plain(), "pw-😀-é", encoding="utf-8")
    assert _texts(HwpxDocument.open(protected, password="pw-😀-é"))[-1] == "암호 시험 abc"


def test_the_fill_after_the_deflate_stream_is_zero_bytes_or_nothing() -> None:
    from hwpx.opc._decrypt import _inflate

    data = "채움 시험 ".encode() * 40
    deflater = zlib.compressobj(9, zlib.DEFLATED, -15)
    deflated = deflater.compress(data) + deflater.flush()

    assert _inflate(deflated, len(data), 1 << 20) == data  # a stream that ends on a block: no fill
    assert _inflate(deflated + b"\x00" * 11, len(data), 1 << 20) == data  # Hancom's zero fill
    assert _inflate(deflated + b"\x05" * 5, len(data), 1 << 20) is None  # anything else is not ours
    assert _inflate(deflated, len(data) - 1, 1 << 20) is None  # the declared size must hold
    assert _inflate(deflated, len(data), 16) is None  # and stay under the reading limit


def test_a_document_that_is_not_encrypted_ignores_the_password() -> None:
    assert _texts(HwpxDocument.open(_plain(), password="unused"))[-1] == "암호 시험 abc"


def test_a_password_that_is_not_text_is_refused_without_showing_it() -> None:
    with pytest.raises(HwpxTypeError) as excinfo:
        HwpxDocument.open(_plain(), password=b"secret-bytes")  # type: ignore[arg-type]
    assert excinfo.value.code == "open-password-invalid"
    assert "secret-bytes" not in str(excinfo.value)


def test_other_declared_encryption_is_refused_not_guessed() -> None:
    blowfish = _encrypt(_plain(), "pw", algorithm="urn:oasis:names:tc:opendocument:xmlns:manifest:1.0#blowfish")
    with pytest.raises(HwpxEncryptionError) as excinfo:
        HwpxDocument.open(blowfish, password="pw")
    assert excinfo.value.code == "open-encryption-unsupported"

    costly = _encrypt(_plain(), "pw", iterations=2_000_000_000)
    with pytest.raises(HwpxEncryptionError) as excinfo:
        HwpxDocument.open(costly, password="pw")
    assert excinfo.value.code == "open-encryption-unsupported"
    assert excinfo.value.context["iterations"] == 2_000_000_000


def test_a_part_damaged_after_encryption_is_not_called_a_wrong_password() -> None:
    protected = _encrypt(_plain(), "pw")
    out = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(protected)) as source, zipfile.ZipFile(out, "w") as target:
        for info in source.infolist():
            data = source.read(info)
            if info.filename == "settings.xml":
                data = bytes(reversed(data))
            target.writestr(info, data)
    with pytest.raises(HwpxEncryptionError) as excinfo:
        HwpxDocument.open(out.getvalue(), password="pw")
    assert excinfo.value.code == "open-encryption-unsupported"
    assert excinfo.value.context["part"] == "settings.xml"


def test_without_cryptography_the_error_names_the_extra(monkeypatch: pytest.MonkeyPatch) -> None:
    real_import = builtins.__import__

    def no_cryptography(name: str, *args: object, **kwargs: object):
        if name.startswith("cryptography"):
            raise ImportError(name)
        return real_import(name, *args, **kwargs)

    protected = _encrypt(_plain(), "pw")
    monkeypatch.setattr(builtins, "__import__", no_cryptography)
    with pytest.raises(HwpxEncryptionError) as excinfo:
        HwpxDocument.open(protected, password="pw")
    assert excinfo.value.code == "open-crypto-missing"
    assert "python-hwpx[crypto]" in excinfo.value.suggestion


# --------------------------------------------------------------------------
# 저장: 암호 없는 파일이 되고, 암호 걸린 원본은 덮어쓰지 않는다
# --------------------------------------------------------------------------


def test_saving_writes_an_unencrypted_file_and_says_so(tmp_path: Path) -> None:
    source = tmp_path / "pw.hwpx"
    source.write_bytes(_encrypt(_plain(), "pw"))
    document = HwpxDocument.open(source, password="pw")
    document.add_paragraph("고친 줄")

    target = tmp_path / "out.hwpx"
    with pytest.warns(UserWarning, match="NOT encrypted"):
        document.save(target)

    reopened = HwpxDocument.open(target)  # no password
    assert _texts(reopened)[-2:] == ["암호 시험 abc", "고친 줄"]
    assert b"encryption-data" not in _parts(target)["META-INF/manifest.xml"]

    stream = io.BytesIO()
    with pytest.warns(UserWarning, match="NOT encrypted"):
        document.save(stream)
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        assert HwpxDocument.open(document.to_bytes()).paragraphs  # to_bytes: no warning


def test_the_protected_source_is_never_written_over(tmp_path: Path) -> None:
    source = tmp_path / "pw.hwpx"
    protected = _encrypt(_plain(), "pw")
    source.write_bytes(protected)
    document = HwpxDocument.open(source, password="pw")

    for save in (
        lambda: document.save(source),
        lambda: document.save(str(tmp_path / "." / "pw.hwpx")),
        lambda: document.package.save(source),
    ):
        with pytest.raises(SaveError) as excinfo:
            save()
        assert excinfo.value.code == "save-over-password-source"
    assert source.read_bytes() == protected


def test_an_ordinary_document_saves_over_its_source_without_the_warning(tmp_path: Path) -> None:
    source = tmp_path / "plain.hwpx"
    source.write_bytes(_plain())
    document = HwpxDocument.open(source, password="unused")
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        document.save(source)


def test_the_password_bytes_follow_hancom_for_characters_outside_cp949() -> None:
    from hwpx.opc._decrypt import _hancom_password_bytes

    assert _hancom_password_bytes("hwpx-Test-1234") == b"hwpx-Test-1234"
    assert _hancom_password_bytes("한글암호12") == "한글암호12".encode("cp949")
    assert _hancom_password_bytes("pw-😀-é") == b"pw-??-?"


@pytest.mark.parametrize("parts", [1, 2, 3])
def test_check_distinguishes_confirmed_damage_from_an_unverifiable_password(parts: int) -> None:
    from hwpx.opc._decrypt import _declarations
    from hwpx.tools.check import check

    # Keep each part valid at the ZIP layer. Only the final part of the
    # three-part sample can still verify the supplied password.
    secret = "private-passphrase"
    plain = _plain()
    with zipfile.ZipFile(io.BytesIO(plain)) as z:
        files = {name: z.read(name) for name in z.namelist()}
    selected = ["Contents/header.xml", "Contents/section0.xml", "settings.xml"][:parts]
    with zipfile.ZipFile(io.BytesIO(_encrypt(plain, secret))) as z:
        manifest = etree.fromstring(z.read("META-INF/manifest.xml"))
        for entry in list(manifest):
            name = entry.get("full-path")
            if name not in selected:
                manifest.remove(entry)
                continue
            raw = z.read(name)
            files[name] = bytes([raw[0] ^ 1]) + raw[1:] if name in selected[:2] else raw
        files["META-INF/manifest.xml"] = etree.tostring(manifest)
    assert len(_declarations(files["META-INF/manifest.xml"])) == parts
    target = io.BytesIO()
    with zipfile.ZipFile(target, "w") as out:
        for name, data in files.items():
            out.writestr(name, data)
    report = check(target.getvalue(), password=secret)
    assert not report.complete and secret not in str(report.to_dict())
    if parts == 3:
        assert not report.ok and report.at("cannot-open")
        assert report.at("cannot-open")[0].part in selected[:2]
    else:
        assert report.ok and not report.at("cannot-open")
        assert any("incorrect password or damaged" in item.message for item in report.findings)
        assert not check(target.getvalue(), password=secret, fail_on="note").ok
