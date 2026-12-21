# SPDX-License-Identifier: Apache-2.0
"""Export HWPX document content as plain text, and the labels Hancom draws.

:func:`export_text` accepts either an :class:`~hwpx.document.HwpxDocument` instance
or raw HWPX file bytes and returns the text as Hancom's text save writes it.

Markdown and HTML export moved to python-hwpx-automation in 7.0
(``hwpx_automation.markdown.to_markdown`` / ``to_html``).
"""

from __future__ import annotations

from collections.abc import Callable

import re
from typing import TYPE_CHECKING
from xml.etree import ElementTree as ET

from ..opc.security import ArchiveReader, parse_xml_stdlib
from ..oxml._document_primitives import _text_element_content
from ..oxml.note_authoring import note_numbers
from ..oxml.paragraph_heading import paragraph_heading
#: A caller-supplied redaction step (``export_text(masking_policy=...)``).
TextSanitizer = Callable[[str], str]

if TYPE_CHECKING:
    from ..document import HwpxDocument
    from ..model import Note, Paragraph, Table

__all__ = [
    "export_text",
    "ListLabels",
    "NoteLabels",
    "NUMBER_TEXT_FORMATS",
    "number_text",
    "table_grid_text",
]

_HP_NS = "http://www.hancom.co.kr/hwpml/2011/paragraph"
_HP = f"{{{_HP_NS}}}"
_HH = "{http://www.hancom.co.kr/hwpml/2011/head}"
#: Elements whose sub-lists hold text outside the body: headers and footers,
#: foot/end notes, memos (a memo's text sits under its ``hp:fieldBegin``) and
#: hidden comments. The exporters do not read below them.
_NOT_BODY_TAGS = frozenset(
    f"{_HP}{name}"
    for name in ("header", "footer", "footNote", "endNote", "fieldBegin", "hiddenComment")
)

_SECTION_RE = re.compile(r"^Contents/section(\d+)\.xml$")

#: Placed blocks whose own paragraphs are exported in place: text boxes and captions.
_PARAGRAPH_BLOCKS = frozenset((f"{_HP}drawText", f"{_HP}caption"))


def _header_xml(source: HwpxDocument | bytes) -> ET.Element | None:
    """The document's ``header.xml`` root (styles, numberings, bullets), if it has one."""
    if isinstance(source, bytes):
        with ArchiveReader(source) as zf:
            name = "Contents/header.xml"
            return parse_xml_stdlib(zf.read(name), part_name=name) if name in zf else None
    headers = source._root.headers
    return headers[0].element if headers else None


_HANGUL_SYLLABLES = "가나다라마바사아자차카타파하"
_HANGUL_JAMO = "ㄱㄴㄷㄹㅁㅂㅅㅇㅈㅊㅋㅌㅍㅎ"
_ROMAN = ((1000, "M"), (900, "CM"), (500, "D"), (400, "CD"), (100, "C"), (90, "XC"), (50, "L"),
          (40, "XL"), (10, "X"), (9, "IX"), (5, "V"), (4, "IV"), (1, "I"))


def _roman(value: int) -> str:
    if value <= 0 or value > 3999:
        return str(value)
    out = ""
    for amount, symbol in _ROMAN:
        count, value = divmod(value, amount)
        out += symbol * count
    return out


#: The number formats a label can be written in. A paragraph whose label uses any
#: other format gets no label (its level still counts).
_NUMBER_FORMATS: dict[str, Callable[[int], str]] = {
    "DIGIT": str,
    "HANGUL_SYLLABLE": lambda n: _HANGUL_SYLLABLES[(n - 1) % len(_HANGUL_SYLLABLES)],
    "HANGUL_JAMO": lambda n: _HANGUL_JAMO[(n - 1) % len(_HANGUL_JAMO)],
    "CIRCLED_DIGIT": lambda n: chr(0x2460 + n - 1) if n <= 20 else str(n),
    "CIRCLED_HANGUL_SYLLABLE": lambda n: chr(0x326E + (n - 1) % 14),
    "CIRCLED_HANGUL_JAMO": lambda n: chr(0x3260 + (n - 1) % 14),
    "ROMAN_CAPITAL": _roman,
    "ROMAN_SMALL": lambda n: _roman(n).lower(),
    "LATIN_CAPITAL": lambda n: chr(ord("A") + (n - 1) % 26),
    "LATIN_SMALL": lambda n: chr(ord("a") + (n - 1) % 26),
}


#: Symbol-font characters (private use area) that Hancom's text save writes as a Unicode
#: symbol when one of them is a whole list label. Other labels, and symbol characters in
#: the text, are kept.
_BULLET_SYMBOLS = {
    "\uf046": "\u261e",  # ☞
    "\uf06c": "\u25cf",  # ●
    "\uf06e": "\u25a0",  # ■
    "\uf06f": "\u25a1",  # □
    "\uf075": "\u25c6",  # ◆
    "\uf076": "\u2605",  # ★
    "\uf077": "\u25c6",  # ◆
    "\uf09f": "\u25cf",  # ●
    "\uf0a1": "\u25cb",  # ○
    "\uf0a4": "\u25cb",  # ○
    "\uf0a7": "\u25a0",  # ■
    "\uf0ab": "\u2605",  # ★
    "\uf0fc": "\u25cf",  # ●
    "\uf0fe": "\u25a1",  # □
}

#: The label of a bullet paragraph whose bullet is not defined.
_DEFAULT_BULLET = "\u25cf"


def _number_text(value: int, number_format: str) -> str:
    if value <= 0:
        return str(value)
    return _NUMBER_FORMATS[number_format](value)


class _ListLabels:
    """Hancom's labels of numbered, outline and bullet paragraphs, counted in reading order.

    Each numbering keeps one counter per level. A paragraph at level L counts level L up
    (from the level's ``start``; a start of 0 or none is 1, and level 1 then takes the
    numbering's own ``start`` when that is not 0) and resets the deeper levels; levels skipped on the way
    down count at their start value. The label is the level's ``hh:paraHead`` text with
    ``^k`` replaced by level k's counter in level k's number format, and ``^N`` by the
    counters of levels 1 to L in digits, each followed by a dot (``1.2.``). A numbering
    that is not defined numbers every level that way. A bullet's label is its character,
    ``●`` when the bullet is not defined. A label that is one symbol-font character is
    written as the Unicode symbol Hancom's text save writes for it (U+F09F as ``●``).
    Outline paragraphs use the section's outline numbering (``outline``).
    """

    def __init__(self, header: ET.Element | None) -> None:
        self.outline: str | None = None
        self._numberings: dict[str, dict[int, tuple[str, str, int]]] = {}
        self._bullets: dict[str, str] = {}
        self._headings: dict[str, tuple[str, str, int]] = {}
        self._counters: dict[str, dict[int, int]] = {}
        if header is None:
            return
        for numbering in header.iter(f"{_HH}numbering"):
            heads = self._numberings.setdefault(numbering.get("id") or "", {})
            for head in numbering.iter(f"{_HH}paraHead"):
                level = _int_attribute(head, "level") or 1
                # Hancom never draws a list from 0: a level whose start is 0 or missing starts at 1,
                # and level 1 at the numbering's own start when that is not 0.
                start = _int_attribute(head, "start") or (_int_attribute(numbering, "start") if level == 1 else 0) or 1
                heads[level] = (head.text or "", head.get("numFormat") or "DIGIT", start)
        for bullet in header.iter(f"{_HH}bullet"):
            self._bullets[bullet.get("id") or ""] = bullet.get("char") or ""
        for para_pr in header.iter(f"{_HH}paraPr"):
            heading = paragraph_heading(para_pr)
            kind = heading.get("type", "NONE") if heading is not None else "NONE"
            if heading is not None and kind != "NONE":
                self._headings[para_pr.get("id") or ""] = (kind, heading.get("idRef") or "", _int_attribute(heading, "level") or 0)

    def label(self, p: ET.Element) -> str:
        heading = self._headings.get(p.get("paraPrIDRef") or "")
        if heading is None:
            return ""
        kind, ref, level = heading[0], heading[1], heading[2] + 1
        if kind == "BULLET":
            text = self._bullets.get(ref, _DEFAULT_BULLET)
        else:
            text = self._number_label((self.outline or "") if kind == "OUTLINE" else ref, level)
        return _BULLET_SYMBOLS.get(text, text)

    def kind(self, p: ET.Element) -> str | None:
        """``"BULLET"``, ``"NUMBER"`` or ``"OUTLINE"`` for a labelled paragraph, else ``None``."""
        heading = self._headings.get(p.get("paraPrIDRef") or "")
        return heading[0] if heading is not None else None

    def _number_label(self, numbering: str, level: int) -> str:
        if level < 1:
            level = 1
        elif level > 10:
            level = 10
        heads = self._numberings.get(numbering)
        if heads is None and numbering:
            heads = {k: ("^N", "DIGIT", 1) for k in range(1, max(level, 10) + 1)}
        if not heads or level not in heads:
            return ""
        counters = self._counters.setdefault(numbering, {})
        for upper in range(1, level):
            if upper not in counters and upper in heads:
                counters[upper] = heads[upper][2]
        counters[level] = counters[level] + 1 if level in counters else heads[level][2]
        for deeper in [k for k in counters if k > level]:
            del counters[deeper]
        template = heads[level][0]
        if any(heads.get(int(k), ("", "DIGIT", 1))[1] not in _NUMBER_FORMATS for k in re.findall(r"\^(\d+)", template)):
            return ""

        def fill(match: re.Match[str]) -> str:
            if match.group(1) == "N":
                return "".join(f"{counters.get(k, 1)}." for k in range(1, level + 1))
            k = int(match.group(1))
            _, number_format, start = heads.get(k, ("", "DIGIT", 1))
            return _number_text(counters.get(k, start), number_format)

        return re.sub(r"\^(\d+|N)", fill, template)

    def count(self, table: ET.Element) -> None:
        """Count the paragraphs of a table that is not written: Hancom numbers them all.

        They count in the order they would be written: each cell's paragraphs, and the
        tables, text boxes and captions placed in them.
        """
        for tc in table.findall(f"{_HP}tr/{_HP}tc"):
            for paragraph in _cell_paragraphs(tc):
                self._count_paragraph(paragraph)

    def _count_paragraph(self, p: ET.Element) -> None:
        self.label(p)
        for piece in _paragraph_pieces(p):
            if isinstance(piece, str):
                continue
            if piece.tag == f"{_HP}tbl":
                self.count(piece)
            else:
                for inner in _text_box_paragraphs(piece):
                    self._count_paragraph(inner)

    def start_section(self, section: ET.Element) -> None:
        sec_pr = next(section.iter(f"{_HP}secPr"), None)
        self.outline = sec_pr.get("outlineShapeIDRef") if sec_pr is not None else None


#: Foot and end notes: the section property that numbers them and their auto number type.
_NOTE_KINDS = {f"{_HP}footNote": ("footNotePr", "FOOTNOTE"), f"{_HP}endNote": ("endNotePr", "ENDNOTE")}


def _note_label(value: int, number_format: ET.Element | None) -> str:
    """Note number *value* in a section's ``autoNumFormat`` (Hancom's ``1)`` when there is none)."""
    if number_format is None:
        return f"{value})"
    kind = number_format.get("type", "DIGIT")
    if kind == "USER_CHAR":
        user_char = (number_format.get("userChar") or "")[:16]
        text = user_char * min(max(value, 0), 64)
    else:
        text = _number_text(value, kind) if kind in _NUMBER_FORMATS else str(value)
    return f"{number_format.get('prefixChar', '')}{text}{number_format.get('suffixChar', '')}"


class _NoteLabels:
    """Hancom's numbers of foot and end notes, counted in document order, and their text.

    Each kind counts on its own, from 1. A section numbered ``ON_SECTION`` starts again
    at its ``newNum``; any other section runs on from the one before. A note in a section
    numbered ``ON_PAGE`` takes the number the file holds (Hancom saves the per-page one;
    pages are not laid out here). An ``hp:newNum`` control of the kind sets the next
    number. The label is the number in the section's ``autoNumFormat`` between its
    prefix and suffix characters (``USER_CHAR`` repeats its character number times),
    for the note's reference and its own number alike.
    """

    def __init__(self, sections: list[ET.Element]) -> None:
        self._labels: dict[ET.Element, str] = {}
        # The numbers are note_authoring.note_numbers' (the count the engine writes into a
        # note's ``number``); this class only writes each in its section's number format.
        numbers = note_numbers(sections)
        for section in sections:
            formats = self._formats(section)
            for element in section.iter():
                if element.tag in _NOTE_KINDS:
                    self._labels[element] = _note_label(numbers[element], formats[_NOTE_KINDS[element.tag][1]])

    @staticmethod
    def _formats(section: ET.Element) -> dict[str, ET.Element | None]:
        """The ``hp:autoNumFormat`` of each note kind of *section*'s settings."""
        sec_pr = next(section.iter(f"{_HP}secPr"), None)
        formats: dict[str, ET.Element | None] = {}
        for tag, kind in _NOTE_KINDS.values():
            properties = sec_pr.find(f"{_HP}{tag}") if sec_pr is not None else None
            formats[kind] = properties.find(f"{_HP}autoNumFormat") if properties is not None else None
        return formats

    def text(self, child: ET.Element, tab_token: str) -> str | None:
        """The notes run child *child* holds, as Hancom's text save writes them where they
        sit: the label, then each paragraph of the note (its own number as the label)
        followed by a line break. ``None`` when *child* holds no note."""
        if child.tag in _NOTE_KINDS:
            notes = [child]
        elif child.tag == f"{_HP}ctrl":
            notes = [note for note in child if note.tag in _NOTE_KINDS]
        else:
            notes = []
        if not notes:
            return None
        parts: list[str] = []
        for note in notes:
            label = self._labels.get(note, "")
            parts.append(label)
            for paragraph in note.findall(f"{_HP}subList/{_HP}p"):
                parts.append(_note_paragraph_text(paragraph, label, tab_token) + "\n")
        return "".join(parts)


def _note_paragraph_text(p: ET.Element, label: str, tab_token: str) -> str:
    """The text of a note's paragraph, its auto number written as *label*."""
    parts: list[str] = []
    for run in p.findall(f"{_HP}run"):
        for child in run:
            auto_num = child.find(f"{_HP}autoNum") if child.tag == f"{_HP}ctrl" else None
            if auto_num is not None and auto_num.get("numType") in ("FOOTNOTE", "ENDNOTE"):
                parts.append(label)
            else:
                parts.append(_run_child_text(child, tab_token) or "")
    return "".join(parts)


def _labelled(text: str, label: str) -> str:
    if not label:
        return text
    return label + (" " if text and not text[0].isspace() else "") + text


def _section_xmls(source: HwpxDocument | bytes) -> list[ET.Element]:
    """Return a list of section root elements from *source*."""
    if isinstance(source, bytes):
        with ArchiveReader(source) as zf:
            # By section number: section10 comes after section9, not after section1.
            names = sorted(
                (n for n in zf.names() if _SECTION_RE.match(n)),
                key=lambda n: int(_SECTION_RE.match(n).group(1)),
            )
            sections = []
            for name in names:
                data = zf.read(name)
                sections.append(parse_xml_stdlib(data, part_name=name))
            return sections
    return [sec.element for sec in source._root.sections]


def _iter_paragraphs(section: ET.Element) -> list[ET.Element]:
    """Yield top-level ``<hp:p>`` elements in document order."""
    return section.findall(f"{_HP}p")


def _section_blocks(section: ET.Element) -> list[ET.Element]:
    """The section's paragraphs in order, with the tables (and their captions) placed in the
    section itself rather than in a paragraph where they sit. Hancom writes tables in
    paragraphs; other writers sometimes do not, and their text is still the document's."""
    blocks: list[ET.Element] = []
    for child in section:
        if child.tag == f"{_HP}p":
            blocks.append(child)
        elif child.tag == f"{_HP}tbl":
            blocks.extend(_blocks_in(child))
    return blocks


def _is_tab_control(child: ET.Element) -> bool:
    return child.tag == f"{_HP}ctrl" and (child.get("id") or "").lower() == "tab"


def _run_child_text(child: ET.Element, tab_token: str) -> str | None:
    """The text a run child adds, or ``None`` when it is a control or an object."""
    if child.tag == f"{_HP}t":
        # 한/글의 하이픈(hp:hyphen)은 보이는 붙임표다. U+00AD(보이지 않는 하이픈)가 아니라 "-"로 쓴다.
        return _text_element_content(child, tab=tab_token).replace("­", "-")
    if child.tag == f"{_HP}tab" or _is_tab_control(child):
        return tab_token
    if child.tag == f"{_HP}lineBreak":
        return "\n"
    if child.tag == f"{_HP}dutmal":
        return _dutmal_text(child)
    if child.tag == f"{_HP}ctrl" and (auto_num := child.find(f"{_HP}autoNum")) is not None:
        return _auto_number_text(auto_num)
    return None


def _auto_number_text(auto_num: ET.Element) -> str:
    """An auto number (a caption's picture or table number, ...) as Hancom shows it: the
    number it holds, in its format, between its prefix and suffix characters."""
    value = _int_attribute(auto_num, "num")
    if value is None:
        return ""
    number_format = auto_num.find(f"{_HP}autoNumFormat")
    kind = number_format.get("type", "DIGIT") if number_format is not None else "DIGIT"
    text = _NUMBER_FORMATS[kind](value) if kind in _NUMBER_FORMATS and value > 0 else str(value)
    if number_format is None:
        return text
    return f"{number_format.get('prefixChar', '')}{text}{number_format.get('suffixChar', '')}"


def _paragraph_pieces(
    p: ET.Element, *, tab_token: str = "\t", notes: "_NoteLabels | None" = None
) -> "list[str | ET.Element]":
    """The text of paragraph *p* and the tables, text boxes and captions placed in it, in order.

    With *notes*, the foot and end notes in it too, as text where they sit.
    """
    pieces: list[str | ET.Element] = []
    for run in p.findall(f"{_HP}run"):
        for child in run:
            text = _run_child_text(child, tab_token)
            if text is None and notes is not None:
                text = notes.text(child, tab_token)
            if text is None:
                pieces.extend(_blocks_in(child))
            elif text:
                pieces.append(text)
    return pieces


def _emit_paragraph(
    p: ET.Element,
    *,
    tab_token: str,
    labels: _ListLabels | None,
    masking_policy: "TextSanitizer | None",
    write_text: Callable[[str], None],
    write_block: Callable[[ET.Element], None],
    notes: "_NoteLabels | None" = None,
) -> None:
    """Write paragraph *p*, its text split where a table, text box or caption sits.

    Hancom's text save writes a placed object where its control sits in the paragraph;
    a numbered paragraph's label goes with the first piece of text.
    """
    label = labels.label(p) if labels is not None else ""
    buffer: list[str] = []
    for piece in [*_paragraph_pieces(p, tab_token=tab_token, notes=notes), None]:
        if isinstance(piece, str):
            buffer.append(piece)
            continue
        text = _mask_text(_labelled("".join(buffer), label), masking_policy)
        if text:
            write_text(text)
        label = ""
        buffer.clear()
        if piece is not None:
            write_block(piece)


def _dutmal_text(dutmal: ET.Element) -> str:
    """덧말 as Hancom's text save writes it: the main text, then ``(덧말:<sub text>)``."""
    main = dutmal.findtext(f"{_HP}mainText") or ""
    sub = dutmal.findtext(f"{_HP}subText") or ""
    return f"{main}(덧말:{sub})" if sub else main


def _mask_text(text: str, masking_policy: "TextSanitizer | None") -> str:
    """Apply the caller's sanitizer, if one was supplied.

    Core knows text should pass a redaction step before it leaves the document;
    what counts as personal information is institutional policy and varies by
    jurisdiction and organisation, so the rule is the caller's. ``None`` means
    unmasked, which is what it has always meant here — reading is not writing,
    and flipping that default silently would be the wrong kind of surprise.
    """

    if masking_policy is None:
        return text
    return masking_policy(text)


def _table_cells_text(
    tbl: ET.Element,
    *,
    tab_token: str = "\t",
    masking_policy: "TextSanitizer | None" = None,
    labels: _ListLabels | None = None,
    notes: "_NoteLabels | None" = None,
) -> list[list[str]]:
    """Return a row-major 2D list of cell texts from a table element."""
    rows: list[list[str]] = []
    for tr in tbl.findall(f"{_HP}tr"):
        row: list[str] = []
        for tc in tr.findall(f"{_HP}tc"):
            row.append(_cell_text(tc, tab_token=tab_token, masking_policy=masking_policy, labels=labels, notes=notes))
        rows.append(row)
    return rows


def _span(value: str | None) -> int:
    """A ``hp:cellSpan`` count as a positive int; anything unreadable is 1."""

    try:
        return max(1, int(value or "1"))
    except ValueError:
        return 1


def _table_cell_spans(tbl: ET.Element) -> list[list[tuple[int, int]]]:
    """Return ``(colspan, rowspan)`` per cell, in the order of :func:`_table_cells_text`."""

    spans: list[list[tuple[int, int]]] = []
    for tr in tbl.findall(f"{_HP}tr"):
        row: list[tuple[int, int]] = []
        for tc in tr.findall(f"{_HP}tc"):
            span = tc.find(f"{_HP}cellSpan")
            if span is None:
                row.append((1, 1))
            else:
                row.append((_span(span.get("colSpan")), _span(span.get("rowSpan"))))
        spans.append(row)
    return spans


def _cell_text(
    tc: ET.Element,
    *,
    tab_token: str = "\t",
    masking_policy: "TextSanitizer | None" = None,
    labels: _ListLabels | None = None,
    notes: "_NoteLabels | None" = None,
) -> str:
    """The text of cell *tc*, a line per paragraph.

    Tables, text boxes and captions in the cell come where they sit, as in the body: a
    nested table's cells in order, then its caption.
    """
    lines: list[str] = []
    for paragraph in _cell_paragraphs(tc):
        _emit_nested_paragraph(paragraph, lines, tab_token=tab_token, labels=labels, notes=notes)
    # blank lines at the cell's ends go; the spaces the text itself holds stay, as Hancom keeps them
    return _mask_text("\n".join(lines).strip("\n"), masking_policy)


def _cell_paragraphs(tc: ET.Element) -> list[ET.Element]:
    """A cell's paragraphs: in its ``hp:subList``, or (as some other writers put them) right in the cell."""
    return tc.findall(f"{_HP}subList/{_HP}p") or tc.findall(f"{_HP}p")


def _emit_nested_paragraph(
    p: ET.Element,
    lines: list[str],
    *,
    tab_token: str,
    labels: _ListLabels | None,
    notes: "_NoteLabels | None" = None,
) -> None:
    """Add paragraph *p* of a cell, text box or caption to *lines*, its objects where they sit."""

    def write_block(block: ET.Element) -> None:
        if block.tag in _PARAGRAPH_BLOCKS:
            for inner in _text_box_paragraphs(block):
                _emit_nested_paragraph(inner, lines, tab_token=tab_token, labels=labels, notes=notes)
            return
        for tc in block.findall(f"{_HP}tr/{_HP}tc"):
            text = _cell_text(tc, tab_token=tab_token, labels=labels, notes=notes)
            if text:
                lines.append(text)

    _emit_paragraph(p, tab_token=tab_token, labels=labels, masking_policy=None,
                    write_text=lines.append, write_block=write_block, notes=notes)


def _int_attribute(element: ET.Element | None, name: str) -> int | None:
    if element is None:
        return None
    try:
        return int(element.get(name) or "")
    except ValueError:
        return None


def _table_grid_text(
    tbl: ET.Element,
    *,
    tab_token: str = "\t",
    masking_policy: "TextSanitizer | None" = None,
    labels: _ListLabels | None = None,
    notes: "_NoteLabels | None" = None,
) -> list[list[str]]:
    """Cell texts laid on the table's column grid.

    Each cell goes to its ``hp:cellAddr`` position (a cell without one follows
    the previous cell of its row), and the grid is as wide as the widest row,
    so no cell is dropped. The positions a merged cell covers stay empty.
    """
    from ..oxml.table_sizes import MAX_CELL_SPAN, _grid_too_large, check_grid

    placed: dict[tuple[int, int], str] = {}
    width = 0
    for row_index, tr in enumerate(tbl.findall(f"{_HP}tr")):
        column = 0
        for tc in tr.findall(f"{_HP}tc"):
            address = tc.find(f"{_HP}cellAddr")
            row_addr = _int_attribute(address, "rowAddr")
            col_addr = _int_attribute(address, "colAddr")
            if row_addr is None or col_addr is None or row_addr < 0 or col_addr < 0:
                row_addr, col_addr = row_index, column
            if row_addr >= MAX_CELL_SPAN or col_addr >= MAX_CELL_SPAN:
                raise _grid_too_large(row_addr + 1, col_addr + 1)
            while (row_addr, col_addr) in placed:
                col_addr += 1
                if col_addr >= MAX_CELL_SPAN:
                    raise _grid_too_large(row_addr + 1, col_addr + 1)
            placed[(row_addr, col_addr)] = _cell_text(
                tc, tab_token=tab_token, masking_policy=masking_policy, labels=labels, notes=notes
            )
            cell_span = tc.find(f"{_HP}cellSpan")
            row_span = _int_attribute(cell_span, "rowSpan")
            col_span = _int_attribute(cell_span, "colSpan")
            if (row_span is not None and row_span > MAX_CELL_SPAN) or (
                col_span is not None and col_span > MAX_CELL_SPAN
            ):
                raise _grid_too_large(row_span or 1, col_span or 1)
            column = col_addr + max(col_span or 1, 1)
            if column > MAX_CELL_SPAN:
                raise _grid_too_large(row_addr + 1, column)
            width = max(width, column)
    if not placed:
        return []
    height = max(row for row, _ in placed) + 1
    check_grid(height, width)
    return [[placed.get((row, col), "") for col in range(width)] for row in range(height)]


def _blocks_in(element: ET.Element) -> list[ET.Element]:
    """Tables, text boxes and captions in *element* (a run child), in document order, outermost only.

    A text box is returned as its ``hp:drawText``. A table's caption follows the
    table, where Hancom's text save puts it; the caption of a picture or a shape
    comes where it sits. A table or text box nested in a cell is already part of
    that cell's text, and one in a header, footer, note or memo is not body text.
    """
    if element.tag in _NOT_BODY_TAGS:
        return []
    if element.tag == f"{_HP}switch":
        # the same object twice: one branch (hp:case, else hp:default) is read
        branch = element.find(f"{_HP}case")
        if branch is None:
            branch = element.find(f"{_HP}default")
        return [] if branch is None else _blocks_in(branch)
    if element.tag == f"{_HP}tbl":
        return [element, *element.findall(f"{_HP}caption")]
    if element.tag in _PARAGRAPH_BLOCKS:
        return [element]
    return [block for child in element for block in _blocks_in(child)]


def _text_box_paragraphs(block: ET.Element) -> list[ET.Element]:
    """The paragraphs of a text box (``hp:drawText``) or a caption."""
    return block.findall(f"{_HP}subList/{_HP}p")


# --------------------------------------------------------------------------- #
# Public reads: what Hancom draws and writes, for any reader of the document
# --------------------------------------------------------------------------- #

#: The number formats :func:`number_text` writes (``hh:paraHead@numFormat``, ``hp:autoNumFormat@type``).
NUMBER_TEXT_FORMATS: frozenset[str] = frozenset(_NUMBER_FORMATS)


def number_text(value: int, number_format: str = "DIGIT") -> str | None:
    """*value* written in Hancom number format *number_format*, as Hancom draws it.

    ``number_text(3, "HANGUL_SYLLABLE")`` is ``"다"``, ``number_text(4, "ROMAN_CAPITAL")``
    ``"IV"``, ``number_text(2, "CIRCLED_DIGIT")`` ``"②"``. A value below 1 is written in
    digits. ``None`` when *number_format* is not one of :data:`NUMBER_TEXT_FORMATS`.
    """

    if number_format not in _NUMBER_FORMATS:
        return None
    return _number_text(value, number_format)


def _element_of(item: object) -> object:
    """The XML element a model object wraps (``.element``), or *item* itself."""
    return getattr(item, "element", item)


class ListLabels:
    """The label Hancom draws before each numbered, outline and bullet paragraph of a document.

    ``ListLabels(doc)`` counts every paragraph once, in Hancom's reading order: each body
    paragraph, then the paragraphs of the tables (cell by cell, nested tables where they
    sit), text boxes and captions placed in it. :meth:`label` and :meth:`kind` then look a
    paragraph up in any order. The count is the document's as it is when the object is
    made; make a new one after editing.

    The label is the one :func:`export_text` writes with ``list_labels=True``: ``"1."``,
    ``"가."``, ``"(1)"``, ``"●"`` and so on. A paragraph without a label has ``""``.
    """

    def __init__(self, document: HwpxDocument) -> None:
        self._document = document
        root = document.oxml
        counter = _ListLabels(root.headers[0].element if root.headers else None)
        self._labels: dict[object, tuple[str, str | None]] = {}

        def visit(p: ET.Element) -> None:
            self._labels[p] = (counter.label(p), counter.kind(p))
            for piece in _paragraph_pieces(p):
                if isinstance(piece, str):
                    continue
                if piece.tag == f"{_HP}tbl":
                    for tc in piece.findall(f"{_HP}tr/{_HP}tc"):
                        for inner in _cell_paragraphs(tc):
                            visit(inner)
                else:
                    for inner in _text_box_paragraphs(piece):
                        visit(inner)

        for section in root.sections:
            counter.start_section(section.element)
            for block in _section_blocks(section.element):
                if block.tag == f"{_HP}p":
                    visit(block)
                elif block.tag == f"{_HP}tbl":
                    for tc in block.findall(f"{_HP}tr/{_HP}tc"):
                        for inner in _cell_paragraphs(tc):
                            visit(inner)
                else:
                    for inner in _text_box_paragraphs(block):
                        visit(inner)

    def _entry(self, paragraph: object) -> tuple[str, str | None]:
        if isinstance(paragraph, int) or hasattr(paragraph, "section"):
            from .._document._resolve import resolve_paragraph

            paragraph = resolve_paragraph(self._document, paragraph, caller="ListLabels")  # type: ignore[arg-type]
        return self._labels.get(_element_of(paragraph), ("", None))

    def label(self, paragraph: Paragraph | int | object) -> str:
        """The label Hancom draws before *paragraph*, ``""`` when it has none.

        *paragraph* is an index into ``doc.paragraphs``, a paragraph object (a body
        paragraph, one in a table cell, a text box or a caption), or the ``hp:p`` element
        of one. An element that is not a paragraph of the document has ``""``.
        """

        return self._entry(paragraph)[0]

    def kind(self, paragraph: Paragraph | int | object) -> str | None:
        """``"NUMBER"``, ``"OUTLINE"`` or ``"BULLET"`` for a paragraph its shape numbers, else ``None``.

        *paragraph* is taken as in :meth:`label`.
        """

        return self._entry(paragraph)[1]


class NoteLabels:
    """The number Hancom gives each foot and end note of a document, as it draws it.

    Foot notes and end notes count on their own, in document order, from 1. A section
    numbered ``ON_SECTION`` starts again at its ``newNum``; any other section runs on (a
    section numbered per page too: pages are not laid out here). An ``hp:newNum`` control
    sets the next number. The number is written in the section's ``autoNumFormat``
    between its prefix and suffix characters: ``"1)"`` when the section says nothing.
    The count is the document's as it is when the object is made.
    """

    def __init__(self, document: HwpxDocument) -> None:
        self._labels = _NoteLabels([section.element for section in document.oxml.sections])._labels

    def label(self, note: Note | object) -> str:
        """The number of *note* (``paragraph.footnotes[i]``, ``paragraph.endnotes[i]`` or the
        ``hp:footNote``/``hp:endNote`` element), ``""`` when it is not a note of the document."""

        return self._labels.get(_element_of(note), "")  # type: ignore[call-overload]


def table_grid_text(table: Table | object, *, tab_token: str = "\t") -> tuple[tuple[str, ...], ...]:
    """The text of each cell of *table* on the table's column grid, row by row.

    A cell's text is what :func:`export_text` writes for it: its paragraphs a line each,
    a nested table's cells and a text box's paragraphs where they sit, tabs as
    *tab_token*. Each cell goes to its ``hp:cellAddr`` position (a cell without one
    follows the previous cell of its row), the grid is as wide as its widest row, and
    the positions a merged cell covers are ``""``. *table* is a table object or its
    ``hp:tbl`` element. A table without cells gives ``()``.
    """

    rows = _table_grid_text(_element_of(table), tab_token=tab_token)  # type: ignore[arg-type]
    return tuple(tuple(row) for row in rows)


def export_text(
    source: HwpxDocument | bytes,
    *,
    paragraph_separator: str = "\n",
    section_separator: str = "\n\n",
    include_tables: bool = True,
    tab_token: str = "\t",
    masking_policy: "TextSanitizer | None" = None,
    list_labels: bool = False,
    notes: bool = False,
    tracked_deletions: str = "keep",
) -> str:
    """Export document content as plain text.

    A paragraph's tables, text boxes and captions come where they sit in its text, as in
    Hancom's text save (a table's caption after the table). A 덧말 is its main text and
    ``(덧말:<sub text>)``.
    With *list_labels*, numbered, outline and bullet paragraphs start with the label
    Hancom draws for them (``1.``, ``가.``, ``●`` ...) and a space.
    With *notes*, foot and end notes come where they sit, as in Hancom's text save: the
    note's number (``1)``), then each paragraph of the note, starting with its number,
    and a line break. Notes are numbered in document order in their section's number
    format; notes numbered per page are numbered straight on.
    Text deleted with change tracking (between ``hp:deleteBegin`` and ``hp:deleteEnd``) is written like
    any other text by default (``tracked_deletions="keep"``, as 7.0 did); ``"drop"`` leaves it out, as
    the text reads once the changes are accepted (``doc.tracking.accept()``). Which of the two Hancom's
    text save writes has not been checked.
    """
    if tracked_deletions not in ("keep", "drop"):
        from ..errors import HwpxValueError

        raise HwpxValueError(
            f"tracked_deletions must be 'keep' or 'drop', got {tracked_deletions!r}",
            code="text-tracked-deletions-invalid",
            context={"requested": repr(tracked_deletions)[:80]},
            suggestion="Pass tracked_deletions='keep' (deleted text written, the default) or 'drop' (left out).",
        )
    sections = _section_xmls(source)
    if tracked_deletions == "drop":
        sections = [_without_tracked_deletions(section) for section in sections]
    labels = _ListLabels(_header_xml(source)) if list_labels else None
    note_labels = _NoteLabels(sections) if notes else None
    section_texts: list[str] = []
    for section_root in sections:
        para_texts: list[str] = []
        if labels is not None:
            labels.start_section(section_root)

        left_out: set[ET.Element] = set()

        def write_block(block: ET.Element) -> None:
            if block in left_out:
                return
            if block.tag in _PARAGRAPH_BLOCKS:
                for inner in _text_box_paragraphs(block):
                    emit(inner)
            elif include_tables:
                rows = _table_cells_text(
                    block, tab_token=tab_token, masking_policy=masking_policy, labels=labels, notes=note_labels
                )
                for row in rows:
                    para_texts.append(tab_token.join(row))
            else:
                left_out.update(block.findall(f"{_HP}caption"))  # a left-out table's captions go with it
                if labels is not None:
                    labels.count(block)

        def emit(p: ET.Element) -> None:
            _emit_paragraph(p, tab_token=tab_token, labels=labels, masking_policy=masking_policy,
                            write_text=para_texts.append, write_block=write_block, notes=note_labels)

        for block in _section_blocks(section_root):
            if block.tag == f"{_HP}p":
                emit(block)
            else:
                write_block(block)
        section_texts.append(paragraph_separator.join(para_texts))
    return section_separator.join(section_texts)


_INLINE_ATOMS = frozenset({"tab", "lineBreak", "nbSpace", "fwSpace", "hyphen"})


def _without_tracked_deletions(section: ET.Element) -> ET.Element:
    """A copy of *section* as it reads once its tracked deletions are accepted; the section itself is
    not touched. The rule is that of ``doc.tracking.accept()``, which is how Hangul 2024 reads the marks
    (measured, #1021): a ``hp:deleteBegin`` pairs with the first ``hp:deleteEnd`` after it in the same
    paragraph with the same ``Id``, what lies between them goes, and an end with ``paraend="1"`` takes
    the paragraph break too, so the next paragraph joins in. A mark that pairs with nothing deletes
    nothing."""

    import copy

    from .._document.tracked import _cut_between, _end_of, _merge_with_next, _own_marks

    root = copy.deepcopy(section)
    delete_begin = f"{_HP}deleteBegin"

    def drop_mark(parent: ET.Element, mark: ET.Element) -> None:
        children = list(parent)
        index = next(i for i, child in enumerate(children) if child is mark)
        if mark.tail:
            if index:
                children[index - 1].tail = (children[index - 1].tail or "") + mark.tail
            else:
                parent.text = (parent.text or "") + mark.tail
        parent.remove(mark)

    def resolve(paragraph: ET.Element, parent: ET.Element) -> bool:
        """Cut the paired deletions of *paragraph*; whether it is still in *parent* afterwards."""

        while True:
            pair = next(
                ((holder, mark, end) for holder, mark in _own_marks(paragraph)
                 if mark.tag == delete_begin and (end := _end_of(paragraph, mark)) is not None),
                None,
            )
            if pair is None:
                return True
            holder, begin, end = pair
            joins = end.get("paraend") == "1"
            _cut_between(paragraph, begin, end)
            for owner, mark in _own_marks(paragraph):
                if mark is begin or mark is end:
                    drop_mark(owner, mark)
            if joins and _merge_with_next(paragraph, parent) and not any(child is paragraph for child in parent):
                return False

    for parent in list(root.iter()):
        for paragraph in [child for child in parent if child.tag == f"{_HP}p"]:
            if any(child is paragraph for child in parent):  # not joined into the one before it
                resolve(paragraph, parent)
    return root


def __getattr__(name: str) -> object:
    """``export_markdown``·``export_html`` (7.0에서 옮김)이면 새 자리를 알려 준다."""

    from .._moved_modules import moved_name_error

    moved = moved_name_error(__name__, name)
    if moved is not None:
        raise moved
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
