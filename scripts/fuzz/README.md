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

To register a confirmed failure, unpack the JSON artifact and run the
following command with the directory containing `result.json`,
`original.json` and `minimal.json`.

```sh
python -m scripts.fuzz.edits promote build/edit-run/seed-0
python -m pytest -q tests/test_fuzz_edits.py
```

The importer checks the two plans, the input hashes, the recorded failure and
the order of operations. It replays the original and repeats the reduced case.
Both must reproduce the recorded failure or both must now pass. Review and
commit the resulting JSON with the fix. Importing the same case twice reuses
the existing file. Pytest discovers every JSON plan in
`tests/fixtures/edit_histories/` and runs seven generated histories as well.

The three plans added from mutation testing cover insertion at a bookmark
(`f9514cb2`), a clickable contents reference after a rename (`3a78268a`) and
an internal link after a rename (`0ef337ef`). The prefixes identify plan files.

With `run --reduce-once`, the first reproducible example of each signature
supplies the reduced plan. Other failing seeds still have their original plan
and a result pointing to that example. Run a single seed with
`--start N --count 1` to reduce it separately. A shared signature can have
several causes.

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

## Continuous regression checks

The `edit-regressions` job runs on pull requests and merge groups alongside
the full test matrix. Every change exercises the saved and generated histories,
mutation catalogue, corpus runner on a Hancom fixture and CI selection rules.
A diff against the base commit adds tests for tables, references, document
transfer or saving. Renames count as deletion and addition. Unknown paths,
shared code, an empty diff and an unavailable base run all four groups.
Documentation-only changes keep the common tests. The selection and JUnit
results go into the `edit-pr` artifact.

Run from an editable installation with the test extra. Omit `--base` for all
groups. The comparison ends at HEAD and excludes uncommitted changes.

```sh
python -m scripts.fuzz.ci --base HEAD~1 --out build/edit-pr
python -m scripts.fuzz.public_documents --out build/public-edit
python -m scripts.fuzz.public_documents --inputs /path/to/cache --id 198528703 --out build/replay-public
```

The weekly run starts on Sundays at 18:17 UTC and is also available via
manual dispatch. The histories job repeats seeds 0 through 255 and tries
another 256 starting at 256 times the workflow run number. Rerunning the
same workflow run preserves that range. Independent jobs exercise the full
mutation catalogue and the pinned public documents. Each job retains its own reports
on failure. The workflow has read-only repository access. It uploads reports
and logs only. Review generated regressions locally before adding them.

Public inputs are downloaded by ID and verified against the size and SHA-256
in [the corpus manifest](../../tests/fixtures/public_document_corpus/baseline-edit-v1.json).
Use `--inputs` to read only local `<id>.hwpx` files. Missing or changed inputs
fail as `input-error`. Use `--id` to repeat one document. The four paths are
an unchanged save, two edits, the same edits with an intermediate snapshot,
and the same edits with an intermediate reopen. Checks compare ZIP members,
reported changes, expected XML, text after reopening, diagnostics and final
output hashes. These recurring cases measure preservation on known inputs.
They do not measure page rendering or performance on unseen documents.
