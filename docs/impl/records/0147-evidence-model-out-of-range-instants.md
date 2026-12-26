# Out-of-range instants

## Work contract

```markdown
#### out-of-range-instants

A timestamp whose UTC value falls outside the calendar crashes a command with a traceback instead of
being refused as bad input.

- Serves: `evidence-model` -- [Evidence model](../design/spec.md#evidence-model)
- Agent status: CLEAR
- Dependencies: [Record 0135](records/0135-object-identity-uuid7-integer-timestamp.md), discovered
  work D-1. Observed: `utc` in `src/kn/review/model.py` lets the `OverflowError` of `astimezone`
  escape, and Pydantic turns only `ValueError` into a validation error.
  - `kn identity retire` with `--performed-at 0001-01-01T00:00:00+01:00` ends in a traceback, while
    `1969-02-30T00:00:00Z` gives `E_INPUT`.
  - A timestamp `KeyPart` and the export watermark in `src/kn/interchange/export/select.py` raise
    `OverflowError` for the same value and for `9999-12-31T23:59:59-01:00`.
  - `instant_problems` in `src/kn/interchange/values.py` reports no problem for the first value.
- User-visible outcome: Every command and package check refuses such a timestamp with its normal
  input error.
- Scope boundary: Conversion of a stated instant to UTC in review, identity, evidence and
  interchange input. Accepted timestamps and their stored form stay unchanged.
- Data and artifact paths: `src/kn/review/`, `src/kn/interchange/`, `tests/`.
- Execution path: Add failing regressions with both values through the CLI, a `KeyPart`, the
  watermark and a package import. Then refuse the value in `utc` and in the package timestamp check.
- Acceptance gates: Both values are refused with `E_INPUT` on the command line, with a validation
  error in models and with a named problem in packages, and no journal or table changes. The first
  and last representable UTC instants are still accepted. `make ci` passes.
- Documentation target: [Evidence model](current/evidence-model.md) and
  [Data interchange](current/data-interchange.md).
```

The work started from revision `5b23612`.

## Failure cases

"Both values" are `0001-01-01T00:00:00+01:00` and `9999-12-31T23:59:59-01:00`. Their UTC value is one
hour before the first or after the last instant of the calendar.

- Order and time:
  - The first and last UTC instants are accepted, stated in UTC or with an offset.
    (`tests/review/test_instants.py`, `tests/interchange/test_instants.py`)
- Recovery:
  - A refused `kn identity retire` leaves the identity journal as it was and creates no file. A
    refused `kn review decide` changes no journal and no table.
    (`tests/identity/test_identity_operator.py`, `tests/integration/test_review_operator.py`)
  - A package that states such a time is refused before the archive exists.
    (`tests/interchange/test_instants.py`)
- Bad input:
  - Both values are a validation error in a decision, a timestamp key part, an identity review, an
    evidence time and a calibration sample file.
  - Both values are a named problem in every timestamp place of a package, in the export watermark and
    in an exchange ledger row.
  - An `updated` field of InvenTree with such a value counts as an unreadable time.
- Scale: does not apply. Each check reads one value.

## Implementation and decisions

- `utc` in `src/kn/review/model.py` holds the rule and raises `ValueError` for a value outside the
  calendar. Every `Instant` field, `KeyPart` and reader of a stored journal uses it.
- The package timestamp check, the export watermark, the row check of the exchange ledger and the
  InvenTree time reader call `utc`. They no longer repeat its offset check. Hints and rules of their
  diagnostics did not change.
- `kn interchange export --since` refuses both values with `E_CONTRACT` at `watermark`, the error it
  gives for any malformed watermark. The gate names `E_INPUT` for the command line; the outcome asks
  for the normal input error of each command, so the code of this command stays.
- An InvenTree `updated` time outside the calendar is read like other unreadable text: the time is
  missing, and a timestamp field with it is refused.

## Discovered work

| Note and evidence | Outcome |
| --- | --- |
| D-1: Source packages, semantic snapshots and source configurations accept both values. PostgreSQL returns them as `0001-12-31 23:00:00+00 BC` and `10000-01-01 00:59:59+00`, and psycopg raises `DataError` when it loads them. Affects `data-contracts` and `ingestion-engine` | Task `out-of-range-source-instants` |
| D-2: `kn raw enforce-retention --at 0001-01-01T00:00:00+01:00` ends in an `OverflowError` traceback, and `CaptureScope` accepts both values. Affects `raw-archive` | Task `out-of-range-source-instants` |
| D-3: The `watermark` of a delta package manifest can be any nonempty text, so both values pass there | Dropped: the contract declares it as text, and no import code reads it as a time |

## Acceptance evidence

Status: accepted.

Before the fix each new refusal test failed, in models, packages, the watermark, ledger rows, the
InvenTree reader and `kn identity retire`. The tests for the first and last instants passed before
and after.

| Gate | Evidence |
| --- | --- |
| `E_INPUT` on the command line, and no journal or table changes | `test_cli_refuses_a_time_that_no_calendar_holds_and_keeps_the_journal` compares every journal file; `tests/integration/test_review_operator.py` finds no decision in the journal or its table |
| Validation error in models | `tests/review/test_instants.py`: decision, identity review, evidence time, key part and calibration sample |
| Named problem in packages | `tests/interchange/test_instants.py` replaces every timestamp of every example document and finds the problem at its place. The import is refused before the archive exists |
| First and last UTC instants accepted | Both `test_instants.py` files, in UTC and with an offset |
| `make ci` passes | `make ci-checks` and `make test`, the two parts of `make ci`, passed on the tree with the updated plan: 3,476 unit tests and no findings |

`make ci-task` widened to the group gate: 3,476 unit tests, 338 database tests, the recovery history
and the SKOS check passed. `make test-inventree` passed with 25 tests, because the InvenTree time
reader changed.

Not run: `make ci-release`. No gate names it.

## Task review

Reviewer: a fresh subagent, `claude-opus-5-6`, on the uncommitted tree over `5b23612`. Verdict: pass,
with no findings. It restored each of the five changed source files in a copy, and the new tests
failed each time. It saw the failure cases of this record before the verdict. It asked for the
`--since` error code to be stated here, and noted D-2 and D-3.

## Handoff

`out-of-range-source-instants` owns the inputs outside this scope. No other work remains.

Plan: `out-of-range-instants` removed from `compact-keys` and from the `Requires` of
`compact-keys-implementation-audit`. `out-of-range-source-instants` added to both. Before and after:
169 tasks, 147 agent, 22 human; BLOCKED BY HUMAN=9, CLEAR=132, HUMAN-GATED=13, RUN NEEDED=15.
Priority agent task: `out-of-range-source-instants`.

Registry: `evidence-model` is `shipped`. Its valid-time tasks and this one are accepted, and no open
task serves it. `object-identity`, `data-interchange` and `inventree-exchange` keep their status.
