# Retired record loads

## Work contract

```markdown
#### retired-record-loads

One retired object stops every later load of its source, also after it is restored.

- Serves: `ingestion-engine` -- [Ingestion engine](../design/spec.md#ingestion-engine)
- Agent status: CLEAR
- Discovered in: [Record 0175](records/0175-adhoc-scope-control-and-exchange-scope.md), D-1
- Dependencies: Observed with `load_records` and an organization that has only a name. After the
  object is retired, the next fetch of its record refuses the whole batch with `integrity_lost`, and
  no review item exists. A restoration does not help, because it does not reopen the link that the
  retirement closed. The same observation loaded again stops with an unhandled `UnlinkedRecord`. Two
  more records of the same rule come from
  [record 0176](records/0176-evidence-model-documented-limits-sweep.md) (L-83, L-93): the record
  that anchors a reclassified successor goes to review after a merge instead of following the
  redirect, and an alias that names a retired object is ignored, so the record can mint a second
  object. The InvenTree import handles the first two: it leaves out the record of a retired object
  as `binding_conflict`, and links it again after the restoration. After a reclassification of a
  bound part, its record opens an `identity_drift` item without a candidate, so no decision can settle
  it ([record 0180](records/0180-object-identity-identity-change-effects.md), D-13).
- User-visible outcome: A retired object keeps out only its own records, and a restored one receives
  them again without a question.
- Scope boundary: Records of ordinary sources whose last object was retired, restored or
  reclassified. New records and match rules do not change.
- Data and artifact paths: `src/kn/engine/loader.py`, `src/kn/identity/matching/`,
  `tests/engine/`, `tests/integration/test_identity_lifecycle.py`.
- Execution path: Add the failing loads after each change, for a changed and an unchanged record. Then
  leave out and count the record of a retired object, and link the record of a restored object to it.
- Acceptance gates: The other records of the batch load, and the run reports the record that was
  left out. After the restoration the next fetch and a replay of the archived batch give the object
  its claims once. An anchor record follows a merge of its successor, and an alias of a retired
  object never mints. A person can settle the InvenTree record of a reclassified part from the
  review queue, or the item names the change in InvenTree that settles it. No case raises an error
  without a declared code. A rebuild before and after gives the same objects, claims, facts and
  journal. `make ci` passes.
- Documentation target: [Ingestion engine](current/ingestion-engine.md).
```

## Failure cases

Record opened before implementation, from revision `57b93eb`. No other task is required.

- Order and time:
  - An object is retired, and the next fetch states its record changed or unchanged. The other records
    load, and the run is `partial` and names the record: `tests/engine/test_retired_records.py`.
  - The object is restored and the source did not change since. The next fetch still loads its record
    once, and the fetch after it is `not_modified`: the same file.
  - A source answers `304` after the restoration, because KN sent the validators of the batch that
    left the record out. KN asks without them: the same file.
  - The object is restored and then merged, or split, before the next fetch. The record goes to the
    survivor, or a person chooses between the successors: `tests/identity/test_former_objects.py`.
- Recovery:
  - A load stops after the identity journal has the match, the object is retired, and the load is run
    again. The record is left out without an error: `tests/engine/test_retired_records.py`.
  - A rebuild after the retirement, and one after the restoration, give the same claims and the same
    journal, although the last state of the object differs from the state at the load: the same file.
  - The archived batch that left the record out is replayed after the restoration. It gives the claims
    once: the same file.
- Bad input:
  - The record states a class that its object no longer has. It is left out with its own reason.
  - An alias names a retired object: `tests/identity/test_former_objects.py`.
- Scale: A left-out record adds one event for each loaded fetch, as every other record does. The lookup
  follows the links of one record and does not read the history.
- InvenTree:
  - A part is reclassified, and its next import states the old class. One queue item names what settles
    it, further imports do not ask again, and removing the manufacturer part or reclassifying back
    closes every conflict: `tests/integration/test_inventree_former_objects.py`.
  - An import stops after the match, and the object is retired before the import resumes: the same file.

## Implementation and decisions

- A left-out record is a match in the identity journal with the new decision `left_out`. A rebuild
  replays the archive against the final journal, so it cannot derive from the state of an object
  that a load left its record out.
- Any other load asks again for a left-out record. A rebuild repeats the recorded decision.
- The report lists a left-out record with the rule `object_retired` or `object_reclassified`, and
  the run is `partial`. It does not count for `quarantine_limit`: that check runs before the load,
  and a retirement in KN is no quality defect of the source.
- A page that did not change is loaded again only when the last batch was `partial` and a left-out record
  has an object that takes it. Only then is a replay of the last batch not `skipped`. A replay of an
  earlier batch stays `skipped`, because it would replace newer records.
- The queue item of a reclassified record has no candidate. It names the change that settles it, as the
  contract allows, and it can be rejected. Accepting it would need an object of the old class, and the
  reclassification says that none exists.
- The owner was asked on 2026-12-28 what later records of a reclassified object should do, and
  answered that one object needs several classifications at the same time, such as manufacturer,
  publisher and finance company. That is a new capability outside this scope. Leaving the record out
  and reporting it was the choice of this task, not an answer of the owner.
- After this task the owner decided that an object has several entity classes, so such a record will
  load ([record 0182](0182-adhoc-object-classes-and-classifications.md)). `object-entity-classes`
  replaces the `reclassified` part of this task. The part about retired objects stays.
- The `matches` table and the event schema have a new value. A local database needs a rebuild.

## Discovered work

| ID and affected path | Trigger, evidence, expected and observed behavior, impact, root cause | Verified fix and check result or linked task ID and acceptance check |
| --- | --- | --- |
| D-1 `src/kn/supply/objects.py` | An organization can have several roles, but the list is closed to five supply roles, the space domain has a list of its own, and no production writer fills either table. A publisher or a finance company cannot be stated. Root cause: roles are fixed in contracts instead of a vocabulary. | Planned: `object-classifications`, with a gate that one organization shows three roles from three sources |
| D-2 `src/kn/engine/loader.py` | The next fetch of a record of a retired object refused the whole batch, also after the restoration (record 0175, D-1). Root cause: the closed link was no longer an owner of the record. | Fixed: `kn.identity.matching.former` finds the last owner. The retire and restore cases of `test_retired_records.py` |
| D-3 `src/kn/engine/decisions.py` | A load stopped after the match and the object was then retired. The next load ended with a bare `E_INPUT` from `UnlinkedRecord`, also after the restoration. Root cause: a recorded match counted as valid without its link. | Fixed: `Recorded.holds` checks the link. The interrupted cases of the same file |
| D-4 `src/kn/engine/snapshot.py`, `src/kn/engine/runner.py` | After a restoration an unchanged page was `not_modified`, and a `304` gave no page, so the object never got its record. Root cause: the skip rule knew the source only. | Fixed: such a page is loaded again and fetched without validators. The unchanged, replay and `304` cases of the same file |
| D-5 `src/kn/identity/matching/resolve.py` | The record that anchors a reclassified successor went to review after a merge (record 0176, L-83). Root cause: only links followed redirects. | Fixed: the anchor is an owner too. `test_former_objects.py` |
| D-6 `src/kn/identity/matching/resolve.py` | An alias of a retired object was ignored, and the record minted a second object (record 0176, L-93). A record linked to a retired object did the same without a review. Root cause: as D-2. | Fixed: both are left out. `test_former_objects.py` |
| D-7 `src/kn/review/queue.py` | The InvenTree record of a reclassified part opened an item that no decision could settle (record 0180, D-13). Root cause: no rule for later records of a reclassified object. | Fixed: `kn.review.left_out` gives one item that names the settling change. `test_the_queue_names_what_settles_a_reclassified_part` |
| D-8 `src/kn/interchange/inventree/imports/ledger.py` | After the manufacturer part was removed in InvenTree, the `review` conflict of its internal part stayed open for ever. Root cause: only a bound or a missing object closed its conflicts, not one that no longer stands for a KN object. | Fixed: such an object settles its review conflict. The `removed` case of the same test, which failed before |
| D-9 `src/kn/interchange/inventree/imports/apply.py` | A rebuild skipped an import with an unchanged snapshot that had run only because a binding waited, and lost its two claims. It came with record 0180, D-9. Root cause: the reason to run is in the present ledger only. | Fixed: a rebuild repeats an import whose captures the identity journal names. The `reclassified` case of the same test, which failed before |
| D-10 `src/kn/interchange/inventree/imports/identify.py` | An import stopped after the match and its object was then retired. The code expected a KN ID that no link gave. Root cause: as D-3. | Fixed: the match is resolved again. `test_an_import_that_stopped_before_a_retirement_is_completed` |
| D-11 `src/kn/identity/matching/observe.py` | No production code gives `Observation.aliases`, `Reading.named` or `ObjectRef` since the exchange removal. Found in the own check of this task: a record that only its alias keeps out has no object of its own, so an unchanged page is not loaded again after the restoration of that object. No source can reach this today. Root cause: inputs without a producer. | Planned: `identity-effects-implementation-audit` removes each input or names the open task that gives it a producer. A task that keeps `aliases` also needs the reload of an unchanged page |

## Acceptance evidence

Status: accepted.

| Gate | Result |
| --- | --- |
| The other records load, and the run reports the record that was left out | The retire cases of `tests/engine/test_retired_records.py`: `partial`, with the rule `object_retired` in the quality report |
| After the restoration the next fetch and a replay of the archived batch give the claims once | The unchanged, changed, `304` and replay cases of the same file |
| An anchor record follows a merge of its successor, and an alias of a retired object never mints | `tests/identity/test_former_objects.py` |
| A person can settle the InvenTree record of a reclassified part, or the item names the change | `test_the_queue_names_what_settles_a_reclassified_part`: the item names the change. Both named changes close every conflict |
| No case raises an error without a declared code | The interrupted cases of both files end `partial` without an error. Accepting the item without a candidate is refused as operator input |
| A rebuild before and after gives the same objects, claims, facts and journal | Each case of `test_retired_records.py` and `test_inventree_former_objects.py` that changes an object compares them |
| `make ci` | Passes, 4272 tests |
| `make ci-task` | Passes, 4317 tests: every unit test and 45 service tests. It selected no heavy test |
| `make test-integration` | Passes, 398 tests |
| `make test-heavy` for the 11 changed or affected files | Passes, 14 tests |
| `make test-inventree` | Passes, 26 tests on the disposable InvenTree |

`make ci-local` and `make ci-release` were not run. The task does not name the first, and the second
belongs to the group audit.

## Task review

Not required, the group audit reviews it.

## Handoff

- Task counts before: 198 tasks, of which 174 for an agent and 24 for a person. After: the same counts.
  `retired-record-loads` left the plan and `object-classifications` entered it.
- `supply-row-writer` now requires `object-classifications`, because it fills the role table.
- A local database needs a rebuild for the new match decision.
