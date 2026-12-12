# Replaying compound edits

Run from the repository root with the core test dependencies installed. This
mode uses HWPX samples from Hancom and hwpxlib. Only the older document
builder mode needs the automation package.

```sh
python -m pytest -q tests/test_fuzz_edits.py
PYTHONPATH=src:. python -m scripts.fuzz.edits run --start 0 --count 256 --out build/edit-run
PYTHONPATH=src:. python -m scripts.fuzz.edits replay tests/fixtures/edit_histories/renamed-bookmark.json
```

Use a fresh output directory for each run. The runner records the plans in
`plans.json` before editing, then records one result per seed in `report.json`.
The exit code is nonzero if any history fails, is invalid or raises an error.
Each replay starts from the original fixture bytes with a fixed clock and
seeded IDs. A digest covers the schema, seed, input hashes and operations.
Changing the input files or modifying a recorded plan invalidates the replay.

Each generated history interleaves nine or ten operations. It includes copying an
external paragraph, moving, replacing and deleting content, saving and
continuing, and saving and reopening. The four families exercise bookmarks
and cross references, shared pictures, memo selections, and tables with
equations. Histories with `seed % 8 == 4` also insert text at
a bookmark and rename it after creating a clickable contents reference.
Previously recorded plans replay their stored operations. Some plans also
try to copy half of a spanning form. That call must
refuse with the expected code and leave the document unchanged.

The independent model predicts paragraph order and content by role. At save
boundaries the runner inspects the serialized XML and binary parts, runs the
structural checks, and compares expected and observed values. It also reads
the reopened document. The final save and reopen always run, even for an
empty history. They are outside the count of removable operations. Rendering
and visual comparison are separate checks.

## Reproducing a failure

Under `seed-N/`, keep `original.json` and `result.json`. When the failure is
repeatable, `minimal.json` is a shortest valid subsequence in the original
order. Replay it from any checkout containing the same fixtures and runner.

```sh
PYTHONPATH=src:. python -m scripts.fuzz.edits replay build/edit-run/seed-0/minimal.json --output build/replayed.hwpx
```

The example path assumes seed 0 failed. The optional output and the files
`original-last-saved.hwpx` and `last-saved.hwpx` contain the most recent
successful serialization, which can precede a failed edit. There is no
snapshot if the failure preceded the first checkpoint. Use the JSON plan
to reproduce the failure. The CLI returns success once the bug is fixed.

Reduction tries subsequences in increasing length, including the empty
sequence. Removing a prerequisite invalidates that candidate. A different
failure cannot replace the original signature. A semantic failure matches
on the observation stage, rule and role. Exceptions match on stage, role,
type and code or message. The runner repeats the original and confirms the
shortest witness on fresh input. If either check disagrees, the result is
`unstable` and no minimal plan is emitted. The limit is ten operations
(1,024 subsequences). This searches for the fewest operations with fixed
arguments and inputs. It does not shrink XML, strings or the source file.

For a confirmed regression, copy the reduced plan to
`tests/fixtures/edit_histories/` and register it in
`test_regressions_extracted_from_old_engines`. The regular pytest run also
executes seven generated histories. On failure it prints the reduced plan, or
the original if the failure could not be confirmed.

To cover another operation, add its prerequisites and prediction in
`edit_model.advance`, its public API call in `edits._apply`, and a chain in
`edit_model.generate`. Extend the saved-data checks and include a negative
control for any new preservation rule.

## Testing the checks with engine mutations

Run this slower experiment explicitly. Use a fresh output directory.

```sh
PYTHONPATH=src:. python -m scripts.fuzz.mutations --out build/edit-mutations --jobs 4
```

The runner tests a clean copy first. Each worker then copies the engine,
changes one expression, compiles the module and checks the path and SHA-256
of the module it imports. It runs the seven generated histories once each
without reduction, plus the reference, transfer, lifecycle and structure
tests and the memo and range cases from the table suite. The regular pytest
run checks the mutation catalogue and scoring rules without launching this
campaign. When moving engine code, update any stale mutation sites.

Read `report.json` alongside the per-mutation pytest logs. The report records
the baseline node IDs, history input hashes, each source change, failing
expectations, other exceptions and per-seed outcomes. A mutation is
`killed` when a test expectation fails or a history reports a semantic
mismatch. An unexpected exception alone earns no credit. If another test
also raises, it remains visible under `errors`. A clean run with the defect
is `survived`. Check whether the changed branch was exercised and whether
its effect was observable before interpreting a survivor. Worker failures,
timeouts, stale edits and mismatched inputs or tests invalidate the result.
The process exits nonzero for a failed baseline or any mutation without a
confirmed detection. These results describe only the listed defects and
samples. They cannot establish overall engine correctness or rendering fidelity.
