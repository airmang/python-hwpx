# SPDX-License-Identifier: Apache-2.0
"""Run and reduce real-document edit histories. See scripts/fuzz/README.md."""

from __future__ import annotations

import argparse
import hashlib
import json
import platform
import sys
from collections import Counter
from contextlib import ExitStack
from dataclasses import asdict, dataclass
from pathlib import Path

from hwpx import HwpxDocument
from hwpx.errors import HwpxValueError
from hwpx.tools.check import check

from .catalog import scenario_digest
from .edit_model import (
    BOOKMARK,
    FORM,
    MAX_STEPS,
    SOURCES,
    Inputs,
    InvalidPlan,
    Mismatch,
    Step,
    advance,
    generate,
    require,
    verify,
)
from .minimize import shortest_subsequence
from .runner import REPLAY_CLOCK

VERSION = "hwpx.edit-history.v1"
CASES = Path(__file__).resolve().parents[2] / "tests/fixtures/edit_histories"


@dataclass(frozen=True)
class Outcome:
    status: str
    signature: tuple[str, ...]
    index: int
    detail: str
    snapshot: bytes | None

    def summary(self):
        return {
            "status": self.status,
            "signature": self.signature,
            "step": self.index,
            "detail": self.detail,
            "sha256": hashlib.sha256(self.snapshot).hexdigest()
            if self.snapshot is not None
            else None,
        }


def _apply(doc, rows, step, inputs, seed):
    op, role, value = step.op, step.role, step.value
    ps = dict(zip(rows, doc.paragraphs, strict=True))
    if op in ("copy", "refuse"):
        path, index = SOURCES[value] if op == "copy" else (FORM, 2)
        with HwpxDocument.open(inputs.raw[path], seed=seed, now=REPLAY_CLOCK) as source:
            before = source.to_bytes()
            if op == "copy":
                source.paragraphs[index].copy_to(doc.paragraphs[-1])
            else:
                target = doc.to_bytes()
                try:
                    source.paragraphs[index].copy_to(doc.paragraphs[-1])
                except HwpxValueError as error:
                    require(
                        "refusal-code",
                        "form",
                        "document-merge-unsupported-reference",
                        error.code,
                    )
                else:
                    raise Mismatch(
                        "refusal", "form", "reject partial field", "accepted"
                    )
                require("rollback", "form", True, target == doc.to_bytes())
            require("source", path.name, True, before == source.to_bytes())
    elif op == "move":
        ps[role].move_after(ps[value])
    elif op == "replace":
        ps[role].text = value
    elif op == "insert-at-mark":
        paragraph = ps[role]
        offset = doc.refs.bookmarks[0].offset
        paragraph.text = paragraph.text[:offset] + value + paragraph.text[offset:]
    elif op == "swap":
        pictures = [key for key, row in rows.items() if row.image]
        doc.media.replace_picture(inputs.png, "png", index=pictures.index(role))
    elif op == "delete":
        if value == "batch":
            count = doc.sections[0].remove_paragraphs([ps[role]])
            require("removed-count", role, 1, count)
        else:
            ps[role].remove()
    elif op == "link":
        ps[role].add_hyperlink("#" + rows["mark"].mark, "이동")
    elif op == "cross":
        options = (
            {"content_type": "OBJECT_TYPE_CONTENTS", "hyperlink": True} if value else {}
        )
        doc.refs.add_cross_reference(rows["mark"].mark, paragraph=ps[role], **options)
    elif op == "rename":
        doc.refs.bookmarks[0].rename(value)
    else:
        raise InvalidPlan(step)


def replay(inputs, seed, steps):
    """Validate every dependency first, then run on fresh bytes, including a final save."""
    if not __debug__:
        raise RuntimeError("The shared XML checks require Python assertions")
    states = [inputs.base]
    for i, step in enumerate(steps, 1):
        try:
            states.append(advance(states[-1], step, inputs))
        except InvalidPlan:
            return Outcome("invalid", (), i, repr(step), None)

    data = None
    stage, role, index = "open", "base", 0
    try:
        with ExitStack() as stack:
            doc = stack.enter_context(
                HwpxDocument.open(inputs.raw[BOOKMARK], seed=seed, now=REPLAY_CLOCK)
            )
            opens = 0
            for index, step in enumerate((*steps, Step("finish")), 1):
                rows = states[index - 1]
                stage, role = step.op, step.role
                if stage not in ("save", "reopen", "finish"):
                    _apply(doc, rows, step, inputs, seed)
                    continue
                stage = "serialize"
                data = doc.to_bytes()
                stage = "xml"
                verify(data, rows)
                stage = "check"
                report = check(data)
                require("complete", "checks", True, report.complete)
                if not report.ok:
                    codes = sorted(
                        {
                            f.code
                            for f in report.findings
                            if f.level in {"content-loss", "cannot-open"}
                        }
                    )
                    raise Mismatch("structure", ",".join(codes), True, False)
                require(
                    "destinations",
                    "body",
                    [],
                    [
                        f.where
                        for f in report.findings
                        if f.code == "reference-target-missing"
                    ],
                )
                if step.op != "save":
                    stage = "open-saved"
                    doc.close()
                    opens += 1
                    doc = stack.enter_context(
                        HwpxDocument.open(data, seed=seed + opens, now=REPLAY_CLOCK)
                    )
                    require(
                        "reopened-text",
                        "body",
                        [r.text for r in rows.values()],
                        [p.text for p in doc.paragraphs],
                    )
                    require(
                        "reopened-memos",
                        "body",
                        sorted(r.memo for r in rows.values() if r.memo),
                        sorted(m.text for m in doc.notes.memos),
                    )
        return Outcome("pass", (), index, "", data)
    except Mismatch as error:
        return Outcome(
            "fail",
            (stage, error.rule, error.role),
            index,
            f"expected {error.expected!r}, got {error.actual!r}",
            data,
        )
    except Exception as error:  # noqa: BLE001 - A checker crash must be counted separately from a semantic mismatch.
        return Outcome(
            "error",
            (stage, role, type(error).__name__, str(getattr(error, "code", error))),
            index,
            str(error),
            data,
        )


def scenario(inputs, seed, steps):
    if type(seed) is not int or seed < 0:
        raise ValueError("invalid seed")
    if len(steps) > MAX_STEPS:
        raise ValueError("edit history exceeds search bound")
    plan = {
        "schemaVersion": VERSION,
        "seed": seed,
        "inputs": inputs.hashes,
        "operations": [asdict(step) for step in steps],
    }
    plan["scenarioDigest"] = scenario_digest(plan)
    return plan


def load_plan(inputs, path):
    plan = json.loads(path.read_text(encoding="utf-8"))
    steps = tuple(Step(**op) for op in plan["operations"])
    if plan != scenario(inputs, plan["seed"], steps):
        raise ValueError("scenario digest, schema or input hashes changed")
    return plan["seed"], steps


def _write(path, payload):
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


def reduce_failure(inputs, seed, steps, original, directory):
    """Only a valid replay with the same failure may be a witness."""
    if len(steps) > MAX_STEPS:
        raise ValueError("edit history exceeds search bound")
    counts = Counter()

    def matches(candidate):
        result = replay(inputs, seed, candidate)
        counts[result.status] += 1
        return (result.status, result.signature) == (
            original.status,
            original.signature,
        )

    if original.status not in ("fail", "error") or not matches(steps):
        return {"status": "unstable", "attempts": dict(counts)}
    try:
        minimal = shortest_subsequence(steps, matches)
    except ValueError:
        return {"status": "unstable", "attempts": dict(counts)}
    confirmed = replay(inputs, seed, minimal)
    if (confirmed.status, confirmed.signature) != (original.status, original.signature):
        return {"status": "unstable", "attempts": dict(counts)}
    witness = scenario(inputs, seed, minimal)
    _write(directory / "minimal.json", witness)
    if confirmed.snapshot is not None:
        (directory / "last-saved.hwpx").write_bytes(confirmed.snapshot)
    counts[confirmed.status] += 1
    return {
        "status": "shortest-subsequence",
        "length": len(minimal),
        "scenarioDigest": witness["scenarioDigest"],
        "attempts": dict(counts),
        "replay": confirmed.summary(),
    }


def promote(inputs, directory):
    """Import only a confirmed witness, never a snapshot or a generated filename from CI."""
    record = json.loads((directory / "result.json").read_text(encoding="utf-8"))
    reduction = record.get("reduction", {})
    if reduction.get("status") != "shortest-subsequence":
        raise ValueError("Expected a confirmed shortest subsequence")
    seed, original = load_plan(inputs, directory / "original.json")
    witness_seed, steps = load_plan(inputs, directory / "minimal.json")
    plan = scenario(inputs, seed, steps)
    remaining = iter(original)
    proof = reduction["replay"]
    if not (
        seed == witness_seed == record["seed"]
        and scenario(inputs, seed, original)["scenarioDigest"]
        == record["scenarioDigest"]
        and plan["scenarioDigest"] == reduction["scenarioDigest"]
        and len(steps) == reduction["length"]
        and all(step in remaining for step in steps)
        and record["status"] in ("fail", "error")
        and (record["status"], record["signature"])
        == (proof["status"], proof["signature"])
    ):
        raise ValueError("Failure evidence does not match the recorded plans")
    # Permit adding a red test or importing after a fix. Do not silently accept
    # a different failure, a missing prerequisite or intermittent behaviour.
    observed = set()
    for sequence in (original, steps, steps):
        result = replay(inputs, seed, sequence)
        observed.add((result.status, result.signature))
    if observed not in (
        {("pass", ())},
        {(record["status"], tuple(record["signature"]))},
    ):
        raise ValueError("The original and minimal case did not replay consistently")
    for path in sorted(CASES.glob("*.json")):
        if load_plan(inputs, path) == (seed, steps):
            return path
    path = CASES / (plan["scenarioDigest"] + ".json")
    with path.open("x", encoding="utf-8") as stream:
        stream.write(json.dumps(plan, ensure_ascii=False, indent=2) + "\n")
    return path


def run_case(inputs, plan, out, *, reduced=None):
    """Both pytest and the batch CLI keep the actual history and the reduced witness."""
    seed = plan["seed"]
    steps = tuple(Step(**op) for op in plan["operations"])
    result = replay(inputs, seed, steps)
    record = dict(seed=seed, scenarioDigest=plan["scenarioDigest"], **result.summary())
    if result.status != "pass":
        directory = out / f"seed-{seed}"
        directory.mkdir()
        _write(directory / "original.json", plan)
        if result.snapshot is not None:
            (directory / "original-last-saved.hwpx").write_bytes(result.snapshot)
        key = result.status, result.signature
        if reduced is not None and key in reduced:
            record["reduction"] = {
                "status": "same-signature",
                "exampleSeed": reduced[key],
            }
        else:
            _write(directory / "result.json", record)
            record["reduction"] = reduce_failure(inputs, seed, steps, result, directory)
            if (
                reduced is not None
                and record["reduction"]["status"] == "shortest-subsequence"
            ):
                reduced[key] = seed
        _write(directory / "result.json", record)
    return record


def run(inputs, start, count, out, *, reduce_once=False):
    if count < 1 or start < 0:
        raise ValueError("use a non-negative first seed and a positive count")
    out.mkdir(parents=True, exist_ok=False)
    plans = [
        scenario(inputs, seed, generate(seed)) for seed in range(start, start + count)
    ]
    _write(out / "plans.json", plans)
    reduced = {} if reduce_once else None
    results = [run_case(inputs, plan, out, reduced=reduced) for plan in plans]
    report = {
        "schemaVersion": VERSION,
        "python": platform.python_version(),
        "planned": count,
        "passed": sum(r["status"] == "pass" for r in results),
        "results": results,
    }
    _write(out / "report.json", report)
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    batch = commands.add_parser("run")
    batch.add_argument("--start", type=int, default=0)
    batch.add_argument("--count", type=int, default=12)
    batch.add_argument("--out", type=Path, required=True)
    batch.add_argument(
        "--reduce-once",
        action="store_true",
        help="Reduce one stable example of each failure signature",
    )
    register = commands.add_parser(
        "promote", help="Register a confirmed seed directory for pytest"
    )
    register.add_argument("directory", type=Path)
    single = commands.add_parser("replay")
    single.add_argument("plan", type=Path)
    single.add_argument("--output", type=Path)
    args = parser.parse_args(argv)
    inputs = Inputs()
    if args.command == "promote":
        print(promote(inputs, args.directory))
        return 0
    if args.command == "run":
        report = run(
            inputs, args.start, args.count, args.out, reduce_once=args.reduce_once
        )
        print(
            f"{report['passed']}/{report['planned']} passed. {args.out / 'report.json'}"
        )
        return int(report["passed"] != report["planned"])
    seed, steps = load_plan(inputs, args.plan)
    result = replay(inputs, seed, steps)
    if args.output and result.snapshot is not None:
        args.output.write_bytes(result.snapshot)
    print(json.dumps(result.summary(), ensure_ascii=False))
    return int(result.status != "pass")


if __name__ == "__main__":
    sys.exit(main())
