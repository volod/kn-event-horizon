# Stored value guards

## Work contract

```markdown
#### stored-value-guards

PostgreSQL and the generated models accept some values that the typed writers refuse, so a second
writer could store them unnoticed.

- Serves: `data-contracts` -- [Data contracts](../design/spec.md#data-contracts)
- Agent status: CLEAR
- Discovered in: [Record 0176](records/0176-evidence-model-documented-limits-sweep.md), L-109, L-112
  and L-132
- Dependencies: Observed: the check of a partial date tests only its shape, so SQL can store
  `2026-13`, which the typed values refuse. The assertion type of `trade_declarations`,
  `compliance_declarations`, `lifecycle_declarations` and `organization_control` has no check. A timestamp
  below a microsecond loses digits in a source package and in a generated row model, while the JSON
  Schema of the field refuses it.
- User-visible outcome: One value is accepted or refused in the same way by the typed rows, the
  generated models and the database.
- Scope boundary: Partial dates, the assertion types of declarations, and timestamp precision. The checks
  come from the contracts. No check is written by hand for one table.
- Data and artifact paths: `src/kn/contracts/`, `contracts/core/`, `generated/`, `src/kn/supply/`,
  `tests/contracts/`, `tests/integration/`.
- Execution path: Add one table of values and layers as a failing test. Then derive each check from the
  contract, with `kn.partial_dates` as the rule for dates, and regenerate the artifacts.
- Acceptance gates: Every layer gives the same answer for each value of the table, also for 29
  February, year 0000 and seven fraction digits. No timestamp loses a digit without an error. The generated
  artifacts match the contracts, and two rebuilds are identical. `make ci` and `make ci-local` pass.
- Documentation target: [Data contracts](current/data-contracts.md).
```

## Failure cases

Each value stands in `tests/contracts/stored_values.py` with its promised answer. The layers are the
typed rows and readers, the generated model, the JSON Schema and the database.

- Order and time: Does not apply. A check reads one value and no other row.
- Recovery: Two compiles of every contract give the same bytes, and a rebuild from empty gives the same
  constraints and rows twice (`tests/contracts/test_generated.py`, `make model-baseline`).
- Bad input, dates: 29 February of a leap year, of another year, of 1900 and of 2000, month 00 and
  13, day 00, 31 April, year 0000, a one-digit month, a line end and another script's digit. Every
  layer answers as the calendar does.
- Bad input, assertion types: Every type in each of the four declaration tables. The database refuses
  what the typed row refuses, also from a writer that does not use the typed rows.
- Bad input, timestamps: Six and seven fraction digits, seven digits that end in zero, a decimal
  comma, no offset, an offset of 60 minutes and lower-case letters. No reader drops a digit.
- Scale: One pattern replaces another in a check of the same row, so the cost of a write does not
  grow with the history.

## Implementation and decisions

- `kn.partial_dates.PARTIAL_DATE` states the calendar as one pattern without lookaround, which the
  regular expressions of Pydantic lack. The compiler writes it into the PostgreSQL check, the JSON
  Schema and the Pydantic model. The second check of the calendar in the typed rows and in the
  package cells is gone.
- The `kn.enum` of `assertion_type` in `trade_declarations`, `organization_control`,
  `compliance_declarations` and `lifecycle_declarations` lists only the types that the typed rows
  admit. The rows read it from the contract, so their own `DECLARED` lists are gone.
- `kn.instants` holds the timestamp pattern and the only two functions that read timestamp text:
  `rfc3339` for the contract form and `read` for another ISO 8601 form of a source or an operator.
  Every earlier `datetime.fromisoformat` of an input goes through them.
- A generated model reads JSON text itself, because Pydantic cuts digits before a validator sees the
  value.
- Decision of the owner, 2026-12-30: PostgreSQL rounds a seventh digit of a text literal before any check
  runs (`.1234567` is stored as `.123457`), so the database layer of the gate means "refused before the
  database". The other option was to store every timestamp as checked text. The fact is in the
  boundaries of [Data contracts](../current/data-contracts.md#boundaries).
- The owner allowed the rebuild of the local development database `kn`. It held only reviewed seeds,
  and `make db-rebuild` gave the same row counts in every table.

## Discovered work

| ID and affected path | Trigger, evidence, expected and observed behavior, impact, root cause | Verified fix and check result or linked task ID and acceptance check |
| --- | --- | --- |
| D-1, `src/kn/engine/packages/cells.py`, `src/kn/identity/tracking/mapping.py` | The offset `+01:60` was read as `+02:00`, and JSON Schema accepted it, while Pydantic and PostgreSQL refuse it. Root cause: each reader called `datetime.fromisoformat` with its own checks | Fixed: `kn.instants` and the pattern refuse it. `test_every_layer_refuses_a_time_that_it_cannot_keep` failed before |
| D-2, `src/kn/interchange/values.py`, `src/kn/instants.py`, `src/kn/sources/config/schema.py` | `2026-01-01t00:00:00z` passed the JSON Schema and the generated model, and the package reader and typed rows refused it. Same root cause as D-1 | Fixed: every reader accepts it as the same instant. `test_every_layer_reads_the_same_instant` failed before |
| D-3, source mappings, archive documents, `kn raw` options, sampling expiry | These readers dropped a seventh digit too, outside the two places that L-132 names. Same root cause as D-1 | Fixed: `test_no_other_reader_drops_a_digit` failed before |
| D-4, `src/kn/db/verification.py` | With the old date check under the same name on `evidence.claims`, `verify_structure` and `verify_compiled_catalog` both passed, in a transaction that was rolled back. A compiler change without a contract change stays unnoticed in an installed database. Root cause: checks are compared by name and the marker holds only the contract digest | Task `release-migration-mode`: `kn db verify` refuses another expression under the name of a compiled check, and such a compiler change needs a migration |

## Acceptance evidence

Status: accepted.

- Before the change 35 cases of the two new unit test groups and two of the three database tests failed,
  each on a value that one layer accepted and another refused. All pass now. The date rule equals
  the calendar of Python for every year, for every 29 February and for the months and days of seven years.
- `tests/integration/test_stored_values.py` writes with SQL and without the typed rows. PostgreSQL
  stores exactly the accepted dates and assertion types, and every digit that a datetime holds.
- `make ci-local` passes as its three independent parts, which ran at the same time under the
  [parallel run rules](../../guide/development.md#parallel-runs) on unchanged content: `make ci`
  with 5134 unit tests and the byte comparison of the generated artifacts, `make test-group` with
  502 database tests, among them the two rebuilds of the model baseline, and the recovery history,
  and `make skos-reference-check`. The pass is recorded for this content.
- `make ci-task` passes on the final tree.
- Not run: `make ci-release`, which belongs to the group audit.

## Task review

Not required, the group audit reviews it.

## Handoff

Before: 201 tasks, 177 agent, 24 human; CLEAR=162. After: 200 tasks, 176 agent, 24 human; CLEAR=161.
`stored-value-guards` left the plan and the `Requires` of `documented-limits-implementation-audit`.
`release-migration-mode` got the evidence and an acceptance check of D-4. No registry status
changed. The affected capabilities are `data-contracts`, `part-supply-model` and
`release-readiness`. An installed development database needs `make db-rebuild`, because the digest
of the supply contract changed. Priority agent task: `inventree-read-corrections`.
