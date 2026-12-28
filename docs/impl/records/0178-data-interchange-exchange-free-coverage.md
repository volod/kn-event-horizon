# Exchange-free coverage

## Work contract

```markdown
#### exchange-free-coverage

Shared helpers and the group history depend on the package import, so its removal would take working
code and coverage with it.

- Serves: `data-interchange` -- [Data interchange](../design/spec.md#data-interchange)
- Agent status: CLEAR
- Dependencies: [Record 0175](records/0175-adhoc-scope-control-and-exchange-scope.md), which lists the
  callers. The InvenTree import uses `import_identity.load_profiles` and `import_values.typed_value`,
  the reviews use `import_model.PACKAGE_SOURCE_ID` and the rule for a rejected package match, and the
  export uses `import_order`, `import_issuers`, `import_model` and `import_identity.stating_record`.
  `tests/integration/test_integrity_history.py`, `tests/integration/test_model_baseline.py` and tests
  of facts, reviews and validity load their records from packages.
- User-visible outcome: Every kept behavior has its code and its checks outside the package import.
- Scope boundary: Move helpers to the modules that own them, and load the test records through an
  ordinary source or the scripted InvenTree instance. The package import still works and behavior
  does not change.
- Data and artifact paths: `src/kn/interchange/`, `src/kn/identity/`, `src/kn/review/`,
  `tests/integration/`, `tests/interchange/`.
- Execution path: List each test that imports a package with the kept behavior that it checks, or
  `import only`. Move the first kind, plant one defect for each moved group, and then move the helpers.
- Acceptance gates: Only the package import, its commands and its replay import `importer` or
  `import_*` of `kn.interchange`, and a test holds this. The record maps each test to its surviving
  assertion. Each planted defect fails a moved test. `make test-history`,
  `make test-heavy TESTS=tests/integration/test_integrity_history.py` and `make ci-local` pass.
- Documentation target: [Data interchange](current/data-interchange.md).
```

## Failure cases

Record opened before implementation, from revision `843515d`. No other task is required.

- Order and time:
  - Two sources load in either order, and a page is fetched with the clock set back. A rebuild
    restores each batch in the order of the loads, without a package among them.
  - A reading is emptied by a later delivery of an ordinary source. The export states it as empty
    under the conditions of its value, also through an earlier empty claim.
  - A decision survives a claim that arrives later and is dated earlier.
- Recovery:
  - The scripted InvenTree import stops before its commit. A rebuild completes it, and a repeated run
    adds nothing. Two rebuilds of the whole history give the same rows, journal and archive.
  - A rebuild waits for a running load of an ordinary source, and both finish.
- Bad input:
  - `verify_bytes` alone refuses each damaged package: members, counts, encodings, duplicate keys and
    objects, ties, retired claim keys, and instants outside the calendar or the key range.
  - The value of an emptied claim was withdrawn. The export reports the loss and guesses nothing.
  - Kept code or a kept test imports the package import, by any form of an import statement. The
    boundary test names the file.
- Scale: Not applicable. The helpers move without a change, and no loop is added.

## Test map

"Kept" names the behavior and its surviving assertion outside the package import. The files marked
`import only` are the list `IMPORT_ONLY` of `tests/interchange/test_import_boundary.py`. Paths are below
`tests/`.

| Test file at the start revision | Kept behavior and surviving assertion | Import only |
| --- | --- | --- |
| `integration/test_integrity_history.py` (1) | Kept whole, loaded by the scripted InvenTree instance and an ordinary public source: `test_durable_history` | None |
| `integration/test_model_baseline.py` | Not affected: its `import_package` is the SATCOM importer (D-1) | None |
| `integration/test_interchange_observation_export.py` (1) | Each observation, price break and substitute with conditions, value, provenance and journal order, and identical bytes of two exports: `integration/test_stated_export.py::test_an_export_states_each_observation_and_substitute` | The round trip |
| `integration/test_emptied_observations.py` (18) | An emptied reading clears no other, conditions of an emptied claim, a withdrawn value, a set without members and an earlier empty claim: the five tests of `test_stated_observations.py` | Waiting statements, stopped imports, unknown subjects, earlier rules |
| `integration/test_import_validity.py` (4) | An interval reaches the export, and a change of only the interval is current: `integration/test_stated_intervals.py` | The round trip, earlier rules and waiting |
| `integration/test_package_decisions.py` (1) | A decision survives a correction dated earlier: `integration/test_stated_corrections.py::test_a_decision_survives_a_correction_dated_before_the_reviewed_values` | None, the file is removed |
| `integration/test_package_corrections.py` (6) | A missing predecessor is refused: `test_stated_corrections.py::test_a_correction_without_the_previous_claim_is_refused`. The last value of one instant: `engine/test_simultaneous_captures.py`. Empty on first sight: `identity/test_tracking.py::test_a_field_first_stated_empty_has_nothing_to_clear`. A stopped load: `integration/test_inventree_import.py` | The other five |
| `integration/test_rebuild_locks.py` (6) | Kept. Its organization comes from an ordinary load, and the new session `_source_load` holds the lock order | The import session, now `integration/test_import_locks.py` |
| `engine/test_package_replay.py` (2) | The order of two sources and a clock that was set back: `engine/test_source_replay.py` | Both, with a package between the pages |
| `engine/test_replay_order.py` | Kept: the order rules of `as_loaded` | The waiting rounds, now `engine/test_waiting_packages.py` |
| `integration/test_interchange_import.py` (2), `test_interchange_reorder.py` (1), `test_package_merges.py` (7), `test_import_producer.py` (8), `test_refused_load.py` (6) | None | All |
| `integration/test_package_subjects.py` (9), `test_own_packages.py` (8) | An owned item stays where a split put it: `integration/test_tracked_claim_projection.py`. Records of a retired object: plan task `retired-record-loads` | All |
| `integration/test_foreign_references.py` (3), `test_foreign_identities.py` (8), `interchange/test_foreign_references.py` (6) | Names of objects and the order of identities: `engine/test_object_references.py`, `engine/test_identity_names.py`. The attribute of a survivor: `interchange/test_interchange_key_independence.py` | All |
| `integration/test_package_reviews.py` (13) | A match of an ordinary source waits for a person: `integration/test_inventree_matching.py::test_a_name_match_waits_for_a_person_and_then_loads`, `integration/test_review_queue.py`, `review/test_identity_effects.py` | All |
| `integration/test_reexported_merges.py` (6), `test_shared_identifiers.py` (8) | What an export states of a merge: `interchange/test_export_identifiers.py`. Public and private issuers: `identity/test_issuers.py`, `integration/test_identity_resolution.py` | All |
| `interchange/test_interchange_key_independence.py` | Kept, read by `verify_bytes` | The order of a first load, now `interchange/test_import_order.py` |
| `interchange/test_emptied_conditions.py` | Kept, read by `verify_bytes` | Field version and waiting, now `test_import_emptied_fields.py` |
| `interchange/test_import_validity.py` | Statement, tie, empty interval and open end: `interchange/test_field_validity.py` | The versions, same file name |
| `interchange/test_export_identifiers.py` | Kept: the stated identifiers | The merges that a reader makes, now `test_import_merge_proofs.py` |
| `interchange/test_package_integrity.py` | Kept by `verify_bytes`, with a new check of another contract version and digest | An older package, now `test_import_members.py` |
| `interchange/test_instants.py` | Kept, with `test_a_package_outside_the_calendar_is_refused` | Nothing archived, now `test_import_instants.py` |
| `interchange/test_package_import.py` | Locator reference, supply columns, first and last day, longest provenance and refused provenance: `interchange/test_package_records.py` | Licences, versions, extensions and the plan |
| `interchange/test_foreign_claims.py` | Kept: an export names itself only on its own claims | The reference through an import, now `test_import_claim_references.py` |
| `interchange/test_relation_grouping.py`, `test_observation_export.py`, `review/test_identity_effects.py`, `keys/test_retired_keys.py` | Kept, helpers from `package_records` and `verify_bytes` | None |
| `identity/test_issuers.py`, `identity/test_key_independence.py` | Kept, the second with a digest of its own as the version | The issuer of an own value, now `interchange/test_import_issuers.py` |
| `interchange/test_disconnected_import.py`, `test_package_merges.py` | None | All |

## Implementation and decisions

- The rules that kept code shares with the import have modules of their own: `package_records` (the
  source record of a package record), `field_values` (a field as a claim statement) and
  `package_ties` (tied statements). `load_profiles` stands in `kn.identity.profiles` and replaces
  two copies. `IdentifierKey` stands in `kn.identity.issuers`, and `shared_private_values` in the
  export of identifiers, its only kept user. The import modules import these names.
- `seal_package` had no caller outside the tests. It is now the test helper
  `tests/interchange/sealing.py`, and `_seal_manifest` left the inventory of hashes.
- `tests/integration/stated_source.py` is an ordinary source for tests. It takes records in wire form,
  mints their KN IDs in the journal and tracks one delivery for each record. A rebuild takes its records
  at the point where it replays the archive, so reviews replay after them, as in production.
- The boundary test reads the syntax tree of all production code and tests. It finds an import in
  each form, a late import and a patched dotted name. It also refuses a kept test that uses an
  import-only file.

## Discovered work

| ID and affected path | Trigger, evidence, expected and observed behavior, impact, root cause | Verified fix and check result or linked task ID and acceptance check |
| --- | --- | --- |
| D-1: `docs/impl/plan.md`, this task | The task says that `tests/integration/test_model_baseline.py` loads records from packages. It calls `kn.domains.space.satcom.importer`, which has a similar name. No impact on the code | False alarm. The test needs no change, and the boundary test tells the two importers apart |
| D-2: `src/kn/identity/lifecycle.py`, `src/kn/review/facts.py` | An organization has an emptied website and an open `empty_claim` item. A review merges a second organization with a website into it. Expected: the live review items equal those of a rebuild. Observed in four of four runs: the live item stays, and a rebuild does not open it. Root cause: a merge does not settle what depends on the object | `identity-change-effects`. It has this case, and its gate compares stored data with a rebuild after each change |
| D-3: `src/kn/interchange/export/identifiers.py` | The history exports a snapshot of an InvenTree import. Observed: `$/identifiers/0/namespace: schema: use the required pattern`. The defect was known. The history removes the identifiers before the export, which would hide the fix | `natural-key-export`. Its gate now exports the whole snapshot of the history |
| D-4: `src/kn/identity/calibration/run.py`, `src/kn/interchange/import_identity.py` | Two functions read the match profiles, one for the calibration and one for the imports. A change of one would not reach the other | Fixed. One `load_profiles` in `kn.identity.profiles`. `tests/identity/test_calibration.py` fails when it finds no profile |
| D-5: `tests/interchange/test_package_integrity.py` | Only the import had a test that a package of another contract version is refused. `kn interchange validate` promises the same | Fixed. `test_a_package_of_another_contract_is_refused` |
| D-6: `docs/impl/plan.md`, `public-identifier-spellings` | The task names `test_shared_identifiers.py`, which ends with the import | Fixed. The task names `test_identity_resolution.py` |

## Acceptance evidence

Status: accepted.

| Gate | Result |
| --- | --- |
| Only the package import, its command and its replay import `importer` or `import_*` | `tests/interchange/test_import_boundary.py` passes for production code and tests |
| The record maps each test to its surviving assertion | [Test map](#test-map) |
| Each planted defect fails a moved test | 22 defects, listed below. Each was removed again |
| `make test-history` | Passes, 1 test |
| `make test-heavy TESTS=tests/integration/test_integrity_history.py` | Passes, 1 test |
| `make ci-local` | Passes: static checks, unit tests, database tests, history and SKOS |

Planted defects, each with a test that failed:

| Group | Defect | Failed test |
| --- | --- | --- |
| Ties | No conflict of two values | `test_two_statements_of_one_fetch_time_are_refused` |
| Field values | The end of an interval is lost | `test_a_statement_has_the_interval_of_its_field` |
| Package records | The key ignores conditions; the field suffix stays | `test_an_emptied_reading_names_the_record_of_its_value`; `test_the_fields_of_one_package_record_name_that_record` |
| Identifiers | No ambiguous private value; no proof of a merge | `test_a_private_proof_stays_beside_the_value_of_another_issuer`; `test_a_merge_states_its_proof_on_both_objects` |
| Verification | An object listed twice is accepted | `test_an_object_listed_twice_is_refused` |
| Claim reference | The reference of another producer is lost | `test_export_reads_claim_key_and_version_from_the_locator` |
| Reviews | A rejected package match gives no object | `test_only_a_rejected_match_of_a_package_gives_its_record_an_object` |
| Match profiles | None is found | `tests/identity/test_calibration.py` |
| Order of a replay | Capture order, in a unit and in a database test | `test_batches_of_different_sources_replay_in_the_order_of_their_loads`; `test_a_rebuild_keeps_the_order_of_two_sources` |
| Boundary | A kept module uses the import | `test_only_the_import_its_command_and_its_replay_use_the_package_import` |
| Observations | Conditions of the earlier claim are not read; claims in key order | Four tests of `test_stated_observations.py`; `test_an_export_states_each_observation_and_substitute` |
| Intervals | The export leaves them out | `test_a_statement_that_changes_only_its_interval_is_current` |
| Corrections | Reviews are ignored; a missing predecessor is accepted | Both tests of `test_stated_corrections.py` |
| Locks | The rebuild locks tables before it takes the identity lock; a reader takes no lock | The `_source_load` session; at least six reader tests |
| History | A private price is exported; a rebuild skips an unfinished import | `test_durable_history` |

A 23rd defect, that the verification accepts another contract digest, failed no test: the manifest
validation of `kn.interchange.packages` refuses the same package with the same rule.

## Task review

Not required, the group audit reviews it.

## Handoff

- Tasks: 201 before, 200 after. `instance-exchange-removal` is ready and is the priority agent task.
- The package import still works. `instance-exchange-removal` deletes the files of `IMPORT_ONLY`
  with it.
- Changed tasks: `identity-change-effects` (D-2), `natural-key-export` (D-3),
  `public-identifier-spellings` (D-6) and `instance-exchange-removal`, which names what to remove.
