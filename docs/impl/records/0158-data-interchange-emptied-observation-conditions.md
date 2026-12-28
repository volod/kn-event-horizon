# Emptied observation conditions

## Work contract

```markdown
#### emptied-observation-conditions

A stock or price reading that a source later empties stays current in the KN instance that imports the
packages.

- Serves: `data-interchange` -- [Data interchange](../design/spec.md#data-interchange)
- Agent status: CLEAR
- Dependencies: [Record 0146](records/0146-data-interchange-interchange-key-independent-order.md),
  discovered work D-2. Observed: the contract allows conditions only beside a value, and
  `record_source` in `src/kn/interchange/import_identity.py` builds the record key from them. The
  export therefore leaves out and reports an observation with conditions that has only emptied
  fields or missing reasons.
- User-visible outcome: A package that empties a conditioned observation clears that reading on import,
  and no other.
- Scope boundary: The conditions of emptied fields and missing reasons in `kn.interchange` 0.1.0,
  changed in place, with its schema, export and import. Fields that are not stated keep their form.
- Data and artifact paths: `interchange/`, `src/kn/interchange/`, `tests/interchange/`.
- Execution path: Add a failing import of a full package and a delta that empties one of two
  conditioned stock readings. Then carry the conditions on the field without a value, and remove the
  loss.
- Acceptance gates: The delta empties the matching reading and leaves the other current, in either
  import order. Export and import round-trip the emptied reading. `make ci` passes.
- Documentation target: [Data interchange](current/data-interchange.md).
```

## Failure cases

Record opened before implementation. Initial `make plan-status`: 165 tasks, 143 agent, 22 human;
BLOCKED BY HUMAN=9, CLEAR=128, HUMAN-GATED=13, RUN NEEDED=15; DELIVERY=155, MODEL=10. Work started
from revision `6ecbd16`.

Unit cases are in `tests/interchange/test_emptied_conditions.py`, database cases in
`tests/integration/test_emptied_observations.py`.

- Order and time:
  - A delta empties one of two conditioned stock readings and one of two price breaks. Imported after
    or before the full package, it leaves the matching readings without a value and the others current.
    Claims, facts and the next export are the same in both orders, and a repeated import adds nothing.
  - An empty statement that is not later than the value that arrives after it does not clear it.
  - One package holds a value and a later empty statement of a reading that is new to the importer.
- Recovery:
  - A rebuild after either order gives the same claims and facts.
  - An import stops between an earlier value and the empty statement that waits for it. A repeated
    import completes it, and so does a rebuild.
  - An import of the delta stops before its first version or between two empty statements, with or
    without a value in the package, before or after the full package. A rebuild completes it. Added after
    the task review for the later stops. A delta that was
    imported before this change recorded no waiting statement, and its rebuild gives the same rows.
  - The package that waits is withdrawn. The later import and a rebuild still work.
  - A package archived in the earlier form, without conditions on its emptied field, is still accepted,
    keeps its field version, and its emptied claim is exported under the conditions of its value.
- Bad input:
  - An emptied field or missing reason with a unit or a qualifier, and a `not_stated` field with
    conditions, are refused by the schema and by the semantic checks.
  - Missing reasons of two condition sets at one time are two records and no conflict.
  - A set that loses one member keeps its reading. A set that loses its last member is an emptied
    reading under its own conditions, not under none.
  - An empty statement about a subject that the instance does not have is refused, like a value.
- Scale: An import reads another package again only when that package states a waiting empty field of
  a record that the import delivers. It loads only those fields.

## Implementation and decisions

- **Contract.** An emptied field and a missing reason may carry conditions, in the published schema and
  in `src/kn/interchange/records.py`. A unit and a qualifier still need a value. `not_stated` is
  unchanged. The version stays `0.1.0`, as the task says. A package of the earlier form stays valid.
- **Export.** Each stated field carries the conditions of its record, so the reported loss is gone.
- **Emptied claims without conditions.** A removed set member and an earlier package leave them out.
  The export took such a claim for the reading without conditions and could replace that reading's
  value: the new test showed `source_empty` in place of 3. It now takes the conditions of the
  superseded claim, the rule of `kn.evidence.projection`. An emptied member beside a current one of
  its set is dropped.
- **Either order.** Import leaves out a field that is empty on first sight, so that an earlier value
  still loads. The facts then agree in both orders, but an export reads the claims of observations, and
  the earlier value stayed current there. To deliver the empty statement at once would have made the
  value history and lost its fact. Instead the journal records the statement as waiting, under a record
  of its own, and an import of an older value loads it after that value
  (`src/kn/interchange/import_waiting.py`). This is the documented second import of the delta, limited
  to the fields that wait. Object fields keep the omission, because their facts already agree.
- **Import rule in the archive.** The journal cannot tell an interrupted import from one of the earlier
  rule. The capture can: `code_sha256` has a new value (`CAPTURE_CODE`), and a replay of the old value
  leaves out what that import left out. Evidence keeps its code digest, so no key changes for it.
- **Field version.** It includes the conditions of a field without a value. Without this, the same claim
  in the earlier and the present form stopped an import with `a source version was delivered again with
  different content`. Versions of the earlier form keep their text, so archived packages replay.
- **Unknown subject.** A package that empties an observation of an unknown subject was accepted without
  effect. It is now refused with rule `reference`, because the value would otherwise stay current later.

## Discovered work

| Note and evidence | Outcome |
| --- | --- |
| D-1: Validation accepts a condition key such as `Warehouse`, although the current-state page promises snake_case keys. `kn.interchange.records` checks keys of JSON values only. Revision `6ecbd16` accepts it beside a value. | Dropped: KN exports only valid keys, and an import stores the set unchanged. A producer that sends other keys would reopen it |
| D-2: Two packages that state the same waiting claim are one version and a sighting, so only the first package is read again. If it is withdrawn and the second is not, the statement does not apply. | Dropped: no data is damaged, and a repeated import of the second package applies it. A retention rule that withdraws single packages would reopen it |

## Acceptance evidence

Status: accepted.

| Gate | Evidence |
| --- | --- |
| The delta empties the matching reading and leaves the other, in either order | `tests/integration/test_emptied_observations.py`, 28 passed |
| Export and import round-trip the emptied reading | The same file and `tests/interchange/test_emptied_conditions.py` |
| Defects are noticed | 24 planted defects in a scratch copy. Four passed at first; after new assertions every one fails a test |
| Heavy reorder test | `make test-heavy TESTS=tests/integration/test_interchange_reorder.py`, 1 passed, before the review fixes |
| Group gate content | `make ci-task` after the review fixes: 4061 unit tests, 398 database tests, the recovery history and the SKOS check passed |
| `make ci` | Exit 0, 4061 unit tests passed |

Not run: `make ci-release` and `make test-inventree`. They belong to the group audit.

## Task review

Reviewer: a fresh subagent, `claude-opus-5-6`, on the uncommitted tree over `6ecbd16`. Its first command
printed the start of this record, and it says so; its results come from its own runs. First verdict:
fail, with one major and one minor finding.

| ID | Severity | Finding and reproduction | Disposition |
| --- | --- | --- | --- |
| F-1 | major | A rebuild dropped the waiting empty statements of an import that stopped after its first version, or that stated no value. A later full package then left the emptied readings current | Fixed: the capture names the import rule, and the replay completes the import. Six of the eight cases of `test_a_rebuild_completes_the_empty_statements_of_an_import_that_stopped` failed before the fix |
| F-2 | minor | An emptied claim without conditions was exported as the reading without conditions when its value had been withdrawn and the database rebuilt | Fixed: it is a reported loss. `test_an_emptied_claim_whose_value_was_withdrawn_is_a_reported_loss` |

The recheck of the two fixes has no verdict: the reviewer stopped on a network error, and the project
owner then moved independent reviews to the group audits
([record 0159](0159-adhoc-group-review-and-task-gate-time.md)). The review of
`compact-keys-implementation-audit` covers these fixes.

## Handoff

Plan tasks: 165 before, 164 after (agent 143 to 142, human 22). No task was added. Next agent task:
`interchange-import-validity`. The capability `data-interchange` keeps its status.
