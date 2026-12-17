"""Read and estimate APIs say what they skipped or estimated (#830).

One synthetic document per structure. For each, what the API leaves out (or only estimates) is a subset of
what its result says it left out: ``FoundElement.text_partial``, the span keys of ``doc.tables.map()``,
``doc.text.plain(tracked_deletions=...)``, low ``confidence`` for vertical text in form-fit, ``fallback`` of an
equation's measured size, ``PageEstimate.warnings``.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from hwpx import HwpxDocument
from hwpx.equation import MAX_GROUP_DEPTH, MAX_SOURCE_LENGTH
from hwpx.equation.measure import EquationSize, measure_equation
from hwpx.form_fit import FitEngine, resolve_slot_metrics
from hwpx.form_fit.measure import measure
from hwpx.layout.pages import estimate_pages
from hwpx.tools.object_finder import ObjectFinder

LONG = "가나다라마바사아자차카타파하 " * 30


# -- ObjectFinder: FoundElement.text stops at an inline child --------------------------------------------------


def test_found_element_text_says_when_it_stops_at_an_inline_child(tmp_path: Path) -> None:
    document = HwpxDocument.new()
    kept = document.add_paragraph("keep this, drop that, end")
    document.tracking.delete(kept, match="drop that")  # marks inside the hp:t
    document.add_paragraph("a\tb")  # a tab inside the hp:t
    document.add_paragraph("plain")
    path = tmp_path / "found.hwpx"
    path.write_bytes(document.to_bytes())

    found = ObjectFinder(path).find_all(tag="t")
    whole = "".join(item.full_text for item in found)
    for phrase in ("keep this, drop that, end", "a\tb", "plain"):
        assert phrase in whole
    for item in found:
        left_out = item.full_text != (item.text or "")
        assert item.text_partial == left_out  # what .text leaves out is declared, and only that
        assert item.full_text.startswith(item.text or "")
    assert any(item.text_partial for item in found)
    assert not next(item for item in found if item.full_text == "plain").text_partial


# -- doc.tables.map(): merged cells -----------------------------------------------------------------------------


def test_the_table_map_says_which_cell_covers_each_position() -> None:
    document = HwpxDocument.new()
    table = document.add_table(3, 3)
    for row in range(3):
        for col in range(3):
            table.set_cell_text(row, col, f"r{row}c{col}")
    table.merge_cells("A1:B2")
    cells = document.tables.map()["tables"][0]["cells"]

    old_keys = {"row", "col", "text", "paragraphs", "location"}
    assert all(old_keys <= set(cell) for cell in cells)  # the 7.0 keys stay
    by_place = {(cell["row"], cell["col"]): cell for cell in cells}
    assert len(by_place) == 9
    anchor = by_place[(0, 0)]
    assert (anchor["row_span"], anchor["col_span"], anchor["is_anchor"]) == (2, 2, True)
    for place in ((0, 1), (1, 0), (1, 1)):
        covered = by_place[place]
        # the repeated text is declared as such: not the cell itself, pointing at the cell it repeats
        assert covered["is_anchor"] is False
        assert (covered["anchor_row"], covered["anchor_col"]) == (0, 0)
        assert covered["text"] == anchor["text"]
    plain = by_place[(2, 2)]
    assert (plain["row_span"], plain["col_span"], plain["is_anchor"]) == (1, 1, True)
    assert sum(cell["is_anchor"] for cell in cells) == 6  # physical cells: 9 positions - 3 covered


# -- text deleted with change tracking --------------------------------------------------------------------------


def test_text_deleted_with_change_tracking_can_be_left_out() -> None:
    document = HwpxDocument.new()
    first = document.add_paragraph("keep this, drop that, end")
    document.tracking.delete(first, match="drop that")
    gone = document.add_paragraph("whole paragraph gone")
    document.tracking.delete(gone)
    document.add_paragraph("last")

    kept = document.text.plain()
    assert kept == document.text.plain(tracked_deletions="keep")  # the default reads as in 7.0
    assert "drop that" in kept and "whole paragraph gone" in kept
    dropped = document.text.plain(tracked_deletions="drop")
    assert "drop that" not in dropped and "whole paragraph gone" not in dropped
    assert "keep this, " in dropped and "last" in dropped
    accepted = HwpxDocument.open(document.to_bytes())
    accepted.tracking.accept()
    assert dropped == accepted.text.plain()
    assert "drop that" in document.text.plain()  # the document itself is untouched


def test_an_unpaired_delete_begin_does_not_drop_the_rest_of_the_section() -> None:
    # A deleteBegin with no deleteEnd after it: accept() removes only the mark, so drop must keep the text after it.
    document = HwpxDocument.new()
    first = document.add_paragraph("head")
    document.add_paragraph("next paragraph")
    paired = document.add_paragraph("left[deleted]right")
    document.tracking.delete(paired, match="[deleted]")
    hp = "{http://www.hancom.co.kr/hwpml/2011/paragraph}"
    text = first.element.find(f".//{hp}t")
    assert text is not None
    begin = text.makeelement(f"{hp}deleteBegin", {"Id": "172", "TcId": "42"})
    begin.tail = "tail"
    text.append(begin)
    data = document.to_bytes()

    dropped = HwpxDocument.open(data).text.plain(tracked_deletions="drop")
    assert "headtail" in dropped and "next paragraph" in dropped
    assert "[deleted]" not in dropped and "leftright" in dropped  # a paired deletion still goes
    accepted = HwpxDocument.open(data)
    accepted.tracking.accept()
    assert dropped == accepted.text.plain()


def test_tracked_deletions_takes_only_keep_or_drop() -> None:
    from hwpx.errors import HwpxValueError

    with pytest.raises(HwpxValueError) as caught:
        HwpxDocument.new().text.plain(tracked_deletions="hide")
    assert caught.value.code == "text-tracked-deletions-invalid"


# -- form-fit: vertical text ------------------------------------------------------------------------------------


def test_form_fit_gives_vertical_text_low_confidence() -> None:
    document = HwpxDocument.new()
    table = document.add_table(1, 2)
    table.cell(0, 1).text_direction = "VERTICAL"
    across, down = table.cell(0, 0), table.cell(0, 1)

    across_slot = resolve_slot_metrics(across, document)
    down_slot = resolve_slot_metrics(down, document)
    assert not across_slot.vertical_text and down_slot.vertical_text
    for value in ("가", LONG):
        assert measure(value, across_slot).confidence == "high"
        verdict = measure(value, down_slot)
        assert verdict.confidence == "low" and any("vertical text" in note for note in verdict.notes)
        result = FitEngine().fit(value, down_slot)
        assert result.confidence == "low" and any("vertical text" in warning for warning in result.warnings)


# -- equations: a script the measurer does not follow -----------------------------------------------------------


@pytest.mark.parametrize(
    ("script", "reason"),
    [
        ("x" * (MAX_SOURCE_LENGTH + 1), "too-long"),
        ("{" * (MAX_GROUP_DEPTH + 2) + "x" + "}" * (MAX_GROUP_DEPTH + 2), "too-deep"),
        ("a over b + sqrt {c}", None),
    ],
)
def test_an_equation_measured_from_its_length_says_so(script: str, reason: str | None) -> None:
    size = measure_equation(script)
    assert size.fallback == reason and size.estimated == (reason is not None)
    assert isinstance(size, EquationSize) and len(size) == 3  # the same three numbers either way
    assert repr(size).startswith("EquationSize(")


# -- page estimate ----------------------------------------------------------------------------------------------


def test_the_page_estimate_names_what_it_does_not_follow() -> None:
    plain = HwpxDocument.new()
    plain.add_paragraph(LONG)
    assert estimate_pages(plain).pages == 1 and estimate_pages(plain).warnings == ()

    boxed = HwpxDocument.new()
    boxed.add_paragraph("body")
    box = boxed.shapes.add_rectangle(paragraph=boxed.add_paragraph("host"))
    box.set_draw_text("text inside the box")
    estimate = estimate_pages(boxed)
    assert estimate.pages is not None and estimate.unsupported == ()
    assert any("text box" in warning for warning in estimate.warnings)

    font = HwpxDocument.new()
    for run in font.add_paragraph(LONG).runs:
        run.set_format(font="NoSuchFontAnywhere")
    estimate = estimate_pages(font)
    assert estimate.pages is not None
    assert any("NoSuchFontAnywhere" in warning for warning in estimate.warnings)
