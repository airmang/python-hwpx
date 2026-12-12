# SPDX-License-Identifier: Apache-2.0
"""Probe the frozen public sample from the core checkout. Keep source documents outside git."""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import sys
import time
import warnings
from collections import Counter
from contextlib import ExitStack
from datetime import datetime
from pathlib import Path
from urllib.request import urlopen
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from hwpx import HwpxDocument
from hwpx.tools.check import check

MANIFEST = (
    Path(__file__).resolve().parents[2]
    / "tests/fixtures/public_document_corpus/baseline-edit-v1.json"
)
SECTION = "Contents/section0.xml"
CLOCK = datetime(2026, 12, 12, 9)
ROUTES = ("noop", "direct", "preview", "reopen")
MARKERS = ("가", "나")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def parts(data):
    with ZipFile(io.BytesIO(data)) as z:
        names = z.namelist()
        assert len(set(names)) == len(names), "duplicate ZIP member"
        return {n: sha(z.read(n)) for n in names}, z.read(SECTION)


def simple(p):
    runs = p.findall("./{*}run")
    if len(runs) != 1 or [
        n for n in p if not n.tag.endswith(("}run", "}linesegarray"))
    ]:
        return False
    children = list(runs[0])
    return (
        len(children) == 1
        and children[0].tag.endswith("}t")
        and not len(children[0])
        and bool((children[0].text or "").strip())
    )


def targets(root):
    body, cells = [], []
    for i, p in enumerate(root.findall("./{*}p")):
        if simple(p):
            body.append([i])
        for j, t in enumerate(p.findall("./{*}run/{*}tbl")):
            for c in t.findall("./{*}tr/{*}tc"):
                a = c.find("./{*}cellAddr")
                for k, cp in enumerate(c.findall("./{*}subList/{*}p")):
                    if simple(cp):
                        cells.append(
                            [i, j, int(a.get("rowAddr")), int(a.get("colAddr")), k]
                        )
    return [body[0], cells[0]] if body and cells else (body or cells)[:2]


def xml_paragraph(root, key):
    p = root.findall("./{*}p")[key[0]]
    if len(key) == 1:
        return p
    t = p.findall("./{*}run/{*}tbl")[key[1]]
    matches = [
        c
        for c in t.findall("./{*}tr/{*}tc")
        if (a := c.find("./{*}cellAddr")) is not None
        and [int(a.get("rowAddr")), int(a.get("colAddr"))] == key[2:4]
    ]
    assert len(matches) == 1, "ambiguous cell"
    return matches[0].findall("./{*}subList/{*}p")[key[4]]


def api_paragraph(doc, key):
    p = doc.sections[0].paragraphs[key[0]]
    if len(key) == 1:
        return p
    return p.tables[key[1]].cell(*key[2:4]).paragraphs[key[4]]


def inspect(data):
    report = check(data)
    findings = sorted(
        (
            f.level,
            f.code,
            f.part or "",
            json.dumps(f.where, ensure_ascii=False, sort_keys=True),
        )
        for f in report.findings
    )
    return {
        "complete": report.complete,
        "ok": report.ok,
        "codes": dict(Counter(f[1] for f in findings)),
        "identities": sha(json.dumps(findings).encode()),
    }


def open_doc(data):
    return HwpxDocument.open(data, seed=89, now=CLOCK)


def compare(record, data, previous, expected, active, receipt):
    members, section = parts(data)
    root = ET.fromstring(section)
    failures = record["issues"]
    changed = sorted(
        k for k in previous.keys() | members.keys() if previous.get(k) != members.get(k)
    )
    record.update(sha256=sha(data), changed=changed, section=sha(section))
    if receipt is not None:
        record["reported"] = sorted(p.path for p in receipt.changed_parts)
        if changed != record["reported"]:
            failures.append("receipt")
    if changed != ([SECTION] if active else []):
        failures.append("part-scope")
    if active:
        before = ET.fromstring(expected)
        for key, value in active:
            a = xml_paragraph(before, key)
            b = xml_paragraph(root, key)
            a.find("./{*}run/{*}t").text = value
            if not simple(b) or b.find("./{*}run/{*}t").text != value:
                failures.append("requested-text")
            for p in (a, xml_paragraph(before, key[:1])):
                for cache in p.findall("./{*}linesegarray"):
                    p.remove(cache)
            for p in (b, xml_paragraph(root, key[:1])):
                if p.find("./{*}linesegarray") is not None:
                    failures.append("layout-cache")
        if ET.tostring(before) != ET.tostring(root):
            failures.append("xml")
            record["firstDiff"] = next(
                (
                    [i, x.tag.split("}")[-1], y.tag.split("}")[-1]]
                    for i, (x, y) in enumerate(zip(before.iter(), root.iter()))
                    if (x.tag, x.attrib, x.text, x.tail)
                    != (y.tag, y.attrib, y.text, y.tail)
                ),
                None,
            )
    with open_doc(data) as saved:
        for key, value in active:
            if api_paragraph(saved, key).text != value:
                failures.append("reopened-text")
    return members


def run_route(row, data, section, initial, plan, route):
    result = {"route": route, "issues": []}
    row["cases"].append(result)
    previous = initial
    try:
        with ExitStack() as stack:
            doc = stack.enter_context(open_doc(data))
            for i, (key, value) in enumerate(plan):
                p = api_paragraph(doc, key)
                assert p.text == value[:-1], "source reader"
                p.text = value
                if i == 0 and route in ("preview", "reopen"):
                    mid = doc.to_bytes(mode="patch")
                    snap = {"issues": []}
                    result["middle"] = snap
                    previous = compare(snap, mid, previous, section, plan[:1], None)
                    if snap["issues"]:
                        result["issues"].append("intermediate")
                    if route == "reopen":
                        doc = stack.enter_context(open_doc(mid))
            out = io.BytesIO()
            receipt = doc.save(out, mode="patch")
            output = out.getvalue()
        compare(result, output, previous, section, plan, receipt)
        result["check"] = inspect(output)
        if not result["check"]["complete"] or result["check"] != row["check"]:
            result["issues"].append("diagnostics")
    except Exception as exc:  # noqa: BLE001 - keep exercising the other routes.
        result["issues"].append("error")
        result["exception"] = [
            type(exc).__name__,
            str(getattr(exc, "code", ""))[:180],
        ]


def probe(row, data):
    initial, section = parts(data)
    root = ET.fromstring(section)
    keys = targets(root)
    plan = [
        (k, xml_paragraph(root, k).find("./{*}run/{*}t").text + m)
        for k, m in zip(keys, MARKERS)
    ]
    row.update(
        targets=keys,
        counts=dict(
            Counter(
                e.tag.split("}")[-1]
                for e in root.iter()
                if e.tag.endswith(
                    ("}tbl", "}pic", "}fieldBegin", "}bookmark", "}equation", "}tc")
                )
            )
        ),
        check=inspect(data),
    )
    for route in ROUTES:
        if route != "noop" and len(plan) != 2:
            row["cases"].append({"route": route, "issues": ["not-exercised"]})
            continue
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            run_route(
                row, data, section, initial, [] if route == "noop" else plan, route
            )
            row["cases"][-1]["warnings"] = dict(
                Counter(w.category.__name__ for w in caught)
            )
    if len({r.get("sha256") for r in row["cases"][1:]}) != 1:
        row["issues"].append("order-dependence")
    if not row["check"]["complete"] or not row["check"]["ok"]:
        row["issues"].append("source-diagnostics")


def corpus(raw):
    items = json.loads(raw)
    if (
        len(items) != 19
        or len({i["id"] for i in items}) != 19
        or len({i["sha256"] for i in items}) != 19
        or any(
            not i["id"].isascii()
            or not i["id"].isdigit()
            or not 0 < i["bytes"] <= 100_000_000
            for i in items
        )
    ):
        raise ValueError("Incomplete or invalid public corpus")
    return items


def source(item, inputs):
    if inputs is not None:
        data = (inputs / (item["id"] + ".hwpx")).read_bytes()
    else:
        url = f"https://www.korea.kr/common/download.do?fileId={item['id']}&tblKey=GMN"
        for attempt in range(3):
            try:
                with urlopen(url, timeout=45) as stream:
                    data = stream.read(item["bytes"] + 1)
                break
            except OSError:
                if attempt == 2:
                    raise
                time.sleep(2**attempt)
    if len(data) != item["bytes"] or sha(data) != item["sha256"]:
        raise ValueError("Input size or hash changed")
    return data


def evaluate(item, inputs):
    row = {"id": item["id"], "sha256": item["sha256"], "issues": [], "cases": []}
    stage = "input-error"
    try:
        data = source(item, inputs)
        stage = "probe-error"
        probe(row, data)
    except Exception as exc:  # noqa: BLE001 - report a failed input and continue with the corpus.
        row["issues"].append(stage)
        row["exception"] = type(exc).__name__
    row["pass"] = (
        not row["issues"]
        and [c["route"] for c in row["cases"]] == list(ROUTES)
        and not any(c["issues"] for c in row["cases"])
    )
    return row


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--inputs", type=Path, help="Offline directory of <id>.hwpx files"
    )
    parser.add_argument("--id", help="Replay one pinned document")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    if not __debug__:
        raise RuntimeError("Assertions required")
    raw = MANIFEST.read_bytes()
    items = corpus(raw)
    if args.id is not None:
        items = [item for item in items if item["id"] == args.id]
        if not items:
            parser.error("Unknown document id")
    args.out.mkdir(parents=True, exist_ok=False)
    report = {"manifest": sha(raw), "planned": len(items), "passed": 0, "results": []}
    for item in items:
        row = evaluate(item, args.inputs)
        report["results"].append(row)
        report["passed"] += int(row["pass"])
        print(
            row["id"],
            "pass" if row["pass"] else (row["issues"] or "route failure"),
            flush=True,
        )
        (args.out / "report.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
    print(f"{report['passed']}/{report['planned']} passed.")
    return int(report["passed"] != report["planned"])


if __name__ == "__main__":
    sys.exit(main())
