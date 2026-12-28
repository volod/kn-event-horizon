# Foreign object references

## Work contract

```markdown
#### foreign-object-references

An instance cannot import a package of another producer when a field in it names an object, such as
the target of a substitute or the manufacturer of a part.

- Serves: `data-interchange` -- [Data interchange](../design/spec.md#data-interchange)
- Agent status: CLEAR
- Dependencies: [Record 0157](records/0157-data-interchange-substitute-relation-grouping.md),
  discovered work D-3. Observed: with another instance ID, `import_package` stops with
  `ValueError: unknown KN ID` for a package with a substitute relation or with a `part.manufacturer`
  field. The same package without them imports. `typed_value` in
  `src/kn/interchange/import_values.py` keeps the KN ID of the producer as the object value, but
  another producer's objects get local IDs.
- User-visible outcome: A package of another producer imports with its object references, and each one
  names the local object.
- Scope boundary: Object values of fields in package import from another producer. An import from the
  same producer keeps its KN IDs. The contract does not change.
- Data and artifact paths: `src/kn/interchange/`, `tests/interchange/`,
  `tests/integration/test_interchange_import.py`.
- Execution path: Add failing imports from another producer with a substitute relation and with a
  manufacturer field. Then resolve each object value to the local owner of the package object before
  the claim is written, and refuse one that names no known object with a diagnostic.
- Acceptance gates: Both packages import, and their object values name the local objects. A repeated
  import adds nothing, and a rebuild gives the same claims. A reference to an unknown object is
  refused before any write, with an `InterchangeError` and not a traceback. `make ci` passes.
- Documentation target: [Data interchange](current/data-interchange.md).
```

## Failure cases

Record opened before implementation. Initial `make plan-status`: 163 tasks, 141 agent, 22 human;
BLOCKED BY HUMAN=9, CLEAR=126, HUMAN-GATED=13, RUN NEEDED=15; DELIVERY=153, MODEL=10. Work started
from revision `2adee46`.

- Order and time:
  - The object that a field names stands after the field in the package, or in an earlier package. Both
    resolve to the local object.
  - The named object is merged or retired here before a repeated import. The repeat adds nothing.
  - A new value names an object that this instance has retired. It is known, so the claim names it.
- Recovery:
  - A rebuild gives the same claims, also after a later merge of the named object.
  - An import that failed before this change left its versions in the journal and its package in the
    archive, and every rebuild fails since then. A repeated import completes it, and so does a rebuild.
- Bad input:
  - A field names an object that neither the package nor this instance has. It is refused before the
    archive and the journal are written, for every producer, and the diagnostic does not repeat the ID.
  - The package lists the named object without any stated field, for example because its fields are
    withheld. The object is known, so it gets a local ID and the claim names it.
- Scale: The check reads the journal once, and only for a package with a reference to an object that
  it does not list. Each reference is one lookup of a source record.

## Implementation and decisions

- **Resolution.** `plan_import` marks each object value of another producer with the source record
  of the object (`ObjectRef`). `load_records` first gives every record its identity, and then
  `src/kn/engine/references.py` finds the local object. The order inside a package has no effect.
- **Stated and resolved value.** `Reading.resolved` holds the local object beside the stated ID. The
  claim stores the local one. The version digest keeps the stated one. With the local ID in the
  digest, a repeated import after a merge would state other content for the same version and be
  refused.
- **Position.** A repeated or replayed delivery resolves as of its place in the journal, so a rebuild
  writes the same claim after a later merge.
- **Failed imports.** The old failure was worse than observed: it left the package in the archive
  and its versions in the journal, and each rebuild failed too. Because the digests did not change,
  a repeated import or a rebuild now completes such an import.
- **Refusal.** `src/kn/interchange/import_references.py` checks before the archive is written. It also
  covers a package of the same producer, which failed with the same `ValueError`. Its KN IDs stay.
- **Object without a field.** One that a value names now gets its identity. Without this, a package that
  withholds the fields of a manufacturer could not be imported.
- The new database cases are in `tests/integration/test_foreign_references.py`, because
  `test_interchange_import.py` is already above the size aim.

## Discovered work

| Note and evidence | Outcome |
| --- | --- |
| D-1: An observation without a known subject is refused only after the package is archived. A probe exported `core.stock_observation` alone and imported it into an instance without the offer: the import and then the rebuild stop with `import the subject in this package`. With another producer, a listed offer without a stated field gives the same. Affects `data-interchange` | New task `unknown-package-subject`. Threshold: a promise is broken for input that a current command produces. The export command writes the package, and one refused import stops every later rebuild |
| D-2: The identity attribute `part.manufacturer` of an imported part keeps the KN ID of the other producer. A probe resolved a local record with the local manufacturer and the same part number: `mint` and not a match. The next export states the foreign ID as the attribute and the local ID as the field. Affects `data-interchange` and `object-identity` | New task `foreign-identity-attributes`. Threshold: data is wrong on a path that current commands reach. The export states a KN ID that is not its own, and one part gets two KN IDs |
| D-3: A listed object whose record is unlinked would be refused after the archive write | Dropped: only a review decision unlinks a record, and it links the record to another object in the same step. A command that only unlinks would reopen it |
| D-4: When a review decision moves the record of a named object, earlier claims still name the former object | Dropped: relations of other sources already keep the object as of their version, and no observed case needs more. A correction of a manufacturer that a person expects in earlier claims would reopen it |
| D-5: After a reviewed merge, the facts of the merged object change only with the next load or rebuild | Dropped: `kn lineage` already reports it as `fact_subject_superseded`, and a rebuild repairs it. A consumer that needs the merged facts at once would reopen it |

## Acceptance evidence

Status: accepted.

Before the change all five database cases failed with `ValueError: unknown KN ID`.

| Gate | Evidence |
| --- | --- |
| Both packages import and name local objects | `test_each_object_value_names_the_local_object`, one package with a substitute and a manufacturer field, also with the manufacturer's fields withheld |
| A repeated import adds nothing, and a rebuild gives the same claims | The same test, and `test_an_object_of_an_earlier_package_is_named_as_it_was_at_the_import` after a merge and a retirement |
| An unknown object is refused before any write, with an `InterchangeError` | `test_an_unknown_object_is_refused_before_any_write`, for both kinds of producer: neither the archive nor the data directory exists |
| An import that failed before is completed | `test_an_import_that_once_failed_on_a_reference_is_completed`, by a repeated import and by a rebuild |
| Defects are noticed | 11 planted defects, each fails at least one test |
| `make ci` | Exit 0, 4140 unit tests passed |
| `make ci-task` | Exit 0 |
| Import, replay and rebuild database tests that the selector can miss | 118 passed, and 2 heavy round trips passed |

The first `make ci-task` failed on the complexity limit of `plan_import`. The function was split,
and the limit did not change.

The scale case has no test of its own: the check returns before it reads the journal when the package
lists every object that it names.

Not run: `make ci-local`, `make ci-release` and `make test-inventree`. No gate of this task names them;
the group gate belongs to the audit.

## Task review

Not required, the group audit reviews it.

## Handoff

No work remains in this task. Plan tasks: 163 before (agent 141, human 22; CLEAR 126) and 164 after
(agent 142, human 22; CLEAR 127). This task left the plan. `unknown-package-subject` and
`foreign-identity-attributes` joined the group and the `Requires` of `compact-keys-implementation-audit`.
Next agent task: `unappliable-plan-objects`. The capability `data-interchange` keeps its status.
