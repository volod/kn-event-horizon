# Test suite reduction

## Work contract

Direct request of the project owner: the suite has grown to over 5,000 tests. Tests cover the public
specification and contracts, not implementation details or history. Analyse them and keep only those
that protect data integrity and public contracts. The owner also allowed a coverage floor of 75% or
lower, because obvious code needs no test for its percentage.

## Findings

Before the change `tests/` had 76,285 lines and `src/` 70,618. A test session collected 6,184 cases of
2,527 functions.

| Group | Decision |
| --- | --- |
| Tooling of the repository: plan and record checks, Markdown, task selection, worker sizing, memory pause, reports of the test harness | Removed. `make lint-md` and `make lint-spec-plan` run the tools on each change |
| Scans of the source, call order, private helpers, message text, work counts | Removed |
| History: old layouts, removed options, one-time cleanups | Removed. No instance exists before the first release. The refusal of a key of the retired scheme stays, because it is a stated error code |
| Several cases of one rule in one area, such as exchange plans | One or a few cases for each rule |
| One rule under all key schemes or arrival orders | One test with every input, through `tests/every_case.py` |
| Idempotence, replay and rebuild, rollback, concurrency, constraints, keys, provenance, rights, secrets, owner data in InvenTree | Kept |
| Commands with JSON and error codes, configuration, storage, package, SKOS and exchange formats, deployment exposure | Kept |

## Implementation and decisions

- The rule is in [what deserves a test](../../guide/development.md#what-deserves-a-test).
- Each function was sorted by the rule that it asserts. Helpers, fixtures and modules that no test uses
  any more went with them.
- Coverage served one check: which lines of `src/kn/` only a removed test had run. Each such line that
  refuses bad data, protects stored data or runs a public command was judged, and 18 tests came back.
  The floor of `make coverage` is 70%.
- The counters of identity writes and replay are no longer tests. They measure cost. The open task
  `lifecycle-replay-scale` measures outside the suite and names the revision that has them.
- Tests that ran every permutation of a rule keep the orders that differ in the rule: pairs, the
  named triples and one later change. Faults planted in the rule show that they still catch it.
- The production code did not change. The gate map names `tests/i18n` for `src/kn/metadata.py`.

## Results

| | Before | After |
| --- | --- | --- |
| Collected cases | 6,184 | 3,891 |
| Test functions | 2,527 | 1,766 |
| Lines in `tests/` | 76,285 | 63,667 |

## Discovered work

None.

## Acceptance evidence

Status: accepted.

- Unit tests: passed, 3,172 tests.
- Database tests that are not heavy: 665 passed and 7 failed, all 7 in
  `tests/engine/test_sampling.py`, because the reduction had removed its `engine_registry` fixture.
  The fixture came back. That file, the restored `tests/engine/test_archived_package.py` and the 15
  heavy tests outside the live stack then passed, 25 tests.
- `make ci-checks`: passed.
- Two cases of `tests/identity/test_late_schedules.py` then took over 10 s in one process. They were
  split into six with the same inputs, which passed alone. The counts above are from before the split.
- Coverage of lines over the unit and the database tests, measured before the 18 tests came back:
  89.6%, and 94.5% without `src/kn/quality/`. This did not measure branches.
- Six faults were planted in memory, and a kept test failed for each: ignored repeats, equal claims ranked
  by key, equal claims ranked by arrival, late claims read in one direction, a late claim not completed
  after a withdrawal, and a scheduled change read as a correction.
- `make coverage`, `make ci-task`, `make ci-local`, `make ci-release` and `make test-inventree` did not
  run. The 31 live InvenTree tests and their support files did not change.

## Task review

Not required, this is no group audit.

## Handoff

- No plan task was added, removed or accepted. `lifecycle-replay-scale` was updated.
- The checks in `src/kn/quality/` and the test harness have no tests now. Plant a defect when one changes.
