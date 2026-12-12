# SPDX-License-Identifier: Apache-2.0
"""Formatting and page-layout domain owner behind the HwpxDocument facade."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, Mapping, Sequence, cast

from ..errors import HwpxStateError, HwpxTypeError, HwpxValueError
from ._resolve import home_paragraph, refused_leaves_no_paragraph
from ..objects.results import (
    ColumnLayout,
    LineSpacing,
    ListFormatResult,
    PageMargins,
    PageSetup,
    PageSize,
    ParagraphFormatResult,
    Units,
)
from ..oxml._document_primitives import (
    NEW_NUM_KINDS,
    _normalize_border_side_names,
    _normalize_border_type,
    _normalize_color,
)
from ..oxml.namespaces import HH, HP
from ..oxml.numbering_kinds import ensure_numbering_levels
from ..oxml.objects import HwpxOxmlInlineObject
from ..oxml.section_format import (
    _PAGE_LANDSCAPE, _PAGE_PORTRAIT, _checked, _page_orientation_value, column_shares, validate_column_gap,
)
from ..oxml.table_sizes import cell_margins_of
from ._units import _border_width_mm_text, _mm_to_hwp_units, _pt_to_hwp_units

if TYPE_CHECKING:
    from hwpx.document import HwpxDocument
    from ..objects.form_field import Bookmark, Hyperlink
    from ..objects.results import NumberRestart, PageHiding
    from ..oxml import (
        HwpxOxmlParagraph,
        HwpxOxmlSection,
        HwpxOxmlSectionHeaderFooter,
    )

_HH = HH


_PAPER_SIZES_MM: dict[str, tuple[float, float]] = {
    "A3": (297.0, 420.0),
    "A4": (210.0, 297.0),
    "A5": (148.0, 210.0),
    "B4": (257.0, 364.0),
    "B5": (182.0, 257.0),
    "LETTER": (215.9, 279.4),
    "LEGAL": (215.9, 355.6),
}


def _normalize_page_orientation(value: str | None) -> str | None:
    if value is None:
        return None
    # PORTRAIT/NARROW -> WIDELY and LANDSCAPE/WIDE -> NARROWLY; the stored
    # values themselves keep Hancom's meaning (WIDELY is portrait).
    orientation = _page_orientation_value(value)
    if orientation is None:
        raise HwpxValueError(
            f"unsupported page orientation: {value}",
            code="page-orientation-unsupported",
            context={"requested": str(value)},
            suggestion="Pass 'PORTRAIT' or 'LANDSCAPE'.",
        )
    return orientation


#: Keys of ``set_paragraph_format(border=...)``.
_PARAGRAPH_BORDER_KEYS = frozenset(
    {"sides", "color", "width_mm", "type", "connect", "offset_mm", "ignore_margin"}
)
_PARAGRAPH_BORDER_SIDES = ("left", "right", "top", "bottom")


def _paragraph_border_problem(
    spec: Mapping[str, Any], sides: tuple[str, ...], offsets: tuple[Any, ...]
) -> str | None:
    unknown = sorted(set(spec) - _PARAGRAPH_BORDER_KEYS)
    if unknown:
        renamed = " — 7.0: 'width': '0.4 mm' is now 'width_mm': 0.4 (mm, a number)" if "width" in unknown else ""
        return f"unknown paragraph border keys: {unknown}{renamed}"
    if not sides or any(side not in _PARAGRAPH_BORDER_SIDES for side in sides):
        return f"unsupported paragraph border sides: {list(sides)}"
    if len(offsets) != 4 or any(
        isinstance(value, bool) or not isinstance(value, (int, float)) or value < 0 for value in offsets
    ):
        return "offset_mm must be a non-negative number or four of them (left, right, top, bottom)"
    return None


def _checked_paragraph_border(
    header: Any,
    border: Mapping[str, Any] | None,
    *,
    bottom_border: bool,
    border_color: str,
    border_width: str,
) -> dict[str, Any] | None:
    """What :func:`_paragraph_border_attrs` writes for ``border`` (or ``bottom_border``), checked and
    not yet written: every refusal of a paragraph border is raised here, before the header gains a
    definition, so a refused call leaves the document as it was."""

    if border is None and not bottom_border:
        return None
    spec: Mapping[str, Any] = (
        border if border is not None
        else {"sides": ("bottom",), "color": border_color}
    )
    raw_sides = spec.get("sides", _PARAGRAPH_BORDER_SIDES)
    sides = tuple(str(side).strip().lower() for side in ((raw_sides,) if isinstance(raw_sides, str) else raw_sides))
    raw_offsets = spec.get("offset_mm", 0)
    offsets = tuple((raw_offsets,) * 4 if isinstance(raw_offsets, (int, float)) else raw_offsets)
    problem = (
        "pass either bottom_border or border, not both"
        if border is not None and bottom_border
        else _paragraph_border_problem(spec, sides, offsets)
    )
    if problem is not None:
        raise HwpxValueError(
            problem,
            code="paragraph-border-invalid",
            context={"border": {str(key): str(value) for key, value in spec.items()}},
            suggestion=(
                "border keys: sides, color, width_mm (a number of mm on Hancom's width list), type, connect, "
                "offset_mm (mm, one number or left/right/top/bottom), ignore_margin."
            ),
        )
    width = (
        _border_width_mm_text(spec["width_mm"], argument="border['width_mm']")
        if spec.get("width_mm") is not None
        else (border_width if border is None else "0.12 mm")
    )
    color, line_type = str(spec.get("color", "#000000")), str(spec.get("type", "SOLID"))
    fill: dict[str, Any] = {
        "border_color": color,
        "border_width": width,
        "active_borders": sides,
        "border_type": line_type,
    }
    # What header.ensure_border_fill refuses (line type, colour, side names), with its own checks.
    _normalize_border_type(header._BORDER_LINE_TYPE_ALIASES.get(line_type.upper(), line_type), header._BORDER_LINE_TYPES)
    _normalize_color(color)
    _normalize_border_side_names(sides)
    left, right, top, bottom = (str(_mm_to_hwp_units(float(value))) for value in offsets)
    return {
        "fill": fill,
        "attrs": {
            "offsetLeft": left,
            "offsetRight": right,
            "offsetTop": top,
            "offsetBottom": bottom,
            "connect": "1" if spec.get("connect") else "0",
            "ignoreMargin": "1" if spec.get("ignore_margin") else "0",
        },
    }


def _paragraph_border_attrs(header: Any, checked: dict[str, Any] | None) -> dict[str, str] | None:
    """``hh:paraPr/hh:border`` attributes for a border :func:`_checked_paragraph_border` passed: the
    border definition is made (or found) here."""

    if checked is None:
        return None
    return {"borderFillIDRef": header.ensure_border_fill(**checked["fill"]), **checked["attrs"]}


def _tree_root(element: Any) -> Any:
    if hasattr(element, "getparent"):
        while element.getparent() is not None:
            element = element.getparent()
    return element


def _resolve_targets(
    doc: "HwpxDocument",
    *,
    paragraph: "HwpxOxmlParagraph | int | None" = None,
    paragraphs: "Sequence[HwpxOxmlParagraph | int] | None" = None,
) -> list[tuple[int | None, HwpxOxmlParagraph]]:
    """The paragraphs ``apply_paragraph_format``/``apply_list_format`` change, each with its place in
    ``doc.paragraphs`` (``None`` for one outside the body), checked before anything changes.

    *paragraph* is one target, *paragraphs* several; neither means every body paragraph. A target is a
    number (the body paragraph at that place in ``doc.paragraphs``) or a paragraph object of this
    document: body, table cell (nested too), header and footer paragraphs all live in a section's XML
    tree, so a paragraph belongs to the document when its element is inside one of the document's
    section elements. A paragraph object given twice counts once.
    """

    from ..oxml import HwpxOxmlParagraph

    if paragraph is not None and paragraphs is not None:
        raise HwpxValueError(
            "use either paragraph or paragraphs, not both",
            code="paragraph-argument-conflict",
            suggestion="Pass only one.",
        )
    # The body list is read only for numbered targets: placing paragraph objects reads no other paragraph.
    body: Sequence[HwpxOxmlParagraph] = ()
    if paragraphs is None:
        if paragraph is None:
            body = doc.paragraphs
        items: list[Any] = list(range(len(body))) if paragraph is None else [paragraph]
        if not items:
            raise HwpxValueError(
                "document does not contain any paragraphs",
                code="paragraph-missing",
                suggestion="Call doc.add_paragraph() first.",
            )
    else:
        items = list(paragraphs)
        if not items:
            raise HwpxValueError(
                "paragraphs 가 비어 있습니다.",
                code="paragraph-indexes-empty",
                suggestion="서식을 적용할 문단(번호나 문단 객체)을 하나 이상 지정하세요.",
            )
    label = "paragraph" if paragraphs is None else "paragraphs[{}]"
    roots = [section.element for section in doc.sections]
    placed: list[tuple[int | None, HwpxOxmlParagraph]] = []
    objects: list[tuple[int, HwpxOxmlParagraph]] = []  # (position in placed, object)
    for position, item in enumerate(items):
        name = label.format(position)
        if isinstance(item, HwpxOxmlParagraph):
            element = item.element
            root = _tree_root(element)
            inside = (
                any(root is section_root for section_root in roots)
                if hasattr(element, "getparent")
                else any(node is element for section_root in roots for node in section_root.iter())
            )
            if not inside:
                raise HwpxValueError(
                    f"{name} 는 이 문서에 속한 문단이 아닙니다.",
                    code="paragraph-not-in-document",
                    context={"position": position},
                    suggestion="이 문서에서 얻은 문단(본문·셀·머리말·꼬리말)을 넘기세요. 지운 문단이나 다른 문서의 문단은 받지 않습니다.",
                )
            if all(element is not seen.element for _, seen in objects):
                objects.append((len(placed), item))
                placed.append((None, item))
            continue
        if isinstance(item, bool) or not isinstance(item, int):
            raise HwpxTypeError(
                f"{name} 는 문단 번호나 문단 객체가 아닙니다 — {type(item).__name__}.",
                code="paragraph-invalid-type",
                context={"position": position, "type": type(item).__name__},
                suggestion="본문 문단 번호(int)나 doc.paragraphs, cell.paragraphs, header.paragraphs 의 문단을 넘기세요.",
            )
        if not body:
            body = doc.paragraphs
        if not body:
            raise HwpxValueError(
                "document does not contain any paragraphs",
                code="paragraph-missing",
                suggestion="Call doc.add_paragraph() first.",
            )
        if item < 0 or item >= len(body):
            from ..errors import HwpxIndexError

            raise HwpxIndexError(
                f"paragraph index {item} out of range ({len(body)} paragraphs)",
                code="paragraph-not-found",
                context={"requested": item, "count": len(body)},
                suggestion=f"본문 문단 번호는 0..{len(body) - 1} 입니다.",
            )
        placed.append((item, body[item]))
    if objects:
        indexes = _body_indexes(doc, [item for _, item in objects])
        for (slot, item), index in zip(objects, indexes):
            placed[slot] = (index, item)
    return placed


def _body_indexes(
    doc: "HwpxDocument", objects: Sequence[HwpxOxmlParagraph]
) -> list[int | None]:
    """Where each paragraph object sits in ``doc.paragraphs``; ``None`` for one outside the body.

    A few objects are placed by counting the paragraphs before them in their section, which reads
    no other paragraph; wrapping every body paragraph to place one made a run of single-paragraph
    calls (a heading per call) quadratic. Many objects, or plain ElementTree elements, go through
    the list of body paragraphs once.
    """

    elements: list[Any] = [paragraph.element for paragraph in objects]
    if len(elements) > 8 or not all(hasattr(element, "itersiblings") for element in elements):
        body_index = {paragraph.element: index for index, paragraph in enumerate(doc.paragraphs)}
        return [body_index.get(element) for element in elements]

    section_roots: list[Any] = [section.element for section in doc.sections]
    starts: list[int] = []  # body index of each section's first paragraph, filled as far as needed

    def start_of(section_position: int) -> int:
        while len(starts) <= section_position:
            previous = len(starts) - 1
            starts.append(
                0 if previous < 0
                else starts[previous] + sum(1 for _ in section_roots[previous].iterchildren("{*}p"))
            )
        return starts[section_position]

    indexes: list[int | None] = []
    for element in elements:
        parent = element.getparent()
        position = next(
            (index for index, root in enumerate(section_roots) if root is parent), None
        )
        if position is None or not isinstance(element.tag, str) or element.tag.rsplit("}", 1)[-1] != "p":
            indexes.append(None)
            continue
        before = sum(1 for _ in element.itersiblings("{*}p", preceding=True))
        indexes.append(start_of(position) + before)
    return indexes


def set_paragraph_format(
    doc: "HwpxDocument",
    *,
    paragraph: "HwpxOxmlParagraph | int | None" = None,
    paragraphs: "Sequence[HwpxOxmlParagraph | int] | None" = None,
    alignment: str | None = None,
    line_spacing: "LineSpacing | int | float | None" = None,
    indent_left_mm: float | None = None,
    indent_right_mm: float | None = None,
    first_line_indent_mm: float | None = None,
    spacing_before_pt: float | None = None,
    spacing_after_pt: float | None = None,
    outline_level: int | None = None,
    keep_with_next: bool | None = None,
    keep_lines: bool | None = None,
    page_break_before: bool | None = None,
    column_break: bool | None = None,
    bottom_border: bool = False,
    border_color: str = "#BFBFBF",
    border_width_mm: float = 0.12,
    tab_stops: Sequence[Mapping[str, Any]] | None = None,
    auto_tab_left: bool | None = None,
    auto_tab_right: bool | None = None,
    border: Mapping[str, Any] | None = None,
) -> ParagraphFormatResult:
    """Apply paragraph-level formatting using human units.

    Targets are *paragraph* (one) or *paragraphs* (several), each a body paragraph's place in
    ``doc.paragraphs`` or a paragraph object of this document: body, table cell (nested tables
    too), header and footer paragraphs (see :func:`_resolve_targets`); neither means every body
    paragraph. The result lists body indexes only; ``formatted`` counts every target.

    Millimetre inputs are converted to HWP units; paragraph spacing uses
    points; line spacing is a percentage or a ``LineSpacing``. ``keep_with_next`` /
    ``keep_lines`` / ``page_break_before`` set the paragraph's keep-together
    (``<hh:breakSetting>``) flags via a freshly minted paraPr. ``column_break``
    is a different mechanism -- ``hp:p``'s own ``columnBreak`` attribute, a
    per-paragraph-instance forced break (not a shared paraPr style property
    like ``page_break_before``) -- applied directly to each target paragraph.

    ``tab_stops`` is a sequence of ``{"pos_mm": ..., "type": "LEFT"|"RIGHT"|
    "CENTER"|"DECIMAL", "leader": "NONE"|...}`` mappings (``type``/``leader``
    default to the real-corpus-majority ``"LEFT"``/``"NONE"``) — order is
    meaningful, matching how real multi-stop documents list them
    position-ascending. Passing ``tab_stops``/``auto_tab_left``/
    ``auto_tab_right`` mints (or reuses — dedupe) a ``hh:tabPr`` and wires
    the paragraph's ``tabPrIDRef`` to it.

    ``border`` is a mapping for a paragraph border: ``sides`` (default all
    four of ``"left"``/``"right"``/``"top"``/``"bottom"``), ``color``
    (``"#000000"``), ``width`` (``"0.12 mm"``), ``type`` (``"SOLID"``),
    ``offset_mm`` (gap to the text in mm, one number or ``(left, right, top,
    bottom)``, default 0), ``connect`` and ``ignore_margin`` (default
    ``False``). With
    ``connect=True`` Hancom draws consecutive paragraphs that share the
    paragraph shape as one box, across columns and pages; give an empty
    paragraph inside the box the same format so it does not split the box.
    ``bottom_border=True`` is the older bottom-only form.
    """

    if not doc._root.headers:
        raise HwpxValueError(
            "document does not contain any headers",
            code="document-header-missing",
            suggestion="Check that this is an intact HWPX package.",
        )
    header = doc._root.headers[0]

    from ..oxml.formatting import line_spacing_value

    # Checked now, so a bad value changes nothing (it is written by ensure_paragraph_format).
    spacing = None if line_spacing is None else line_spacing_value(line_spacing)

    margins: dict[str, int] = {}
    if first_line_indent_mm is not None:
        margins["intent"] = _mm_to_hwp_units(float(first_line_indent_mm))
    if indent_left_mm is not None:
        margins["left"] = _mm_to_hwp_units(float(indent_left_mm))
    if indent_right_mm is not None:
        margins["right"] = _mm_to_hwp_units(float(indent_right_mm))
    if spacing_before_pt is not None:
        margins["prev"] = _pt_to_hwp_units(float(spacing_before_pt))
    if spacing_after_pt is not None:
        margins["next"] = _pt_to_hwp_units(float(spacing_after_pt))

    heading: dict[str, str | int] | None = None
    if outline_level is not None:
        level = int(outline_level)
        if level <= 0:
            heading = {"type": "NONE", "idRef": "0", "level": "0"}
        elif level <= 10:
            heading = {"type": "OUTLINE", "idRef": "0", "level": str(level - 1)}
        else:
            raise HwpxValueError(
                "outline_level must be between 0 and 10",
                code="paragraph-outline-level-out-of-range",
                context={"requested": level, "min": 0, "max": 10},
                suggestion="0 means no outline. Use doc.add_heading() for heading paragraphs.",
            )

    break_setting: dict[str, bool] = {}
    if keep_with_next is not None:
        break_setting["keep_with_next"] = bool(keep_with_next)
    if keep_lines is not None:
        break_setting["keep_lines"] = bool(keep_lines)
    if page_break_before is not None:
        break_setting["page_break_before"] = bool(page_break_before)

    wants_tab_definition = (
        tab_stops is not None or auto_tab_left is not None or auto_tab_right is not None
    )

    if (
        alignment is None
        and spacing is None
        and not margins
        and heading is None
        and not bottom_border
        and border is None
        and not break_setting
        and not wants_tab_definition
        and column_break is None
    ):
        raise HwpxValueError(
            "at least one paragraph formatting option is required",
            code="paragraph-format-empty",
            suggestion="Pass alignment, line_spacing, or another option to change.",
        )

    # Resolve every target (and the border line width) before the header gains tab or border
    # definitions, so a bad target changes nothing.
    border_width = _border_width_mm_text(border_width_mm, argument="border_width_mm")
    if isinstance(border, Mapping) and border.get("width_mm") is not None:
        _border_width_mm_text(border["width_mm"], argument="border['width_mm']")
    targets = _resolve_targets(doc, paragraph=paragraph, paragraphs=paragraphs)
    # The alignment and the border are refused before the header gains a tab or a border definition:
    # they used to be checked after the tab definition (and the border's own definition) was written,
    # so a refused call left one behind.
    if alignment is not None:
        header._normalize_paragraph_alignment(alignment)
    checked_border = _checked_paragraph_border(
        header,
        border,
        bottom_border=bottom_border,
        border_color=border_color,
        border_width=border_width,
    )

    tab_pr_id: str | None = None
    if wants_tab_definition:
        converted_stops: list[dict[str, object]] = []
        for index, stop in enumerate(tab_stops or ()):
            if "pos_mm" not in stop or stop["pos_mm"] is None:
                raise HwpxValueError(
                    f"tab_stops[{index}] is missing 'pos_mm'",
                    code="paragraph-tab-pos-invalid",
                    context={"index": index},
                    suggestion="각 tab stop은 'pos_mm'(mm, 0 이상)가 필요합니다.",
                )
            converted_stops.append({
                "pos": _mm_to_hwp_units(float(stop["pos_mm"])),
                "type": stop.get("type"),
                "leader": stop.get("leader"),
            })
        tab_pr_id = header.ensure_tab_definition(
            tab_stops=converted_stops,
            auto_tab_left=bool(auto_tab_left),
            auto_tab_right=bool(auto_tab_right),
        )

    border_attrs = _paragraph_border_attrs(header, checked_border)

    # column_break bypasses paraPr entirely (it's hp:p's own attribute, not
    # a shared style) -- only mint a new paraPr when one of the *other*
    # options actually needs it, so a column_break-only call doesn't churn
    # a needless duplicate paraPr id.
    wants_para_pr_change = (
        alignment is not None
        or spacing is not None
        or bool(margins)
        or heading is not None
        or border_attrs is not None
        or bool(break_setting)
        or wants_tab_definition
    )

    # A percentage is written where 6.x wrote line_spacing_percent=; a LineSpacing as ensure_paragraph_format does.
    percent = line_spacing if spacing is not None and not isinstance(line_spacing, LineSpacing) else None
    for target in (target for _, target in targets):
        if wants_para_pr_change:
            para_pr_id = header.ensure_paragraph_format(
                base_para_pr_id=target.para_pr_id_ref,
                alignment=alignment,
                line_spacing_percent=cast("int | float | None", percent),
                margins=margins,
                heading=heading,
                border=border_attrs,
                break_setting=break_setting or None,
                tab_pr_id_ref=tab_pr_id,
                line_spacing=spacing if percent is None else None,
            )
            target.para_pr_id_ref = para_pr_id
        if column_break is not None:
            target.column_break = column_break

    return ParagraphFormatResult(
        formatted=len(targets),
        paragraphs=tuple(index for index, _ in targets if index is not None),
        units=Units(indent="mm", paragraph_spacing="pt", line_spacing="%"),
    )


#: Heading types Hancom counts: paragraphs that share a numbering definition number on.
_COUNTED_HEADING_TYPES = {"number": "NUMBER", "numbered": "NUMBER", "numbering": "NUMBER", "outline": "OUTLINE"}


def _previous_numbering_id(doc: "HwpxDocument", heading_type: str, before: int) -> str | None:
    """The numbering definition of the last *heading_type* paragraph before paragraph *before*."""

    header = doc._root.headers[0]
    para_prs = {para_pr.get("id"): para_pr for para_pr in header.element.iter(f"{_HH}paraPr")}
    for paragraph in reversed(doc.paragraphs[:before]):
        para_pr = para_prs.get(str(paragraph.para_pr_id_ref))
        heading = None if para_pr is None else para_pr.find(f"{_HH}heading")
        if heading is not None and heading.get("type") == heading_type:
            return heading.get("idRef")
    return None


def _list_para_pr_id(
    doc: "HwpxDocument",
    *,
    kind: str,
    level: int,
    level_specs: list[dict[str, str]],
    continue_before: int | None,
) -> str:
    """The list paragraph shape of *level*: in the list before paragraph *continue_before*
    when there is one to continue, else in a new numbering definition."""

    heading_type = _COUNTED_HEADING_TYPES.get(kind.lower())
    if continue_before is not None and heading_type is not None:
        numbering_id = _previous_numbering_id(doc, heading_type, continue_before)
        if numbering_id is not None:
            header = doc._root.headers[0]
            ensure_numbering_levels(header, numbering_id, level)
            return header._ensure_para_property_heading(
                heading_type=heading_type, id_ref=numbering_id, level=level - 1
            )
    return doc._root.ensure_numbering(kind=kind, levels=level_specs)[level - 1]


def set_list_format(
    doc: "HwpxDocument",
    *,
    paragraph: "HwpxOxmlParagraph | int | None" = None,
    paragraphs: "Sequence[HwpxOxmlParagraph | int] | None" = None,
    kind: str = "bullet",
    level: int = 1,
    bullet_char: str | None = None,
    number_format: str | None = None,
    start: int | None = None,
    continue_list: bool = False,
) -> ListFormatResult:
    """Apply bullet or numbered-list paragraph properties to paragraphs (targets as
    :func:`set_paragraph_format` takes them). A continued list numbers on from the list before the
    first body paragraph among the targets."""

    if continue_list and (number_format or start is not None):
        raise HwpxValueError(
            "continue_list cannot be combined with number_format or start",
            code="style-list-continue-conflict",
            context={"numberFormat": number_format, "start": start},
            suggestion="A continued list numbers on in the format of the list before it: "
            "leave out number_format and start, or continue_list to start a new list.",
        )
    if isinstance(level, bool) or not isinstance(level, int) or not 1 <= level <= 10:
        raise HwpxValueError(
            f"level must be an int from 1 to 10; got {level!r}",
            code="style-list-level-invalid",
            context={"requested": repr(level)},
            suggestion="Hancom lists have ten levels, 1 to 10; it cannot save a document using a deeper one.",
        )
    if not doc._root.headers:
        raise HwpxValueError(
            "document does not contain any headers",
            code="document-header-missing",
            suggestion="Check that this is an intact HWPX package.",
        )
    if start is not None and (isinstance(start, bool) or not isinstance(start, int) or not 0 <= start <= 0xFFFF):
        raise HwpxValueError(  # Hancom keeps a list's start as 16 bits unsigned (0 drawn as 1)
            f"start must be an int from 0 to 65535; got {start!r}",
            code="style-list-start-value",
            context={"requested": repr(start)},
            suggestion="Pass the number the list starts at, from 0 to 65535.",
        )

    level_specs: list[dict[str, str]] = [{} for _ in range(level)]
    if bullet_char:
        level_specs[level - 1]["char"] = str(bullet_char)
    if number_format:
        level_specs[level - 1]["format"] = str(number_format).upper()
    if start is not None:
        level_specs[level - 1]["start"] = str(start)

    targets = _resolve_targets(doc, paragraph=paragraph, paragraphs=paragraphs)
    list_para_pr_id = _list_para_pr_id(
        doc,
        kind=kind,
        level=level,
        level_specs=level_specs,
        continue_before=(
            min((index for index, _ in targets if index is not None), default=None) if continue_list else None
        ),
    )
    header = doc._root.headers[0]
    list_para_pr = header.element.find(f".//{_HH}paraPr[@id='{list_para_pr_id}']")
    heading_element = list_para_pr.find(f"{_HH}heading") if list_para_pr is not None else None
    if heading_element is None:
        raise HwpxStateError(
            "failed to create list paragraph property",
            code="style-list-property-failed",
            suggestion="Check that the document header.xml is intact.",
        )
    heading = {
        "type": heading_element.get("type", "NONE"),
        "idRef": heading_element.get("idRef", "0"),
        "level": heading_element.get("level", str(level - 1)),
    }

    first_para_pr_id: str | None = None
    for _, target in targets:
        para_pr_id = header.ensure_paragraph_format(
            base_para_pr_id=target.para_pr_id_ref,
            heading=heading,
        )
        target.para_pr_id_ref = para_pr_id
        if first_para_pr_id is None:
            first_para_pr_id = para_pr_id

    return ListFormatResult(
        formatted=len(targets),
        paragraphs=tuple(index for index, _ in targets if index is not None),
        kind=kind,
        level=level,
        para_pr_id_ref=first_para_pr_id if first_para_pr_id is not None else list_para_pr_id,
    )


def set_page_setup(
    doc: "HwpxDocument",
    *,
    paper_size: str | None = None,
    width_mm: float | None = None,
    height_mm: float | None = None,
    orientation: str | None = None,
    margins_mm: Mapping[str, float] | None = None,
    margin_left_mm: float | None = None,
    margin_right_mm: float | None = None,
    margin_top_mm: float | None = None,
    margin_bottom_mm: float | None = None,
    header_margin_mm: float | None = None,
    footer_margin_mm: float | None = None,
    gutter_mm: float | None = None,
    columns: int | None = None,
    column_gap_mm: float | None = None,
    section: HwpxOxmlSection | None = None,
) -> PageSetup:
    """Set page size, margins, orientation, and optional columns in human units.

    The page is written as Hancom writes it: ``WIDELY`` for portrait and
    ``NARROWLY`` for landscape, both with the paper's portrait size. The
    returned ``page_size`` reports the page as drawn (landscape is wider).
    """

    normalized_orientation = _normalize_page_orientation(orientation)
    if columns is not None:  # the gap checked before the page or its margins change
        validate_column_gap(_mm_to_hwp_units(float(column_gap_mm or 0)))
    target_width_mm = width_mm
    target_height_mm = height_mm
    if paper_size:
        paper_key = paper_size.strip().upper()
        if paper_key not in _PAPER_SIZES_MM:
            raise HwpxValueError(
            f"unsupported paper_size: {paper_size}",
            code="page-paper-size-unsupported",
            context={"requested": str(paper_size), "supported": sorted(_PAPER_SIZES_MM)},
            suggestion=f"Supported: {', '.join(sorted(_PAPER_SIZES_MM))}",
        )
        paper_width, paper_height = _PAPER_SIZES_MM[paper_key]
        target_width_mm = paper_width if target_width_mm is None else target_width_mm
        target_height_mm = paper_height if target_height_mm is None else target_height_mm

    if target_width_mm is not None and target_height_mm is not None:
        short_side, long_side = sorted((target_width_mm, target_height_mm))
        if normalized_orientation == _PAGE_LANDSCAPE:
            target_width_mm, target_height_mm = long_side, short_side
        elif normalized_orientation == _PAGE_PORTRAIT:
            target_width_mm, target_height_mm = short_side, long_side

    width = _mm_to_hwp_units(float(target_width_mm)) if target_width_mm is not None else None
    height = _mm_to_hwp_units(float(target_height_mm)) if target_height_mm is not None else None
    margin_source = dict(margins_mm or {})
    margin_values = {
        "left": margin_left_mm if margin_left_mm is not None else margin_source.get("left"),
        "right": margin_right_mm if margin_right_mm is not None else margin_source.get("right"),
        "top": margin_top_mm if margin_top_mm is not None else margin_source.get("top"),
        "bottom": margin_bottom_mm if margin_bottom_mm is not None else margin_source.get("bottom"),
        "header": header_margin_mm if header_margin_mm is not None else margin_source.get("header"),
        "footer": footer_margin_mm if footer_margin_mm is not None else margin_source.get("footer"),
        "gutter": gutter_mm if gutter_mm is not None else margin_source.get("gutter"),
    }
    hwp_margins = {
        name: _mm_to_hwp_units(float(value))
        for name, value in margin_values.items()
        if value is not None
    }
    for name, value in (("width", width), ("height", height), *hwp_margins.items()):
        if value is not None:  # checked before the page or its margins change
            _checked(name, value, 2**31 - 1, "page-size-value")
    col_count: int | None = None
    if columns is not None:
        # ... and the columns too: a count below 1 was refused after the paper size and the margins
        # had been written, so the refused call changed the page.
        col_count = int(columns)
        if not 1 <= col_count <= 255:  # what set_columns takes: 256 was refused there, after the paper
            raise HwpxValueError(
                "columns must be between 1 and 255",
                code="page-columns-invalid",
                context={"requested": col_count},
                suggestion="Use columns=1 to remove columns.",
            )
        validate_column_gap(_mm_to_hwp_units(float(column_gap_mm or 0)))
    if width is not None or height is not None or normalized_orientation is not None:
        # Call the local primitives directly rather than `doc.set_page_size`/
        # `doc.set_page_margins`/`doc.set_columns` below — all three names
        # moved in 6.0 (design table rows 88/91/82 respectively), and going
        # through the facade would fire a DeprecationWarning on every
        # `set_page_setup` call even when reached via the new
        # `doc.page.setup` namespace path.
        set_page_size(
            doc,
            width=width,
            height=height,
            orientation=normalized_orientation,
            section=section,
        )

    if hwp_margins:
        set_page_margins(
            doc,
            section=section,
            **hwp_margins,
        )

    column_layout: ColumnLayout | None = None
    if col_count is not None:
        gap_mm = float(column_gap_mm or 0)
        gap = _mm_to_hwp_units(gap_mm)
        set_columns(
            doc,
            col_count=col_count,
            same_gap=gap,
            section=section,
        )
        column_layout = ColumnLayout(count=col_count, gap_mm=gap_mm)

    return PageSetup(
        page_size=PageSize(
            width_mm=target_width_mm,
            height_mm=target_height_mm,
            orientation=normalized_orientation,
        ),
        margins=PageMargins(**margin_values),
        columns=column_layout,
        units=Units(page="mm", margins="mm", columns_gap="mm"),
    )


@refused_leaves_no_paragraph
def set_columns(
    doc: "HwpxDocument",
    col_count: int = 2,
    *,
    col_type: str = "NEWSPAPER",
    layout: str = "LEFT",
    same_size: bool = True,
    same_gap: int = 1200,
    column_widths: "Sequence[tuple[int, int]] | None" = None,
    separator_type: str | None = None,
    separator_width_mm: float | None = None,
    separator_color: str | None = None,
    paragraph: HwpxOxmlParagraph | None = None,
    section: HwpxOxmlSection | None = None,
) -> HwpxOxmlInlineObject:
    """Set the columns of a section, or start new columns at a paragraph.

    Without ``paragraph``, or with a section's first one, this rewrites the
    section's own column layout (the ``hp:colPr`` next to ``hp:secPr``) in
    place, so the whole section is laid out in ``col_count`` columns. With a
    later ``paragraph`` it adds a column definition there, used from it on.

    Args:
        col_count: Number of columns (1–255).
        col_type: ``NEWSPAPER``, ``BALANCED_NEWSPAPER``, or ``PARALLEL``.
        same_gap: Gap in HWPUNIT (7200 = 1 inch).
        column_widths: With ``same_size=False``, a ``(width, gap)`` pair per
            column, in HWPUNIT adding up to the text width or in plain
            proportions; Hancom keeps them as shares of 32768 of the text width.
        separator_type: Optional column separator line type (e.g. ``SOLID``).
        separator_width_mm: The separator's width in mm, written as the nearest of Hancom's widths.
    """
    separator_width = (
        None if separator_width_mm is None
        else _border_width_mm_text(separator_width_mm, argument="separator_width_mm")
    )
    if isinstance(col_count, bool) or not isinstance(col_count, int) or not 1 <= col_count <= 255:
        raise HwpxValueError(
            "col_count must be an int between 1 and 255",
            code="page-columns-invalid",
            context={"requested": col_count},
            suggestion="Use columns=1 to remove columns.",
        )
    if same_size:
        validate_column_gap(same_gap)  # before a paragraph is added
    elif column_widths:
        column_shares(column_widths)  # checked before a paragraph is added too
    if paragraph is None:
        target_section = _resolve_section(doc, section=section)
        ctrl = target_section.properties.set_columns(
            col_count,
            col_type=col_type,
            layout=layout,
            same_size=same_size,
            same_gap=same_gap,
            column_widths=column_widths,
            separator_type=separator_type,
            separator_width=separator_width,
            separator_color=separator_color,
        )
        if ctrl is not None:
            return HwpxOxmlInlineObject(ctrl, target_section.paragraphs[0])
        paragraph = home_paragraph(
            doc, "", section=section,
            include_run=False,
        )
    return paragraph.add_column_definition(
        col_count,
        col_type=col_type,
        layout=layout,
        same_size=same_size,
        same_gap=same_gap,
        column_widths=column_widths,
        separator_type=separator_type,
        separator_width=separator_width,
        separator_color=separator_color,
    )


@refused_leaves_no_paragraph
def add_bookmark(
    doc: "HwpxDocument",
    name: str,
    *,
    paragraph: HwpxOxmlParagraph | None = None,
    section: HwpxOxmlSection | None = None,
    offset: int | None = None,
) -> "Bookmark":
    """Insert a bookmark marker in the document.

    Returns it as :class:`~hwpx.objects.Bookmark` (``paragraph.add_bookmark``'s, 7.0).
    """
    if paragraph is None:
        paragraph = home_paragraph(
            doc, "", section=section,
            include_run=False,
        )
    return paragraph.add_bookmark(name, offset=offset)


@refused_leaves_no_paragraph
def add_hyperlink(
    doc: "HwpxDocument",
    url: str,
    display_text: str,
    *,
    paragraph: HwpxOxmlParagraph | None = None,
    section: HwpxOxmlSection | None = None,
    char_pr_id_ref: str | int | None = None,
    field_char_pr_id_ref: str | int | None = None,
) -> "Hyperlink":
    """Insert a hyperlink (fieldBegin + text + fieldEnd).

    The display text follows the Hancom convention (blue ``#0000FF`` text
    with a blue bottom underline — dominant styling across real-corpus
    hyperlinks) on the character look of the paragraph it goes into, unless
    ``char_pr_id_ref`` overrides it. ``paragraph.add_hyperlink`` picks that
    style, so a link looks the same whichever way it was added.

    Returns it as :class:`~hwpx.objects.Hyperlink` (``paragraph.add_hyperlink``'s, 7.0).
    """
    if paragraph is None:
        paragraph = home_paragraph(
            doc, "", section=section,
            include_run=False,
        )
    return paragraph.add_hyperlink(url, display_text, char_pr_id_ref=char_pr_id_ref,
                                   field_char_pr_id_ref=field_char_pr_id_ref)


def _resolve_section(
    doc: "HwpxDocument",
    section: HwpxOxmlSection | None = None,
) -> HwpxOxmlSection:
    target_section = section
    if target_section is None:
        if not doc._root.sections:
            raise HwpxValueError(
            "document does not contain any sections",
            code="section-missing",
            suggestion="Call doc.add_section() first.",
        )
        target_section = doc._root.sections[-1]
    return target_section


def set_page_size(
    doc: "HwpxDocument",
    *,
    width: int | None = None,
    height: int | None = None,
    orientation: str | None = None,
    gutter_type: str | None = None,
    section: HwpxOxmlSection | None = None,
) -> None:
    """Set page dimensions on the requested section through the public facade."""

    target_section = _resolve_section(doc, section=section)
    target_section.properties.set_page_size(
        width=width,
        height=height,
        orientation=_normalize_page_orientation(orientation),
        gutter_type=gutter_type,
    )


def set_page_margins(
    doc: "HwpxDocument",
    *,
    left: int | None = None,
    right: int | None = None,
    top: int | None = None,
    bottom: int | None = None,
    header: int | None = None,
    footer: int | None = None,
    gutter: int | None = None,
    section: HwpxOxmlSection | None = None,
) -> None:
    """Set page margins on the requested section through the public facade."""

    target_section = _resolve_section(doc, section=section)
    target_section.properties.set_page_margins(
        left=left,
        right=right,
        top=top,
        bottom=bottom,
        header=header,
        footer=footer,
        gutter=gutter,
    )


def set_header_text(
    doc: "HwpxDocument",
    text: str,
    *,
    section: HwpxOxmlSection | None = None,
    page_type: str = "BOTH",
) -> HwpxOxmlSectionHeaderFooter:
    """Ensure the requested section contains a header for *page_type* and set its text."""

    target_section = _resolve_section(doc, section=section)
    return target_section.properties.set_header_text(text, page_type=page_type)


def set_footer_text(
    doc: "HwpxDocument",
    text: str,
    *,
    section: HwpxOxmlSection | None = None,
    page_type: str = "BOTH",
) -> HwpxOxmlSectionHeaderFooter:
    """Ensure the requested section contains a footer for *page_type* and set its text."""

    target_section = _resolve_section(doc, section=section)
    return target_section.properties.set_footer_text(text, page_type=page_type)


def set_header_content(
    doc: "HwpxDocument",
    content: Sequence[Mapping[str, Any]],
    *,
    section: HwpxOxmlSection | None = None,
    page_type: str = "BOTH",
) -> HwpxOxmlSectionHeaderFooter:
    """Ensure the requested section contains a rich header for *page_type*."""

    target_section = _resolve_section(doc, section=section)
    return target_section.properties.set_header_content(content, page_type=page_type)


def set_footer_content(
    doc: "HwpxDocument",
    content: Sequence[Mapping[str, Any]],
    *,
    section: HwpxOxmlSection | None = None,
    page_type: str = "BOTH",
) -> HwpxOxmlSectionHeaderFooter:
    """Ensure the requested section contains a rich footer for *page_type*."""

    target_section = _resolve_section(doc, section=section)
    return target_section.properties.set_footer_content(content, page_type=page_type)


def _spec_has(content: Sequence[Mapping[str, Any]], want: str) -> bool:
    """Whether the header/footer *content* specs write a page number (*want* ``"number"``) or
    visible text (``"text"``)."""

    for paragraph in content:
        children = paragraph.get("children") or paragraph.get("runs") or ()
        if want == "text" and str(paragraph.get("text") or "").strip() and not children:
            return True
        for child in children:
            if want == "number" and (child.get("type") == "page_number" or child.get("page_number")):
                return True
            if want == "text" and child.get("type", "run") == "run" and str(child.get("text") or "").strip():
                return True
    return False


def _warn_story_overwrite(
    section: "HwpxOxmlSection",
    kind: str,
    page_type: str,
    *,
    text: str | None,
    content: Sequence[Mapping[str, Any]] | None,
    keep_page_number: bool = False,
) -> None:
    """Warn when setting a header or footer drops a page number or text it held.

    ``set_footer(text=...)`` after ``set_page_number()`` (or the other way round)
    replaces the footer: the page number (or the text) goes. Both stay when they
    are set together in one ``content=``, or with ``keep_page_number=True``.
    """

    import warnings

    try:
        existing = section.properties._get_story(kind, page_type)
    except HwpxValueError:
        return
    if existing is None:
        return
    element = existing.element
    had_number = any(node.get("numType") == "PAGE" for node in element.iter(f"{HP}autoNum"))
    had_text = any((node.text or "").strip() for node in element.iter(f"{HP}t"))
    specs = content if content is not None else [{"text": text or ""}]
    lost = [
        name for name, had, want in (("쪽 번호", had_number and not keep_page_number, "number"), ("문구", had_text, "text"))
        if had and not _spec_has(specs, want)
    ]
    if not lost:
        return
    label = "머리말" if kind == "header" else "꼬리말"
    warnings.warn(
        f"{label}을 새로 쓰면서 있던 {'·'.join(lost)}이(가) 지워집니다. 문구와 쪽 번호를 함께 두려면 "
        f"doc.page.set_{kind}(content=[{{\"align\": \"CENTER\", \"children\": [{{\"type\": \"run\", "
        f"\"text\": \"대외비 \"}}, {{\"type\": \"page_number\"}}]}}]) 처럼 한 번에 쓰거나, 있던 쪽 번호를 "
        f"그대로 두려면 doc.page.set_{kind}(text=..., keep_page_number=True) 로 쓰세요.",
        UserWarning,
        stacklevel=4,
    )


def set_header_footer(
    doc: "HwpxDocument",
    *,
    kind: str,
    text: str | None = None,
    content: Sequence[Mapping[str, Any]] | None = None,
    section: HwpxOxmlSection | None = None,
    page_type: str = "BOTH",
    keep_page_number: bool = False,
) -> HwpxOxmlSectionHeaderFooter:
    """Set a header or footer using plain text or rich content specs.

    With *keep_page_number* (``text=`` only) the page number the header or footer held stays as it was:
    see :func:`_keep_page_number`."""

    normalized = kind.strip().lower()
    if normalized not in {"header", "footer"}:
        raise HwpxValueError(
            "kind must be 'header' or 'footer'",
            code="page-kind-invalid",
            context={"requested": kind},
            suggestion="Use doc.page.set_header() / doc.page.set_footer().",
        )
    if content is not None and text is not None:
        raise HwpxValueError(
            "use either text or content, not both",
            code="page-argument-conflict",
            suggestion="Use text= for one line, content= for multiple paragraphs.",
        )
    if keep_page_number is not True and keep_page_number is not False:
        raise HwpxTypeError(
            f"keep_page_number must be True or False, got {type(keep_page_number).__name__}",
            code="hwpx-type-error",
            context={"argument": "keep_page_number"},
        )
    if keep_page_number and content is not None:
        raise HwpxValueError(
            "keep_page_number keeps the page number when text= replaces the rest; content= writes all of it",
            code="page-argument-conflict",
            context={"caller": f"doc.page.set_{normalized}"},
            suggestion='Put {"type": "page_number"} in content=, or use text= with keep_page_number=True.',
        )
    target = _resolve_section(doc, section=section)
    kept = _page_number_runs(target, normalized, page_type) if keep_page_number else None
    _warn_story_overwrite(
        target, normalized, page_type, text=text, content=content, keep_page_number=keep_page_number,
    )
    # Call the local primitives directly rather than `doc.set_header_content`/
    # `doc.set_footer_content`/`doc.set_header_text`/`doc.set_footer_text` —
    # all four names moved in 6.0 (design table rows 83-86), and going
    # through the facade would fire a DeprecationWarning on every call even
    # when reached via the new `doc.page.set_header`/`set_footer` paths.
    if content is not None:
        if normalized == "header":
            return set_header_content(
                doc,
                content,
                section=section,
                page_type=page_type,
            )
        return set_footer_content(
            doc,
            content,
            section=section,
            page_type=page_type,
        )

    value = "" if text is None else text
    write = set_header_text if normalized == "header" else set_footer_text
    story = write(doc, value, section=section, page_type=page_type)
    if kept is not None:
        _keep_page_number(story, kept)
    return story


#: The controls that show a page number in a header or footer: the number (and the page count) and its place.
_PAGE_NUMBER_CONTROLS = ("autoNum", "pageNum")


def _page_number_runs(section: HwpxOxmlSection, kind: str, page_type: str) -> "tuple[Any, list[Any]] | None":
    """The paragraph of the header or footer *kind* of *section* that shows the page number, and copies of its
    runs from the first page number control to the last (``1``, ``1/12`` and the text between), or ``None``
    when it shows none."""

    from copy import deepcopy

    try:
        existing = section.properties._get_story(kind, page_type)
    except HwpxValueError:
        return None
    if existing is None:
        return None
    for paragraph in existing.element.iter(f"{HP}p"):
        runs = paragraph.findall(f"{HP}run")
        showing = [index for index, run in enumerate(runs)
                   if any(f"{HP}{name}" == node.tag for node in run.iter() for name in _PAGE_NUMBER_CONTROLS)]
        if showing:
            return paragraph, [deepcopy(run) for run in runs[showing[0]:showing[-1] + 1]]
    return None


def _keep_page_number(story: HwpxOxmlSectionHeaderFooter, kept: "tuple[Any, list[Any]]") -> None:
    """Put the page number *kept* (:func:`_page_number_runs`) after the text *story* now holds, in the
    paragraph shape and style of the paragraph that showed it (its alignment)."""

    holder, runs = kept
    paragraph = next(story.element.iter(f"{HP}p"), None)
    if paragraph is None:
        return
    for name in ("paraPrIDRef", "styleIDRef"):
        if holder.get(name) is not None:
            paragraph.set(name, holder.get(name))
    for run in paragraph.findall(f"{HP}run"):
        if not "".join(run.itertext()):
            paragraph.remove(run)  # no text: the number starts the line
    linesegs = paragraph.find(f"{HP}linesegarray")
    for run in runs:
        if linesegs is not None:
            linesegs.addprevious(run)
        else:
            paragraph.append(run)


def set_page_number(
    doc: "HwpxDocument",
    *,
    target: str = "footer",
    page_type: str = "BOTH",
    format: str = "page",
    align: str = "CENTER",
    position: str = "BOTTOM_CENTER",
    prefix: str = "",
    suffix: str = "",
    format_type: str | None = None,
    control: bool = True,
    section: HwpxOxmlSection | None = None,
) -> HwpxOxmlSectionHeaderFooter:
    """Replace header/footer content with an automatic page-number field."""

    children: list[dict[str, Any]] = []
    if prefix:
        children.append({"type": "run", "text": prefix})
    children.append(
        {
            "type": "page_number",
            "page_number": format,
            "position": position,
            "formatType": format_type,
            "control": control,
        }
    )
    if suffix:
        children.append({"type": "run", "text": suffix})

    # `set_header_footer` (local) rather than `doc.set_header_footer` — that
    # facade name is demoted (not just moved) in 6.0 (design table row 102),
    # so the shim warns too; calling the primitive directly avoids that on
    # every `set_page_number` call even via `doc.page.set_page_number`.
    return set_header_footer(
        doc,
        kind=target,
        content=[{"align": align, "children": children}],
        section=section,
        page_type=page_type,
    )


def add_number_restart(
    doc: "HwpxDocument",
    paragraph: "HwpxOxmlParagraph",
    *,
    number: int = 1,
    kind: str = "PAGE",
) -> "NumberRestart":
    """Restart *kind*'s running count at *number* from *paragraph* onward.

    Inserts ``<hp:ctrl><hp:newNum num="{number}" numType="{kind}"/></hp:ctrl>``
    — a section-mid restart point, distinct from ``set_page_number`` (which
    places the *display* field in a header/footer). ``kind`` defaults to
    ``"PAGE"``, the only value real corpus (hwpxlib_corpus) observes; the
    other six (``FOOTNOTE``/``ENDNOTE``/``PICTURE``/``TABLE``/``EQUATION``/
    ``TOTAL_PAGE``) are schema-legal but unattested.
    """

    normalized_kind = str(kind or "PAGE").upper()
    if normalized_kind not in NEW_NUM_KINDS:
        raise HwpxValueError(
            f"unsupported kind {kind!r}",
            code="page-new-num-kind-invalid",
            context={"kind": normalized_kind, "allowed": sorted(NEW_NUM_KINDS)},
            suggestion="Use one of: " + ", ".join(sorted(NEW_NUM_KINDS)),
        )
    return paragraph.add_number_restart(number=number, kind=normalized_kind)


def add_page_hiding(
    doc: "HwpxDocument",
    paragraph: "HwpxOxmlParagraph",
    *,
    header: bool = False,
    footer: bool = False,
    master_page: bool = False,
    border: bool = False,
    fill: bool = False,
    page_num: bool = False,
) -> "PageHiding":
    """Hide the named page elements on *paragraph*'s page only.

    Inserts ``<hp:ctrl><hp:pageHiding .../></hp:ctrl>`` (``ParaList XML
    schema.xml:148-163`` — six independent booleans, all default unhidden).
    Hancom applies it to that page alone (its "hide on the current page
    only"); the next page shows the elements again. *page_num* hides
    Hancom's page-number control, not the header/footer number that
    ``set_page_number`` writes -- hide that one with *footer* (or *header*).
    """

    return paragraph.add_page_hiding(
        header=header,
        footer=footer,
        master_page=master_page,
        border=border,
        fill=fill,
        page_num=page_num,
    )


def remove_header(
    doc: "HwpxDocument",
    *,
    section: HwpxOxmlSection | None = None,
    page_type: str = "BOTH",
) -> None:
    """Remove the header linked to *page_type* from the requested section if present."""

    target_section = section
    if target_section is None:
        if not doc._root.sections:
            return
        target_section = doc._root.sections[-1]
    target_section.properties.remove_header(page_type=page_type)


def remove_footer(
    doc: "HwpxDocument",
    *,
    section: HwpxOxmlSection | None = None,
    page_type: str = "BOTH",
) -> None:
    """Remove the footer linked to *page_type* from the requested section if present."""

    target_section = section
    if target_section is None:
        if not doc._root.sections:
            return
        target_section = doc._root.sections[-1]
    target_section.properties.remove_footer(page_type=page_type)


def flow_table_taller_than_page(doc: "HwpxDocument", table: Any) -> None:
    """Let a new body *table* flow across pages when its rows alone outgrow a page.

    Hancom never breaks a table laid out as a character (``treatAsChar``, the
    ``add_table`` default) across pages: one taller than the page body is cut
    off at the paper's edge. Such a table becomes a flowing one instead
    (``table.treat_as_char = False``), which Hancom splits as its ``page_split`` says.
    """

    properties = table.paragraph.section.properties
    size, margins = properties.page_size, properties.page_margins
    sizes = (size.drawn_height, margins.top, margins.bottom, margins.header, margins.footer)
    body = 0 if None in sizes else sizes[0] - sizes[1] - sizes[2] - sizes[3] - sizes[4]  # type: ignore[operator]
    if body > 0 and _table_min_height(doc, table.element) > body:
        table.set_treat_as_char(False)


def _table_min_height(doc: "HwpxDocument", table: Any) -> int:
    """A lower bound of the drawn height: every row is at least its tallest
    single-row cell, and a cell at least one line of its text plus its top and
    bottom margins."""

    total = 0
    for row in table.findall(f"{HP}tr"):
        tallest = 0
        for cell in row.findall(f"{HP}tc"):
            span = cell.find(f"{HP}cellSpan")
            if span is not None and span.get("rowSpan", "1") != "1":
                continue
            run = cell.find(f".//{HP}run")
            line = _char_height(doc, run.get("charPrIDRef") if run is not None else None)
            margins = cell_margins_of(cell, table)
            padding = margins.top + margins.bottom if margins is not None else 0
            tallest = max(tallest, _int_attr(cell.find(f"{HP}cellSz"), "height"), line + padding)
        total += tallest
    return total


def _char_height(doc: "HwpxDocument", char_pr_id_ref: str | None) -> int:
    style = doc._root.char_property(char_pr_id_ref if char_pr_id_ref is not None else "0")
    try:
        return int(style.attributes.get("height", "1000")) if style is not None else 1000
    except ValueError:
        return 1000


def _int_attr(element: Any, name: str) -> int:
    if element is None:
        return 0
    try:
        return int(element.get(name, "0"))
    except ValueError:
        return 0


def tables_cut_at_page_end(doc: "HwpxDocument", sections: Any = None) -> list[tuple[Any, Any]]:
    """``(table element, TABLE_TALLER_THAN_PAGE finding)`` for each body table of *sections* (all of
    the document's by default) Hancom cuts at a page end: set as a character or set not to split
    (``NONE``) and taller than the page body, or set to split only between rows (``TABLE``) with a row
    taller than it. It reads the live sections, so nothing is serialized."""

    from ..layout.lint import tables_cut_at_page_end as _cut

    headers = doc.parts.headers
    roots = [(section.part_name, section.element) for section in (doc.sections if sections is None else sections)]
    return list(_cut(roots, headers[0].element if headers else None))


def tables_cut_as_read(doc: "HwpxDocument", sections: Any) -> dict[tuple[str | None, str | None], int]:
    """``(part name, table id)`` to least height, for each body table of *sections* that Hancom already
    cut at a page end in the bytes the document was read with. A save in this session does not change
    those bytes: a table this session made too tall and saved is still not one the document came with.
    A section made in this session, or one whose bytes cannot be read, has none."""

    from lxml import etree  # type: ignore[reportAttributeAccessIssue]  # lxml has no complete bundled typing

    from ..layout.lint import tables_cut_at_page_end as _cut
    from ..opc.xml_utils import parse_xml

    package = doc._package
    opened = getattr(package, "_received_members", None) or getattr(package, "_opened_members", None) or {}
    roots: list[tuple[str, Any]] = []
    for section in sections:
        name = section.part_name
        data = opened.get(name)
        if not isinstance(data, bytes):
            continue
        try:
            roots.append((name, parse_xml(data)))
        except (etree.XMLSyntaxError, ValueError):
            continue
    headers = doc.parts.headers
    found: dict[tuple[str | None, str | None], int] = {}
    for table, finding in _cut(roots, headers[0].element if headers else None):
        key = (finding.part, table.get("id"))
        found[key] = max(found.get(key, 0), (finding.detail or {}).get("min_height", 0))
    return found


def sections_edited_since_saved(doc: "HwpxDocument") -> list[Any]:
    """The sections changed since the document was read or last saved: those with edits not yet
    serialized, and those a ``to_bytes()`` serialized since then. ``to_bytes()`` hands bytes back
    without moving that baseline, so a preview before saving does not hide an edit."""

    declared = set(getattr(doc._package, "_declared_since_baseline", None) or ())
    return [section for section in doc.sections if section.dirty or section.part_name in declared]


def tables_cut_by_edits(doc: "HwpxDocument", sections: Any) -> tuple[list[tuple[Any, Any]], list[tuple[Any, Any]]]:
    """Split the body tables of *sections* that Hancom would cut at a page end now (see
    :func:`tables_cut_at_page_end`) into ``(made so by edits, left as they are)``, each a list of
    ``(table element, finding)``.

    A table is made so by edits when the bytes the document was read with did not have it cut: it
    fitted, or it is new. Saves in this session do not change that (see :func:`tables_cut_as_read`).
    One already cut in those bytes is left as it is, taller now or not: what the author of the
    document saw is theirs to change. So is a table whose match in those bytes is unclear (no ``id``,
    or an ``id`` that two tables of its section share; none of 4,761 tables in 1,274 documents Hancom
    saved was either)."""

    cut = tables_cut_at_page_end(doc, sections)
    if not cut:
        return [], []
    as_read = tables_cut_as_read(doc, sections)
    seen: dict[tuple[str | None, str], int] = {}
    for section in sections:
        for element in section.element.iter(f"{HP}tbl"):
            table_id = element.get("id")
            if table_id is not None:
                key = (section.part_name, table_id)
                seen[key] = seen.get(key, 0) + 1
    by_edits: list[tuple[Any, Any]] = []
    left: list[tuple[Any, Any]] = []
    for element, finding in cut:
        table_id = element.get("id")
        unclear = table_id is None or seen.get((finding.part, table_id), 0) > 1
        if unclear or (finding.part, table_id) in as_read:
            left.append((element, finding))
        else:
            by_edits.append((element, finding))
    return by_edits, left
