# Own package known objects

## Work contract

```markdown
#### own-package-known-objects

An instance cannot import its own package when another source brought the objects in it.

- Serves: `data-interchange` -- [Data interchange](../design/spec.md#data-interchange)
- Agent status: CLEAR
- Dependencies: [Record 0166](records/0166-data-interchange-unknown-package-subject.md), discovered
  work D-8. Observed: an offer arrives from another producer and gets a local KN ID. A package of
  this instance that lists the offer under that ID with a stated field is refused with
  `the package identity needs review`. The same package without a field is imported.
- User-visible outcome: An instance imports its own export, and every object keeps its KN ID.
- Scope boundary: Listed objects of the same producer that this instance knows from another source.
  Objects of other producers and the match rules do not change.
- Data and artifact paths: `src/kn/interchange/import_identity.py`, `tests/integration/test_package_subjects.py`.
- Execution path: Add failing imports of an own export with and without authoritative identifiers.
  Then link the record of the package object to the object with its KN ID before the identities
  resolve, and settle the issuer of an identifier that another source registered.
- Acceptance gates: A full export of an instance with objects of two sources imports into the same
  instance without a new object. A repeated import adds nothing, and a rebuild gives the same
  objects and claims. A KN ID of another class is still refused. `make ci` passes.
- Documentation target: [Data interchange](current/data-interchange.md).
```

## Failure cases

Record opened before implementation at `d77adde`. Initial `make plan-status`: 165 tasks, 143 agent, 22
human; BLOCKED BY HUMAN=9, CLEAR=128, HUMAN-GATED=13, RUN NEEDED=15; DELIVERY=155, MODEL=10. Record
0166 D-8 is available and no task is required first.

- Order and time:
  - Another source brought the object, with and without an authoritative identifier. The own package
    states a field of it. The KN ID stays and there is no new object.
  - A full export of objects of two sources is imported into the same instance.
  - The object was retired or merged here after the export. It is left out, as before.
- Recovery:
  - A repeated import adds nothing, and a rebuild gives the same objects, claims and journal, also
    after a later merge of the object.
  - The import stops after the link is journaled. The next import completes it.
- Bad input:
  - The KN ID belongs to an object of another class. The package is refused before any write.
  - The package gives an object an identifier that another object holds. It is refused before any
    write, whoever issued the identifier.
  - The package states another discriminating attribute than the object has. It still needs a review.
- Scale: Each listed object is one lookup of its links, and each identifier one lookup in the registry
  index. Nothing reads the whole history, so there is no test of its own.

## Implementation and decisions

- **Link of a known object.** `mint_same` links the package's record of a listed object to the object
  with its KN ID, when that record has neither an anchor nor any link, open or ended. A record that a
  person moved or unlinked stays as it is. The check of the class comes first, as before.
- **Issuer of an identifier.** The export does not carry it. `registered_issuers` reads the first
  registration of each identifier that an own package states, and `identity_observation` uses that
  issuer in place of the producer. The first registration never changes, so a replay repeats the
  request of the import. An identifier that another object holds still gives a conflict.
- **Merges.** `for_matching` and the proof of a redirect use the same issuers, because an own package
  can now merge two objects of another source.
- Packages of other producers get no issuers, so their identities resolve as before.
- The database cases are in the new `tests/integration/test_own_packages.py`, because
  `test_package_subjects.py` is above the size aim already.

## Discovered work

| ID and affected path | Trigger, evidence, expected and observed behavior, impact | Verified fix and check result or linked task ID and acceptance check |
| --- | --- | --- |
| D-1, `data-interchange`, `mint_same` | An own package lists a part of another source under its KN ID, with another MPN. The import was accepted. Nothing linked the record to that part, so it could resolve to another object than its KN ID names. It must need a review | Fixed. `test_another_discriminating_attribute_still_needs_a_review` did not raise before the change and passes |
| D-2, `data-interchange`, `import_merges.py` | An own package merges two objects of another source. The proof looked for the key under the producer as issuer, although the other source registered it | Fixed. `test_an_own_package_merges_objects_of_another_source` failed and passes for both holders of the key |
| D-3, `data-interchange`, `importer.py` | An own package states an organization whose LEI another producer brought. After a change of `KN_INSTANCE_ID` the rebuild stops with `the package identity needs review`. Before this task the import itself was refused | Updated task `import-producer-in-rebuild`: the same claims and journal after the renaming |
| D-4, `data-interchange`, `_lifecycle` in `import_read.py` | A full export after a reviewed merge of two organizations with different LEIs is refused with `a merge needs a shared authoritative identifier`, and one after a split with `split import is not supported`. The instance has both states already. Probes with objects of both origins for the merge | New task `own-export-after-review`: the export imports with the same objects and redirects |
| D-5, `data-interchange`, `guard` in `drift.py` | Two own parts with different MPNs are merged by review. A package that lists the survivor with a new identifier is refused with `the package identity needs review`, because the merged part's reading disagrees | New task `own-export-after-review`: a merge of parts with different MPNs is one of its gates |
| D-6, `data-interchange`, `inactive_ids` | An object is retired, a package that states a new name for it imports 0 claims, and the object is restored. A rebuild then loads the name: claims grow from 1 to 2 and the journal from 9 to 14 events. An object that this instance minted shows it too, where this task changes nothing | New task `restored-object-replay`: claims, facts and journal are the same after the rebuild |
| D-7, `data-interchange`, `test_own_packages.py` | A planted defect in `for_matching` passed every test, because only the survivor held the shared key | Fixed. The merge test now covers both holders, and the planted defect fails it |

## Acceptance evidence

Status: accepted.

Before the change 7 of the first 9 database cases failed. The two that passed were the refusals of
another class and of an identifier that another object holds.

| Gate | Evidence |
| --- | --- |
| A full export of an instance with objects of two sources imports into the same instance without a new object | `test_a_full_export_of_two_sources_returns_to_its_instance`, through `read_snapshot`, `build_package` and the file import: four objects before and after |
| Imports of an own export with and without authoritative identifiers | `test_a_stated_object_of_another_source_keeps_its_kn_id` |
| A repeated import adds nothing, and a rebuild gives the same objects and claims | The same tests, with equal journal bytes or lengths, and `test_a_later_merge_keeps_the_claims_of_an_own_package` |
| An interrupted import is completed | `test_an_import_that_stopped_after_the_link_is_completed` |
| A KN ID of another class is still refused | `test_a_kn_id_of_another_class_is_refused`: no row, journal entry or archive file is added |
| Defects are noticed | Five planted defects each fail at least one test, one of them only after D-7 |
| Import, replay and identity database tests that the selector can miss | All cases of 14 files passed. The only failures of that run were five temporary probes, which are D-4 to D-6 |
| `make test-heavy TESTS=tests/integration/test_interchange_import.py` | 1 passed |
| `make ci` | Exit 0, 4227 unit tests passed |
| `make ci-task` | Exit 0, 1009 selected tests passed |

Not run: `make ci-local`, `make ci-release` and `make test-inventree`. No gate of this task names them;
the group gate belongs to the audit.

## Task review

Not required, the group audit reviews it.

## Handoff

No work remains in this task. Plan tasks: 165 before (agent 143, human 22; CLEAR 128) and 166 after
(agent 144, human 22; CLEAR 129). This task left the plan. `own-export-after-review` and
`restored-object-replay` joined the group and the `Requires` of `compact-keys-implementation-audit`,
and `import-producer-in-rebuild` has a new case. Next agent task: `import-producer-in-rebuild`. The
capability `data-interchange` keeps its status.
