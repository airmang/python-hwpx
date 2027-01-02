# Release runbook

core (`python-hwpx`) ships on its own cadence, independent of `python-hwpx-
automation`'s three-state promotion machine (that runbook lives in the
automation repo: `docs/release-runbook.md` there). This document exists
because the 6.1.0 release train (2026-08-15) almost shipped a public version
regression: a 112-commit feature branch had forked from `main` *before* a
security patch (6.0.3, GHSA-8g8m-xpm4-wxvx) published independently on
`origin/main`, and nobody checked the remote until the tag was about to be
pushed. Had it shipped as-is, users upgrading from 6.0.3 to 6.1.0 would have
silently lost a published security fix — a worse regression than either
version alone. `git fetch` at the very start of release prep would have
caught it a day earlier, with a small merge instead of a near-miss.

**The same pattern repeated within hours, in the companion repo.** While
promoting `python-hwpx-automation`'s `currentPublic` coordinate to follow
core's 6.1.0, the push itself was rejected non-fast-forward: `origin/main`
had gained an unrelated CI commit since the local checkout was last synced.
This is not a core-specific risk — it recurs independently in every repo in
this three-repo ecosystem (core, automation, skill), and it recurs *within* a
single task, not only across sessions. §0 below applies to **all three
repos**, and at **two points**, not one.

## 0. Before anything else — and again right before push: check origin

**The first action of any release-prep task, and of any long-lived branch's
work session, is `git fetch origin` followed by a diff against the branch's
own base** — not the last step, not something the branch owner remembers to
do "eventually." A branch that forks and then lives for many commits (a
multi-cycle train, in this project's own vocabulary) is exactly the shape
that lets a fork-point drift unnoticed. **Do this in whichever of the three
repos (`python-hwpx`, `python-hwpx-automation`/`hwpx-mcp-server`,
`hwpx-skill`/`hwpx-plugins`) the task touches — each has its own independent
`origin/main` and drifts independently.**

```
git fetch origin
git log --oneline <branch>..origin/main
```

If that list is non-empty:

- **Read every commit**, not just the subject lines — a security release, a
  hygiene fix, or a coordinate change can hide behind an innocuous-looking
  subject.
- **Merge, do not rebase**, onto the feature branch (this project's own
  history convention — see the 2026-08-15 merge commit `2e87583` for the
  shape: resolve conflicts preserving both sides, verify with a defect-
  resurrection proof on anything security-relevant, re-run the full pre-tag
  checklist below on the merged tree before any tag).
- If any upstream commit is itself a release (a version bump + tag), the
  version coordinate for the branch's own release must still order correctly
  above it (semver comparison, not date) and the CHANGELOG must fold the
  upstream release's own entry in, not overwrite or omit it.

**Run the same check again immediately before pushing**, not only at task
start — the automation-repo incident above landed between those two points
within a single work session. A rejected non-fast-forward push is the
git-level guardrail when this second check is skipped, but relying on that
guardrail means discovering the drift only after preparing a push that then
has to be redone; checking first is strictly cheaper.

This applies at **cycle start**, not only at release-prep time — the earlier
a divergence is caught, the smaller the merge.

## Pre-tag checklist

Run all of these locally before any tag is pushed. This is the exact
sequence used for the 6.1.0 and 6.1.0-merge trains; skipping any single gate
locally while it still runs in CI is how a tag gets burned (see `CHANGELOG.md`
for the preserved-failed-tag record of trains that skipped one).

1. **Confirm the checkout.** `git rev-parse --abbrev-ref HEAD` and
   `git log --oneline -1` against the train's own branch — stale sibling
   worktrees in this workspace have produced wrong conclusions before.
2. **Origin check** (§0 above), merge if needed.
3. Both ruff gates: `ruff check --select E9,F .` (repo-wide) and
   `ruff check --select E4,E7,E9,F` against the specific scoped file list in
   `.github/workflows/release.yml`.
4. `python scripts/check_typing_generics_scope.py`.
5. `mypy` and `pyright --pythonpath <venv>/bin/python` — **both**, and pyright
   needs the explicit `--pythonpath` flag or it silently checks against the
   wrong interpreter and under-reports.
6. `python scripts/check_public_hygiene.py` — catches internal codename
   leakage and private-origin markers baked into committed `.hwpx` gold
   fixtures (real-Hancom-captured fixtures can carry the capturing machine's
   own username in `opf:metadata/lastsaveby`; scrub by rewriting only that
   ZIP member's bytes, never touch the fixture's structural content).
7. The three `--check` scripts: `scripts/error_code_census.py --check`,
   `scripts/coverage_ledger.py --check`, `scripts/editor_surface_inventory.py
   --check`, plus `scripts/sync_contract_docs.py --check`.
8. `python -m hwpx.capabilities --verify`.
9. Full test suite: `pytest -q --cov=hwpx --cov-report=term-missing
   --cov-fail-under=80`.
   Then the checks that take every fixture, which a pull request runs on a
   sample: `HWPX_EVERY_FIXTURE=1 pytest -q
   tests/test_engine_rules_over_every_fixture.py
   tests/test_fixes_that_had_no_test.py`. The `Every fixture` workflow runs
   the same command once a day; check that its last run on `main` passed.
10. **Record the size history.** `python scripts/size_ratchet.py` prints the
    working tree against the last recorded release, per subpackage, plus the
    `import hwpx` module count and time. Then `python scripts/size_ratchet.py
    --record <version>` appends this release to `docs/size-history.json`;
    commit it with the release. When core grew noticeably (a subpackage by a
    large share, or more modules loaded by `import hwpx`), say what grew and why
    in the release notes. If the module count dropped, tighten
    `tests/data/import_breadth.json` with `--lower-bound`.
11. Local build + install smoke: `python -m build`, `twine check dist/*`,
    then install the built wheel into a throwaway venv (`uv venv` / `uv pip
    install`) and exercise a real round trip (author something, save, reopen)
    plus an import of anything the train specifically changed — this is the
    closest local proxy to the actual PyPI artifact users will get, and has
    caught issues neither the source-tree test suite nor `twine check` alone
    would.
12. **Time the first use** against the last public version, from wheels already
    on disk (the script's docstring has the commands that gather them):
    `python scripts/measure_first_use.py --wheels last=wheels/old --wheels
    new=wheels/new --runs 7 --out first-use.json`. It is not a gate: compare the
    two columns on the same machine, and if a phase clearly grew, find out why
    and say so in the release notes. Times from different machines do not
    compare. Baseline, medians of 7 new environments each (Linux x86_64, CPython
    3.13.18, lxml 6.2.1, 2027-01-02):

    | phase | 7.5.0 from PyPI | `main` after it |
    |---|---|---|
    | install from local wheels | 1.134 s | 1.138 s |
    | whole first process | 0.288 s | 0.290 s |
    | `import hwpx` | 0.158 s | 0.160 s |
    | create, fill a 2×2 table | 0.014 s | 0.014 s |
    | save | 0.052 s | 0.053 s |
    | reopen and check | 0.003 s | 0.003 s |

    The wheel was 1,926,430 and 1,938,872 bytes; with lxml 7,187,678 and
    7,200,120. Windows and macOS have no baseline yet.

## Cross-repo coordinate propagation (when this train touches automation/skill)

If core's version moves, decide — do not assume — whether `python-hwpx-
automation`'s `MIN_PYTHON_HWPX` floor and `hwpx-skill`'s pinned core version
need to move too. Both questions are answered by *reading the actual gate
code*, not by the field names:

- automation's skew check (`quality.py`) is a strict `<` comparison against
  the floor — a newer core satisfies an unmoved floor without triggering
  anything.
- automation's `identity.json` also carries `releaseState.candidate` /
  `currentPublic.pythonHwpx`, which is a *separate* concept from the floor:
  it is "the currently externally-observed installable coordinate," and it
  legitimately advances on a core-only train even when automation's own
  version does not move (`scripts/release_coordinates.py`'s own docstring in
  the automation repo documents two such precedents). Whether to promote it
  is a judgment call informed by that module, not a mechanical copy.
- skill's core-version pin is derived from automation's own synced floor
  (`tests/test_tool_contract_sync.py`'s hard-link assertion in the skill
  repo), not from core's latest release directly — it only moves when
  automation's floor moves.

Whichever way the judgment lands, state the reasoning and the file:line
evidence in the commit message, not just the conclusion.

**Each repo's test suite needs its own environment, not core's.** Running
automation's suite without `HWPX_ORACLE_STRUCTURAL_ONLY=1` wakes a live
Hancom-oracle code path that fails outside a properly permissioned macOS GUI
session — a run without it produced 12 unrelated-looking failures that
vanished under the correct environment (1481/1485 passed, 0 failed). Confirm
a suspicious failure is real by reproducing it with the repo's own documented
local-test invocation before reporting it as a regression, not by assuming a
bare `pytest -q` is equivalent everywhere.
