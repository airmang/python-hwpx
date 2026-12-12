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

Each generated history interleaves nine operations. It includes copying an
external paragraph, moving, replacing and deleting content, saving and
continuing, and saving and reopening. The four families exercise bookmarks
and cross references, shared pictures, memo selections, and tables with
equations. Some plans also try to copy half of a spanning form. That call must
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
executes six generated histories. On failure it prints the reduced plan, or
the original if the failure could not be confirmed.

To cover another operation, add its prerequisites and prediction in
`edit_model.advance`, its public API call in `edits._apply`, and a chain in
`edit_model.generate`. Extend the saved-data checks and include a negative
control for any new preservation rule.
