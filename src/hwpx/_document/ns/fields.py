# SPDX-License-Identifier: Apache-2.0
"""`doc.fields` — 누름틀·셀 필드·글상자 필드·체크박스 양식개체.

능력 레지스트리의 `form-field-create` 와 `check-box` 두 영역이 여기로 온다.
5.x 는 여섯 이름(`add_form_field`·`list_form_fields`·`fill_form_field`·
`add_check_box`·`list_check_boxes`·`set_check_box`)을 루트에 흩어 두었다.

## 반환은 도메인 객체다

5.x 는 여기서 dict 를 돌려줬다. `add_form_field` 의 dict 는 **20키**였고 그중
`field_id`/`id`/`fieldid` 셋이 같은 값의 별칭, `prompt`/`instruction` 과
`field_type`/`control_type` 이 각각 중복, 위치가 5키로 흩어져 있었다.

6.0 은 `FormField`·`CheckBox` 라이브 뷰와 `FieldFillResult` 를 돌려준다.
id 별칭은 `field_id` 하나로, 위치 5키는 `location` 하나로 접혔다.

`CheckBox.checked` 가 쓰기 가능한 속성이므로 `set_check_box` 는 사실상
`doc.fields.check_boxes[i].checked = False` 로 대체된다. 5.x 이름은 shim 으로
살아 있고, 이 네임스페이스에도 같은 이름을 남겨 이주 중 양쪽이 겹치게 했다.

글자로 적힌 선택 칸(``□ 예  □ 아니오``)을 읽고 고르는 `choices`·`choose` 는 문단 글에서
양식을 짐작하는 일이라 7.0에서 python-hwpx-automation(`hwpx_automation.forms`)으로 옮겼다.
"""

from __future__ import annotations

from collections.abc import Mapping
from types import ModuleType
from typing import TYPE_CHECKING

from ...model import Paragraph, Section
from ...objects import CellField, CheckBox, FieldFillResult, FormField, FormulaField, TextBoxField
from ...objects.checkbox import Button, ComboBox, EditBox, RadioButton
from ...oxml import HwpxOxmlParagraph, HwpxOxmlSection
from .._resolve import optional_paragraph, resolve_section
from ._base import _LazyModule, _Namespace

# Named in an annotation only; loaded when the hint is resolved (``import hwpx`` stays light).
def _load_fit_policy() -> ModuleType:
    from ...form_fit import policy

    return policy


if TYPE_CHECKING:
    from ...form_fit import policy as _fit_policy
else:
    _fit_policy = _LazyModule(_load_fit_policy)

__all__ = ["FieldsNamespace"]


class FieldsNamespace(_Namespace):
    """누름틀·체크박스 양식개체."""

    __slots__ = ()
    _path = "doc.fields"

    # -- 누름틀 ------------------------------------------------------------

    def add(
        self,
        name: str,
        *,
        prompt: str = "",
        memo: str = "",
        editable: bool = True,
        paragraph: "HwpxOxmlParagraph | int | None" = None,
        section: "int | HwpxOxmlSection | None" = None,
    ) -> "FormField":
        """누름틀(form field)을 만들고 그 라이브 뷰를 돌려준다.

        ``paragraph=``는 문단 객체나 번호(*section*을 주면 그 구역 안, 아니면 문서 전체에서
        몇 번째)다. 주지 않으면 새 문단을 더한다.
        """

        from .. import fields as _fields

        return _fields.add_form_field(
            self._doc,
            name=name,
            prompt=prompt,
            memo=memo,
            editable=editable,
            paragraph=optional_paragraph(
                self._doc, paragraph, section=section, caller="doc.fields.add"
            ),
            section=resolve_section(
                self._doc, section, caller="doc.fields.add"
            ),
        )

    @property
    def all(self) -> "tuple[FormField, ...]":
        """문서의 모든 누름틀을 문서 순서로.

        이름이 빈 누름틀(``name=""``)도 빈 이름으로 나오고 ``field_id``로 구별한다.
        ``fill(name=)``은 한/글처럼 이런 누름틀을 찾지 않지만, ``fill(index=)``·
        ``fill(field_id=)``로는 채울 수 있다.
        """

        from .. import fields as _fields

        return _fields.list_form_fields(self._doc)

    def fill(
        self,
        value: str,
        *,
        index: int | None = None,
        field_id: str | None = None,
        name: str | None = None,
        fit: "_fit_policy.FitPolicy | None" = None,
        box_width: int | None = None,
        font_pt: float | None = None,
        char_pr_id_ref: str | int | None = None,
    ) -> "FieldFillResult":
        """누름틀 하나를 채우고 채움 결과를 돌려준다.

        채울 누름틀은 *index*(:attr:`all` 의 몇 번째, 0부터)·*field_id*·*name* 가운데 하나로
        고른다. *fit* (``FitPolicy``)을 주면 칸에 맞게 글자를 줄이거나 줄을 나눈다.

        *value* 는 글이나 수(수는 ``str()`` 의 숫자로 쓴다)다. ``None``·목록·dict·``True`` 같은 다른 값은
        ``HwpxTypeError(code="hwpx-type-error")`` 로 거절한다(비우려면 ``""``).

        값의 글자 모양은 한/글처럼 누름틀 시작이 든 런의 모양이다. *char_pr_id_ref* 를 주면 값만
        그 글자 모양(``doc.styles.char_properties`` 의 id)이 된다. 값이 다른 것(누름틀 시작·끝,
        누름틀 밖의 글)과 한 런에 있으면 그 런을 자식 사이에서 나눠 값 조각만 바꾸고, 나머지는
        제 모양을 지킨다. 문서에 없는 id 는 ``field-char-pr-not-found``, *fit* 과 함께 주면
        ``field-fill-char-shape-conflict`` 로 거절한다(채우기 전에).

        내용이 여러 문단에 걸친 누름틀은 한/글처럼 채운다. 걸친 문단(그 안의 표 포함)을 지우고,
        값과 누름틀 끝을 시작 문단에 둔다. 끝 문단에서 누름틀 끝 뒤에 있던 글은 시작 문단으로 합친다.
        끝(``hp:fieldEnd``)이 없는 누름틀은 바꿀 내용이 없으므로
        ``HwpxValueError(code="field-end-missing")``를 낸다.

        실패는 결과의 불리언 필드가 아니라 typed error 로 나간다 — 5.x 의
        ``ok`` 키는 없다(설계서 §2.4, 헌법 VI fail-closed).
        """

        from .. import fields as _fields

        return _fields.fill_form_field(
            self._doc,
            value=value,
            index=index,
            field_id=field_id,
            name=name,
            fit=fit,
            box_width=box_width,
            font_pt=font_pt,
            char_pr_id_ref=char_pr_id_ref,
        )

    def fill_many(
        self,
        values: "Mapping[str, str | int | float]",
        *,
        fit: "_fit_policy.FitPolicy | None" = None,
        box_width: int | None = None,
        font_pt: float | None = None,
        char_pr_id_ref: str | int | None = None,
    ) -> "dict[str, FieldFillResult]":
        """여러 누름틀을 이름으로 한꺼번에 채우고 이름마다 채움 결과를 돌려준다.

        *values* 는 ``{이름: 값}`` 이다. 주어진 차례로, 이름마다 ``fill(값, name=이름)`` 이 채우는 그대로
        채운다(같은 이름 규칙·같은 값 규칙·한/글과 같은 채움). 다른 점은 누름틀을 문서에서 한 번만 찾는 것이다:
        ``fill`` 을 N번 부르면 부를 때마다 문서를 훑어 N²이 든다.

        *fit*·*box_width*·*font_pt*·*char_pr_id_ref* 는 ``fill`` 과 같고 모든 채움에 쓴다.

        쓰기 전에 모든 이름·값·끝·글자 모양·맞춤을 검사한다. 하나라도 거부되면 ``fill`` 이 그 값에 내는
        오류(``field-not-found``·``field-ambiguous``·``field-end-missing``·``field-fit-failed``·
        ``hwpx-type-error`` …)를 내고 아무것도 바꾸지 않는다. 앞의 값을 채우면 없어질 누름틀(앞 누름틀의
        내용 안에 든 것)을 뒤에서 부르면 ``fill`` 이 그때 내는 ``field-not-found``(끝만 없어지면
        ``field-end-missing``)로 미리 거부한다.
        """

        from .. import fields as _fields

        return _fields.fill_form_fields(
            self._doc,
            values,
            fit=fit,
            box_width=box_width,
            font_pt=font_pt,
            char_pr_id_ref=char_pr_id_ref,
        )

    # -- 셀 필드 -----------------------------------------------------------

    @property
    def cells(self) -> "tuple[CellField, ...]":
        """이름 붙은 표 칸(한/글 "셀 필드")을 문서 순서로. 본문 표와 그 칸 안의 표를 본다.

        칸에 이름을 붙이려면 ``table.cell(r, c).field_name = "이름"``을 쓴다.
        """

        from .. import fields as _fields

        return _fields.list_cell_fields(self._doc)

    def fill_cell(self, value: str, *, name: str, index: int | None = None) -> "tuple[CellField, ...]":
        """이름이 *name* 인 셀 필드의 글을 *value* 로 바꾸고, 바꾼 셀 필드들을 돌려준다.

        한/글 ``PutFieldText``처럼 같은 이름의 칸이 여럿이면 모두 채운다. *index*(0부터,
        문서 순서)를 주면 그 하나만 채운다(한/글의 ``이름{{n}}``). 누름틀은 건드리지 않는다
        (누름틀은 :meth:`fill`). 없으면 ``HwpxValueError(code="field-cell-not-found")``.
        """

        from .. import fields as _fields

        return _fields.fill_cell_fields(self._doc, value, name=name, index=index)

    # -- 계산식 필드 -------------------------------------------------------

    @property
    def formulas(self) -> "tuple[FormulaField, ...]":
        """한/글이 저장한 표 계산식(``fieldBegin type="FORMULA"``)을 문서 순서로. 본문 표와 그 칸
        안의 표를 본다.

        값은 한/글이 적은 그대로다. 다시 계산하지 않는다: ``formula``는 한/글 표기(``=SUM(?1:?3)``의
        ``?`` 같은)를 그대로 두고, ``last_result``는 한/글이 마지막으로 계산한 값, ``value``는
        문서에 보이는 글이다. ``cell_address``는 계산식이 든 칸의 ``(행, 열)``이다.
        """

        from .. import fields as _fields

        return _fields.list_formula_fields(self._doc)

    # -- 글상자 필드 -------------------------------------------------------

    @property
    def text_boxes(self) -> "tuple[TextBoxField, ...]":
        """이름 붙은 글상자를 문서 순서로. 한/글은 이름(``hp:drawText@name``)이 있는 글상자를
        필드로 보고 필드 목록에 넣고 이름으로 채운다. 이름 없는 글상자는 뺀다.

        글상자에 이름을 붙이려면 ``shape.set_draw_text(글, name="이름")``을 쓴다.
        """

        from .. import fields as _fields

        return _fields.list_text_box_fields(self._doc)

    def fill_text_box(self, value: str, *, name: str, index: int | None = None) -> "tuple[TextBoxField, ...]":
        """이름이 *name* 인 글상자의 글을 *value* 로 바꾸고, 바꾼 글상자들을 돌려준다.

        한/글 ``PutFieldText``처럼 글상자의 글을 값 한 문단으로 바꾼다(첫 문단과 첫 run의
        모양은 그대로). 같은 이름의 글상자가 여럿이면 모두 채우고, *index*(0부터, 문서 순서)를
        주면 그 하나만 채운다. 없으면 ``HwpxValueError(code="field-text-box-not-found")``.
        """

        from .. import fields as _fields

        return _fields.fill_text_box_fields(self._doc, value, name=name, index=index)

    # -- 체크박스 ----------------------------------------------------------

    def add_check_box(
        self,
        caption: str,
        *,
        checked: bool = False,
        name: str | None = None,
        paragraph: "HwpxOxmlParagraph | int | None" = None,
        section: "int | HwpxOxmlSection | None" = None,
    ) -> "CheckBox":
        """체크박스 양식개체를 만들고 그 라이브 뷰를 돌려준다.

        ``paragraph=``는 :meth:`add`와 같이 문단 객체나 번호를 받는다.
        """

        from .. import fields as _fields

        return _fields.add_check_box(
            self._doc,
            caption=caption,
            checked=checked,
            name=name,
            paragraph=optional_paragraph(
                self._doc, paragraph, section=section, caller="doc.fields.add_check_box"
            ),
            section=resolve_section(
                self._doc, section, caller="doc.fields.add_check_box"
            ),
        )

    @property
    def check_boxes(self) -> "tuple[CheckBox, ...]":
        """문서의 모든 체크박스를 문서 순서로."""

        from .. import fields as _fields

        return _fields.list_check_boxes(self._doc)

    def set_check_box(
        self,
        checked: bool,
        *,
        index: int | None = None,
        name: str | None = None,
    ) -> "CheckBox":
        """체크박스 상태를 바꾸고 그 라이브 뷰를 돌려준다.

        ``doc.fields.check_boxes[i].checked = False`` 와 같은 일을 한다 —
        선택자로 찾아야 할 때 쓴다.
        """

        from .. import fields as _fields

        return _fields.set_check_box(self._doc, checked=checked, index=index, name=name)

    # -- 그 밖의 양식 개체 ---------------------------------------------------

    @property
    def radio_buttons(self) -> "tuple[RadioButton, ...]":
        """문서의 모든 라디오 단추(``hp:radioBtn``)를 문서 순서로.

        ``checked`` 를 쓰면 같은 묶음(``group``)의 다른 단추는 풀린다.
        """

        from .. import fields as _fields

        return _fields.list_form_objects(self._doc, "radioBtn")

    @property
    def combo_boxes(self) -> "tuple[ComboBox, ...]":
        """문서의 모든 콤보 상자(``hp:comboBox``)를 문서 순서로. ``items`` 는 항목 목록, ``value`` 는 고른 값."""

        from .. import fields as _fields

        return _fields.list_form_objects(self._doc, "comboBox")

    @property
    def edit_boxes(self) -> "tuple[EditBox, ...]":
        """문서의 모든 입력 상자(``hp:edit``)를 문서 순서로. ``text`` 를 읽고 쓴다."""

        from .. import fields as _fields

        return _fields.list_form_objects(self._doc, "edit")

    @property
    def buttons(self) -> "tuple[Button, ...]":
        """문서의 모든 명령 단추(``hp:btn``)를 문서 순서로. ``caption`` 은 단추에 적힌 글(읽기만)."""

        from .. import fields as _fields

        return _fields.list_form_objects(self._doc, "btn")

    def _place(self, paragraph, section, caller: str):
        return (
            optional_paragraph(self._doc, paragraph, section=section, caller=f"doc.fields.{caller}"),
            resolve_section(self._doc, section, caller=f"doc.fields.{caller}"),
        )

    def add_radio_button(
        self,
        caption: str,
        *,
        group: str = "",
        checked: bool = False,
        name: str | None = None,
        paragraph: "Paragraph | int | None" = None,
        section: "int | Section | None" = None,
    ) -> "RadioButton":
        """라디오 단추를 한/글이 새로 만드는 모양 그대로 만들고 그 라이브 뷰를 돌려준다.

        *group* 이 같은 단추끼리 하나만 고를 수 있다(``radioGroupName``). ``checked=True`` 면
        같은 묶음의 다른 단추는 풀린다. *name* 을 주지 않으면 한/글처럼 ``RadioButton1``,
        ``RadioButton2`` … 를 붙인다. *paragraph* 를 주지 않으면 *section* 끝에 새 문단을 만든다.
        캡션이 비면 ``field-radio-caption-empty``.
        """

        from .. import fields as _fields

        target, owner = self._place(paragraph, section, "add_radio_button")
        return _fields.add_radio_button(
            self._doc, caption, group=group, checked=checked, name=name, paragraph=target, section=owner,
        )

    def add_combo_box(
        self,
        text: str = "",
        *,
        editable_text: bool = True,
        name: str | None = None,
        paragraph: "Paragraph | int | None" = None,
        section: "int | Section | None" = None,
    ) -> "ComboBox":
        """콤보 상자를 한/글이 새로 만드는 모양 그대로 만들고 그 라이브 뷰를 돌려준다.

        한/글은 콤보 상자의 고를 목록을 파일에 두지 않는다(.hwp 양식 개체에 목록 칸이 없다).
        상자에 보이는 글 *text* 를 목록 항목 하나의 값으로 둔다 — 한/글 저장본과 같은 모양이다.
        여러 항목의 목록은 한/글 저장본에서 본 적이 없어 쓰지 않는다. *editable_text* 는 직접
        입력할 수 있는지(``editEnable``, 한/글 새 상자의 기본은 켬)다.
        """

        from .. import fields as _fields

        target, owner = self._place(paragraph, section, "add_combo_box")
        return _fields.add_combo_box(
            self._doc, text, editable_text=editable_text, name=name, paragraph=target, section=owner,
        )

    def add_edit_box(
        self,
        text: str = "",
        *,
        multi_line: bool = False,
        read_only: bool = False,
        name: str | None = None,
        paragraph: "Paragraph | int | None" = None,
        section: "int | Section | None" = None,
    ) -> "EditBox":
        """입력 상자를 한/글이 새로 만드는 모양 그대로 만들고 그 라이브 뷰를 돌려준다.

        *text* 는 상자에 든 글이다. 한 줄 상자(``multi_line=False``)는 줄 바꿈을 빈칸으로 바꾼다.
        *read_only* 면 양식 모드에서 고칠 수 없다.
        """

        from .. import fields as _fields

        target, owner = self._place(paragraph, section, "add_edit_box")
        return _fields.add_edit_box(
            self._doc, text, multi_line=multi_line, read_only=read_only, name=name, paragraph=target, section=owner,
        )
