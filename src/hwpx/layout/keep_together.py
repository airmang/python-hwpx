# SPDX-License-Identifier: Apache-2.0
"""Keep a date, or a number and its unit, on one line.

:func:`keep_together` returns the text with the space inside such a group replaced by a no-break
space (U+00A0).  It changes nothing else and touches no document: write the result with
``paragraph.add_run(text, expand_special_characters=True)``, which stores the no-break space as
``hp:nbSpace``.

Measured on Hancom 2024 (13.0.0.653, issue 1027):

* Hancom does not break a line at ``hp:nbSpace`` or at a U+00A0 character between Latin words, or
  in a Korean paragraph that breaks by word (``breakNonLatinWord="BREAK_WORD"``, what a new
  python-hwpx document uses).  In a paragraph that breaks by character (``KEEP_WORD``) the line
  breaks there all the same, so this has no effect.
* ``hp:nbSpace`` is drawn as wide as a plain space (5.05 pt at 10 pt); a U+00A0 character left in
  ``hp:t`` is drawn narrower (3.06 pt), which moves the line breaks.  So write it expanded.
* In a justified line a no-break space keeps its width and the plain spaces take all the stretch;
  many of them in one paragraph widen the gaps that are left.
"""

from __future__ import annotations

import re

__all__ = ["keep_together"]

_NBSP = "\u00a0"
#: ``2026. 12. 31.`` and ``2. 23.(화)``: the space after a number and a full stop, before the next.
_DATE = re.compile(r"(?<=\d\.) (?=\d{1,2}\.)")
_UNITS = ("개월", "시간", "차시", "학급", "원", "명", "개", "건", "회", "쪽", "권", "곳", "점", "호")
#: ``100만 원``, ``1,068백만 원``, ``18 명``: the space between a number and its unit.
_AMOUNT = re.compile(r"(?<=[\d만천억조]) (?=(?:" + "|".join(_UNITS) + r"))")
_NUMBER_BEFORE = re.compile(r"\d[\d,.]*(?:백만|천만|만|천|억|조)?$")
#: ``(Kim, 2026)``: the space before the year of a citation.
_CITATION = re.compile(r"(?<=,) (?=\d{4}[a-z]?\))")


def keep_together(text: str) -> str:
    """Return *text* with a no-break space (U+00A0) in place of the space inside a date
    (``2026. 12. 31.``), between a number and its unit (``100만 원``, ``18 명``) and before the year
    of a citation (``(Kim, 2026)``), so that Hancom keeps each on one line.  The same text comes
    back when it has none of these; text that already holds no-break spaces keeps them."""

    text = _DATE.sub(_NBSP, text)
    text = _CITATION.sub(_NBSP, text)

    def amount(match: re.Match[str]) -> str:
        return _NBSP if _NUMBER_BEFORE.search(text, 0, match.start()) else " "

    return _AMOUNT.sub(amount, text)
