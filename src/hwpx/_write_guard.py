# SPDX-License-Identifier: Apache-2.0
"""Every public call that writes leaves the document as it was when it is refused, wherever it is refused.

Until 7.2 each entry point kept this rule by hand: it checked what it was given before writing, and
the few that could be refused half-way (a merge, a copy from another document, a range that crosses
paragraphs) took a :class:`~hwpx._checkpoint.Checkpoint` (#932). A refusal that came after the first
write -- a warning turned into an error, an id the header did not have, an error in a step the
check before did not foresee -- left the document half changed.

Here the rule is kept in one place. :func:`install` wraps each public method and setter of the
document, its namespaces and the objects they hand out (:data:`WRITES`), except the ones that only
read (:data:`READS`). A wrapped call marks what it can reach before it runs
(:class:`~hwpx._checkpoint.CallMark`) and puts it back when anything is raised; a call made inside
another adds what it reaches to the outer one. What a call reaches is: the document's own state, its
id source and its package; the root of each part and the header's definition lists, one level each;
each object of the document the call is made on or handed, with everything in it, and the elements
above it, one level each. A call that reaches further names it in :data:`REACHES`; one that stays in
the object it writes in, whatever the size of the document, is in :data:`WITHIN`.

``tests/test_refusal_rolls_back.py`` holds every wrapped call to it: it lets each call run to its
last step and then refuses it, and compares the whole document with what it was.
"""

from __future__ import annotations

import functools
import inspect
import os
import sys
from contextvars import ContextVar
from typing import Any, Callable

from ._checkpoint import CallMark, changes_between, node_state, without_put
from .oxml._document_primitives import SameElement

__all__ = ["APPENDS", "FORWARDS", "NARROWS", "READS", "REACHES", "WITHIN", "WRITES", "class_of", "install", "is_guarded"]

#: The marks of the guarded calls running now, outermost first.
_RUNNING: ContextVar[tuple[CallMark, ...]] = ContextVar("hwpx_write_guard", default=())

#: Called with the call's name after the outermost guarded call ran without error, and before it
#: returns: what it raises refuses the call. ``tests/test_refusal_rolls_back.py`` sets it.
_refuse_after: Callable[[str], None] | None = None


def is_guarded(member: Any) -> bool:
    return bool(getattr(member, "__hwpx_rolls_back__", False))


def _mark_objects(mark: CallMark, values: Any, *, state: bool, depth: int = 0) -> None:
    from ._document.ns._base import _Namespace
    from .document import HwpxDocument
    from .oxml.document_parts import HwpxOxmlDocument

    for value in values:
        if value is None or isinstance(value, (str, bytes, int, float, bool)):
            continue
        if isinstance(value, HwpxDocument):
            mark.document(value._root, value, state=state)
        elif isinstance(value, _Namespace):
            document = value._doc
            mark.document(document._root, document, state=state)
        elif isinstance(value, HwpxOxmlDocument):
            mark.document(value, state=state)
        elif isinstance(value, (list, tuple)) and depth == 0:
            # the items as stored: a sequence of the caller's own that does something when it is
            # iterated is not iterated here
            items = list.__iter__(value) if isinstance(value, list) else tuple.__iter__(value)
            _mark_objects(mark, items, state=state, depth=1)
        elif not _from_hwpx(type(value).__module__):
            continue  # an object of the caller's own is not read here
        elif hasattr(value, "part_name") and hasattr(value, "element"):  # a part: its root is marked
            owner = getattr(value, "document", None)
            if owner is not None:
                mark.document(owner, state=state)
            else:
                mark.shallow(value.element)
        else:
            _mark_object(mark, value, state=state, depth=depth)


#: Attributes through which an object of :mod:`hwpx.objects` holds what it stands for.
_HOLDERS = ("_paragraph", "_cell", "_draw_text", "_doc")


def _mark_object(mark: CallMark, value: Any, *, state: bool, depth: int) -> None:
    if not isinstance(value, type):
        mark.state(value)
    element = None
    for name in ("element", "_element"):
        try:
            element = getattr(value, name, None)
        except Exception:  # noqa: BLE001 - an object whose element cannot be read holds nothing to mark
            element = None
        if element is not None and hasattr(element, "tag"):
            break
        element = None
    if element is not None:
        if hasattr(element, "getroottree"):
            from ._checkpoint import _owner_document

            owner = _owner_document(element)
            if owner is not None:
                mark.document(owner, state=state)
            mark.deep(element)
            _mark_field_partners(mark, element)
        else:  # an xml.etree tree knows no parents: what holds the element is marked with its part
            _mark_etree_holders(mark, value, state=state)
            mark.deep(element)
    if depth < 2 and not isinstance(value, SameElement):  # a model object is marked by its element alone
        held = []
        for name in _HOLDERS:
            try:
                held.append(getattr(value, name, None))
            except Exception:  # noqa: BLE001
                continue
        if any(item is not None for item in held):
            _mark_objects(mark, held, state=state, depth=depth + 1)


def _mark_etree_holders(mark: CallMark, value: Any, *, state: bool) -> None:
    """An object on an ``xml.etree`` tree (a document built in code from one), which knows no parents:
    the part it is in is found through what it holds (a run's paragraph, a paragraph's section) and
    marked whole."""

    current = value
    for _ in range(4):
        section = _attribute(current, "section")
        if section is not None and hasattr(section, "part_name"):
            owner = _attribute(section, "document")
            if owner is not None:
                mark.document(owner, state=state)
            mark.deep(section.element)
            return
        current = _attribute(current, "paragraph") or _attribute(current, "table")
        if current is None:
            return


def _attribute(value: Any, name: str) -> Any:
    try:
        return getattr(value, name, None)
    except Exception:  # noqa: BLE001 - what cannot be read holds nothing to mark
        return None


def _mark_field_partners(mark: CallMark, element: Any) -> None:
    """The other end of each field *element* is, is in or holds the start or the end of: removing a field
    (a memo, a hyperlink, a form field) removes its end too, which may be in another run or paragraph.
    The run holding that end is marked; in the paragraph of the start first, then in the part."""

    from .oxml.namespaces import HP

    begin_tag, end_tag = f"{HP}fieldBegin", f"{HP}fieldEnd"
    begins = list(element.iter(begin_tag)) + list(element.iterancestors(begin_tag))
    ends = list(element.iter(end_tag))
    if not begins and not ends:
        return
    for begin in begins:
        key = begin.get("id")
        if key is None or any(end.get("beginIDRef") == key for end in ends):
            continue
        holder = next(begin.iterancestors(f"{HP}p"), None)
        found = None
        for scope in (holder, begin.getroottree().getroot()):
            if scope is None:
                continue
            found = next((end for end in scope.iter(end_tag) if end.get("beginIDRef") == key), None)
            if found is not None:
                break
        if found is not None:
            _mark_run_of(mark, found)
    begin_ids = {begin.get("id") for begin in begins}
    for end in ends:
        key = end.get("beginIDRef")
        if key is None or key in begin_ids:
            continue
        root = end.getroottree().getroot()
        found = next((begin for begin in root.iter(begin_tag) if begin.get("id") == key), None)
        if found is not None:
            _mark_run_of(mark, found)


def _mark_run_of(mark: CallMark, node: Any) -> None:
    from .oxml.namespaces import HP

    run = next(node.iterancestors(f"{HP}run"), None)
    mark.deep(run if run is not None else node)


def _from_hwpx(module: Any) -> bool:
    return isinstance(module, str) and (module == "hwpx" or module.startswith("hwpx."))


#: Value types whose methods run no code of the caller's while a call reads them.
#: Value types whose methods run no code of the caller's while a call reads them: these types exactly,
#: not a subclass (a ``str`` subclass may define ``count``).
_PLAIN = frozenset({str, bytes, bytearray, int, float, complex, bool, type(None), range, slice})
_CONTAINERS = frozenset({list, tuple, dict, set, frozenset})


def _runs_callers_code(values: Any, depth: int = 0) -> bool:
    """Whether reading *values* can run code of the caller's: a function, a generator, a subclass of a
    built-in type, or an object of a class from outside hwpx (a custom iterable, a ``__str__``), at any
    depth of the plain containers."""

    for value in values:
        kind = type(value)
        if kind in _PLAIN:
            continue
        if kind in _CONTAINERS:
            items = list(dict.items(value)) if kind is dict else kind.__iter__(value)
            flat = (part for item in items for part in (item if kind is dict else (item,)))
            if depth >= 4 or _runs_callers_code(flat, depth + 1):
                return True
            continue
        module = getattr(kind, "__module__", "") or ""
        if _from_hwpx(module) or module in _STDLIB_VALUE_MODULES:
            continue
        return True
    return False


_STDLIB_VALUE_MODULES = frozenset({"pathlib", "decimal", "fractions", "datetime", "uuid", "lxml.etree"})


def _caller_frames() -> Callable[[Any], bool]:
    import sysconfig

    roots = tuple({sysconfig.get_paths()[key] for key in ("stdlib", "platstdlib")})
    own = os.path.dirname(os.path.abspath(__file__))

    def is_callers(frame: Any) -> bool:
        filename = frame.f_code.co_filename
        if filename.startswith(own) or filename.startswith(roots) or filename.startswith("<frozen"):
            return False
        return not _from_hwpx(frame.f_globals.get("__name__"))

    return is_callers


_IS_CALLERS: Callable[[Any], bool] | None = None


def _watching_the_callers_code(marks: tuple[CallMark, ...]) -> Callable[[], None] | None:
    """While the call runs, note what code of the caller's that runs inside it (an argument read, a hook)
    changes in what *marks* reach: each time it is entered from hwpx the elements are read, and each time
    it returns to hwpx what changed in them is kept (:meth:`CallMark.keep`), so a refusal puts it back
    after the rest. It watches with ``sys.setprofile``; where a profiler that is no Python function holds
    that (``cProfile``), with ``sys.settrace``, handing every event on to a Python trace function that
    held it before, so a profiled or traced call saves what a plain one does. Returns what stops
    watching; ``None`` (nothing watched, the call rolls back whole) only when both are held by tools
    that are no Python functions."""

    global _IS_CALLERS
    if _IS_CALLERS is None:
        _IS_CALLERS = _caller_frames()
    is_callers = _IS_CALLERS
    entered: list[dict[int, Any]] = []

    def caller_entered(frame: Any) -> bool:
        if not is_callers(frame):
            return False
        back = frame.f_back
        return back is not None and not is_callers(back)

    # what the marked elements held when watching began: an element the call made after that and before
    # the caller's code ran (a run it inserts, then reads an argument) is the call's, not the caller's
    there = {id(node) for mark in marks for node in mark.nodes()}
    there.update(id(child) for mark in marks for node in mark.nodes() for child in node)

    def on_enter() -> None:  # entered from hwpx (a generator resumed too)
        entered.append({id(node): (node, node_state(node)) for mark in marks for node in mark.nodes()})

    def on_leave() -> None:
        if entered:
            before = entered.pop()
            changes = changes_between(before)
            if changes:
                made = {id(child) for _, state in before.values() for child in state[4]} - there
                changes = without_put(changes, made)
                for mark in marks:
                    mark.keep(changes)

    profiling = sys.getprofile()
    if profiling is None or inspect.isfunction(profiling) or inspect.ismethod(profiling):

        def profile(frame: Any, event: str, arg: Any) -> None:
            if profiling is not None:
                profiling(frame, event, arg)
            if event in ("call", "return") and caller_entered(frame):
                on_enter() if event == "call" else on_leave()

        sys.setprofile(profile)
        return lambda: sys.setprofile(profiling)
    tracing = sys.gettrace()
    if tracing is not None and not (inspect.isfunction(tracing) or inspect.ismethod(tracing)):
        return None  # held by a tracer that is no Python function (a C tracer) and a C profiler both

    def leaving(inner: Any) -> Any:
        def local(frame: Any, event: str, arg: Any) -> Any:
            nonlocal inner
            if inner is not None:
                inner = inner(frame, event, arg)
            if event == "return":
                on_leave()
            return local

        return local  # a local trace: it is told when this frame returns, and passes on to the tracer's

    def trace(frame: Any, event: str, arg: Any) -> Any:
        inner = tracing(frame, event, arg) if tracing is not None else None
        if event == "call" and caller_entered(frame):
            on_enter()
            return leaving(inner)
        return inner

    sys.settrace(trace)
    return lambda: sys.settrace(tracing)


def _guard(func: Callable[..., Any], name: str) -> Callable[..., Any]:
    reaches = REACHES.get(name)
    narrow = NARROWS.get(name)
    appends = APPENDS.get(name)
    forwards = name in FORWARDS
    within = WITHIN.get(name)

    @functools.wraps(func)
    def rolls_back(*args: Any, **kwargs: Any) -> Any:
        running = _RUNNING.get()
        if forwards and not running:
            return func(*args, **kwargs)  # the guarded call it makes marks, and puts back, the same
        mark = CallMark(within=within is not None and within(args, kwargs))
        outermost = not running
        # a call the caller's own code makes while another runs (an argument read, a warning hook) is the
        # caller's edit, not part of the call it runs inside: it is marked as a call of its own
        foreign = not outermost and not _from_hwpx(sys._getframe(1).f_globals.get("__name__"))
        appended = appends(args, kwargs) if appends is not None and args else None
        if appended is not None and next(iter(appended), None) is not None:
            mark.tail(appended)  # before anything marks the section's paragraphs one level
        cells = narrow(args, kwargs) if narrow is not None and args else None
        if cells is None:
            _mark_objects(mark, args, state=outermost or foreign)
        else:
            receiver = args[0]
            mark.state(receiver)
            mark.shallow(receiver.element)
            _mark_objects(mark, (*cells, *args[1:]), state=outermost or foreign)
        _mark_objects(mark, kwargs.values(), state=outermost or foreign)
        if reaches is not None:
            reaches(mark, args, kwargs)
        token = _RUNNING.set((*running, mark))
        stop: Callable[[], None] | None = None
        try:
            # an argument that runs the caller's code while the call reads it may edit the document itself
            if _runs_callers_code(args[1:] if args else ()) or _runs_callers_code(kwargs.values()):
                stop = _watching_the_callers_code((*running, mark))
            try:
                result = func(*args, **kwargs)
            finally:
                if stop is not None:  # nothing of the caller's runs inside the call any more
                    stop()
            if outermost and _refuse_after is not None:
                _refuse_after(name)
        except BaseException:
            mark.restore()
            raise
        finally:
            _RUNNING.reset(token)
        if foreign:
            running[0].rebase(mark)
        elif not outermost:
            running[0].adopt(mark)
        return result

    rolls_back.__hwpx_rolls_back__ = True  # type: ignore[attr-defined]
    return rolls_back


#: id of a member as defined -> what it was wrapped into: a member one class takes from another by
#: assignment (``z_order = ObjectPlacement.z_order``) stays the same object in both after wrapping.
_WRAPPED: dict[int, tuple[Any, Any]] = {}


def _wrapped(static: Any, make: Callable[[], Any]) -> Any:
    held = _WRAPPED.get(id(static))
    if held is not None and held[0] is static:
        return held[1]
    made = make()
    _WRAPPED[id(static)] = (static, made)
    return made


def _guard_class(cls: type, key: str, names: frozenset[str]) -> None:
    for name in sorted(names):
        # wrapped where it is defined: classes that share a member (a table and a shape place alike)
        # keep sharing it
        owner = next(klass for klass in cls.__mro__ if name in vars(klass))
        static = vars(owner)[name]
        label = f"{key}.{name}"
        if isinstance(static, property):
            if static.fset is None or is_guarded(static.fset):
                continue
            setattr(owner, name, _wrapped(static, lambda: property(
                static.fget, _guard(static.fset, label), static.fdel, static.__doc__)))
        elif inspect.isfunction(static):
            if not is_guarded(static):
                setattr(owner, name, _wrapped(static, lambda: _guard(static, label)))
        # anything else (a read-only property) is not a write: the policy test keeps the table to
        # methods and settable properties


def class_of(key: str) -> type:
    """The class a key of :data:`WRITES` stands for."""

    from . import model, objects
    from ._document.ns import NAMESPACES
    from .document import HwpxDocument

    layer, _, name = key.partition(".")
    if layer == "root":
        return HwpxDocument
    if layer == "namespaces":
        return NAMESPACES[name]
    if layer == "model":
        return getattr(model, name)  # type: ignore[no-any-return]
    return getattr(objects, name)  # type: ignore[no-any-return]


_INSTALLED = False


def install() -> None:
    """Wrap the calls of :data:`WRITES` (once). Base classes first, so a subclass that inherits a
    guarded member keeps it."""

    global _INSTALLED
    if _INSTALLED:
        return
    _INSTALLED = True
    keyed = sorted(WRITES.items(), key=lambda item: len(class_of(item[0]).__mro__))
    for key, names in keyed:
        cls = class_of(key)
        _guard_class(cls, key, names)
        # a subclass that defines a member again (a memo in a MEMO field) is the same entry point
        pending = list(cls.__subclasses__())
        while pending:
            sub = pending.pop()
            pending.extend(sub.__subclasses__())
            _guard_class(sub, key, frozenset(name for name in names if name in vars(sub)))


# -- the policy: which calls are guarded, and what each reaches ------------------------------------
#
# Every method and settable property of the contract (``tests/data/public_surface.json``: the root, the
# namespaces, :mod:`hwpx.model` and :mod:`hwpx.objects`) is in exactly one of :data:`WRITES` and
# :data:`READS`; ``tests/test_refusal_rolls_back.py`` checks it against the lock, so a new entry point
# is guarded unless it is listed as a reader -- and a reader is held to changing nothing. Keys are the
# lock's: ``root``, ``namespaces.<name>``, ``model.<Name>``, ``objects.<Name>``.


def _names(text: str) -> frozenset[str]:
    return frozenset(text.split())


#: The guarded calls: they put the document back when they are refused.
WRITES: dict[str, frozenset[str]] = {
    "root": _names(
        "add_heading add_paragraph add_picture add_section add_table remove_section reset_caret "
        "set_caret"
    ),
    "namespaces.styles": _names(
        "add_numbering apply_list_format apply_paragraph_format ensure_border_fill ensure_bullet "
        "ensure_font ensure_memo_shape ensure_numbering ensure_outline_styles "
        "ensure_paragraph_format ensure_run ensure_style ensure_tab_definition "
        "put_definitions_in_id_order remove_style remove_unused_definitions replace_font "
        "set_char_property set_numbering_level set_style_format"
    ),
    "namespaces.tables": _names(
        "delete_columns delete_rows fix_page_overflow insert_columns insert_rows merge_cells "
        "split_cell"
    ),
    "namespaces.fields": _names(
        "add add_check_box add_combo_box add_edit_box add_radio_button fill fill_cell fill_many "
        "fill_text_box set_check_box"
    ),
    "namespaces.shapes": _names(
        "add_arc add_chart add_composed_character add_connector add_container add_curve "
        "add_drop_cap add_ellipse add_equation add_line add_polygon add_rectangle add_ruby "
        "remove_unused_charts"
    ),
    "namespaces.media": _names(
        "add_image remove_image remove_unused_images replace_picture"
    ),
    "namespaces.notes": _names(
        "add_endnote add_footnote add_memo attach remove_memo set_memo_shape"
    ),
    "namespaces.refs": _names(
        "add_bookmark add_cross_reference add_hyperlink add_table_of_contents"
    ),
    "namespaces.tracking": _names(
        "accept add_change author change delete insert reject replace"
    ),
    "namespaces.page": _names(
        "add_number_restart add_page_hiding remove_footer remove_header "
        "remove_master_page_reference set_columns set_endnote_shape set_footer set_footnote_shape "
        "set_grid set_header set_line_numbers set_margins set_master_page set_page_border "
        "set_page_number set_size set_start_numbers set_text_direction set_visibility setup"
    ),
    "namespaces.text": _names(
        "apply_changes highlight highlight_span replace"
    ),
    "namespaces.parts": _names(
        "add_master_page clear_document_authors clear_document_metadata clear_preview "
        "remove_license_mark remove_master_page set_begin_numbers set_document_metadata "
        "set_document_options set_paragraph_auto_spacing"
    ),
    "model.Document": _names(
        "add_paragraph add_section clear_layout_cache insert_paragraphs remove_paragraph "
        "remove_section"
    ),
    "model.DrawText": _names(
        "add_paragraph"
    ),
    "model.Equation": _names(
        "copy_to description flip_horizontal flip_vertical font font_size move_to numbering_type "
        "remove resize rotation script set_attribute set_out_margins set_position z_order"
    ),
    "model.HeaderFooter": _names(
        "add_page_number_field add_paragraph add_run clear_content id page_type set_content "
        "set_simple_text_preserving text"
    ),
    "model.InlineObject": _names(
        "copy_to description flip_horizontal flip_vertical move_to numbering_type remove resize "
        "rotation set_attribute set_out_margins set_position z_order"
    ),
    "model.MasterPage": _names(
        "add_paragraph"
    ),
    "model.Memo": _names(
        "copy_to id move_to remove set_attribute set_text text"
    ),
    "model.MemoGroup": _names(
        "add_memo"
    ),
    "model.Note": _names(
        "add_hyperlink add_paragraph add_run copy_to move_to remove text"
    ),
    "model.Paragraph": _names(
        "add_bookmark add_chart add_check_box add_ellipse add_endnote add_equation add_footnote "
        "add_auto_number add_form_field add_highlight add_hyperlink add_line add_number_restart add_page_hiding "
        "add_picture add_rectangle add_run add_table alignment char_pr_id_ref clear_content "
        "clear_layout_cache clear_text column_break copy_to delete_range first_line_indent_mm "
        "format_range indent_left_mm indent_right_mm insert_after insert_before insert_text "
        "keep_lines keep_with_next line_spacing merge_with_next move_after move_before move_range outline_level "
        "page_break page_break_before para_pr_id_ref remove replace_range set_bullet set_numbering "
        "spacing_after_pt spacing_before_pt split_at split_run style style_id_ref text widow_orphan"
    ),
    "model.Picture": _names(
        "copy_to crop description flip_horizontal flip_vertical move_to numbering_type remove "
        "resize rotation set_attribute set_out_margins set_position z_order"
    ),
    "model.Run": _names(
        "bold char_pr_id_ref color font highlight italic letter_spacing ratio remove replace_text "
        "set_font set_format size strike subscript superscript text underline"
    ),
    "model.Section": _names(
        "add_memo add_paragraph clear_body clear_layout_cache insert_paragraphs remove_paragraph "
        "remove_paragraphs"
    ),
    "model.SectionProperties": _names(
        "footer header memo_shape_id_ref outline_shape_id_ref remove_footer remove_header "
        "remove_master_page_reference set_footer_content set_footer_text set_header_content "
        "set_header_text set_page_margins set_page_size set_start_numbers"
    ),
    "model.Shape": _names(
        "copy_to description flip_horizontal flip_vertical line_color line_style line_width_mm "
        "move_to numbering_type remove remove_draw_text resize rotation set_attribute set_draw_text "
        "set_out_margins set_position ungroup z_order"
    ),
    "model.Table": _names(
        "add_cell_zone alignment border_fill_id_ref cell_spacing copy_after copy_rows copy_to "
        "delete_columns delete_rows equalize_column_widths equalize_row_heights insert_columns "
        "insert_rows merge_cells move_rows move_to no_adjust numbering_type page_split remove "
        "remove_cell_zone repeat_header set_borders set_cell_border_fill set_cell_borders "
        "set_cell_fill_gradient set_cell_fill_image set_cell_shading set_cell_text set_cell_zone "
        "set_column_width set_column_widths set_header_rows set_in_margins set_out_margins "
        "set_position set_row_height set_row_heights set_shading set_width split_cell "
        "split_merged_cell z_order"
    ),
    "model.TableCell": _names(
        "add_paragraph add_table border_fill_id_ref clear editable is_header protected remove "
        "set_margins set_size set_span set_text text text_direction vertical_alignment"
    ),
    "model.TableColumn": _names(
        "width"
    ),
    "model.TableRow": _names(
        "height"
    ),
    "objects.Bookmark": _names(
        "remove rename"
    ),
    "objects.Caption": _names(
        "add_paragraph"
    ),
    "objects.CellField": _names(
        "text"
    ),
    "objects.CheckBox": _names(
        "checked"
    ),
    "objects.ComboBox": _names(
        "text value"
    ),
    "objects.ComposedCharacter": _names(
        "arrangement frame remove text"
    ),
    "objects.CrossReference": _names(
        "content_type hyperlink remove set_target"
    ),
    "objects.EditBox": _names(
        "text"
    ),
    "objects.FormField": _names(
        "editable memo name prompt remove value"
    ),
    "objects.Hyperlink": _names(
        "remove text url"
    ),
    "objects.RadioButton": _names(
        "checked"
    ),
    "objects.Ruby": _names(
        "alignment position remove ruby_text text"
    ),
    "objects.TableOfContents": _names(
        "rebuild refresh_on_open remove"
    ),
    "objects.TextBoxField": _names(
        "text"
    ),
}

#: The calls that only read: not wrapped.
READS: dict[str, frozenset[str]] = {
    "root": _names(
        "close save to_bytes validate"
    ),
    "namespaces.styles": _names(
        "border_fill bullet char_property font_face fonts get items keys memo_shape "
        "misplaced_definitions numbering outline_level outline_style paragraph_property resolve "
        "tab_property values"
    ),
    "namespaces.tables": _names(
        "check_column_widths map"
    ),
    "namespaces.page": _names(
        "auto_numbers columns endnote_shape footer footers footnote_shape grid header headers "
        "line_numbers margins master_page_refs number_restarts page_border page_hidings "
        "page_number_controls size start_numbers text_direction vertical_header_footer visibility"
    ),
    "namespaces.text": _names(
        "find find_runs iter_blocks iter_objects iter_paragraphs iter_runs outline plain"
    ),
    "model.Document": _names(
        "copy_paragraph_range"
    ),
    "model.HeaderPart": _names(
        "border_fill bullet memo_shape paragraph_property style track_change track_change_author"
    ),
    "model.Paragraph": _names(
        "copy_range iter_objects iter_paragraphs nested_text"
    ),
    "model.Section": _names(
        "copy_paragraph_range"
    ),
    "model.Shape": _names(
        "iter_paragraphs"
    ),
    "model.Table": _names(
        "cell cells_in iter_grid"
    ),
    "objects.Bookmark": _names(
        "to_dict"
    ),
    "objects.Bullet": _names(
        "matches_id"
    ),
    "objects.CellField": _names(
        "to_dict"
    ),
    "objects.ComposedCharacter": _names(
        "to_dict"
    ),
    "objects.CrossReference": _names(
        "to_dict"
    ),
    "objects.Hyperlink": _names(
        "to_dict"
    ),
    "objects.InlineItem": _names(
        "attribute to_dict"
    ),
    "objects.MemoShape": _names(
        "matches_id"
    ),
    "objects.NumberingInfo": _names(
        "level to_dict"
    ),
    "objects.ParagraphProperty": _names(
        "matches_id"
    ),
    "objects.Ruby": _names(
        "to_dict"
    ),
    "objects.RunStyle": _names(
        "matches"
    ),
    "objects.Style": _names(
        "matches_id"
    ),
    "objects.TableOfContents": _names(
        "to_dict"
    ),
    "objects.TextBoxField": _names(
        "to_dict"
    ),
    "objects.TextOutline": _names(
        "to_text"
    ),
    "objects.TrackChange": _names(
        "matches_id"
    ),
    "objects.TrackChangeAuthor": _names(
        "matches_id"
    ),
}

_Reach = Callable[[Any, tuple[Any, ...], dict[str, Any]], None]


def _section_settings(mark: Any, args: tuple[Any, ...], kwargs: dict[str, Any]) -> None:
    """The runs that hold a section's settings (``hp:secPr``) and its controls (columns, headers, footers,
    page numbers), with everything in them: what the page calls write."""

    from .oxml.namespaces import HP

    for root in mark.documents:
        for section in getattr(root, "_sections", ()):
            if not hasattr(section.element, "getparent"):  # an xml.etree tree: marked whole
                mark.deep(section.element)
                continue
            # Hancom keeps them in the first paragraph; a section that has them elsewhere is looked through
            first = section.element.find(f"{HP}p")
            found = [] if first is None else first.findall(f"{HP}run/{HP}secPr")
            if not found:
                found = section.element.findall(f"{HP}p/{HP}run/{HP}secPr")
            for settings in found:
                paragraph = settings.getparent().getparent()
                for run in paragraph.iterfind(f"{HP}run"):
                    if run.find(f"{HP}secPr") is not None or run.find(f"{HP}ctrl") is not None:
                        mark.deep(run)


def _next_paragraph(mark: Any, args: tuple[Any, ...], kwargs: dict[str, Any]) -> None:
    """Joining paragraphs also moves children of the receiver's next sibling."""
    element = args[0].element
    if hasattr(element, "getnext") and element.getnext() is not None:
        mark.deep(element.getnext())


def _tracked_changes(mark: Any, args: tuple[Any, ...], kwargs: dict[str, Any]) -> None:
    """The paragraphs holding a mark of a tracked change, and the paragraph after each (accepting a
    deleted paragraph end joins it): what accepting or rejecting changes writes."""

    from .oxml.namespaces import HP

    tags = [f"{HP}{name}" for name in ("insertBegin", "insertEnd", "deleteBegin", "deleteEnd")]
    for root in mark.documents:
        for section in getattr(root, "_sections", ()):
            if not hasattr(section.element, "getparent"):
                mark.deep(section.element)
                continue
            for change in section.element.iter(*tags):
                paragraph = next(change.iterancestors(f"{HP}p"), None)
                if paragraph is None:
                    continue
                mark.deep(paragraph)
                following = paragraph.getnext()
                if following is not None:
                    mark.deep(following)


def _indexed_paragraphs(mark: Any, args: tuple[Any, ...], kwargs: dict[str, Any]) -> None:
    """A paragraph named by its index in ``doc.paragraphs`` (where an object is copied or moved to, the
    paragraph a tracked change goes in), with everything in it."""

    indexes = [value for value in (*args[1:], kwargs.get("paragraph"), kwargs.get("target"))
               if isinstance(value, int) and not isinstance(value, bool)]
    if not indexes:
        return
    for root in mark.documents[:1]:
        held = getattr(root, "_facade", None)
        document = held() if held is not None else None
        if document is None:
            return
        paragraphs = document.paragraphs
        for index in indexes:
            if -len(paragraphs) <= index < len(paragraphs):
                mark.deep(paragraphs[index].element)


def _paragraph_keyword(mark: Any, args: tuple[Any, ...], kwargs: dict[str, Any]) -> None:
    """A paragraph named by its index (``paragraph=3``) where a namespace call puts what it makes."""

    _indexed_paragraphs(mark, (None,), {"paragraph": kwargs.get("paragraph")})


def _headers(mark: Any, args: tuple[Any, ...], kwargs: dict[str, Any]) -> None:
    """Every header with everything in it: calls that change definitions already there."""

    for root in mark.documents:
        for header in getattr(root, "_headers", ()):
            mark.deep(header.element)


def _layout_caches(mark: Any, args: tuple[Any, ...], kwargs: dict[str, Any]) -> None:
    """Each paragraph holding a line cache under the receiver (a section, or every section of a document),
    one level: what clearing the caches takes out."""

    from .oxml._line_caches import cache_elements

    receiver = args[0] if args else None
    element = getattr(receiver, "element", None)
    if element is not None and hasattr(element, "getparent") and not hasattr(receiver, "sections"):
        roots = [element]
    else:
        roots = [section.element for root in mark.documents for section in getattr(root, "_sections", ())]
    for root in roots:
        if not hasattr(root, "getparent"):
            mark.deep(root)
            continue
        for cache in cache_elements(root):
            mark.shallow(cache.getparent())


def _everything(mark: Any, args: tuple[Any, ...], kwargs: dict[str, Any]) -> None:
    """Every part with everything in it: calls that renumber what the whole document refers to."""

    from ._checkpoint import _parts

    for root in mark.documents:
        for part in _parts(root):
            mark.deep(part.element)


def _fields_and_forms(mark: Any, args: tuple[Any, ...], kwargs: dict[str, Any]) -> None:
    """What the form-fill calls find by name anywhere in the document: the paragraph of each field start,
    the run of each form object, each named cell and each named text box."""

    from .oxml.namespaces import HP

    begin = f"{HP}fieldBegin"
    forms = tuple(f"{HP}{name}" for name in ("checkBtn", "radioBtn", "comboBox", "editBox", "listBox", "btn"))
    for root in mark.documents:
        for part in (*getattr(root, "_sections", ()), *getattr(root, "_master_pages", ())):
            if not hasattr(part.element, "getparent"):
                mark.deep(part.element)
                continue
            for node in part.element.iter(begin, *forms, f"{HP}tc", f"{HP}drawText"):
                tag = node.tag
                if tag == begin:
                    holder = next(node.iterancestors(f"{HP}p"), None)
                    mark.deep(holder if holder is not None else node)
                elif tag in forms:
                    holder = next(node.iterancestors(f"{HP}run"), None)
                    mark.deep(holder if holder is not None else node)
                elif node.get("name"):
                    mark.deep(node)


def _pictures(mark: Any, args: tuple[Any, ...], kwargs: dict[str, Any]) -> None:
    """Every picture of the document and the headers' fills: what replacing or removing an image
    rewrites where it is used."""

    from .oxml.namespaces import HP

    for root in mark.documents:
        for part in (*getattr(root, "_sections", ()), *getattr(root, "_master_pages", ())):
            for picture in part.element.iter(f"{HP}pic"):
                mark.deep(picture)  # (an xml.etree tree is marked whole by deep())
    _headers(mark, args, kwargs)


def _both(*reaches: _Reach) -> _Reach:
    def reach(mark: Any, args: tuple[Any, ...], kwargs: dict[str, Any]) -> None:
        for each in reaches:
            each(mark, args, kwargs)

    return reach


_MOVES = ("copy_to", "move_to", "copy_after")

#: "key.member" -> what the call reaches past the objects it is made on or handed (see
#: :class:`~hwpx._checkpoint.CallMark`): a function ``(mark, args, kwargs)`` that marks it.
def _appended_section(args: tuple[Any, ...], kwargs: dict[str, Any]) -> Any:
    """The section element an ``add_paragraph`` appends to (``None``: not known before the call, which
    then marks as usual)."""

    receiver = args[0]
    if hasattr(receiver, "_add_paragraph") and hasattr(receiver, "part_name"):  # a section
        return receiver.element
    root = getattr(receiver, "_root", receiver)
    target = getattr(root, "_target_section", None)
    if target is None:
        return None
    try:
        section = target(kwargs.get("section"))
    except Exception:  # the call refuses it itself, before writing
        return None
    element = getattr(section, "element", None)
    return element if hasattr(element, "getparent") else None


#: Calls that only add paragraphs after a section's last: its paragraphs are marked by their count.
APPENDS: dict[str, Callable[[tuple[Any, ...], dict[str, Any]], Any]] = {
    "root.add_paragraph": _appended_section,
    "model.Document.add_paragraph": _appended_section,
    "model.Section.add_paragraph": _appended_section,
}


REACHES: dict[str, _Reach] = {
    "model.Section.clear_layout_cache": _layout_caches,
    "model.Document.clear_layout_cache": _layout_caches,
    **{f"namespaces.page.{name}": _section_settings for name in WRITES["namespaces.page"]},
    **{f"model.SectionProperties.{name}": _section_settings for name in WRITES["model.SectionProperties"]},
    "model.Paragraph.merge_with_next": _next_paragraph,
    "namespaces.tracking.accept": _tracked_changes,
    "namespaces.tracking.reject": _tracked_changes,
    **{f"namespaces.tracking.{name}": _indexed_paragraphs for name in ("insert", "delete", "replace", "change")},
    **{f"{key}.{name}": _indexed_paragraphs
       for key in ("model.Table", "model.InlineObject", "model.Picture", "model.Equation", "model.Shape")
       for name in _MOVES if name in WRITES[key]},
    # a paragraph put first takes the section's settings from the paragraph that was first
    **{f"{key}.{name}": _section_settings
       for key in ("model.Section", "model.Document")
       for name in ("insert_paragraphs", "remove_paragraph", "remove_paragraphs", "clear_body", "add_paragraph")
       if name in WRITES[key]},
    **{f"model.Paragraph.{name}": _section_settings
       for name in ("insert_after", "insert_before", "move_after", "move_before", "remove", "copy_to", "move_range")},
    **{f"root.{name}": _section_settings for name in ("add_heading", "add_paragraph", "add_table", "add_picture")},
    "namespaces.parts.add_master_page": _section_settings,
    "namespaces.parts.remove_master_page": _section_settings,
    **{f"namespaces.{space}.{name}": _paragraph_keyword
       for space in ("fields", "shapes", "media", "notes", "refs") for name in WRITES[f"namespaces.{space}"]
       if name.startswith("add")},
    **{f"namespaces.styles.{name}": _headers for name in WRITES["namespaces.styles"] if not name.startswith("ensure")},
    **{f"namespaces.styles.{name}": _everything
       for name in ("remove_style", "remove_unused_definitions", "put_definitions_in_id_order", "replace_font")},
    **{f"namespaces.parts.{name}": _headers
       for name in ("set_paragraph_auto_spacing", "set_begin_numbers")},
    "namespaces.refs.add_table_of_contents": _both(_section_settings, _paragraph_keyword),
    **{f"namespaces.fields.{name}": _fields_and_forms
       for name in ("fill", "fill_many", "fill_cell", "fill_text_box", "set_check_box")},
    **{f"namespaces.media.{name}": _pictures for name in ("replace_picture", "remove_image", "remove_unused_images")},
    **{f"namespaces.styles.{name}": _everything for name in ("set_style_format", "apply_list_format")},
    "namespaces.text.replace": _everything,
    "namespaces.text.apply_changes": _everything,
    "namespaces.tables.fix_page_overflow": _everything,
    "namespaces.notes.remove_memo": _fields_and_forms,
    "namespaces.notes.set_memo_shape": _section_settings,
    "namespaces.parts.remove_license_mark": _headers,
}


def _the_cell(args: tuple[Any, ...], kwargs: dict[str, Any]) -> list[Any] | None:
    """The cell a table call on one cell writes in (``table.set_cell_text(row, col, ...)``), so the
    call marks that cell and not the whole table; ``None`` (mark the table) when it may split a merged
    cell or the cell cannot be told."""

    if kwargs.get("split_merged") or kwargs.get("fit") is not None:
        return None
    try:
        table = args[0]
        row = args[1] if len(args) > 1 else kwargs["row"]
        col = args[2] if len(args) > 2 else kwargs["col"]
        if kwargs.get("logical"):
            return [table._grid_entry(row, col).cell]
        return [table.cell(row, col)]
    except Exception:  # noqa: BLE001 - the call refuses such a cell itself; mark the whole table
        return None


#: Setters that only hand their value to one other guarded call on the same object: that call does the
#: marking, so the document is not marked twice. Inside another call they are guarded like the rest,
#: since who made the call (hwpx or the caller's own code) is told from the frame that made it.
FORWARDS = frozenset({"model.TableCell.text"})


def _plain_values(args: tuple[Any, ...], kwargs: dict[str, Any]) -> bool:
    """Whether a call was handed nothing but plain values beside its receiver: no other object it could
    write in, and none that runs the caller's code while it is read."""

    return all(type(value) in _PLAIN for value in (*args[1:], *kwargs.values()))


def _plain_values_in_one_cell(args: tuple[Any, ...], kwargs: dict[str, Any]) -> bool:
    # split_merged makes cells, and fit may add a character shape to the header
    return not kwargs.get("split_merged") and kwargs.get("fit") is None and _plain_values(args, kwargs)


#: "key.member" -> whether a call, as made (``(args, kwargs)``), changes no tree outside the object it
#: writes in and the elements above it (no paragraph of the section, no definition of the header):
#: marked without those (``CallMark(within=True)``). What a call made inside it reaches is marked by
#: that call. ``tests/test_refusal_rolls_back.py`` holds each to it.
WITHIN: dict[str, Callable[[tuple[Any, ...], dict[str, Any]], bool]] = {
    "model.TableCell.text": _plain_values,
    "model.TableCell.set_text": _plain_values,
    "model.Table.set_cell_text": _plain_values_in_one_cell,
}


#: "key.member" -> the objects a call on a large object writes in, marked in place of that object
#: (which keeps only its attributes and its element one level marked): a function ``(args, kwargs)``
#: that names them, or ``None`` to mark the object whole after all.
#: ``set_cell_borders`` is not here: a border is shared, and the cells beside take it too.
NARROWS: dict[str, Callable[[tuple[Any, ...], dict[str, Any]], "list[Any] | None"]] = {
    f"model.Table.{name}": _the_cell
    for name in ("set_cell_text", "set_cell_border_fill", "set_cell_shading",
                 "set_cell_fill_gradient", "set_cell_fill_image")
}
