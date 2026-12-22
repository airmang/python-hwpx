# SPDX-License-Identifier: Apache-2.0
"""Write a long report once, from first line to last, without keeping its cells as objects.

An :class:`~hwpx.document.HwpxDocument` keeps every paragraph and cell as an element that can be read and
changed later, and marks what each call reaches so a refused call leaves the document as it was. A report of
tens of thousands of cells that is written once and saved needs neither. :class:`WriteOnlyDocument` writes
each paragraph and table as XML text the moment it is added and keeps only that text::

    from hwpx.write_only import WriteOnlyCell, WriteOnlyDocument

    doc = WriteOnlyDocument()
    bold = doc.base.styles.ensure_run(bold=True)
    doc.add_heading("점검 보고서", level=1)
    doc.add_paragraph("2026년 12월 점검 결과입니다.")
    doc.add_table(
        [[WriteOnlyCell("항목", char_pr_id_ref=bold), WriteOnlyCell("결과", char_pr_id_ref=bold)],
         ["전원", "정상"],
         ["온도", "24도"]],
        header_rows=1,
    )
    doc.save("report.hwpx")

What was added cannot be read, changed or removed. Styles, page setup, headers and footers are those of
:attr:`WriteOnlyDocument.base`, an ordinary document: set them there, or pass one that is ready (a template
with a cover page) and the report is written after what it holds. The file is checked before it is written,
as ``HwpxDocument.save`` checks its own.
"""

from __future__ import annotations

import io
import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from os import PathLike
from typing import TYPE_CHECKING, Any, BinaryIO

from .errors import HwpxTypeError, HwpxValueError
from .oxml._document_primitives import (
    _DEFAULT_CELL_HEIGHT,
    _default_cell_attributes,
    _default_cell_inner_margin_attributes,
    _default_cell_margin_attributes,
    _default_sublist_attributes,
    _distribute_size,
    _object_id,
    _paragraph_id,
    _sanitize_text,
    paragraph_attributes,
)
from .oxml.namespaces import HP
from .oxml.table_sizes import NEW_TABLE_COLUMN_FLOOR, new_table_width

if TYPE_CHECKING:
    from .document import HwpxDocument

__all__ = ["WriteOnlyCell", "WriteOnlyDocument"]

_HP_URI = HP[1:-1]
_VERTICAL_ALIGNMENTS = ("TOP", "CENTER", "BOTTOM")
_PAGE_SPLITS = ("CELL", "TABLE", "NONE")
_ESCAPES = re.compile("[&<>\t\n]")
_ESCAPED = {"&": "&amp;", "<": "&lt;", ">": "&gt;", "\t": "<hp:tab/>", "\n": "<hp:lineBreak/>"}


@dataclass(frozen=True)
class WriteOnlyCell:
    """One cell of :meth:`WriteOnlyDocument.add_table` that is more than its text.

    The ids are those of the base document's definitions: ``doc.base.styles.ensure_run(...)`` for
    *char_pr_id_ref*, ``ensure_paragraph_format(...)`` for *para_pr_id_ref*, ``ensure_border_fill(...)`` for
    *border_fill_id_ref*; ``None`` is what a new table's cell has. A cell with *col_span* or *row_span* covers
    the places right of and below it, and the rows leave those places out, as an HTML table does."""

    text: str = ""
    char_pr_id_ref: str | int | None = None
    para_pr_id_ref: str | int | None = None
    border_fill_id_ref: str | int | None = None
    col_span: int = 1
    row_span: int = 1
    vertical_alignment: str = "CENTER"


class WriteOnlyDocument:
    """A document that is only added to and saved (see :mod:`hwpx.write_only`).

    *base* is the ordinary document that gives the styles and the page, and whose content comes first; ``None``
    makes a blank one (``HwpxDocument.new()``). What is added goes to the end of its last section."""

    def __init__(self, base: "HwpxDocument | None" = None) -> None:
        from .document import HwpxDocument

        if base is None:
            base = HwpxDocument.new()
        elif not isinstance(base, HwpxDocument):
            raise HwpxTypeError(
                f"base must be a HwpxDocument or None, got {type(base).__name__}",
                code="write-only-base-type",
                context={"type": type(base).__name__},
                suggestion="Pass HwpxDocument.new() or HwpxDocument.open(path), or leave base out for a blank document.",
            )
        self._base = base
        self._section = base.sections[-1]
        self._chunks: list[str] = []
        self._formats: dict[tuple[Any, ...], tuple[dict[str, str], str]] = {}
        self._used: dict[str, set[str]] = {"charPr": set(), "paraPr": set(), "borderFill": set()}
        self._object_ids: set[str] | None = None
        self._z_order = 0
        self._border_fill: str | None = None

    @property
    def base(self) -> "HwpxDocument":
        """The ordinary document that gives the styles, the page and what comes before the report. Do not remove
        a definition the report uses: the save is refused then."""

        return self._base

    # -- adding ------------------------------------------------------------------------------------

    def add_paragraph(
        self,
        text: str = "",
        *,
        style: str | int | None = None,
        para_pr_id_ref: str | int | None = None,
        char_pr_id_ref: str | int | None = None,
        page_break: bool = False,
    ) -> None:
        """Add a paragraph: ``HwpxDocument.add_paragraph`` with ``inherit_style=False``. ``"\\t"`` and ``"\\n"``
        become a tab and a line break. *page_break* starts it on a new page."""

        if char_pr_id_ref is not None:
            char_pr_id_ref = self._known("charPr", char_pr_id_ref)
        self._paragraph(("paragraph", style, para_pr_id_ref, char_pr_id_ref), text, page_break, lambda value: (
            self._base.add_paragraph(value, section=self._section, style=style, para_pr_id_ref=para_pr_id_ref,
                                     char_pr_id_ref=char_pr_id_ref, inherit_style=False)))

    def add_heading(self, text: str = "", level: int = 1, *, page_break: bool = False) -> None:
        """Add a heading of outline *level* 1 to 10, as ``HwpxDocument.add_heading`` does."""

        self._paragraph(("heading", level), text, page_break,
                        lambda value: self._base.add_heading(value, level, section=self._section))

    def add_table(
        self,
        rows: "Iterable[Sequence[str | WriteOnlyCell]]",
        *,
        column_widths: Sequence[int] | None = None,
        width: int | None = None,
        header_rows: int = 0,
        border_fill_id_ref: str | int | None = None,
        treat_as_char: bool = False,
        page_split: str = "CELL",
    ) -> None:
        """Add a table of *rows*, each a sequence of ``str`` or :class:`WriteOnlyCell`. *rows* may be a generator:
        it is read once. When it raises, or a row does not fit, nothing is added.

        *column_widths* (HWPUNIT) sets each column; otherwise the columns share *width*, or the text width.
        *header_rows* rows from the top are title rows, repeated on each page. The table flows across pages
        (``treat_as_char=False``), unlike a new ``HwpxDocument`` table: how tall the rows get is not known
        here, and Hancom cuts off a table set as a character that is taller than the page. *page_split* is
        ``table.page_split``."""

        if not isinstance(treat_as_char, bool):
            raise _refused(f"treat_as_char must be True or False; got {treat_as_char!r}", "table-treat-as-char-value",
                           "Pass True or False.")
        if page_split not in _PAGE_SPLITS:
            raise _refused(f"page_split must be one of {', '.join(_PAGE_SPLITS)}; got {page_split!r}",
                           "table-page-split-value", 'Pass "CELL", "TABLE" or "NONE".')
        if isinstance(header_rows, bool) or not isinstance(header_rows, int) or header_rows < 0:
            raise _refused(f"header_rows must be an int of 0 or more; got {header_rows!r}", "table-header-rows-value",
                           "Pass how many rows from the top are title rows.")
        if border_fill_id_ref is None:
            if self._border_fill is None:
                self._border_fill = str(self._base._root.ensure_basic_border_fill())
            border_fill_id_ref = self._border_fill
        border = self._known("borderFill", border_fill_id_ref)

        written = _TableRows(self, border, header_rows, column_widths, width)
        body = written.write(rows)

        paragraph, _ = self._format(("paragraph", None, None, None), lambda: self._base.add_paragraph(
            "", section=self._section, inherit_style=False))
        table = {
            "id": self._new_object_id(), "zOrder": str(self._z_order), "numberingType": "TABLE",
            "textWrap": "TOP_AND_BOTTOM", "textFlow": "BOTH_SIDES", "lock": "0", "dropcapstyle": "None",
            "pageBreak": page_split, "repeatHeader": "1" if header_rows else "0", "rowCnt": str(written.count),
            "colCnt": str(len(written.widths)), "cellSpacing": "0", "borderFillIDRef": border, "noAdjust": "0",
        }
        size = {"width": str(sum(written.widths)), "widthRelTo": "ABSOLUTE",
                "height": str(written.count * _DEFAULT_CELL_HEIGHT), "heightRelTo": "ABSOLUTE", "protect": "0"}
        position = {
            "treatAsChar": "1" if treat_as_char else "0", "affectLSpacing": "0", "flowWithText": "1",
            "allowOverlap": "0", "holdAnchorAndSO": "0", "vertRelTo": "PARA", "horzRelTo": "COLUMN",
            "vertAlign": "TOP", "horzAlign": "LEFT", "vertOffset": "0", "horzOffset": "0",
        }
        self._chunks.append("".join((
            _open("p", {**paragraph, "id": self._new_id()}), '<hp:run charPrIDRef="0">', _open("tbl", table),
            _empty("sz", size), _empty("pos", position), _empty("outMargin", _default_cell_margin_attributes()),
            _empty("inMargin", _default_cell_inner_margin_attributes()), body, "</hp:tbl></hp:run></hp:p>",
        )))
        self._z_order += 1

    # -- saving ------------------------------------------------------------------------------------

    def to_bytes(self) -> bytes:
        """The HWPX file as bytes, checked as ``HwpxDocument.to_bytes`` checks its own."""

        from .opc.package import HwpxPackage

        self._refuse_removed_definitions()
        data = self._base.to_bytes()
        if not self._chunks:
            return data
        package = HwpxPackage.open(io.BytesIO(data))
        name = self._section.part_name
        payload = package.get_part(name)
        end = payload.rfind(b"</")  # the section's own end tag
        chunks = self._chunks
        if getattr(self._section.element, "nsmap", {}).get("hp") != _HP_URI:  # a file that calls the namespace otherwise
            chunks = [chunk.replace("<hp:p ", f'<hp:p xmlns:hp="{_HP_URI}" ', 1) for chunk in chunks]
        # Put in as it is: the base document's part was normalized when it was saved above, and what is written
        # here holds nothing set_part would change (no line caches, the namespaces of the part's root).
        package._files[name] = payload[:end] + "".join(chunks).encode("utf-8") + payload[end:]
        package._invalidate_caches(name)
        return package._save_to_bytes(verify_open_safety=True, mark_clean=False)

    def save(self, target: "str | PathLike[str] | BinaryIO") -> None:
        """Write the HWPX file to *target*, a path or a binary stream. A file already at the path is replaced only
        once the new one passed its checks. More can be added and saved again afterwards."""

        from .quality.save_pipeline import write_bytes_atomically

        data = self.to_bytes()
        if isinstance(target, (str, PathLike)):
            write_bytes_atomically(target, data)
        else:
            target.write(data)

    # -- helpers -----------------------------------------------------------------------------------

    def _new_id(self) -> str:
        return _paragraph_id(self._section._ids)

    def _new_object_id(self) -> str:
        if self._object_ids is None:
            from .oxml.shape_position import _object_nodes, _top_z_order

            self._object_ids = {node.get("id") for part in self._base.sections for node in _object_nodes(part.element)}
            self._z_order = int(_top_z_order(self._section))
        found = _object_id(self._section._ids)
        while found in self._object_ids:
            found = _object_id(self._section._ids)
        self._object_ids.add(found)
        return found

    def _paragraph(self, key: tuple[Any, ...], text: str, page_break: bool, make: Any) -> None:
        written = _markup(text)
        if not self._chunks and self._base._first_line_free and not page_break:
            make(text)  # the first line of a blank document, as an ordinary document's first paragraph takes it
            return
        attributes, char_pr = self._format(key, lambda: make(""))
        attributes = {**attributes, "id": self._new_id()}
        if page_break:
            attributes["pageBreak"] = "1"
        self._chunks.append(f'{_open("p", attributes)}<hp:run charPrIDRef="{char_pr}">{written}</hp:run></hp:p>')

    def _format(self, key: tuple[Any, ...], make: Any) -> tuple[dict[str, str], str]:
        """The attributes of the paragraph *make* adds to the base document and the character shape of its run:
        made there once, read and taken out again, so a paragraph written here is the one written there."""

        held = self._formats.get(key)
        if held is None:
            base, free = self._base, self._base._first_line_free
            base._first_line_free = False
            try:
                paragraph = make()
            finally:
                base._first_line_free = free
            element = paragraph.element
            run = element.find(f"{HP}run")
            attributes = paragraph_attributes("0", **{str(k): str(v) for k, v in element.attrib.items() if k != "id"})
            held = attributes, run.get("charPrIDRef", "0")
            element.getparent().remove(element)
            self._used["paraPr"].add(attributes["paraPrIDRef"])
            self._used["charPr"].add(held[1])
            self._formats[key] = held
        return held

    def _definitions(self, kind: str) -> Any:
        styles = self._base.styles
        return {"charPr": lambda: styles.char_properties, "paraPr": lambda: styles.paragraph_properties,
                "borderFill": lambda: styles.border_fills}[kind]()

    def _known(self, kind: str, value: str | int) -> str:
        wanted = str(value).strip()
        if wanted not in self._used[kind]:
            if isinstance(value, bool) or not isinstance(value, (str, int)) or wanted not in self._definitions(kind):
                raise _refused(f"the base document has no hh:{kind} {value!r}", "write-only-definition-missing",
                               "Pass an id that doc.base.styles gave (ensure_run, ensure_paragraph_format, "
                               "ensure_border_fill).", kind=kind, requested=repr(value))
            self._used[kind].add(wanted)
        return wanted

    def _refuse_removed_definitions(self) -> None:
        for kind, used in self._used.items():
            missing = sorted(used - set(self._definitions(kind))) if used else []
            if missing:
                raise _refused(f"the report uses hh:{kind} {', '.join(missing)}, which the base document no longer has",
                               "write-only-definition-missing", "Keep the definitions the report was written with.",
                               kind=kind, requested=missing)


class _TableRows:
    """Writes the rows of one table: which column each cell starts at, and the ``hp:tc`` markup, whose parts that
    are the same in every cell of a kind are made once."""

    def __init__(self, doc: WriteOnlyDocument, border: str, header_rows: int,
                 column_widths: Sequence[int] | None, width: int | None) -> None:
        self.doc, self.border, self.header_rows, self.width = doc, border, header_rows, width
        self.count = 0
        self.widths: list[int] = []
        if column_widths is not None:
            if width is not None:
                raise _refused("pass column_widths or width, not both", "table-width-value",
                               "column_widths already gives the table's width.")
            self.widths = [new_table_width(value, 1) for value in column_widths]
        self._starts: dict[tuple[Any, ...], tuple[str, str]] = {}
        self._ends: dict[tuple[int, int, int], str] = {}

    def _columns(self, count: int) -> None:
        width = self.width
        if width is None:
            paragraph = self.doc._section.paragraphs[-1]
            width = max(paragraph._context_table_width() or count * 7200, count * NEW_TABLE_COLUMN_FLOOR)
        self.widths = _distribute_size(new_table_width(width, count), count)

    def write(self, rows: "Iterable[Sequence[str | WriteOnlyCell]]") -> str:
        out: list[str] = []
        covered: list[int] = []  # for each column, how many of the rows to come a cell above covers
        started: set[int] = set()
        new_id = self.doc._new_id
        for row in rows:
            if isinstance(row, (str, bytes)) or not isinstance(row, Sequence):
                raise HwpxTypeError(
                    f"row {self.count} must be a sequence of cells, got {type(row).__name__}",
                    code="write-only-row-type", context={"row": self.count, "type": type(row).__name__},
                    suggestion='Pass each row as a list: [["항목", "결과"], ["전원", "정상"]].')
            if not self.widths:
                self._columns(max(sum(cell.col_span if isinstance(cell, WriteOnlyCell) else 1 for cell in row), 1))
            columns = len(self.widths)
            covered = covered or [0] * columns
            if not row:
                raise self._does_not_fit("no cell starts in it")
            out.append("<hp:tr>")
            column = 0
            for cell in row:
                while column < columns and covered[column]:
                    covered[column] -= 1
                    column += 1
                if isinstance(cell, str):
                    text, across, down = cell, 1, 1
                    key: tuple[Any, ...] = (None, None, None, "CENTER", self.count < self.header_rows, cell != "")
                elif isinstance(cell, WriteOnlyCell):
                    text, across, down = cell.text, cell.col_span, cell.row_span
                    key = self._kind(cell)
                else:
                    raise HwpxTypeError(
                        f"a cell of row {self.count} must be a str or a WriteOnlyCell, got {type(cell).__name__}",
                        code="write-only-cell-type", context={"row": self.count, "type": type(cell).__name__},
                        suggestion=f"Convert it first: str({cell!r}).")
                if column + across > columns or any(covered[column:column + across]):
                    raise self._does_not_fit("it has more cells than fit")
                before_id, after_id = self._starts.get(key) or self._start(key)
                out.append(f"{before_id}{new_id()}{after_id}{_markup(text)}{self._end(column, across, down)}")
                started.add(column)
                for at in range(column, column + across):
                    covered[at] = down - 1
                column += across
            while column < columns and covered[column]:
                covered[column] -= 1
                column += 1
            if column != columns:
                raise self._does_not_fit(f"it ends at column {column}")
            out.append("</hp:tr>")
            self.count += 1
        if not self.count:
            raise _refused("a table needs at least one row", "table-size-invalid", "Leave the table out when there is no data.")
        if any(covered):
            raise _refused("a cell's row_span goes past the last row", "write-only-row-size",
                           "Make row_span end at the last row, or add the rows it covers.")
        if len(started) != len(self.widths):  # Hancom takes such a column out of the table
            missing = sorted(set(range(len(self.widths))) - started)
            raise _refused(f"no cell starts at column {missing[0]}", "write-only-row-size",
                           "Make the table narrower: every column needs a cell that starts at it.", columns=missing)
        if self.header_rows > self.count:
            raise _refused(f"header_rows must be an int in 0..{self.count}; got {self.header_rows}",
                           "table-header-rows-value", "Pass how many rows from the top are title rows.")
        return "".join(out)

    def _does_not_fit(self, why: str) -> HwpxValueError:
        return _refused(f"row {self.count} does not fill the table's {len(self.widths)} columns: {why}",
                        "write-only-row-size", "Give each row one cell for each column, leaving out the places a "
                        "col_span or row_span covers.", row=self.count, columns=len(self.widths))

    def _kind(self, cell: WriteOnlyCell) -> tuple[Any, ...]:
        for name, span in (("col_span", cell.col_span), ("row_span", cell.row_span)):
            if isinstance(span, bool) or not isinstance(span, int) or span < 1:
                raise _refused(f"{name} must be an int of 1 or more; got {span!r}", "write-only-row-size",
                               "Pass how many columns or rows the cell covers.", row=self.count)
        if self.count < self.header_rows < self.count + cell.row_span:
            raise _refused(f"a cell of row {self.count} is merged across the line under the title rows",
                           "table-header-rows-value", "End its row_span at the last title row.", row=self.count)
        if cell.vertical_alignment not in _VERTICAL_ALIGNMENTS:
            raise _refused(f"vertical_alignment must be one of {', '.join(_VERTICAL_ALIGNMENTS)}; got "
                           f"{cell.vertical_alignment!r}", "write-only-cell-alignment", 'Pass "TOP", "CENTER" or "BOTTOM".')
        return (cell.char_pr_id_ref, cell.para_pr_id_ref, cell.border_fill_id_ref, cell.vertical_alignment,
                self.count < self.header_rows, cell.text != "")

    def _start(self, key: tuple[Any, ...]) -> tuple[str, str]:
        """The markup of a cell up to its paragraph's id, and from there to its text."""

        char_pr, para_pr, border, vertical, header, filled = key
        known = self.doc._known
        cell = _default_cell_attributes(self.border if border is None else known("borderFill", border))
        cell.update(header="1" if header else "0", dirty="1" if filled else "0")
        attributes = paragraph_attributes("\0", paraPrIDRef="0" if para_pr is None else known("paraPr", para_pr))
        before_id, after_id = _open("p", attributes).split("\0")
        run = "0" if char_pr is None else known("charPr", char_pr)
        found = (
            _open("tc", cell) + _open("subList", {**_default_sublist_attributes(), "vertAlign": vertical}) + before_id,
            f'{after_id}<hp:run charPrIDRef="{run}">',
        )
        self._starts[key] = found
        return found

    def _end(self, column: int, across: int, down: int) -> str:
        """The markup of a cell after its text."""

        found = self._ends.get((column, across, down))
        if found is None:
            margin = _empty("cellMargin", _default_cell_inner_margin_attributes())
            size = {"width": str(sum(self.widths[column:column + across])), "height": str(_DEFAULT_CELL_HEIGHT * down)}
            found = self._ends[column, across, down] = (
                f'</hp:run></hp:p></hp:subList><hp:cellAddr colAddr="{column}" rowAddr="\0"/>'
                f'<hp:cellSpan colSpan="{across}" rowSpan="{down}"/>{_empty("cellSz", size)}{margin}</hp:tc>')
        return found.replace("\0", str(self.count))


def _markup(text: str) -> str:
    """The ``hp:t`` of *text*, as ``paragraph.text = text`` writes it."""

    if isinstance(text, str) and "\r" in text:
        text = text.replace("\r\n", "\n").replace("\r", "\n")
    if not isinstance(text, str) or "\t" not in text:
        text = _sanitize_text(text)  # refuses what is not a str
    else:
        text = "\t".join(_sanitize_text(part) for part in text.split("\t"))
    if not text:
        return "<hp:t/>"
    return f"<hp:t>{_ESCAPES.sub(lambda found: _ESCAPED[found.group()], text)}</hp:t>"


def _attributes(values: "dict[str, str]") -> str:
    return "".join(
        ' {}="{}"'.format(name, str(value).replace("&", "&amp;").replace("<", "&lt;").replace('"', "&quot;"))
        for name, value in values.items())


def _open(name: str, values: "dict[str, str]") -> str:
    return f"<hp:{name}{_attributes(values)}>"


def _empty(name: str, values: "dict[str, str]") -> str:
    return f"<hp:{name}{_attributes(values)}/>"


def _refused(message: str, code: str, suggestion: str, **context: Any) -> HwpxValueError:
    return HwpxValueError(message, code=code, context=context, suggestion=suggestion)
