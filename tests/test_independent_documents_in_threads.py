# SPDX-License-Identifier: Apache-2.0
"""Different documents in different threads do not reach each other (#1061).

What is shared between them is what the package caches. The tests here start from bytes, not from
``HwpxDocument.new()``, whose cached template has its own test."""

from __future__ import annotations

import io
import sys
import threading
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from zipfile import ZipFile

import pytest

from hwpx import HwpxDocument, _checkpoint
from hwpx.oxml import schema
from hwpx.templates import blank_document_bytes
from hwpx.tools import validator

_THREADS = 8


@pytest.fixture(autouse=True)
def _switch_threads_often() -> Iterator[None]:
    before = sys.getswitchinterval()
    sys.setswitchinterval(1e-6)
    yield
    sys.setswitchinterval(before)


def test_a_document_made_while_the_live_ones_are_listed_waits() -> None:
    """The list of live documents is not added to while another thread goes through it (it raised
    ``RuntimeError: Set changed size during iteration`` out of an edit of an unrelated document)."""

    made = threading.Event()

    def make() -> None:
        HwpxDocument.open(io.BytesIO(blank_document_bytes()))
        made.set()

    with _checkpoint._LIVE_DOCUMENTS_LOCK:
        worker = threading.Thread(target=make)
        worker.start()
        assert not made.wait(0.5)
    worker.join(30)
    assert made.is_set()


def test_schema_violations_of_one_document_are_not_given_to_another() -> None:
    with ZipFile(io.BytesIO(blank_document_bytes())) as archive:
        clean = archive.read("Contents/section0.xml")
    broken = clean.replace(b"<hp:run ", b'<hp:run bogus="1" ')
    assert broken != clean
    payloads = (clean, broken)
    alone = [validator._owpml_violations(payload, "section") for payload in payloads]
    assert alone[0] != alone[1]

    with ThreadPoolExecutor(_THREADS) as pool:
        together = list(pool.map(lambda i: validator._owpml_violations(payloads[i % 2], "section"), range(400)))
    assert [i for i, found in enumerate(together) if found != alone[i % 2]] == []


def test_two_schemas_are_not_compiled_at_once() -> None:
    """The first saves of a process, in several threads, could fail with ``XMLSchemaParseError``."""

    loaded = threading.Event()

    def load() -> None:
        schema.load_schema(validator._DEFAULT_SCHEMA_DIR / validator._OWPML_SCHEMAS["section"])
        loaded.set()

    with schema._COMPILE_LOCK:
        worker = threading.Thread(target=load)
        worker.start()
        assert not loaded.wait(0.5)
    worker.join(30)
    assert loaded.is_set()


def test_documents_made_edited_saved_and_reopened_together_hold_their_own_content() -> None:
    def one(number: int) -> tuple[bytes, list[str], str]:
        doc = HwpxDocument.open(io.BytesIO(blank_document_bytes()), seed=number)
        doc.add_paragraph(f"문서 {number}")
        doc.add_table(3, 3).cell(1, 1).text = f"칸 {number}"
        data = doc.to_bytes()
        reopened = HwpxDocument.open(io.BytesIO(data))
        texts = [paragraph.text for paragraph in reopened.paragraphs if paragraph.text]
        return data, texts, reopened.tables.all[0].cell(1, 1).text

    with ThreadPoolExecutor(_THREADS) as pool:
        together = list(pool.map(one, range(104)))
    for number, (data, texts, cell) in enumerate(together):
        assert f"문서 {number}" in texts
        assert cell == f"칸 {number}"
    for number in range(0, 104, 13):  # the same bytes as the document made alone, part by part
        alone, _, _ = one(number)
        with ZipFile(io.BytesIO(alone)) as one_archive, ZipFile(io.BytesIO(together[number][0])) as other:
            assert one_archive.namelist() == other.namelist()
            for name in one_archive.namelist():
                assert one_archive.read(name) == other.read(name), (number, name)
