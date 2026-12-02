"""Every measurement section names the version and date it was measured on (#833).

The corpus page once said it was re-measured every release while its newest
numbers came from python-hwpx 5.7.0.  A number without its version reads as a
number about the current one.
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PAGE = ROOT / "docs" / "corpus-metrics.md"
_MEASURED = re.compile(r"python-hwpx \d+\.\d+\.\d+[^·]*· 20\d\d-\d\d-\d\d")
#: Sections that describe the page rather than report a measurement.
_NOT_MEASUREMENTS = {"릴리스별 히스토리", "방법론 요약"}


def _sections() -> list[str]:
    return [
        line[3:].strip()
        for line in PAGE.read_text(encoding="utf-8").splitlines()
        if line.startswith("## ")
    ]


def test_every_measurement_heading_names_version_and_date() -> None:
    measured = [title for title in _sections() if title not in _NOT_MEASUREMENTS]
    assert measured
    missing = [title for title in measured if not _MEASURED.search(title)]
    assert not missing, missing


def test_the_page_does_not_promise_per_release_remeasurement() -> None:
    text = PAGE.read_text(encoding="utf-8")
    assert "릴리스마다 재측정" not in text
    assert "## 최신 측정" not in text
