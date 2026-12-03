"""A form field with no end, copied in its document, gets an id of its own (#807).

Hancom writes some form fields without an ``hp:fieldEnd`` (two saved samples). ``paragraph.insert_after()``
gave the copy of such a field a new id; ``section.insert_paragraphs`` and ``paragraph.copy_to`` kept the
original's, and the two could not be told apart by id.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from hwpx import HwpxDocument
from hwpx.errors import HwpxError

HP = "{http://www.hancom.co.kr/hwpml/2011/paragraph}"
SAVED = Path(__file__).parent / "fixtures" / "hancom_saved"


def _copy(document: HwpxDocument, how: str) -> None:
    section = document.oxml.sections[0]
    host = next(p for p in section.paragraphs if p.element.find(f".//{HP}fieldBegin") is not None)
    if how == "insert_paragraphs":
        section.insert_paragraphs(len(section.paragraphs), [host.element])
    elif how == "insert_after":
        host.insert_after()
    else:
        host.copy_to(section.paragraphs[-1])


@pytest.mark.parametrize("sample", ["form_field_no_end_before.hwpx", "form_field_no_end_after.hwpx"])
@pytest.mark.parametrize("how", ["insert_paragraphs", "insert_after", "copy_to"])
def test_the_copy_of_a_field_with_no_end_has_its_own_id(sample: str, how: str) -> None:
    document = HwpxDocument.open(str(SAVED / sample))
    _copy(document, how)
    begins = [node for node in document.oxml.sections[0].element.iter(f"{HP}fieldBegin")
              if node.get("type") == "CLICK_HERE"]
    assert len(begins) == 2
    assert len({node.get("id") for node in begins}) == 2
    reopened = HwpxDocument.open(document.to_bytes())
    fields = reopened.fields.all
    assert len({field.field_id for field in fields}) == 2
    for field in fields:
        # each id names one field: it is refused as a field with no end, not as two fields of one id
        with pytest.raises(HwpxError) as excinfo:
            reopened.fields.fill("합성 값", field_id=field.field_id)
        assert excinfo.value.code == "field-end-missing"
