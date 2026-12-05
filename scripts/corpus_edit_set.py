"""Offline part of the 2026-12 corpus measurement, run with the python-hwpx under test.

    python -X utf8 scripts/corpus_edit_set.py <list.txt> <out_dir>

For every input .hwpx in the list (one path per line):
  noedit   open() then to_bytes() with the defaults; is the result the same file, byte for byte?
  edit     open(), replace one word (first run of 2+ Hangul syllables, else 2+ letters/digits) with a made-up
           word of the same length (limit=1, everywhere=True), to_bytes(mode="patch", fallback="error").
           The edited file goes to <out_dir>/edited/<name>; Hangul opens it in a later step.
  estimate hwpx.layout.pages.estimate_pages(original bytes): pages and whether it declined.

Writes <out_dir>/edit.jsonl (resumable). No document text is recorded: only lengths, counts and codes.
"""
from __future__ import annotations

import json
import re
import sys
import time
from pathlib import Path

import hwpx
from hwpx import HwpxDocument

files = [Path(x.strip()) for x in Path(sys.argv[1]).read_text(encoding="utf-8-sig").splitlines() if x.strip()]
out = Path(sys.argv[2])
(out / "edited").mkdir(parents=True, exist_ok=True)
prog = out / "edit.jsonl"
done = {json.loads(x)["name"] for x in prog.read_text(encoding="utf-8").splitlines() if x.strip()} if prog.exists() else set()

try:
    from hwpx.layout.pages import estimate_pages
except Exception:  # noqa: BLE001
    estimate_pages = None

HANGUL = re.compile(r"[가-힣]{2,}")
WORD = re.compile(r"[A-Za-z0-9]{2,}")


def made_up(word: str) -> str:
    if HANGUL.fullmatch(word):
        return "".join("나" if ch == "가" else "가" for ch in word)
    return "".join(("1" if ch == "0" else "0") if ch.isdigit() else ("y" if ch == "x" else "x") for ch in word)


def pick(doc: HwpxDocument) -> str | None:
    for pattern in (HANGUL, WORD):
        for place in doc.text.iter_paragraphs():  # body, cells, text boxes, headers, notes
            text = place.paragraph.text or ""
            m = pattern.search(text)
            if m:
                return m.group(0)
    return None


def err(ex: BaseException) -> str:
    code = getattr(ex, "code", None)
    return f"{type(ex).__name__}{'[' + str(code) + ']' if code else ''}: {str(ex)[:160]}"


for f in files:
    if f.name in done:
        continue
    rec: dict = {"name": f.name, "set": f.name.split("-")[0]}
    data = f.read_bytes()
    t0 = time.perf_counter()
    try:
        doc = HwpxDocument.open(str(f))
        again = doc.to_bytes()
        rec["noedit_same"] = again == data
    except Exception as ex:  # noqa: BLE001
        rec["noedit_error"] = err(ex)
    rec["noedit_s"] = round(time.perf_counter() - t0, 3)
    t0 = time.perf_counter()
    try:
        doc = HwpxDocument.open(str(f))
        word = pick(doc)
        if word is None:
            rec["edit"] = "no_word"
        else:
            n = doc.text.replace(word, made_up(word), limit=1, everywhere=True)
            rec["word_len"] = len(word)
            rec["replaced"] = n
            if n != 1:
                rec["edit"] = "not_replaced"
            else:
                payload = doc.to_bytes(mode="patch", fallback="error")
                (out / "edited" / f.name).write_bytes(payload)
                rec["edit"] = "saved"
    except Exception as ex:  # noqa: BLE001
        rec["edit"] = "refused" if getattr(ex, "code", None) else "error"
        rec["edit_error"] = err(ex)
    rec["edit_s"] = round(time.perf_counter() - t0, 3)
    if estimate_pages is not None:
        try:
            est = estimate_pages(data)
            rec["est_pages"] = est.pages
            rec["est_unsupported"] = bool(est.unsupported)
        except Exception as ex:  # noqa: BLE001
            rec["est_error"] = err(ex)
    with open(prog, "a", encoding="utf-8") as fp:
        fp.write(json.dumps(rec, ensure_ascii=False) + "\n")
print("python-hwpx", hwpx.__version__, "done", len(files))
