# SPDX-License-Identifier: Apache-2.0
"""Time the first use of python-hwpx in a throwaway environment, phase by phase (#1094).

Every run makes a new virtual environment, installs the wheel and its dependencies, and starts a new
process that imports ``hwpx``, makes the small table of ``downstream_smoke.py``, saves it, opens it
again and checks the values. Installing from a local wheel folder and downloading from an index are
different things, so each result says which it was.

    # 1. gather the files once (network), then measure without one
    python -m pip download --dest wheels/old "python-hwpx==7.5.0"
    python -m pip wheel --wheel-dir wheels/new .
    python scripts/measure_first_use.py --wheels old=wheels/old --wheels new=wheels/new --runs 5 --out first-use.json

    # or with the download in it (pip's cache is off)
    python scripts/measure_first_use.py --index "released=python-hwpx==7.5.0" --runs 3

The JSON keeps every run, failed ones too with the phase that failed; ``summary`` holds the medians of
the runs that reached each phase, and how many of all runs did. It is a measurement, not a gate: the
exit status is 1 only when no run of some candidate finished. Synthetic content only. The files the
system already holds in memory are not dropped, so the first run of a series can be slower; runs of the
candidates alternate for that reason.
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

SMOKE = Path(__file__).resolve().with_name("downstream_smoke.py")
PHASES = ("install", "process", "import", "create", "save", "reopen")

#: Runs in the new environment with ``-I``. Nothing but the clock is imported before ``hwpx``, and every phase
#: is printed when it ends, so a failure leaves the earlier ones. The smoke's helpers load outside the timing.
PROBE = """
import sys, time
def done(phase, start):
    print("phase", phase, time.perf_counter() - start, flush=True)
start = time.perf_counter()
import hwpx
done("import", start)
import importlib.util
from importlib.metadata import version
from pathlib import Path
print("hwpx", version("python-hwpx"), Path(hwpx.__file__).resolve(), flush=True)
print("lxml", version("lxml"), "-", flush=True)
spec = importlib.util.spec_from_file_location("smoke", sys.argv[1])
smoke = importlib.util.module_from_spec(spec)
spec.loader.exec_module(smoke)
target = Path(sys.argv[2])
start = time.perf_counter()
doc = smoke.make_table()
done("create", start)
start = time.perf_counter()
doc.save(target)
done("save", start)
start = time.perf_counter()
smoke.check_table(target)
done("reopen", start)
"""


def _environment() -> dict[str, str]:
    kept = {name: value for name, value in os.environ.items() if not name.startswith(("PYTHON", "PIP_", "VIRTUAL_ENV"))}
    # The update notice may ask PyPI; it is not part of what is measured.
    return {**kept, "HWPX_NO_UPDATE_CHECK": "1", "PYTHONUTF8": "1", "PIP_DISABLE_PIP_VERSION_CHECK": "1"}


def _python_of(environment: Path) -> Path:
    return environment / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def _failure(phase: str, done: subprocess.CompletedProcess[str], hidden: list[str]) -> dict[str, str]:
    lines = [line for line in done.stderr.splitlines() if line.strip()]
    said = lines[-1] if lines else f"exit status {done.returncode}"
    for path in hidden:
        said = said.replace(path, "<path>")
    return {"phase": phase, "error": said[:300]}


def _probe(python: Path, work: Path, environment: dict[str, str]) -> dict[str, Any]:
    start = time.perf_counter()
    done = subprocess.run(
        [str(python), "-I", "-X", "utf8", "-c", PROBE, str(SMOKE), str(work / "first.hwpx")],
        cwd=work, env=environment, capture_output=True, text=True, encoding="utf-8",
    )
    whole = time.perf_counter() - start
    result: dict[str, Any] = {"seconds": {}, "versions": {}}
    for line in done.stdout.splitlines():
        kind, name, value = line.split(" ", 2)
        if kind == "phase":
            result["seconds"][name] = float(value)
        else:
            result["versions"]["python-hwpx" if kind == "hwpx" else kind] = name
            if kind == "hwpx" and not Path(value).is_relative_to(work.resolve()):
                raise RuntimeError("the measured hwpx is not the one that was installed")
    if done.returncode == 0:
        result["seconds"]["process"] = whole  # interpreter start to exit, the phases below included
    else:
        reached = [phase for phase in ("import", "create", "save", "reopen") if phase not in result["seconds"]]
        result["failed"] = _failure(reached[0] if reached else "process", done, [str(work), str(SMOKE.parent)])
    return result


def measure_once(install: list[str]) -> dict[str, Any]:
    """One run in a new environment; *install* is what ``pip install`` is given."""

    environment = _environment()
    with tempfile.TemporaryDirectory() as temp:
        work = Path(temp)
        subprocess.run([sys.executable, "-m", "venv", str(work / "venv")], check=True, env=environment)
        python = _python_of(work / "venv")
        start = time.perf_counter()
        done = subprocess.run(
            [str(python), "-m", "pip", "install", "--compile", "--no-cache-dir", "--only-binary", ":all:", *install],
            cwd=work, env=environment, capture_output=True, text=True, encoding="utf-8",
        )
        seconds = time.perf_counter() - start
        if done.returncode:
            hidden = [str(work), *(part for part in install if Path(part).is_absolute())]
            return {"seconds": {}, "versions": {}, "failed": _failure("install", done, hidden)}
        result = _probe(python, work, environment)
        result["seconds"] = {"install": seconds, **result["seconds"]}
        return result


def _candidate(value: str, *, folder: bool) -> dict[str, Any]:
    label, mark, source = value.partition("=")
    if not (label and mark and source):
        raise SystemExit(f"expected LABEL={'FOLDER' if folder else 'REQUIREMENT'}, got {value!r}")
    if not folder:
        return {"label": label, "installFrom": "index", "requirement": source, "install": [source]}
    root = Path(source).resolve()
    sizes = {path.name: path.stat().st_size for path in sorted(root.glob("*.whl"))}
    own = [name for name in sizes if name.startswith("python_hwpx-")]
    if len(own) != 1:
        raise SystemExit(f"{label}: the folder must hold exactly one python_hwpx wheel, found {len(own)}")
    return {
        "label": label,
        "installFrom": "local-wheels",
        "wheel": own[0],
        "wheelBytes": sizes[own[0]],
        "folderWheels": sizes,
        "folderWheelBytes": sum(sizes.values()),
        "install": ["--no-index", "--find-links", str(root), str(root / own[0])],
    }


def summarize(runs: list[dict[str, Any]]) -> dict[str, Any]:
    """The median of each phase over the runs that finished it, and the count out of **all** runs."""

    phases = {}
    for phase in PHASES:
        seconds = [run["seconds"][phase] for run in runs if phase in run["seconds"]]
        phases[phase] = {
            "medianSeconds": round(statistics.median(seconds), 4) if seconds else None,
            "finished": len(seconds),
            "runs": len(runs),
        }
    return {"phases": phases, "failedRuns": sum("failed" in run for run in runs)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--wheels", action="append", default=[], metavar="LABEL=FOLDER",
                        help="install from a folder with the wheel and its dependencies, no network (repeatable)")
    parser.add_argument("--index", action="append", default=[], metavar="LABEL=REQUIREMENT",
                        help="install from the package index, download included (repeatable)")
    parser.add_argument("--runs", type=int, default=5, help="new environments per candidate (default 5)")
    parser.add_argument("--out", type=Path, help="write the JSON here as well as a short table to the screen")
    args = parser.parse_args(argv)
    candidates = [_candidate(value, folder=True) for value in args.wheels]
    candidates += [_candidate(value, folder=False) for value in args.index]
    if not candidates or args.runs < 1:
        parser.error("give at least one --wheels or --index, and --runs of 1 or more")
    if len({item["label"] for item in candidates}) != len(candidates):
        parser.error("labels must differ")

    for item in candidates:
        item["runs"] = []
    for _ in range(args.runs):  # alternating, so that a machine that slows down slows all of them
        for item in candidates:
            item["runs"].append(measure_once(item["install"]))
    for item in candidates:
        del item["install"]  # holds local paths
        item["summary"] = summarize(item["runs"])

    report = {
        "schemaVersion": "python-hwpx.first-use/v1",
        "python": platform.python_version(),
        "implementation": platform.python_implementation(),
        "os": platform.system(),
        "osRelease": platform.release(),
        "architecture": platform.machine(),
        "conditions": {
            "environment": "a new venv per run", "pipCache": "off", "bytecode": "compiled by pip at install",
            "osFileCache": "not dropped", "updateNotice": "off",
        },
        "candidates": candidates,
    }
    if args.out:
        args.out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"{'phase':<10}" + "".join(f"{item['label']:>16}" for item in candidates))
    for phase in PHASES:
        cells = []
        for item in candidates:
            row = item["summary"]["phases"][phase]
            median = "-" if row["medianSeconds"] is None else f"{row['medianSeconds']:.3f}s"
            cells.append(f"{median} {row['finished']}/{row['runs']}")
        print(f"{phase:<10}" + "".join(f"{cell:>16}" for cell in cells))
    for item in candidates:
        for run in item["runs"]:
            if "failed" in run:
                print(f"{item['label']}: failed at {run['failed']['phase']}: {run['failed']['error']}", file=sys.stderr)
    return int(any(item["summary"]["failedRuns"] == args.runs for item in candidates))


if __name__ == "__main__":
    raise SystemExit(main())
