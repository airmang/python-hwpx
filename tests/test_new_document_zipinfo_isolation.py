# SPDX-License-Identifier: Apache-2.0
"""Regression: building new documents must not mutate the cached template members.

``_blank_document_members()`` is ``lru_cache``-d and hands out the same
``ZipInfo`` objects to every caller. ``zipfile`` rewrites CRC, sizes and the
header offset on a ``ZipInfo`` as it writes it, so writing with the shared
object corrupts the cache and races between threads.
"""

from __future__ import annotations

import io
from datetime import datetime, timezone
from zipfile import ZipFile, ZipInfo

from hwpx.templates import (
    _CONTENT_HPF,
    _blank_document_members,
    blank_document_bytes,
    new_document_bytes,
)


def _snapshot(info: ZipInfo) -> dict[str, object]:
    return {name: getattr(info, name, None) for name in ZipInfo.__slots__}


def test_new_document_bytes_does_not_mutate_cached_template_entries() -> None:
    # Start from a freshly parsed cache so earlier calls in this process
    # cannot hide a mutation.
    _blank_document_members.cache_clear()
    before = {
        info.filename: _snapshot(info) for info, _ in _blank_document_members()
    }
    fixed = datetime(2026, 1, 2, 3, 4, 5, tzinfo=timezone.utc)

    first = new_document_bytes(created=fixed)
    second = new_document_bytes(created=fixed)

    after = {
        info.filename: _snapshot(info) for info, _ in _blank_document_members()
    }
    assert after == before, "cached ZipInfo objects were modified by new_document_bytes()"

    # Output stays deterministic for identical inputs.
    assert first == second

    # Every member other than content.hpf is the skeleton's payload unchanged.
    with ZipFile(io.BytesIO(first)) as out, ZipFile(io.BytesIO(blank_document_bytes())) as src:
        assert out.namelist() == src.namelist()
        for name in src.namelist():
            if name == _CONTENT_HPF:
                continue
            assert out.read(name) == src.read(name), name
        content = out.read(_CONTENT_HPF)
    assert b'name="CreatedDate" content="text">2026-01-02T03:04:05Z</opf:meta>' in content
    assert b'name="ModifiedDate" content="text">2026-01-02T03:04:05Z</opf:meta>' in content
