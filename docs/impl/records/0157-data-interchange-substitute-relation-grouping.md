# Substitute relation grouping

## Work contract

```markdown
#### substitute-relation-grouping

A part with several substitutes exports at most one of them, so a package or a second KN instance
misses declared alternatives.

- Serves: `data-interchange` -- [Data interchange](../design/spec.md#data-interchange)
- Agent status: CLEAR
- Dependencies: [Record 0146](records/0146-data-interchange-interchange-key-independent-order.md),
  discovered work D-1. Observed: `_grouped` in `src/kn/interchange/export/observations.py` groups
  relation claims by subject, class and condition set. For two substitutes without conditions the later
  one replaces the earlier, and two of one time are both left out as disputed. Import gives each target
  its own record.
- User-visible outcome: Every declared substitute of a part is exported with its own kind and declarer.
- Scope boundary: How the export groups relation claims. Observations keep their grouping. The choice
  between statements of one relation keeps the rules of `src/kn/interchange/export/ties.py`, and no
  record ID or key decides a value.
- Data and artifact paths: `src/kn/interchange/export/`, `tests/interchange/`,
  `tests/integration/test_interchange_observation_export.py`.
- Execution path: Add failing fixtures with two substitutes of one part, at one time and at different
  times. Then group the claims of a relation by the target that their source record states.
- Acceptance gates: Both substitutes are exported and return after import into an empty rebuild. Two
  targets that one record states at one time stay a reported conflict. The result is the same under
  every scheme of `tests/key_schemes.py`. `make ci` passes.
- Documentation target: [Data interchange](current/data-interchange.md).
```

## Failure cases

Record opened before implementation. Initial `make plan-status`: 165 tasks, 143 agent, 22 human;
BLOCKED BY HUMAN=9, CLEAR=128, HUMAN-GATED=13, RUN NEEDED=15; DELIVERY=155, MODEL=10. Work started
from revision `222e8ee`.

Unit cases are in `tests/interchange/test_relation_grouping.py`, under every scheme of
`tests/key_schemes.py`. The database case is in
`tests/integration/test_interchange_observation_export.py`.

- Order and time:
  - Two records state two substitutes of one part, at one time or at different times. Both are
    exported, each with its own kind and declarer.
  - Two records state one target. They are one relation, and `ties.py` chooses between them: the later
    statement stands, and different values of one time are a reported conflict that leaves the other
    substitute alone. Of equal statements the first journaled is cited, however the records interleave.
  - One record states two targets. It is a reported conflict and exports nothing, and a substitute of
    another record stays. The targets of a set are current together even when they were added at
    different times, so the later one does not silently replace the earlier.
- Recovery: Both substitutes return after export and import into an empty rebuild, and an export of
  that rebuild states the same relations. An import tracks each field as its own record, so the
  fields of one relation are joined again by the package record that they belong to.
- Bad input: A record whose target is emptied, missing or not in the snapshot is a reported loss. Its
  other fields do not enter another relation, and two such records are two losses.
- Scale: One more query for the source records of the claims that the export already reads, and one
  pass over the claims of a part.

## Implementation and decisions

- `collect_observations` in `src/kn/interchange/export/observations.py` still groups claims by subject,
  class and condition set. `_by_target` then divides the claims of a relation by the target that their
  source record states. Observations keep their grouping.
- `Statement` names its source record. The record decides only which claims belong together. The rules
  of `ties.py` choose every value, and no value depends on a key.
- An import tracks each field as its own record, so a kind and its target have different record IDs.
  `stating_record` in `src/kn/interchange/import_identity.py` is the inverse of `field_record` and gives
  the package record of both. The parent link of a version is not used for this: a fragment of another
  source can share its parent with other fragments that state other substitutes.
- A record with several current targets is a conflict at any time, not only at one time. A new scalar
  value supersedes the earlier claim, so several current targets come only from a set, and the
  source states all members of a set together. Taking the latest would drop the others without a report.
- Two records that state one target stay one relation, because the package contract identifies a
  relation by its source, target and conditions.

## Discovered work

| Note and evidence | Outcome |
| --- | --- |
| D-1: A relation document states its target when the audience may not receive `substitute.target_part`. With only that field restricted, `select` counts the field as excluded and still writes `target_kn_id`. | Dropped: the fields of one source record share its rights, and no current source or KN export states a relation with mixed rights. A source or a package with rights for each field of a relation would reopen it |
| D-2: A substitute whose source empties its target is a reported loss, so an instance that imported it before keeps it current. | Dropped: no current source states substitutes, and a KN export never writes an emptied target. The first source that maps `substitute.target_part` would reopen it |
| D-3: A package of another producer cannot be imported when a field in it names an object. Found by the task review and reproduced: `ValueError: unknown KN ID` for a package with a substitute and for one with a `part.manufacturer` field, and a normal import without them. Revision `222e8ee` fails in the same way with one substitute. | Task `foreign-object-references`. Threshold: a promise of the specification is broken for input of a current command. `kn interchange import` stops on a package that its contract accepts |

## Acceptance evidence

Status: accepted.

| Gate | Evidence |
| --- | --- |
| Both substitutes are exported and return after import into an empty rebuild | `test_an_export_round_trips_each_observation_and_substitute` in PostgreSQL, with two substitutes of one time and one of another. An export after the rebuild states the same relations |
| Two targets that one record states at one time stay a reported conflict | `test_two_targets_of_one_record_are_a_conflict_beside_another_substitute` and the existing `test_a_relation_with_two_targets_of_one_time_is_a_conflict` |
| The result is the same under every scheme of `tests/key_schemes.py` | The tests of `tests/interchange/test_relation_grouping.py` that choose between records run under all nine |
| `make ci` passes | Exit 0, 4037 unit tests |
| `make ci-task` passes | Exit 0, 838 tests, with the database round trip |

- Before the change, each new grouping case failed with one relation, or none, for two substitutes.
- Eight planted defects in the grouping each fail a unit test. An export that does not join the fields
  of a package record fails only the database round trip.
- The first `make ci-task` failed: `collect_observations` had complexity 16. The function was
  simplified, and the limit did not change.
- Not run: `make ci-local`, `make ci-release`, `make test-inventree` and the heavy tests. No gate of
  this task names them, and the InvenTree plan reads no relations.

## Task review

Reviewer: a fresh subagent, `claude-opus-5-6`, on the uncommitted tree over `222e8ee`. Its first command
printed this record before its verdict, and it says so; its results come from its own runs. Verdict:
pass, with one minor finding. No code changed after the review, so no recheck was needed.

| ID | Severity | Finding and reproduction | Disposition |
| --- | --- | --- | --- |
| F-1 | minor | Two records with one target can export a kind and a declarer that no single record states: `a` changes its kind after `b` declared the same target. Revision `222e8ee` gives the same output | Accepted: the scope keeps the rules of `ties.py`, which choose for each field. It is a known limit of [data interchange](../current/data-interchange.md#package-export), with what reopens it |

## Handoff

Remaining work: none in this task.

Plan: `substitute-relation-grouping` removed from `compact-keys` and from the `Requires` of
`compact-keys-implementation-audit`. `foreign-object-references` added to both. Before: 165 tasks (143
agent, 22 human; CLEAR=128). After: 165 tasks (143 agent, 22 human; CLEAR=128). The other statuses
and stages did not change. Priority agent task: `emptied-observation-conditions`. Capability
`data-interchange` keeps its registry status.
