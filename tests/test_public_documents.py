# SPDX-License-Identifier: Apache-2.0
"""Offline coverage of the public corpus runner with a Hancom-saved input."""

from __future__ import annotations

import io
import json
from pathlib import Path

import pytest
from fuzz import public_documents as public


def test_frozen_inputs_are_distinct_and_complete():
    raw = public.MANIFEST.read_bytes()
    items = public.corpus(raw)
    assert len(items) == 19
    for invalid in (items[:-1], items[:-1] + items[:1]):
        with pytest.raises(ValueError):
            public.corpus(json.dumps(invalid))


def test_live_path_rejects_substituted_bytes(monkeypatch):
    item = public.corpus(public.MANIFEST.read_bytes())[0]

    def wrong_document(url, timeout):
        assert (
            url.startswith("https://www.korea.kr/")
            and item["id"] in url
            and timeout > 0
        )
        return io.BytesIO(b"unexpected")

    monkeypatch.setattr(public, "urlopen", wrong_document)
    assert public.evaluate(item, None)["issues"] == ["input-error"]


def test_replay_pins_the_input_and_requires_all_routes(tmp_path, monkeypatch):
    source = Path(__file__).parent / "fixtures/hancom_saved/formfit_inline_objects.hwpx"
    data = source.read_bytes()
    item = {"id": "1", "bytes": len(data), "sha256": public.sha(data)}
    path = tmp_path / "1.hwpx"
    path.write_bytes(data)
    monkeypatch.setattr(public, "corpus", lambda raw: [item])
    args = ["--inputs", str(tmp_path), "--id", "1", "--out"]
    assert public.main([*args, str(tmp_path / "success")]) == 0
    (row,) = json.loads((tmp_path / "success/report.json").read_bytes())["results"]
    assert [r["route"] for r in row["cases"]] == ["noop", "direct", "preview", "reopen"]
    assert sum("middle" in r for r in row["cases"]) == 2
    assert len(row["targets"]) == 2 and path.read_bytes() == data
    monkeypatch.setattr(public, "targets", lambda root: [])
    assert public.main([*args, str(tmp_path / "miss")]) == 1
    path.write_bytes(bytes(len(data)))
    assert public.main([*args, str(tmp_path / "changed")]) == 1
    (failed,) = json.loads((tmp_path / "changed/report.json").read_bytes())["results"]
    assert failed["issues"] == ["input-error"] and not failed["cases"]
    path.unlink()
    assert public.evaluate(item, tmp_path)["issues"] == ["input-error"]
    with pytest.raises(SystemExit):
        public.main(["--id", "missing", "--out", str(tmp_path / "empty")])
