# SPDX-License-Identifier: Apache-2.0
"""``doc.fields.fill_many``: many fields filled by name with the fields found once (#628).

Filling N fields with ``fill`` looks through the document N times. ``fill_many`` fills them as ``fill`` does,
one after another in the order given, so the saved document is byte for byte the one ``fill`` makes. Every
value is checked before anything is written: one refused refuses them all, with ``fill``'s error."""

from __future__ import annotations

import io

import pytest

from hwpx import HwpxDocument
from hwpx._document import fields as native_fields
from hwpx.errors import HwpxTypeError, HwpxValueError
from hwpx.form_fit import FitPolicy


def _saved(doc: HwpxDocument) -> bytes:
    out = io.BytesIO()
    doc.save(out)
    return out.getvalue()


def _form(count: int = 12) -> bytes:
    doc = HwpxDocument.new()
    for index in range(count):
        doc.fields.add(f"칸{index}", prompt=f"안내 {index}")
    paragraph = doc.add_paragraph("한 문단에 둘: ")
    doc.fields.add("앞", paragraph=paragraph)
    doc.fields.add("뒤", paragraph=paragraph)
    table = doc.add_table(1, 2)
    table.cell(0, 0).text = "칸 안"
    doc.fields.add("표 안", paragraph=table.cell(0, 1).paragraphs[0])
    return _saved(doc)


def _values(count: int = 12) -> dict[str, object]:
    values: dict[str, object] = {f"칸{index}": f"값 {index}" for index in range(0, count, 2)}
    values.update({"뒤": 42, "앞": "먼저 쓴 글", "표 안": "칸 값", "안내 3": "안내로 고른 칸"})
    return values


@pytest.mark.parametrize("options", [{}, {"fit": FitPolicy(mode="shrink"), "box_width": 40_000}])
def test_filling_many_saves_what_filling_one_by_one_saves(options: dict) -> None:
    base = _form()
    one_by_one = HwpxDocument.open(base)
    expected = {name: one_by_one.fields.fill(value, name=name, **options) for name, value in _values().items()}
    at_once = HwpxDocument.open(base)

    results = at_once.fields.fill_many(_values(), **options)

    assert _saved(at_once) == _saved(one_by_one)
    assert list(results) == list(_values())
    for name, result in results.items():
        assert (result.before, result.after, result.style_before, result.style_after) == (
            expected[name].before, expected[name].after, expected[name].style_before, expected[name].style_after)
        assert (result.field.name, result.field.value) == (expected[name].field.name, expected[name].field.value)


def test_a_character_shape_goes_to_every_value() -> None:
    base = _form(4)
    one_by_one = HwpxDocument.open(base)
    shape = one_by_one.styles.ensure_run(bold=True)
    for name in ("칸0", "칸2"):
        one_by_one.fields.fill("굵게", name=name, char_pr_id_ref=shape)
    at_once = HwpxDocument.open(base)
    assert at_once.styles.ensure_run(bold=True) == shape

    at_once.fields.fill_many({"칸0": "굵게", "칸2": "굵게"}, char_pr_id_ref=shape)

    assert _saved(at_once) == _saved(one_by_one)


def test_the_fields_are_found_once(monkeypatch: pytest.MonkeyPatch) -> None:
    doc = HwpxDocument.open(_form(30))
    finds: list[int] = []
    found = native_fields._form_field_begins
    monkeypatch.setattr(native_fields, "_form_field_begins", lambda d: (finds.append(1), found(d))[1])

    doc.fields.fill_many({f"칸{index}": "값" for index in range(30)})

    assert len(finds) == 1


@pytest.mark.parametrize(
    ("values", "code"),
    [
        ({"칸0": "값", "없는 이름": "값"}, "field-not-found"),
        ({"칸0": "값", "": "값"}, "field-selector-conflict"),
        ({"칸0": "값", "칸1": None}, "hwpx-type-error"),
        ({"칸0": "값", "칸1": ["목록"]}, "hwpx-type-error"),
        ({"칸0": "값", 3: "값"}, "hwpx-type-error"),
    ],
)
def test_one_refused_refuses_all_before_anything_is_written(values: dict, code: str) -> None:
    base = _form(4)
    doc = HwpxDocument.open(base)

    with pytest.raises((HwpxValueError, HwpxTypeError)) as caught:
        doc.fields.fill_many(values)

    assert caught.value.code == code
    assert _saved(doc) == _saved(HwpxDocument.open(base))


def test_a_name_two_fields_carry_is_refused_as_fill_refuses_it() -> None:
    doc = HwpxDocument.new()
    doc.fields.add("같은 이름")
    doc.fields.add("같은 이름")
    doc.fields.add("다른 이름")
    base = _saved(doc)
    doc = HwpxDocument.open(base)
    with pytest.raises(HwpxValueError) as by_fill:
        doc.fields.fill("값", name="같은 이름")

    with pytest.raises(HwpxValueError) as by_many:
        doc.fields.fill_many({"다른 이름": "값", "같은 이름": "값"})

    assert by_many.value.code == by_fill.value.code == "field-ambiguous"
    assert _saved(doc) == _saved(HwpxDocument.open(base))


def test_a_value_that_does_not_fit_refuses_all() -> None:
    base = _form(4)
    doc = HwpxDocument.open(base)
    fit = FitPolicy(mode="error")

    with pytest.raises(HwpxValueError) as caught:
        doc.fields.fill_many({"칸0": "짧음", "칸1": "아주 긴 값 " * 40}, fit=fit, box_width=4_000)

    assert caught.value.code == "field-fit-failed"
    assert "name='칸1'" in str(caught.value)
    assert _saved(doc) == _saved(HwpxDocument.open(base))


def test_something_else_than_a_mapping_is_refused() -> None:
    doc = HwpxDocument.open(_form(2))
    with pytest.raises(HwpxTypeError):
        doc.fields.fill_many([("칸0", "값")])  # type: ignore[arg-type]


def _nested() -> bytes:
    doc = HwpxDocument.new()
    doc.add_paragraph("앞 문단")
    paragraph = doc.add_paragraph("바깥: ")
    doc.fields.add("바깥", paragraph=paragraph)
    doc.fields.add("안", paragraph=paragraph)
    runs = paragraph.element.findall("{*}run")
    paragraph.element.remove(runs[2])  # the outer field's end goes after the inner field's
    paragraph.element.append(runs[2])
    return _saved(doc)


def test_a_field_a_filling_before_it_takes_out_is_refused_before_anything_is_written() -> None:
    base = _nested()
    doc = HwpxDocument.open(base)
    one_by_one = HwpxDocument.open(base)
    one_by_one.fields.fill("바깥 값", name="바깥")
    with pytest.raises(HwpxValueError) as by_fill:
        one_by_one.fields.fill("안 값", name="안")

    with pytest.raises(HwpxValueError) as by_many:
        doc.fields.fill_many({"바깥": "바깥 값", "안": "안 값"})

    assert by_many.value.code == by_fill.value.code == "field-not-found"
    assert by_many.value.context == {"name": "안", "takenBy": "바깥"}
    assert _saved(doc) == _saved(HwpxDocument.open(base))


def test_the_inner_field_filled_first_then_the_outer_saves_what_fill_saves() -> None:
    base = _nested()
    one_by_one = HwpxDocument.open(base)
    for name, value in (("안", "안 값"), ("바깥", "바깥 값")):
        one_by_one.fields.fill(value, name=name)
    at_once = HwpxDocument.open(base)

    at_once.fields.fill_many({"안": "안 값", "바깥": "바깥 값"})

    assert _saved(at_once) == _saved(one_by_one)
    assert [field.name for field in at_once.fields.all] == ["바깥"]


def test_a_field_over_paragraphs_filled_first_moves_the_places_of_those_after_it() -> None:
    doc = HwpxDocument.new()
    first = doc.add_paragraph("처음: ")
    doc.fields.add("걸친", paragraph=first)
    second = doc.add_paragraph("가운데")
    third = doc.add_paragraph("끝 문단")
    runs = first.element.findall("{*}run")
    first.element.remove(runs[-1])  # the field's end goes to the start of the third paragraph
    third.element.insert(0, runs[-1])
    assert second.text == "가운데"
    doc.fields.add("다음", paragraph=doc.add_paragraph("다음: "))
    base = _saved(doc)
    one_by_one = HwpxDocument.open(base)
    expected = {name: one_by_one.fields.fill(value, name=name) for name, value in (("걸친", "한 줄"), ("다음", "값"))}
    at_once = HwpxDocument.open(base)

    results = at_once.fields.fill_many({"걸친": "한 줄", "다음": "값"})

    assert _saved(at_once) == _saved(one_by_one)
    for name, result in results.items():
        assert result.field.location == expected[name].field.location
