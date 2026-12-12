# SPDX-License-Identifier: Apache-2.0
"""Challenge the edit checks with one targeted engine defect per fresh process."""

from __future__ import annotations

import argparse
import hashlib
import importlib
import json
import os
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[2]
SUITES = (
    "tests/test_table_edit_invariants.py",
    "tests/test_reference_edit_invariants.py",
    "tests/test_structure_references.py",
    "tests/test_cross_document_invariants.py",
    "tests/test_reference_lifecycle.py",
)
SEEDS = (0, 1, 2, 3, 4, 57, 58)


@dataclass(frozen=True)
class Mutation:
    name: str
    module: str
    before: str
    after: str

    def apply(self, source: str) -> str:
        if source.count(self.before) != 1 or self.before == self.after:
            raise ValueError(f"{self.name}: expected one unique, nontrivial change")
        changed = source.replace(self.before, self.after)
        compile(changed, self.module, "exec")
        return changed


RANGE = "oxml._reference_text"
EDIT = "oxml._paragraph_text_edit"
MERGE = "tools.document_merge"
LINK = "oxml.hyperlink_form"

MUTATIONS = (
    Mutation("include-left-insertion", RANGE, "if a >= right:", "if a > right:"),
    Mutation("include-right-insertion", RANGE, "if b <= left:", "if b < left:"),
    Mutation(
        "shift-point-on-insertion",
        RANGE,
        "point = a if a <= left",
        "point = a if a < left",
    ),
    Mutation(
        "allow-entry-before-end", RANGE, "start < gap <= end", "start < gap < end"
    ),
    Mutation(
        "discard-partial-memo",
        RANGE,
        'if end in selected or kind == "MEMO":',
        "if end in selected:",
    ),
    Mutation(
        "leave-form-end",
        EDIT,
        "ends.extend(ends_to_remove(parent, elements))",
        "ends_to_remove(parent, elements)",
    ),
    Mutation("leak-image", EDIT, "remove_orphaned_images(section, images)", "pass"),
    Mutation(
        "accept-partial-form",
        MERGE,
        'raise _missing_reference("fieldEnd", key)',
        "continue",
    ),
    Mutation(
        "accept-foreign-bookmark",
        MERGE,
        'raise _missing_reference("bookmark", min(missing))',
        "pass",
    ),
    Mutation(
        "use-foreign-style",
        MERGE,
        'raise _missing_reference("style", old_id)',
        "continue",
    ),
    Mutation("duplicate-image", MERGE, "if signature in existing:", "if False:"),
    Mutation(
        "reuse-memo-number",
        MERGE,
        "_number_memo_field(node, number)",
        "_number_memo_field(node, 1)",
    ),
    Mutation(
        "lose-memo-command-shape", MERGE, "parts[1] = memo_shape[parts[1]]", "pass"
    ),
    Mutation(
        "keep-old-crossref",
        LINK,
        'param.text = "?" + new\n',
        'param.text = "?" + old\n',
    ),
    Mutation(
        "reset-crossref-options",
        LINK,
        'param.text = "?" + new + ";" + value[len(prefix):]',
        'param.text = "?" + new + (";6;0;0;0;" if param.get("name") == "Command" else ";")',
    ),
    Mutation(
        "append-options-to-path",
        LINK,
        'param.text = "?" + new + ";" + value[len(prefix):]',
        'param.text = "?" + new + ";6;0;0;0;"',
    ),
    Mutation(
        "drop-link-tip",
        LINK,
        "param.text = replacement + value[len(prefix):]",
        "param.text = replacement",
    ),
    Mutation(
        "stale-link-name",
        LINK,
        'field.set("name", "#" + new)',
        'field.set("name", "#" + old)',
    ),
    Mutation(
        "ignore-outline-link",
        LINK,
        'elif url.startswith("?#") and url[2:].isdigit():',
        "elif False:",
    ),
    Mutation(
        "ignore-master-pages",
        "tools.check",
        "holders = [*document.sections, *document.oxml.master_pages]",
        "holders = [*document.sections]",
    ),
)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write(path, value):
    path.write_text(
        json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


def worker(directory, module, expected):
    """Import from the private tree before pytest can change sys.path."""
    import pytest

    loaded = Path(importlib.import_module("hwpx." + module).__file__).resolve()
    target = directory / "hwpx" / Path(*module.split(".")).with_suffix(".py")
    if loaded != target or digest(loaded) != expected or not __debug__:
        raise RuntimeError("wrong engine or disabled assertions")

    from fuzz.edits import Inputs, generate, replay

    inputs = Inputs()
    histories = {
        str(seed): replay(inputs, seed, generate(seed)).summary() for seed in SEEDS
    }
    nodes = []
    executed = []
    failures = {}
    errors = {}

    class Results:
        def pytest_collection_finish(self, session):
            nodes.extend(item.nodeid for item in session.items)

        @pytest.hookimpl(tryfirst=True)
        def pytest_runtest_makereport(self, item, call):
            if call.when == "call":
                executed.append(item.nodeid)
            if call.excinfo is None:
                return
            exc = call.excinfo.value
            # A failed expectation (including pytest.raises) is evidence.
            # Unrelated exceptions and fixture failures never earn credit.
            bucket = (
                failures
                if call.when == "call"
                and isinstance(exc, (AssertionError, pytest.fail.Exception))
                and not Path(call.excinfo.traceback[-1].path).is_relative_to(
                    directory / "hwpx"
                )
                else errors
            )
            bucket[item.nodeid] = f"{type(exc).__name__}: {exc}"[:240]

    result = pytest.main(
        [
            "-o",
            "pythonpath=",
            "-p",
            "no:cacheprovider",
            "-q",
            "--tb=short",
            "-k",
            "not test_table_edit_invariants or memo or range_at_edges",
            *SUITES,
        ],
        plugins=[Results()],
    )
    if not nodes or nodes != executed or result != (1 if failures or errors else 0):
        raise RuntimeError(f"incomplete pytest run ({result})")
    write(
        directory / "result.json",
        {
            "nodes": nodes,
            "inputs": inputs.hashes,
            "histories": histories,
            "failures": failures,
            "errors": errors,
        },
    )


def classify(result, baseline):
    if baseline is not None and any(
        result[k] != baseline[k] for k in ("nodes", "inputs")
    ):
        return "error"
    histories = result["histories"]
    if set(histories) != set(map(str, SEEDS)):
        return "error"
    states = {s["status"] for s in histories.values()}
    if not states <= {"pass", "fail", "error"}:
        return "error"
    if result["failures"] or "fail" in states:
        return "killed"
    if result["errors"] or "error" in states:
        return "error"
    return "survived"


def measure(out, mutation, baseline):
    name = mutation.name if mutation else "baseline"
    module = mutation.module if mutation else RANGE
    record = {"name": name, "status": "error"}
    if mutation:
        record.update(asdict(mutation))
    with TemporaryDirectory(dir=out) as temp:
        directory = Path(temp)
        shutil.copytree(
            ROOT / "src/hwpx",
            directory / "hwpx",
            ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
        )
        path = directory / "hwpx" / Path(*module.split(".")).with_suffix(".py")
        record["original"] = digest(path)
        if mutation:
            try:
                changed = mutation.apply(path.read_text(encoding="utf-8"))
            except (ValueError, SyntaxError) as exc:
                return {**record, "reason": str(exc)}
            path.write_text(changed, encoding="utf-8")
        record["loaded"] = digest(path)
        env = dict(
            os.environ,
            PYTHONPATH=os.pathsep.join(map(str, (directory, ROOT / "scripts", ROOT))),
            PYTHONDONTWRITEBYTECODE="1",
            PYTEST_DISABLE_PLUGIN_AUTOLOAD="1",
            PYTEST_ADDOPTS="",
        )
        with (out / f"{name}.log").open("wb") as log:
            try:
                child = subprocess.run(
                    [
                        sys.executable,
                        __file__,
                        "--worker",
                        temp,
                        module,
                        record["loaded"],
                    ],
                    check=False,
                    cwd=ROOT,
                    env=env,
                    stdout=log,
                    stderr=subprocess.STDOUT,
                    timeout=120,
                )
            except subprocess.TimeoutExpired:
                return {**record, "reason": "timeout"}
        if child.returncode:
            return {**record, "reason": f"worker exited {child.returncode}"}
        result = json.loads((directory / "result.json").read_text(encoding="utf-8"))
        verdict = classify(result, baseline)
        if baseline is None:
            verdict = "clean" if verdict == "survived" else "error"
        elif verdict != "error":
            del result["nodes"], result["inputs"]
        return {**record, **result, "status": verdict}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--jobs", type=int, default=2)
    args = parser.parse_args()
    if args.jobs < 1:
        parser.error("jobs must be positive")
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    baseline = measure(out, None, None)
    report = {"baseline": baseline, "mutations": []}
    write(out / "report.json", report)
    if baseline["status"] != "clean":
        print("Baseline failed. See", out)
        return 1
    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        for record in pool.map(lambda m: measure(out, m, baseline), MUTATIONS):
            report["mutations"].append(record)
            print(record["name"], record["status"], flush=True)
            write(out / "report.json", report)
    killed = sum(m["status"] == "killed" for m in report["mutations"])
    print(f"{killed}/{len(MUTATIONS)} detected. Report in {out}")
    return int(killed != len(MUTATIONS))


if __name__ == "__main__":
    if sys.argv[1:2] == ["--worker"]:
        worker(Path(sys.argv[2]), *sys.argv[3:])
    else:
        sys.exit(main())
