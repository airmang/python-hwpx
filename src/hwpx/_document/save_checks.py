# SPDX-License-Identifier: Apache-2.0
"""Two things the file says that Hancom reads differently from the engine, caught when a document is written.

* A line layout cache (``hp:linesegarray``) the paragraph's text has outgrown. Hancom takes where each line
  starts from the cache, so a line break written into the text under an old one-line cache is not drawn (Mac
  Hancom, 2026-12-02: ``첫째줄입니다<hp:lineBreak/>둘째줄입니다`` under its old cache came out on one line, and
  on two once the cache was gone). The engine's own text verbs drop the cache of each paragraph they change;
  this catches one changed by hand (lxml) in a section marked changed. A cache is provably stale when it has
  fewer lines than the paragraph's line breaks make, or a line starts past the end of the text: such a cache
  is dropped, which loses nothing (Hancom lays the paragraph out again), and a :class:`UserWarning` naming
  ``stale-line-cache-dropped`` says where.
* A header definition list whose ids are not its places (:mod:`hwpx.oxml.definition_order`): a
  :class:`UserWarning` naming ``header-definition-ids-not-places``. It is not changed here (the save writes
  what the document says); ``doc.styles.put_definitions_in_id_order()`` puts it in order.
"""

from __future__ import annotations

import warnings
from typing import TYPE_CHECKING, Any

from ..oxml.namespaces import HP

if TYPE_CHECKING:
    from ..document import HwpxDocument

__all__ = ["drop_stale_line_caches", "stale_line_cache", "warn_about_misplaced_definitions"]

_CONTROL_WIDTH = 8  # what a control (an object, a field mark, a tab) takes in Hancom's line text positions


def _local(element: Any) -> str:
    tag = element.tag
    return tag.rsplit("}", 1)[-1] if isinstance(tag, str) else ""


def _text_length_at_most(paragraph: Any) -> int:
    """The most characters the paragraph's text can take in Hancom's line text positions: a character two at
    most (past the Basic Multilingual Plane), a tab or any other control eight, a line break and the paragraph's
    end one (a Hancom-saved paragraph of a picture alone starts its second line at 9)."""

    length = 1
    for run in paragraph.findall(f"{HP}run"):
        for child in run:
            if _local(child) != "t":
                length += _CONTROL_WIDTH
                continue
            length += 2 * len(child.text or "")
            for mark in child:
                length += (_CONTROL_WIDTH if _local(mark) == "tab" else 1) + 2 * len(mark.tail or "")
    return length


def stale_line_cache(paragraph: Any) -> bool:
    """Whether the paragraph's own line layout cache provably no longer fits its text."""

    cache = paragraph.find(f"{HP}linesegarray")
    if cache is None:
        return False
    starts = []
    for segment in cache.findall(f"{HP}lineseg"):
        try:
            starts.append(int(segment.get("textpos", "0")))
        except ValueError:
            return False  # not a cache this can read: leave it to Hancom
    if not starts:
        return False  # an empty cache tells Hancom nothing
    breaks = len(paragraph.findall(f"{HP}run/{HP}t/{HP}lineBreak"))
    return len(starts) < breaks + 1 or max(starts) > _text_length_at_most(paragraph)


def drop_stale_line_caches(doc: "HwpxDocument", *, stacklevel: int = 5) -> None:
    """Drop each provably stale line layout cache in a changed section, with one warning per section."""

    for index, section in enumerate(doc.sections):
        if not section.dirty:
            continue
        stale = [paragraph for paragraph in section.element.iter(f"{HP}p") if stale_line_cache(paragraph)]
        if not stale:
            continue
        for paragraph in stale:
            for cache in paragraph.findall(f"{HP}linesegarray"):
                paragraph.remove(cache)
        texts = ", ".join(repr("".join(paragraph.itertext())[:20]) for paragraph in stale[:3])
        warnings.warn(
            f"section {index}: {len(stale)} paragraph(s) ({texts}{', ...' if len(stale) > 3 else ''}) kept a line "
            "layout cache their text has outgrown; Hancom would have drawn the old lines (a line break written into "
            "the text is not drawn). The save dropped those caches; Hancom lays the paragraphs out again. Changing "
            "text through the engine drops them itself (stale-line-cache-dropped)",
            UserWarning,
            stacklevel=stacklevel,  # this, save/to_bytes, the archive-read wrapper, HwpxDocument
        )


def warn_about_misplaced_definitions(doc: "HwpxDocument", *, stacklevel: int = 5) -> None:
    """Warn about each definition list of a changed header whose ids are not its places."""

    from ..oxml.definition_order import misplaced_definitions

    for header in doc.parts.headers:
        if not header.dirty:
            continue
        for entry in misplaced_definitions(header.element):
            place = entry.first_misplaced
            warnings.warn(
                f"the header's {entry.kind} list holds id {entry.ids[place]} at place {place} (from 0), where "
                f"Hancom reads it as id {entry.first + place}: Hancom finds a {entry.kind} by its place in the list, "
                "not by its id, so runs and paragraphs pointing at the ids from there on show other formats there. "
                "Call doc.styles.put_definitions_in_id_order() before saving, or add definitions through the "
                "engine's format verbs, which add them at the end (header-definition-ids-not-places)",
                UserWarning,
                stacklevel=stacklevel,
            )
