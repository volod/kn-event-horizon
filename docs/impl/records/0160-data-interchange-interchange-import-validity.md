# Interchange import validity

## Work contract

```markdown
#### interchange-import-validity

A value with a limited validity becomes valid without limit when another KN instance imports it.

- Serves: `data-interchange` -- [Data interchange](../design/spec.md#data-interchange)
- Agent status: CLEAR
- Dependencies: [Record 0146](records/0146-data-interchange-interchange-key-independent-order.md),
  discovered work D-3. Observed: `field_statement` in `src/kn/interchange/import_values.py` passes no
  `valid_from` or `valid_to` to the statement, although the contract carries both and the statement
  accepts them.
- User-visible outcome: An imported claim has the validity interval that the package states.
- Scope boundary: Validity of fields in package import, including the version of a field whose interval
  alone changes. The contract does not change.
- Data and artifact paths: `src/kn/interchange/`, `tests/interchange/`,
  `tests/integration/test_interchange_import.py`.
- Execution path: Add a failing import of a field with an interval and with an open end. Then pass the
  interval to the statement and include it in the field version and in the tie check of `src/kn/interchange/import_order.py`.
- Acceptance gates: Export, import and export again give the same interval, with an open end as JSON
  null. A package that changes only the interval gives a new current version, and a repeated import adds
  nothing. `make ci` passes.
- Documentation target: [Data interchange](current/data-interchange.md).
```

## Failure cases

Record opened before implementation. Initial `make plan-status`: 164 tasks, 142 agent, 22 human;
BLOCKED BY HUMAN=9, CLEAR=127, HUMAN-GATED=13, RUN NEEDED=15; DELIVERY=154, MODEL=10. Work started
from revision `22a57f2`.

Unit cases are in `tests/interchange/test_import_validity.py`, database cases in
`tests/integration/test_import_validity.py`. They need helpers of modules that import
`test_interchange_import.py`, so they have a file of their own.

- Order and time:
  - A field has an interval with both ends, an open end or an open start. Export, import and export
    again give the same interval, and an open end is JSON null. The same holds for a missing reason.
  - A later package changes only the interval. The new version is current, also at the same fetch time.
    A repeated import of either package adds nothing.
  - One package states a value twice at one fetch time with different intervals: refused. Two texts of
    one instant are one interval.
- Recovery:
  - A rebuild gives the same claims and facts, with their intervals.
  - A package that was imported before this change has claims without an interval. Its rebuild gives
    the same rows and adds no journal event, and so does a repeated import. A new export of the same
    claims corrects them. A waiting empty statement of such a package follows the same rule.
- Bad input: An empty or reversed interval is refused before the archive commit. The contract checks
  do this already, and the unit file now has a test for it.
- Scale: The interval is read from the field itself. A repeated import reads the metadata of its own
  capture and no other.

## Implementation and decisions

- **Interval.** `field_statement` passes both ends. The precision follows the instant, because two texts
  of one instant must give one version with one content: `second`, or `subsecond` with a fraction.
- **Field version.** It includes the interval only when the field has one. All other versions keep their
  text, so archived packages replay and a repeated import finds them.
- **Order in a package.** One value with two intervals at one fetch time is refused, as the export
  already treats it as a dispute. The load order includes the interval, so it stays deterministic.
- **Export.** Two defects broke the round trip. An interval without a start stopped the export with
  `expected a timestamp`. The interval of a missing reason or an empty statement was left out
  without a report. The contract allows both, and it did not change.
- **Packages of an earlier import.** The journal holds their versions without an interval. If a rebuild
  read the interval, it would state versions that the journal does not have, and the earlier claims that
  these supersede would be missing. The capture names the import rule, so there is a new `CAPTURE_CODE`,
  and a package of an earlier rule loses its intervals when it is opened. A repeated import of the same
  file follows its capture too (`Archive.batch_metadata`). A new export has other bytes and corrects
  the claims.

## Discovered work

| Note and evidence | Outcome |
| --- | --- |
| D-1: Import drops the validity of an identifier. `identity_observation` in `src/kn/interchange/import_identity.py` reads the namespace and the value only, although the contract carries `valid_from` and `valid_to`. | Dropped: no KN code gives an identifier an end, so no package that KN exports states one. A source or command that ends an identifier would reopen it |
| D-2: The contract carries no precision, so a start that a source states as `2026` arrives as an instant to the second. | Dropped: the instant is right and no selection reads the precision. The current-state page names the limit. A consumer that shows the precision would reopen it |

## Acceptance evidence

Status: accepted.

The unit cases ran before the change: 24 failed for the expected reasons, and the cases of refused
intervals and of the unchanged version text passed.

| Gate | Evidence |
| --- | --- |
| Export, import and export again give the same interval, with an open end as JSON null | `test_an_interval_returns_through_export_and_import` in `tests/integration/test_import_validity.py`, for an object field, stock readings, a price and a missing reason |
| A package that changes only the interval is current, and a repeated import adds nothing | `test_a_package_that_changes_only_intervals_is_current`, at the same and at a later fetch time, with a rebuild |
| Packages of an earlier import | `test_a_package_of_an_earlier_import_rule_replays_without_its_intervals` and `test_a_waiting_empty_statement_follows_the_rule_of_its_own_package` |
| Defects are noticed | 10 planted defects, each fails a unit or a database test |
| Database tests that name the interchange | `make test-integration` with 17 files: 118 passed |
| Round trip and reorder | `make test-heavy` with `test_interchange_import.py` and `test_interchange_reorder.py`: 2 passed |
| `make ci` | Exit 0, 4098 unit tests passed |
| `make ci-task` | 4135 tests passed |

Not run: `make ci-release` and `make test-inventree`. They belong to the group audit.

## Task review

Not required, the group audit reviews it.

## Handoff

No work remains in this task. Plan tasks: 164 before, 163 after (agent 142 to 141, human 22; CLEAR 127
to 126). No task was added. The task left the `Requires` of `compact-keys-implementation-audit`. Next
agent task: `price-break-without-price`. The capability `data-interchange` keeps its status.
