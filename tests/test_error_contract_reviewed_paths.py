# SPDX-License-Identifier: Apache-2.0
"""Public paths that raised a bare ``ValueError`` now carry a code (still a ``ValueError``)."""

from __future__ import annotations

import pytest

from hwpx import HwpxDocument
from hwpx.errors import ERROR_CODES, HwpxError


def test_merging_from_inside_a_merged_cell_is_a_coded_value_error() -> None:
    with HwpxDocument.new() as doc:
        table = doc.add_table(3, 3)
        table.merge_cells(0, 0, 1, 1)
        with pytest.raises(ValueError) as caught:
            table.merge_cells(1, 1, 2, 2)
        assert isinstance(caught.value, HwpxError)
        assert caught.value.code == "table-merge-range-invalid" and caught.value.code in ERROR_CODES
        assert caught.value.context["merged_cell_at"] == [0, 0]


def test_merging_across_part_of_a_merged_cell_is_a_coded_value_error() -> None:
    with HwpxDocument.new() as doc:
        table = doc.add_table(3, 3)
        table.merge_cells(1, 1, 2, 2)
        with pytest.raises(ValueError) as caught:
            table.merge_cells(0, 0, 1, 1)
        assert isinstance(caught.value, HwpxError)
        assert caught.value.code == "table-merge-range-invalid"
        assert caught.value.context["merged_cell_at"] == [1, 1]


def test_a_document_without_a_header_part_refuses_run_styles_with_a_code() -> None:
    with HwpxDocument.new() as doc:
        root = doc._root
        root._headers.clear()
        for call in (
            lambda: root.ensure_run_style(bold=True),
            lambda: root.ensure_numbering(kind="NUMBER"),
            lambda: root.add_track_change("Insert"),
        ):
            with pytest.raises(ValueError) as caught:
                call()
            assert isinstance(caught.value, HwpxError)
            assert caught.value.code == "document-header-missing"
