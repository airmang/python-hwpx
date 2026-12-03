# -*- coding: utf-8 -*-
"""Make a set of synthetic documents with the public python-hwpx API, one feature each.

    python scripts/hangul_open_set.py <out_dir>

Run with the python-hwpx under test on PYTHONPATH. Writes <out_dir>/<case>.hwpx and
<out_dir>/manifest.json ({"version", "cases": [{"case", "file"|"error"}]}). Made-up text only.
"""
from __future__ import annotations

import json
import struct
import sys
import traceback
import zlib
from pathlib import Path

import hwpx
from hwpx import HwpxDocument

out = Path(sys.argv[1])
out.mkdir(parents=True, exist_ok=True)


def png(width: int = 8, height: int = 8) -> bytes:
    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)

    raw = b"".join(b"\x00" + b"\x80\x40\x20" * width for _ in range(height))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))


CASES = {}


def case(fn):
    CASES[fn.__name__] = fn
    return fn


@case
def blank(doc):
    pass


@case
def paragraphs_and_headings(doc):
    doc.add_heading("첫째 장 합성 제목", level=1)
    doc.add_paragraph("합성 본문 문단입니다. 줄이 넘어가도록 조금 길게 씁니다. " * 4)
    doc.add_heading("둘째 절 합성 제목", level=2)
    for i in range(1, 6):
        doc.add_paragraph(f"{i}번째 합성 문단입니다.")


@case
def many_pages(doc):
    for i in range(1, 160):
        doc.add_paragraph(f"{i}번째 합성 문단입니다. 쪽을 여러 장 넘기려고 같은 문장을 되풀이합니다. " * 2)


@case
def table(doc):
    doc.add_paragraph("합성 표")
    table = doc.add_table(4, 3)
    for r in range(4):
        for c in range(3):
            table.cell(r, c).text = f"칸 {r}-{c}"


@case
def table_merged(doc):
    doc.add_paragraph("합친 칸이 있는 합성 표")
    table = doc.add_table(3, 3)
    table.cell(0, 0).text = "합친 머리"
    table.merge_cells(0, 0, 0, 2)
    table.cell(1, 0).text = "왼쪽"


@case
def picture(doc):
    doc.add_paragraph("합성 그림")
    doc.add_picture(png(), "png", width_mm=30, height_mm=30)


@case
def equation(doc):
    from hwpx.equation import latex_to_eqedit

    doc.add_paragraph("합성 수식")
    doc.shapes.add_equation(latex_to_eqedit(r"\frac{a+b}{2} = \sqrt{x^2 + 1}"))


@case
def footnote_endnote(doc):
    doc.add_paragraph("각주와 미주가 붙는 합성 문단입니다.")
    doc.notes.add_footnote("합성 각주입니다.", paragraph=-1)
    doc.notes.add_endnote("합성 미주입니다.", paragraph=-1)


@case
def memo(doc):
    doc.add_paragraph("메모가 붙는 합성 문단입니다.")
    doc.notes.add_memo("합성 메모입니다.", paragraph=-1)


@case
def header_footer_page_number(doc):
    doc.page.set_header(text="합성 머리말")
    doc.page.set_footer(text="합성 꼬리말")
    doc.page.set_page_number()
    for i in range(1, 60):
        doc.add_paragraph(f"{i}번째 합성 문단입니다. " * 3)


@case
def two_columns(doc):
    doc.page.set_columns(2)
    for i in range(1, 30):
        doc.add_paragraph(f"{i}번째 2단 합성 문단입니다. " * 2)


@case
def check_box(doc):
    doc.add_paragraph("확인란이 있는 합성 문단")
    doc.fields.add_check_box("동의함", checked=True, paragraph=-1)


@case
def table_of_contents(doc):
    doc.add_heading("합성 1장", level=1)
    doc.add_paragraph("본문", style="본문")
    doc.add_heading("합성 2장", level=1)
    doc.refs.add_table_of_contents()


@case
def table_of_contents_with_lists(doc):
    doc.add_heading("합성 1장", level=1)
    doc.add_paragraph("본문", style="본문")
    doc.add_table(2, 2)
    doc.add_heading("합성 2장", level=1)
    doc.refs.add_table_of_contents(lists=("headings", "tables"))


manifest = {"version": hwpx.__version__, "cases": []}
for name, fn in CASES.items():
    record = {"case": name}
    try:
        doc = HwpxDocument.new()
        fn(doc)
        target = out / f"{name}.hwpx"
        doc.save(target)
        HwpxDocument.open(target)  # reopens in the engine itself
        record["file"] = target.name
    except Exception as exc:  # recorded, not hidden
        record["error"] = f"{type(exc).__name__}: {exc}"
        record["trace"] = traceback.format_exc().splitlines()[-3:]
    manifest["cases"].append(record)
    print(name, record.get("file") or record["error"], flush=True)
(out / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
