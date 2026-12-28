# Import producer in rebuild

## Work contract

```markdown
#### import-producer-in-rebuild

A rebuild changes the rights and the keys of claims that were imported with `--producer`.

- Serves: `data-interchange` -- [Data interchange](../design/spec.md#data-interchange)
- Agent status: CLEAR
- Dependencies: [Record 0166](records/0166-data-interchange-unknown-package-subject.md), discovered
  work D-9. Observed: `kn interchange import --producer other-host` of a package of `other-host`
  keeps the licence `CC0-1.0`. A rebuild with `KN_INSTANCE_ID=local` reads the package as one of
  another producer: the four claims get the rights `owner_private` and other keys, and the facts
  change with them. [Record 0167](records/0167-data-interchange-foreign-identity-attributes.md),
  discovered work D-4. Observed: an own package whose field names an object of this instance that it
  does not list imports. After a change of `KN_INSTANCE_ID` the rebuild stops with
  `name an object of this package or of an earlier import`.
  [Record 0168](records/0168-data-interchange-refused-load-rebuild.md), D-14. Treating this failure
  as an earlier refusal rebuilt one claim out of three.
  [Record 0170](records/0170-data-interchange-own-package-known-objects.md), D-3. Observed: another
  producer brought an organization with an LEI, and an own package states it. After a change of
  `KN_INSTANCE_ID` the rebuild stops with `the package identity needs review`, because the replay takes
  the package producer as the issuer of the LEI.
- User-visible outcome: A rebuild gives the claims of each import, whatever instance ID the
  environment has.
- Scope boundary: The local producer of an import and of its replay. The command line and the
  package format do not change.
- Data and artifact paths: `src/kn/interchange/importer.py`, `src/kn/interchange/import_model.py`, `tests/integration/test_package_subjects.py`.
- Execution path: Add a failing rebuild after an import with the flag, and one after a change of
  `KN_INSTANCE_ID`. Then keep with the import whether its producer was the local one, and read that
  in the replay. Define the result for earlier imports, which did not keep it.
- Acceptance gates: The claims, facts and journal are the same after a rebuild in both cases, also
  for an own package whose field names an object that it does not list. After renaming the instance,
  restore all three claims for the part and its unlisted manufacturer in D-14 with no refused
  packages. The own package of record 0170 D-3 gives the same claims and journal after the renaming.
  Check both new and earlier captures. An earlier import otherwise rebuilds as before.
  `make ci` passes.
- Documentation target: [Data interchange](current/data-interchange.md).
```

## Failure cases

Record opened before implementation at `1a7f9ba`. Initial `make plan-status`: 166 tasks, 144 agent, 22
human; BLOCKED BY HUMAN=9, CLEAR=129, HUMAN-GATED=13, RUN NEEDED=15; DELIVERY=156, MODEL=10. The four
cited records are accepted and no task is required first.

- Order and time:
  - The flag names another instance than the environment. A rebuild keeps rights, keys and facts.
  - The instance is renamed after an own import, or renamed to the producer of a foreign one. Both
    keep their claims.
  - The same file is imported again under another instance ID. The first import decides, nothing is
    added, and a warning says so.
  - An empty statement of an own package waits, and a package read as foreign brings the older value.
    The empty statement keeps the rights of its own import.
- Recovery:
  - The import stops after the archive commit. A rebuild under another instance ID completes it with
    the rights of the import.
  - A capture of each earlier rule rebuilds after a renaming, also a second own package that mints and
    links nothing.
  - A recorded object value that cannot be resolved still rolls the rebuild back.
- Bad input: The journal of an earlier capture does not tell whose package it was. The environment
  decides, as before.
- Scale: A capture of the new rule needs no journal lookup. An earlier one reads the events once, as
  its replay already reads all versions, so there is no test of its own.

## Implementation and decisions

- **Where it is kept.** The capture names one of two import rules, `OWN_CODE` or `FOREIGN_CODE`, in its
  existing `code_sha256`. The archive format does not change, and an import that stopped before the
  journal has the answer too.
- **One reader.** `own_import` in the new `kn.interchange.import_producer` answers for a replay, a
  repeated import and a waiting statement.
- **The first import decides.** A repeated import of the same bytes repeats the original rule, as it
  already did for the validity. It logs a warning when the local producer now differs.
- **Earlier captures.** The journal tells it when the importer itself minted or linked an object under
  its own KN ID, or when the engine minted another ID for one that this instance does not have. Without
  such an event an own object of an earlier package of that producer decides, and then the environment,
  as before. A link by the matching engine decides nothing, because both kinds of import write it.
- **Known limit of the inference.** An earlier foreign package can bring no new object after an own one
  of the same producer. It is then read as own. The journal is identical in both cases, so nothing can
  tell them apart. Packages of the current rule are not affected.
- The database cases are in the new `tests/integration/test_import_producer.py`, because
  `test_package_subjects.py` is above the size aim already. Tests of earlier rules now replace
  `capture_code`, which took the place of the constant `CAPTURE_CODE`.
- `test_rebuild_cannot_discard_an_accepted_reference_after_a_rename` expected the failure that this task
  removes. It keeps its check of the rollback, now with a forced wrong reading.

## Discovered work

| ID and affected path | Trigger, evidence, expected and observed behavior, impact | Verified fix and check result or linked task ID and acceptance check |
| --- | --- | --- |
| D-1, `data-interchange`, `due` in `import_waiting.py` | An own package has an empty statement that waits, and a package read as foreign brings the older value. The waiting statement was loaded with the reading of the incoming package, so its rights were wrong | Fixed. `test_a_waiting_statement_keeps_the_rights_of_its_own_import` passes, and fails when the old reading is planted |
| D-2, `data-contracts`, `derivations.json` | The first `make ci` stopped in `contract-check`: `kn.interchange.import_model:<module>: 7 hash(es), 5 inventory entry(ies)`. The two new rules were not in the inventory | Fixed. Both are listed as `integrity_digest`, and `make ci` passes |
| D-3, `data-interchange`, `_accept` in `importer.py` | A package is imported under a wrong instance ID. The same file under the right one adds 0 claims, and a rebuild repeats the first reading. Before this task a rebuild under the right ID changed the rights. Nothing can correct the import now | New task `import-producer-correction`: a correction gives the KN IDs and rights of an own import, the same after two rebuilds |

## Acceptance evidence

Status: accepted.

With only the environment deciding, all 34 cases of the first draft failed. One of them, the waiting
statement, had a wrong fetch date in its fixture. After the correction its planted defect fails it.
The draft ran every earlier rule; the kept cases use the current rule, one from before the check and
the last one before this task.

| Gate | Evidence |
| --- | --- |
| Claims, facts and journal are the same after a rebuild of an import with the flag | `test_an_import_with_the_flag_keeps_its_rights`, for an own and a foreign package under three instance IDs, with equal rows and journal bytes |
| The same after a change of `KN_INSTANCE_ID`, with an object that the package does not list | `test_an_own_part_of_an_unlisted_manufacturer_survives_a_rename`: the three claims of record 0168 D-14, and no refused package |
| The own package of record 0170 D-3 | `test_an_own_statement_of_an_identifier_of_another_source_survives_a_rename` |
| New and earlier captures | Each of these tests, and `test_an_own_package_of_known_objects_survives_a_rename`, for three import rules |
| An earlier import otherwise rebuilds as before | `test_the_environment_decides_when_the_journal_does_not_tell`, and the unchanged cases of earlier rules in `test_import_validity.py`, `test_emptied_observations.py` and `test_package_merges.py` |
| An interrupted import | `test_a_stopped_import_is_completed_under_its_own_producer` |
| Defects are noticed | Two planted defects, the reading of a waiting statement and the scope of the journal events, each fail one test |
| `make test-heavy` for `test_interchange_import.py` and `test_interchange_reorder.py` | 2 passed |
| `make ci` | Exit 0, 4227 unit tests passed |
| `make ci-task` | Exit 0, 4355 selected tests passed |

Not run: `make ci-local`, `make ci-release` and `make test-inventree`. No gate of this task names them;
the group gate belongs to the audit.

## Task review

Not required, the group audit reviews it.

## Handoff

No work remains in this task. Plan tasks: 166 before and 166 after (agent 144, human 22; CLEAR 129).
This task left the plan. `import-producer-correction` joined the group and the `Requires` of
`compact-keys-implementation-audit`. Next agent task: `shared-identifier-issuers`. The capability
`data-interchange` keeps its status.
