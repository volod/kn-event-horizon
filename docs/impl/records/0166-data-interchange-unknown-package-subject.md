# Unknown package subject

## Work contract

```markdown
#### unknown-package-subject

An import that is refused because an observation has no known subject leaves an archived package that
stops every later rebuild.

- Serves: `data-interchange` -- [Data interchange](../design/spec.md#data-interchange)
- Agent status: CLEAR
- Dependencies: [Record 0163](records/0163-data-interchange-foreign-object-references.md),
  discovered work D-1. Observed: `kn interchange export --class core.stock_observation` writes a
  package without the offers. Its import into an instance without them is refused with
  `import the subject in this package`, after the archive holds the package. Each rebuild then stops
  with the same error. A package of another producer that lists the subject without a stated field
  fails in the same way.
- User-visible outcome: A refused package leaves nothing behind, and a listed subject is enough for its
  observations.
- Scope boundary: The subject of an observation and the source of a relation in package import. The
  contract and the export do not change.
- Data and artifact paths: `src/kn/interchange/`, `tests/interchange/`,
  `tests/integration/test_foreign_references.py`.
- Execution path: Add a failing import for an absent subject and for a listed one without a field. Then
  include the subject in the check of `src/kn/interchange/import_references.py`, and give a listed one
  its identity as for an object that a value names.
- Acceptance gates: An absent subject is refused before any write for every producer, and a rebuild
  after it succeeds. The observations of a listed subject without a field are imported, a repeated
  import adds nothing, and a rebuild gives the same claims. `make ci` passes.
- Documentation target: [Data interchange](current/data-interchange.md).
```

## Failure cases

Record opened before implementation. Initial `make plan-status`: 162 tasks, 140 agent, 22 human;
BLOCKED BY HUMAN=9, CLEAR=125, HUMAN-GATED=13, RUN NEEDED=15; DELIVERY=152, MODEL=10. Work started
from revision `56fadd3`.

- Order and time:
  - The subject came with an earlier package. An observation alone is imported, for every producer.
  - The subject is an object of this instance that another source brought. A package of this instance
    that names only its KN ID is imported, and the KN ID stays.
  - The subject was retired here, also when its record was linked by a match. The observation is left
    out, as for every retired object.
  - The subject was split here, and the observation went to the other successor. A repeated import adds
    nothing and leaves it there.
  - The other producer has merged the subject, and both of its objects are one object here.
- Recovery:
  - A rebuild after a refused package succeeds, and one after an accepted package gives the same claims,
    also after a later retirement or split of the subject.
  - A package that an earlier version refused is still in the archive. The import of its subject
    completes it, and so does the next rebuild.
- Bad input:
  - The subject is absent, for an observation and for a relation, and for both kinds of producer. The
    package is refused before the archive and the journal are written, and the diagnostic does not
    repeat the ID. The same holds for an observation that states no field, because a later reader could
    know a field that this one leaves out.
  - The subject is an object of another class than the observation says, listed or of an earlier import.
    It is refused in the same way.
  - The package lists the subject without a stated field, or with one that is empty on first sight. The
    subject gets its identity.
- Scale: The check reads the journal once, and only when the package names an object that it does not
  list. Each subject is one lookup.

## Implementation and decisions

- **Check before the archive.** `src/kn/interchange/import_references.py` now covers the subject of an
  observation and the source of a relation beside the object values. It still returns before it reads
  the journal when the package lists every object that it names.
- **Class of the subject.** The check includes the class, because a subject of another class stopped
  the load in the same way.
- **Listed subject.** `plan_import` gives a listed subject of another producer its identity as for an
  object that a value names, and only when a record about it loads.
- **Known subject of this instance.** An own package can name an object that another source brought.
  The import links the package's record of the object, so that a replay finds it without the
  instance ID.
- **Linked observations stay.** `link_records` no longer compares the link of an observation with the
  present object of its subject. Only an identity decision of this instance can make them differ, and
  that decision holds.
- **Retired subject.** `local_owner` finds an object that was retired here also when its record was
  linked by a match, with the rule that object values already use.
- **Packages left by an earlier version.** Their rebuild still stops until the subject is imported. To
  skip such a package silently would hide data that the archive holds.
- The database cases are in the new `tests/integration/test_package_subjects.py`, because they would
  take `test_foreign_references.py` far above the size aim.

## Discovered work

| ID and affected path | Trigger, evidence, expected and observed behavior, impact | Verified fix and check result or linked task ID and acceptance check |
| --- | --- | --- |
| D-1, `data-interchange`, `local_owner` | A producer has two IDs for one organization, so the second record is linked by its identifier. After a reviewed retirement of the organization, a rebuild stops with `import the subject in this package`. An accepted import and an ordinary review stopped every rebuild | Fixed. `test_a_subject_that_was_retired_here_stops_no_rebuild` failed and passes |
| D-2, `data-interchange`, `link_records` | A reviewed split gives an observation to another successor than the record of its subject. A rebuild and a repeated import stop with `keep the object linked to this source record` | Fixed. `test_an_observation_stays_where_a_split_put_it` failed and passes |
| D-3, `data-interchange`, `import_references.py` | An observation names an object of another class. The package was refused with `the package identity needs review` after the archive write, and each rebuild stopped | Fixed. The unit refusal test and `test_a_subject_of_another_class_is_refused_and_an_earlier_observation_stays` pass |
| D-4, `data-interchange`, `link_records` | A package of this instance observes its own object that another source brought. It was refused as unknown, after the archive write | Fixed. `test_an_own_package_observes_an_object_that_another_source_brought` failed and passes |
| D-5, `data-interchange`, `_merge` in `import_identity.py` | Another producer's merged object and its survivor are one object here. The import stopped with `ValueError: merge requires distinct active objects of the same class`, a traceback, and so did each rebuild | Fixed. `test_a_subject_that_the_producer_merged_is_one_object_here` failed and passes |
| D-6, `data-interchange`, `importer.py` | A package that is refused for its identities, for the class of a KN ID or for its merge stays in the archive. Probes of each: the rebuild stops with the same error | New task `refused-load-rebuild`: the archive stays as it was, and a rebuild after each refusal succeeds |
| D-7, `data-interchange`, `_proof` in `import_identity.py` | A merge needs an identifier that both objects hold, and the registry refuses that. Probes with both kinds of producer, into an empty instance and into one with both objects, are all refused | New task `imported-object-merges`: each import gives one object with the claims of both |
| D-8, `data-interchange`, `mint_same` in `import_identity.py` | A package of this instance lists an offer that another source brought, with a field. It is refused with `the package identity needs review` | New task `own-package-known-objects`: an own export imports without a new object |
| D-9, `data-interchange`, `replay_interchange` | An import with `--producer other-host` keeps `CC0-1.0`. A rebuild with another `KN_INSTANCE_ID` gives `owner_private`, and claims, facts and outcomes differ | New task `import-producer-in-rebuild`: claims, facts and journal are the same after a rebuild |

## Acceptance evidence

Status: accepted.

Before the change 10 of the 14 first database cases failed, and so did the new unit cases. The four that
passed were the listed subject in a package of the same producer, and the completion of a package that
an earlier version left.

| Gate | Evidence |
| --- | --- |
| An absent subject is refused before any write for every producer | `test_an_unknown_object_is_refused_before_any_write`, for an observation and a relation and for both kinds of producer: neither the archive nor the data directory exists |
| A rebuild after the refusal succeeds | `test_a_refused_package_stops_no_rebuild`, for both kinds of producer |
| The observations of a listed subject without a field are imported, a repeated import adds nothing, and a rebuild gives the same claims | `test_a_listed_subject_without_a_value_is_enough`, for no field and for an empty one, with an observation and a relation |
| Defects are noticed | 15 planted defects. 13 failed at least one test, one of them only after a test was added for it. The other two removed fallbacks that are older than this task: the anchor of an unlinked record, and the filter of retired owners. They were planted before two functions were split for the complexity limit |
| `make ci` | Exit 0, 4198 unit tests passed |
| `make ci-task` | Exit 0, 1000 selected tests passed |
| Import, replay and rebuild database tests that the selector can miss | 87 passed, and 2 heavy round trips passed |

The first two runs of `make ci` and the first of `make ci-task` failed on the complexity limit, for
`plan_import` and `refuse_unknown`. The functions were split, and the limit did not change.

The scale case has no test of its own: the check returns before it reads the journal when the package
lists every object that it names.

Not run: `make ci-local`, `make ci-release` and `make test-inventree`. No gate of this task names them;
the group gate belongs to the audit.

## Task review

Not required, the group audit reviews it.

## Handoff

No work remains in this task. Plan tasks: 162 before (agent 140, human 22; CLEAR 125) and 165 after
(agent 143, human 22; CLEAR 128). This task left the plan. `refused-load-rebuild`,
`imported-object-merges`, `own-package-known-objects` and `import-producer-in-rebuild` joined the group
and the `Requires` of `compact-keys-implementation-audit`. The count grew because probes of package
import around the subject found four older defects outside the scope boundary. Next agent task:
`foreign-identity-attributes`. The capability `data-interchange` keeps its status.
