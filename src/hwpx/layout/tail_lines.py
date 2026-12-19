# SPDX-License-Identifier: Apache-2.0
"""Take back the last line of a paragraph when it holds only a few characters.

:func:`tighten_tail_lines` finds the body paragraphs whose last line is such a tail, by this
library's own line estimate (:func:`hwpx.layout.pages.estimate_layout`), and narrows the letter
spacing of each by one percent at a time until the estimate has one line fewer.  A paragraph that
does not lose the line within *max_tighten* percent is left exactly as it was.

The lines are this library's estimate, not Hancom's.  Where the two differ a paragraph keeps its
tail with narrower spacing, or had none to begin with; the measurements are in issue 1027.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from ..errors import HwpxValueError

if TYPE_CHECKING:
    from ..document import HwpxDocument

__all__ = ["TailLineChange", "tighten_tail_lines"]


@dataclass(frozen=True)
class TailLineChange:
    """One paragraph :func:`tighten_tail_lines` changed: where it is (zero-based indices of the section and
    of the paragraph in the section's body), the text of the line it lost, the percent taken off the
    letter spacing of its runs, and its estimated number of lines before and after."""

    section: int
    paragraph: int
    tail: str
    tightened_by: int
    lines_before: int
    lines_after: int


def _line_counts(document: Any) -> dict[tuple[int, int], tuple[int, str | None, bool]]:
    from .pages import estimate_layout

    counts: dict[tuple[int, int], tuple[int, str | None, bool]] = {}
    for placed in estimate_layout(document).paragraphs:
        lines = [line for line in placed.lines if not line.hidden]
        texts = [line.text for line in lines]
        whole = bool(lines) and all(text is not None for text in texts)
        counts[(placed.section, placed.paragraph)] = (len(lines), texts[-1] if whole else None, whole)
    return counts


def tighten_tail_lines(
    document: "HwpxDocument", *, max_tail_chars: int = 3, max_tighten: int = 5
) -> tuple[TailLineChange, ...]:
    """Narrow the letter spacing of the body paragraphs of *document* whose estimated last line holds
    at most *max_tail_chars* characters other than spaces, so that the line before takes them.

    Each such paragraph gets 1, 2, ... up to *max_tighten* percent taken off the letter spacing of
    all of its runs, and keeps the first amount at which its estimated line count drops; one that
    never drops gets its runs back unchanged.  Paragraphs holding a table, a picture or another
    object, paragraphs in table cells, and documents the page estimate declines are not touched.
    Returns the paragraphs changed, in document order; an empty tuple means the document is as it
    was.  ``HwpxValueError`` (``tail-lines-argument``) for a *max_tail_chars* under 1 or a
    *max_tighten* outside 1..10.
    """

    if isinstance(max_tail_chars, bool) or not isinstance(max_tail_chars, int) or max_tail_chars < 1:
        raise HwpxValueError("max_tail_chars must be an int of 1 or more", code="tail-lines-argument")
    if isinstance(max_tighten, bool) or not isinstance(max_tighten, int) or not 1 <= max_tighten <= 10:
        raise HwpxValueError("max_tighten must be an int from 1 to 10", code="tail-lines-argument")

    before = _line_counts(document)
    sections = document.sections
    waiting: dict[tuple[int, int], tuple[Any, list[tuple[Any, str | None, int]], str]] = {}
    for key, (count, last, whole) in before.items():
        if count < 2 or not whole or last is None:
            continue
        tail = last.strip()
        if not 1 <= sum(not char.isspace() for char in tail) <= max_tail_chars:
            continue
        paragraph = sections[key[0]].paragraphs[key[1]]
        if paragraph.tables or paragraph.shapes or paragraph.pictures:
            continue
        runs = [(run, run.char_pr_id_ref, run.letter_spacing or 0) for run in paragraph.runs]
        if runs:
            waiting[key] = (paragraph, runs, tail)

    changes: list[TailLineChange] = []
    for step in range(1, max_tighten + 1):
        if not waiting:
            break
        for _, runs, _ in waiting.values():
            for run, _, spacing in runs:
                run.letter_spacing = spacing - step
        after = _line_counts(document)
        for key in list(waiting):
            count = after.get(key, (before[key][0], None, False))[0]
            if count < before[key][0]:
                changes.append(TailLineChange(key[0], key[1], waiting.pop(key)[2], step, before[key][0], count))
    for _, runs, _ in waiting.values():
        for run, reference, _ in runs:
            run.char_pr_id_ref = reference
    return tuple(sorted(changes, key=lambda change: (change.section, change.paragraph)))
