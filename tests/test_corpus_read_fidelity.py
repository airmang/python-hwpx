# SPDX-License-Identifier: Apache-2.0
"""Run-format round-trip on every pinned hwpxlib document. No visual claim."""
from __future__ import annotations

import hashlib
import json
from collections import Counter
from pathlib import Path

import pytest

from hwpx.tools.read_fidelity import corpus_fidelity

CORPUS = Path(__file__).parent / "fixtures" / "hwpxlib_corpus"
# 19cb8fdd changed only Contents/content.hpf in the vendored SimpleVideo.
# Keep the original upstream hash in the manifest, and pin both sides here.
_LOCAL = {
    ("reader_writer__SimpleVideo.hwpx", "dd415c756a105236bf0ef398015f71751b30e3888e188c1ffed29ecefad0e7df"):
        "beabead7d20f1317ca1d51ae4bb51d3cbffedf2af4025683056fa2d626e01860",
}


def _corpus_paths() -> list[Path]:
    manifest = json.loads((CORPUS / "manifest.json").read_text(encoding="utf-8"))
    samples = manifest["samples"]
    assert len(samples) == manifest["count"] == 47
    paths = [CORPUS / entry["file"] for entry in samples]
    assert Counter(paths) == Counter(CORPUS.glob("*.hwpx"))
    for entry, path in zip(samples, paths):
        expected = _LOCAL.get((entry["file"], entry["sha256"]), entry["sha256"])
        assert hashlib.sha256(path.read_bytes()).hexdigest() == expected, path.name
    return paths


def _require_complete(paths, report):
    assert paths and len(set(paths)) == len(paths), "empty or duplicate corpus"
    assert not report["errors"], report["errors"]
    assert report["files"] == len(paths)
    assert Counter(report["per_file"].keys()) == Counter(map(str, paths))


@pytest.fixture(scope="module")
def measured():
    paths = _corpus_paths()
    report = corpus_fidelity(paths)
    _require_complete(paths, report)
    return report


def test_corpus_run_format_roundtrip_fidelity_ge_95(measured):
    assert measured["total_runs"] > 1000
    assert measured["run_format_fidelity"] >= 0.95, measured["files_below_100pct"][:10]


def test_corpus_no_run_loss(measured):
    assert measured["files_below_100pct"] == [], measured["files_below_100pct"][:10]


@pytest.mark.parametrize("fault", ["missing", "duplicate", "exception", "empty"])
def test_an_incomplete_measurement_never_passes(fault):
    first, second = _corpus_paths()[:2]
    paths = [first, second]
    report = {"files": 2, "per_file": {str(first): {}, str(second): {}}, "errors": {}}
    if fault == "missing":
        report["per_file"].pop(str(first))
    elif fault == "duplicate":
        paths = [first, first]
    elif fault == "exception":
        report["errors"][str(first)] = "reader failed"
    else:
        paths = []
        report.update(files=0, per_file={})
    with pytest.raises(AssertionError):
        _require_complete(paths, report)
