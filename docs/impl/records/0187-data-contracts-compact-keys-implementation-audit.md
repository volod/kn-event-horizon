# Compact keys implementation audit

## Work contract

```markdown
#### compact-keys-implementation-audit

Later contracts and domain pipelines will copy whichever key and digest conventions this group
leaves.

- Serves: `data-contracts` -- [Data contracts](../design/spec.md#data-contracts)
- Agent status: CLEAR
- Dependencies: The accepted task records of the group and the [implementation
  audit](../guide/planning-workflow.md#implementation-audits) checks.
- User-visible outcome: Key and digest roles are verified end to end, and every finding has a
  disposition before the development baseline freezes.
- Scope boundary: Key roles, derivation, generated types, display policy, and journal and ledger
  replay. Surrogates and partitions belong to `internal-surrogate-evaluation`. Fixes only; new
  behavior becomes plan tasks.
- Data and artifact paths: `src/kn/`, `generated/`, `tests/`, `docs/impl/plan.md` and the task
  record.
- Execution path: Rerun the group's acceptance commands and the identifier design's corner cases.
  Plant a 64-hex value in a content key column, a column without a role, a key of the wrong kind, a
  truncated integrity digest, a tie decided by key and a review with a changed target. Search for
  any reader of a 64-hex key. Then complete the six checks.
- Acceptance gates: Every group gate reproduces. The record holds the complete gate matrix for the
  shared and KN-specific gates and corner cases:
  - G7 covers required and optional checks, and concurrent identical and conflicting writes;
  - G8 covers each adopted engine and the fetch ledger;
  - G9 covers restore, withdrawal, purge, re-ingestion and audience filtering;
  - G10 records the declared budgets and the measured logged-table writes with full validation.

  The record keeps the counts of `tests/integration/test_identity_write_scale.py` from
  `make test-heavy TESTS="tests/integration/test_identity_write_scale.py -rP"`, which prints them.
  Investigate increases beyond the test's limits using the
  [steps for a work count test](../guide/development.md#a-work-count-test-fails).
  Decreases and block growth up to twice the small baseline are allowed.

  Every finding has a severity, evidence and a disposition, no `blocker` is accepted, and every fix
  starts from a failing regression test. `make ci` and `make ci-release` pass.
- Documentation target: [Data contracts](current/data-contracts.md).
```

## Failure cases

- Order and time: two equal and two different decisions recorded together, claims of one time, captures
  of one batch in another order. See D-1, D-2 and the planted defects.
- Interruption and concurrency: two sessions that write one key with equal content, with other content
  and with a rollback; a retention sweep between the capture and the load of a run. See D-3 and D-4.
- Recovery: a withdrawal, a purge, a restore and content that arrives again, each before and after a
  rebuild. See D-5, D-6, D-7 and D-8.
- Bad input: a 64-hex value, a key of another kind, a short digest, a column without a role, an approval
  of another payload.
- Scale: the counts of the identity write at 5,000 and 50,000 objects.

## Implementation and decisions

Work started from revision `67bffb3` with a clean checkout. No `Requires` task was open. The group is
records 0129 to 0164 without the numbers that belong to other work, and the key study 0124. Its base
revision is `090f003`.

Decision of the owner on 2026-12-29, about purged content that a source delivers again: the
retention policy file that `kn raw enforce-retention` already reads gets a rule that readmits a
purge scope from a stated date. Without the rule, purged content stays out and each run reports it.
The alternatives were a command that lifts one purge, and a purge that never ends. The
[identifier design](../../design/identifiers.md#corner-cases) and the
[specification](../../design/spec.md) state the rule, and `withdrawn-content-recapture` builds it.

Decisions of the owner on 2026-12-29, after the group review and its recheck:

- Identity attributes and identifiers follow their evidence in what KN exports. An object without a
  complete key that the audience may read is left out and listed in the loss report. This replaces
  the documented rule that they always stay. The alternatives were to remove them only after a
  withdrawal, and to keep them always. `identity-attribute-suppression` builds it.
- The audit closes with the major findings D-5 and D-7 scheduled and not fixed. Both are defects of
  retention and not of keys or digests, and they need another stored format. The alternative was to keep
  the audit open until both tasks are done.
- The audit also closes with the major finding D-13 scheduled. The first question had not named it,
  so it was asked on its own after the recheck. The alternatives were to fix it in this audit, and a
  human task.

The tasks belong to the group that `documented-limits-implementation-audit` closes.

Other decisions:

- A decision between two values reads `kn.review.selection` in every consumer. An acceptance and a
  rejection of one time leave the value of KN, because a rejection comes last.
- A withdrawn claim leaves an export at once, but it still supersedes the claim that it replaced. The
  specification says that a replaced value does not return.
- A column description is a part of the generated documents, so lint refuses one that calls a UUID
  key a SHA-256. 29 descriptions from the time before the group were wrong.
- A check of the stored values, `tests/integration/undeclared_keys.py`, complements lint, which
  reads only names and descriptions.

### Audit checks

| Check | Result |
| --- | --- |
| Implementation validation | Every gate of the group reproduces through `make ci-release`, before and after the fixes, and through the write scale test |
| Specification conformance | The matrices below map each gate and row to a test. Gaps were D-1 to D-8 and D-10 to D-17 |
| Design scope | Expensive to change later: the 53 kinds and their recipes, the roles, the `uuid` and `bytea` columns, the binary ledger columns, and the withdrawal receipts. The receipts miss the replaced claim (D-5), and `withdrawn-evidence-rebuild` changes them before the first release. New kinds, columns and engines extend the registry without a change of a key |
| Corner cases | The matrices below |
| Best practices | `make ci` passes. No new dependency, credential or absolute path. The changed modules are typed |
| Debt | One parallel implementation of a rule (D-1), removed. No skipped check and no `TODO` note in the key modules |

### Gate matrix

The owner of every KN row is this repository. kn-ontology `3.1.0` shows G1 to G4 for the shared library
and its vectors.

| Gate | Tests and result |
| --- | --- |
| G1 Inventory | `test_a_column_that_identifies_something_needs_a_role`, `test_the_reviewed_inventory_describes_the_code`, `test_a_new_hash_needs_an_entry`, and the check of stored values in `test_rebuild_projects_each_observation_once` and `test_a_replay_and_a_rebuild_reproduce_the_import_without_a_network` |
| G2 Canonicalization | `test_a_second_derivation_gives_every_vector` derives every KN vector with the independent `tests/keys/oracle.py`. `test_every_registered_recipe_is_bound_to_the_registered_contracts` |
| G3 Conflicts | `test_changed_content_under_a_stored_key_is_refused`, `test_a_key_stored_with_other_content_fails_the_whole_batch`, `test_two_sessions_that_write_one_key_store_one_row`, `test_database_refuses_a_second_active_binding_and_a_changed_replay` |
| G4 Evolution | `test_a_new_descriptive_column_leaves_every_key_unchanged`, `test_a_registry_that_differs_from_its_pin_is_refused`, `test_the_key_space_extends_every_producer_kind` |
| G5 Historical compatibility | Not applicable before the first release: no earlier form is read. `tests/keys/test_retired_keys.py` shows the named refusal at each reader |
| G6 Semantic equivalence | `tests/evidence/test_key_independence.py`, `tests/supply/test_key_independence.py`, `tests/identity/test_key_independence.py`, `tests/identity/test_match_key_independence.py` and `tests/interchange/test_interchange_key_independence.py` hold the literal baseline of record 0138 under other key values |
| G7 Database integrity | Required and optional checks: `test_generated_key_checks_are_definite_for_every_value`, `test_a_value_of_another_form_violates_the_check`. References: `test_a_reference_to_no_stored_row_violates_the_foreign_key`. Concurrent identical and conflicting writes: `test_two_sessions_that_write_one_key_store_one_row`, new with D-3. Partition bounds: no KN table is partitioned; `internal-surrogate-evaluation` owns that decision |
| G8 Lake interoperability | The adopted engine is PyArrow with the Parquet fetch ledger: `test_ids_and_digests_are_binary_and_read_back_as_text`, `test_key_columns_have_a_fixed_width_and_need_no_statistics` (new with D-8, statistics on and off), `test_archive_and_ledger_replay_in_the_declared_order`. Iceberg, Trino, Spark and DuckDB are not adopted and not verified |
| G9 Rights and restore | Restore and reindex: `tests/archive/test_restore.py`, `tests/archive/test_retention.py`, `test_tombstones_hide_stale_rows_and_purged_revisits`. Withdrawal: `tests/engine/test_retention.py`, `tests/engine/test_concurrent_withdrawal.py`. Republication: `tests/integration/test_withdrawn_export.py`, new with D-2, and `tests/integration/test_stored_plan.py`, new with D-12. Identity attributes are still published (D-13, scheduled). Audience: `test_selection_is_audience_specific_and_hides_restricted_evidence`, `test_the_package_holds_every_book_rule`, `test_a_plan_is_deterministic_and_omits_a_restricted_value`. Re-ingestion: withdrawn content stays suppressed, but a permitted new capture does not return either (D-7, scheduled). Re-keying: not applicable, no key is re-derived in place |
| G10 Performance | `make test-heavy TESTS="tests/integration/test_identity_write_scale.py -rP"`, see the counts under Acceptance evidence. All 148 KN tables are logged, and validation and conflict checks were on |

### Corner-case matrix of KN

| Row | Test, or the reason why it cannot occur |
| --- | --- |
| Two rebuilds from the same archive and journals | `test_identity_replay_twice_and_database_drop_preserve_all_rows`, `test_two_rebuilds_reattach_the_original_queue_decision`, `test_review_decisions_reproduce_canonical_facts_after_two_rebuilds`. A withdrawn correction is the exception: D-5 |
| A rebuild under an incompatible registry snapshot | `test_a_rebuild_under_another_registry_snapshot_changes_nothing` |
| A book package under another registry snapshot, or of another schema version | `test_a_package_from_another_release_is_refused` |
| A book document whose key does not derive from its text | `test_a_document_key_that_does_not_derive_from_its_text_is_refused` |
| Two decimals that differ in the 38th digit | `test_distinct_exact_decimals_keep_distinct_text`, `test_identifying_paths_keep_distinct_values` |
| Two corrections recorded at the same instant | `test_branched_corrections_at_one_time_give_one_successor_set`; two decisions: `test_acceptances_recorded_together_name_one_decision_in_every_order` |
| Values `0, 1, 2` with tolerance 1 | `test_an_accumulated_tolerance_chain_groups_from_the_lowest_value`, `test_an_equal_rank_tolerance_chain_conflicts` |
| Several claims of one record version for one field | `test_two_stored_claims_for_one_field_are_refused` |
| Two KN IDs merged | `test_a_rerun_after_a_merge_keeps_the_claims_the_version_made`, `test_long_redirect_chain_resolves_without_recursion` |
| Evidence withdrawn, then the same content captured again | It stays ineligible, also when it is permitted again: D-7 |
| Purged content captured again | It stays out, but no run reports it: D-7 |
| A purged claim without full content | `test_rebuild_recovers_claim_status_after_aborted_database_projection`, `test_retention_survives_rebuild_with_a_retained_successor` |
| A claim key from another producer | `test_export_reads_claim_key_and_version_from_the_locator`, `test_a_locator_that_holds_a_producer_key_never_decides` |
| A `local-only` book claim and an unrestricted export | `test_the_package_holds_every_book_rule`, `test_local_only_has_no_export_audience` |
| An exchange operation retried unchanged | `test_a_stopped_write_resumes_and_is_sent_once`, `test_a_create_whose_reply_was_lost_is_found_and_not_sent_again` |
| An exchange operation with a corrected payload | `test_projection_keeps_three_versions_and_idempotency_keys` for the key; `test_an_approval_does_not_cover_a_corrected_payload` for the approval, new with D-9 |
| An InvenTree part bound to a KN object | `test_every_matched_object_is_bound_once` |
| A SATCOM table row | `test_real_mixture_round_trips_and_additive_evolution_preserves_data` |
| An optional key column holding NULL | `test_generated_key_checks_are_definite_for_every_value` |
| A reference column given a key of another kind | `test_a_value_of_another_form_violates_the_check`, `test_a_foreign_key_accepts_only_what_its_target_holds` |
| A staged and an archive-backed book import | `test_a_staged_fetch_is_the_other_fetch_reference`, `test_generated_key_checks_are_definite_for_every_value` |
| A 64-hex key in a journal, ledger, package or command | The six tests of `tests/keys/test_retired_keys.py`, `test_a_retired_key_never_reaches_a_statement` |
| A review whose target text changed | `test_a_target_that_does_not_match_the_stored_claim_is_stale`, `test_changed_content_does_not_inherit_approval_and_row_scope_is_independent` |
| A layout T table partitioned by month | Cannot occur: no registered contract declares `kn.partition`. The days of a key are covered by `test_the_day_of_a_key_is_the_day_of_its_instant` |
| Archive IDs in the fetch ledger | `test_archive_and_ledger_replay_in_the_declared_order` |
| Two sources with one native ID | `test_one_native_id_in_two_sources_gives_two_records`, new in this audit; `test_one_native_id_on_two_counterparts_gives_two_keys` |
| An archive fetch ID in upper case or of another version | `test_only_the_archive_spelling_of_a_fetch_id_is_key_input` |
| Two concurrent writers of conflicting records | `test_two_sessions_that_write_one_key_store_one_row` |

### Shared rows that KN owns

The rows about canonical bytes, codecs, scheme editions and layout T derivation belong to the shared
library. KN calls it for every key and replays its own vectors, positive and negative, at the first
use in each process.

| Rows | Test, or the reason why it cannot occur |
| --- | --- |
| New descriptive column, renamed column, unrelated kind | `test_a_new_descriptive_column_leaves_every_key_unchanged`, `test_the_key_space_extends_every_producer_kind` |
| Absent and null member; excess text or count | `test_an_absent_and_a_null_member_give_one_key`, `test_fitting_texts_leave_room_for_the_rest_of_every_recipe`, `test_a_review_item_has_a_key_for_any_number_of_candidates_in_any_order` |
| Times outside the days of a key, zone-less times | `test_instants_without_an_offset_are_refused`, `test_row_models_keep_the_first_and_last_instants_as_stated` |
| Planted collision in PostgreSQL and in a batch | `test_changed_content_under_a_stored_key_is_refused`, `test_a_key_stored_with_other_content_fails_the_whole_batch` |
| Imported key inconsistent with its fields | `tests/books/test_derived_keys.py` |
| Concurrent writers of one record or of conflicting records | `test_two_sessions_that_write_one_key_store_one_row` |
| Concurrent withdrawal during validation | `tests/engine/test_concurrent_withdrawal.py`, new with D-4; for a stored plan `test_a_plan_is_not_applied_after_its_evidence_was_withdrawn`, new with D-12 |
| Two lake appenders, lake batches, compaction, bucket and bloom filters | Cannot occur: the fetch ledger is one derived index that one process replaces as a whole, and `reindex.lock` serializes it |
| Legacy digests, crosswalks, journal bytes of an earlier format | Cannot occur before the first release: `tests/keys/test_retired_keys.py` |
| Review target content changed | See the KN matrix |
| Restore in another row order | `test_archive_and_ledger_replay_in_the_declared_order` |
| UUIDv7: one millisecond, clock, before 1970, two hosts | `test_ids_minted_in_one_millisecond_are_distinct`, `test_journal_order_does_not_follow_the_id_timestamp`, `test_instants_before_the_epoch_are_refused`, `test_concurrent_anchor_mint_retries_keep_uuid_after_sql_loss` |
| Merge, split, redirect chain, retired object | `test_resolve_uses_flat_redirects_and_history_follows_successors`, `test_nonactive_objects_refuse_links_and_merges` |
| Publication history of books | `test_an_unsound_history_is_refused`, `test_a_republished_document_keeps_its_predecessor` |
| Purged content arriving again | D-7 |
| Same content captured under a new fetch | The keys follow the recipe: `test_any_content_or_provenance_change_gives_a_new_claim_key`. The suppression does not follow its scope: D-7 |
| Restricted record in an unrestricted export | `test_restricted_evidence_is_withheld_and_counted`, `test_the_package_holds_every_book_rule`. The object and its identity attributes are still exported: D-13 |
| Version or variant bit flipped, foreign variant in an optional column | `test_generated_key_checks_are_definite_for_every_value` |
| Key of another kind or label | `test_a_value_of_another_form_violates_the_check`, `test_the_generated_model_accepts_only_the_declared_kinds` |

### Planted defects

Each defect was planted in a private copy of the checkout and failed the named test.

| Defect | Failed test |
| --- | --- |
| A 64-hex text passes as a key | `tests/keys/` and `test_compact_key_storage.py`, 31 failures |
| Lint accepts a column without a role | `test_a_column_that_identifies_something_needs_a_role` |
| A generated check ignores the kind, or accepts a short digest | `test_a_value_of_another_form_violates_the_check` |
| A generated check ignores the variant, or is null for one | `test_generated_key_checks_are_definite_for_every_value`, `test_postgresql_stores_uuid_and_bytes_with_definite_checks` |
| The claim key decides a tie | `tests/evidence/test_key_independence.py`, 65 failures |
| A changed review target is not stale | `test_changed_content_does_not_inherit_approval_and_row_scope_is_independent` |
| Stored content under a key is not compared, in evidence and in the exchange ledger | `test_changed_content_under_a_stored_key_is_refused`, `test_database_refuses_a_second_active_binding_and_a_changed_replay` |
| A second writer overwrites a key | `test_two_sessions_that_write_one_key_store_one_row` |
| A rebuild ignores the registry snapshot | `test_a_rebuild_under_another_registry_snapshot_changes_nothing` |
| Any outside text fits a key | `test_fitting_texts_leave_room_for_the_rest_of_every_recipe` |
| An export or a fact ignores a withdrawal | `tests/integration/test_withdrawn_export.py`, `test_retention_survives_rebuild_with_a_retained_successor` |
| The conditions of a withdrawn value are exported | `test_the_conditions_of_a_withdrawn_value_leave_the_export_with_it` |
| Every audience reads every right | `test_selection_is_audience_specific_and_hides_restricted_evidence` |
| Captures of a batch replay in reverse | `test_archive_and_ledger_replay_in_the_declared_order` |
| A restore leaves purged objects; a rebuild forgets withdrawals | `tests/archive/test_retention.py`; `tests/engine/test_retention.py` |
| A rejection recorded together does not come last | `test_decisions_recorded_together_keep_the_kn_value_whatever_their_keys` |
| A digest is displayed whole | `tests/i18n/test_digest_display.py`, 17 failures |
| A ledger key column has no fixed width | None at first, see D-8. Now `test_key_columns_have_a_fixed_width_and_need_no_statistics` |
| An approval of another payload stands | None at first, see D-9. Now `test_an_approval_does_not_cover_a_corrected_payload` |
| A snapshot, a package or an import loads a capture that was withdrawn after its read | None at first, see D-4. Now the three tests of `tests/engine/test_concurrent_withdrawal.py` |
| A load checks only the pages that it reads and not the other captures of the batch | None at first, see D-14. Now `test_a_page_copy_withdrawn_before_the_load_refuses_the_whole_batch` |
| The scan of stored values finds nothing, or misses KN IDs | None at first, see D-14. Now `test_each_stored_form_is_found_unless_the_column_declares_it` |
| Apply ignores a withdrawal; a plan names no claim, or every claim | `tests/integration/test_stored_plan.py` |
| `kn inventree apply` does not run the check | `test_plan_and_apply_from_the_entry_point_keep_and_report_an_edit` |
| A plan names no claim for a parameter, for metadata, for a native value or for a conflict, or names the claim of the provenance | None at first for three of them, see D-15. Now `tests/interchange/inventree/test_plan_claims.py` |
| The check of a plan takes no lock | None at first, see D-15. Now `test_the_check_waits_for_a_sweep_that_has_begun` |
| A number from a fact or an observation stays a Decimal, or its reading carries no claim | `tests/integration/test_stored_plan.py` |
| An import checks its manifest and not its responses | None at first. Now `test_a_response_withdrawn_after_the_read_is_noticed` |

The search for a reader of a 64-hex key found none: every use of a 64-hex form handles a digest, and
each boundary refuses it as a key with `key.form`. A read-only scan of the local `kn` database found
no key in a column without a role.

## Discovered work

| ID and affected path | Trigger, evidence, expected and observed behavior, impact, root cause | Verified fix and check result or linked task ID and acceptance check |
| --- | --- | --- |
| D-1 `src/kn/interchange/inventree/export/review.py`, `src/kn/review/selection.py` | Major. An acceptance and a rejection of one conflict, recorded at one time: the hash in the decision ID decided whether an owner edit was overwritten. A revoked decision also removed the verdict about another item. Two equal decisions of one time were cited in storage order (minor). Root cause: the export had its own copy of the rule for the latest decision | Fixed: the export reads `kn.review.selection`, and a rejection comes last. `test_decisions_recorded_together_keep_the_kn_value_whatever_their_keys`, `test_a_revoked_decision_leaves_the_one_about_the_other_item` and `test_acceptances_recorded_together_name_one_decision_in_every_order` failed before |
| D-2 `src/kn/interchange/export/claim_read.py` | Major, G9. The package and InvenTree exports still published a withdrawn observation until the next rebuild. Root cause: the reader of observations did not read `claim_evidence_status` | Fixed. Three of the four tests of `tests/integration/test_withdrawn_export.py` failed before |
| D-3 `tests/integration/test_compact_key_storage.py` | Blocker, because a gate had no test: concurrent identical and conflicting writes of one key (G7). The code was right. Root cause: the adoption record tested one session | Fixed: `test_two_sessions_that_write_one_key_store_one_row`, for a commit, other content and a rollback |
| D-4 `src/kn/interchange/inventree/imports/` | Major, G9. A sweep between the capture and the load of an InvenTree import: 130 claims of withdrawn captures were stored as available until the next sweep. The other two load paths check again, but no test held them to it. Root cause: only the import did not repeat the check under the lock | Fixed: `failed` with `integrity_lost`, nothing is stored, and the next run fetches again. `test_an_import_withdrawn_before_its_load_is_refused` failed before |
| D-5 `src/kn/engine/claim_withdrawals.py` | Major. A correction is withdrawn: the live facts have no value, as the specification says, but a rebuild makes the replaced value current again (live none, rebuilt 176.5 kg). Root cause: a receipt keeps the withdrawn claim and not the one that it superseded | Scheduled: `withdrawn-evidence-rebuild`, live state equals two rebuilds for each case |
| D-6 `src/kn/evidence/lineage.py`, `src/kn/review/queue.py` | Minor. `kn lineage` and the review queue show the content of a withdrawn claim until the next rebuild and do not say that it was withdrawn. The queue was found by reading. Root cause: each reader of claims decides alone about a withdrawal | Scheduled: `withdrawn-evidence-rebuild`, lineage names the withdrawal and shows no content |
| D-7 `src/kn/engine/snapshot.py`, `src/kn/identity/tracking/changes.py` | Major, G9. Content whose capture was withdrawn does not come back when its source delivers it again: the run reports `not_modified`, or loads the record without a claim, also after a rebuild. A value also disappears when only the first of two captures that stated it expired. Purged content behaves in the same way, and no run reports it. Root cause: a checkpoint and a known version count without a look at the withdrawal of the capture behind them | Fixed by the task `withdrawn-content-recapture` (record 0197), with a table of cases for the HTTP, curated, package and InvenTree paths |
| D-8 `tests/archive/test_ledger_storage.py` | Blocker, because a gate had no test: the fixed width of the key columns and equal results with statistics on and off (G8). The code was right | Fixed: `test_key_columns_have_a_fixed_width_and_need_no_statistics` |
| D-9 `tests/interchange/test_ledger_replay.py` | Minor. No test failed when an approval of another payload stood. The code was right | Fixed: `test_an_approval_does_not_cover_a_corrected_payload` |
| D-10 `space.service.enabling_constellations`, `space.terminal_model.compatible_systems` | Minor. One text column holds several KN IDs and declares no key. Only a fixture writes it. Root cause: the space model has no rows for a set of references | Scheduled: `space-row-writer`, rows with declared KN IDs and no exception in `undeclared_keys.py` |
| D-11 `src/kn/interchange/ledger/roles.py`, `src/kn/contracts/key_roles.py` | Minor, G1. Six ledger columns, `bindings.series` and `record_version` of five tables, can hold a SHA-256 and declared no role. 29 descriptions still called a UUID key a SHA-256. Root cause: lint reads only names and descriptions, and it did not compare a description with the type | Fixed: the roles are declared, `undeclared_keys` reads the stored values, and lint refuses such a description. `test_a_native_key_is_not_described_as_a_digest` failed before |
| D-12 `src/kn/interchange/inventree/export/` | Major, G9, R-3 of the review. A stored InvenTree plan was applied after the evidence behind its values was withdrawn, so withdrawn content reached another system. Root cause: a plan kept its values without their claims, and apply looked only for identity changes | Fixed: a plan names its claims, and apply refuses it before the first request and before each object. `tests/integration/test_stored_plan.py` |
| D-13 `src/kn/interchange/export/query.py`, `src/kn/interchange/inventree/export/bodies.py` | Major, G9, R-4. A package publishes identity attributes and identifiers to an audience without a right to them, and after a withdrawal, a purge and a rebuild (22 of 22 objects). A plan creates new objects with the same attributes. Root cause: they are read from the identity events, which state neither rights nor withdrawal | Fixed by the task `identity-attribute-suppression` (record 0203), after two decisions of the owner |
| D-14 `tests/` | Minor, R-5 and R-6. No test failed when a load checked only its pages, or when the scan of stored values found nothing. Root cause: each was tested only where nothing was wrong | Fixed with the two tests in the table above |
| D-15 `src/kn/interchange/inventree/export/choose.py` | Minor, found by the recheck. The fix of D-12 took the claim from the provenance, which can name the claim of another instance. Such a plan would be refused for ever. It cannot occur yet, because KN imports no package. Metadata, parameters, conflicts and the lock had no test | Fixed: a reading carries the stored claim apart from its provenance. `tests/interchange/inventree/test_plan_claims.py`, `test_a_value_that_cites_another_instance_does_not_block_its_plan`, `test_the_check_waits_for_a_sweep_that_has_begun` |
| D-16 `src/kn/interchange/export/query.py`, `src/kn/interchange/inventree/export/choose.py` | Major, found by the recheck, outside the scope and older than this group. `kn inventree plan` could not save a plan with a price or another number from the database: PostgreSQL returns a Decimal, and only the package export turned it into its wire form. A parameter was also sent as a JSON number or boolean. InvenTree 1.7.6 stores `5` as the text `5`, which was reported as different, and answers 400 to a boolean, which ended the apply. Root cause: tests stated values that were already in wire form, and the scripted instance stored any JSON | Fixed: `wire_form` in `src/kn/interchange/field_values.py` is the one conversion of stored values, and a parameter is sent as text. The scripted instance answers like the real one. `test_a_plan_with_a_stored_price_is_saved_and_loaded`, `test_a_number_or_flag_is_the_text_of_its_parameter` |
| D-17 `src/kn/interchange/inventree/export/` | Minor, outside the scope, found with the live check of D-16. InvenTree refuses a part whose company is not flagged as its manufacturer or supplier, so a company without that role ends an apply. Nothing wrong is written | Fixed by the task `inventree-company-roles` (record 0204) |

## Acceptance evidence

Status: accepted.

| Gate | Result |
| --- | --- |
| `make ci-release` on the untouched checkout | Pass. The gates of the group reproduce |
| `make ci-release` on the code before the review | Pass: 4,381 unit, 418 database, 1 recovery history, SKOS, 20 heavy and 26 InvenTree tests |
| `make ci-release` on the final code, first run | Fail, 1 of 26 InvenTree tests. The others passed: 4,386 unit, 426 database, 1 recovery history, SKOS and 20 heavy tests |
| `make ci-release` on the final code, second run | Fail, the same InvenTree test |
| `make ci-release` on the final code, third run | Pass: 20 heavy and 26 InvenTree tests on a new test stack. The unit, database, recovery and SKOS passes of the first run were reused, because the tested inputs were identical |
| `make ci` | Pass, also as part of `make ci-release` |
| `make test-heavy` for the write scale | Pass, counts below |
| Planted defects | Each defect of the table above fails a named test now |
| `make db-rebuild` and `make db-verify` of the local `kn` | Pass after the change of the contract descriptions. The later fixes change no contract |

No gate was skipped. `test_the_live_catalogue_imports_repeats_and_rebuilds` failed twice because of
data that this audit had left in the shared InvenTree test stack. A live check of D-16 had created
companies, templates and a part, and a list with one more part costs the import one more request.
The test token may not delete a part, so the owner approved `make inventree-test-reset`. The code
and the test did not change. The check is not part of the tests, because KN never deletes what it
creates there. Its answers are in `$DATA_DIR/compact-keys/0187/inventree-parameter-text.txt`.

Counts of `make test-heavy TESTS="tests/integration/test_identity_write_scale.py -rP"`, which passed
in 198 s with full validation and conflict checks on logged tables:

| Objects | Statements | Scans | Rows | Steps | Elements | File bytes | Blocks |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 5,000 | 17 | 31 | 25 | 2911 | 24 | 0 | 209 to 211 |
| 50,000 | 17 | 31 | 25 | 2911 | 24 | 0 | 215 to 217 |

The limits of that test are the declared budgets of the base design, and all hold. One warm submit took
25.2 ms at 5,000 and 15.5 ms at 50,000 objects. No time budget is declared; `performance-gate` owns it.

## Task review

An independent reviewer (Claude Opus 5.6, fresh context) reviewed the range from `090f003` to the
working tree. The first verdict was `fail` with four major findings. All findings were reproduced.

| Finding | Severity | Disposition |
| --- | --- | --- |
| R-1 A rebuild brings back a value that a withdrawn correction replaced; lineage shows withdrawn content | major | Scheduled, D-5 and D-6 |
| R-2 A withdrawal of one capture suppresses the same content of other captures | major | Scheduled, D-7. Its missing case, a value that a kept capture confirmed, is now part of the task |
| R-3 A stored InvenTree plan sends a withdrawn value | major | Fixed, D-12 |
| R-4 A package publishes identity attributes of purged captures and without a right | major | Scheduled after a decision of the owner, D-13 |
| R-5 The recheck of a whole batch has no test | minor | Fixed, D-14 |
| R-6 The scan of stored values has no negative test | minor | Fixed, D-14 |
| R-7 The record holds no G10 counts | minor | Fixed, see Acceptance evidence |

The same reviewer rechecked the fix of R-3 and closed it. The final verdict is `fail`, only because
R-1, R-2 and R-4 stay open in the code. The owner accepted all three as scheduled, see the decisions
above. The recheck reported these further findings:

| Finding | Severity | Disposition |
| --- | --- | --- |
| A value that cites another instance would block its plan for ever | minor | Fixed, D-15 |
| Three parts of the fix of R-3 have no test | minor | Fixed, D-15 |
| `identity-attribute-suppression` needs the stored plan, and its InvenTree half is reproduced | minor | Added to the task |
| A plan with a price from the database cannot be saved | major, outside the group | Fixed, D-16 |
| The rows D-12 to D-14 of this record were no table rows | minor | Fixed |

The guide asks for one recheck, so no second reviewer saw the fixes of D-15 and D-16. Their evidence
is the regression tests, the planted defects and the gates below.

## Handoff

Before: 195 tasks, agent 171, human 24, agent tasks with human prerequisites 93. Statuses:
BLOCKED BY HUMAN 9, CLEAR 156, HUMAN-GATED 15, RUN NEEDED 15. Stages: DELIVERY 180, MODEL 15.
Priority agent task `compact-keys-implementation-audit`. Priority human task
`provide-supply-source-access`.

After: 198 tasks, agent 174, human 24, agent tasks with human prerequisites 93. Statuses:
BLOCKED BY HUMAN 9, CLEAR 159, HUMAN-GATED 15, RUN NEEDED 15. Stages: DELIVERY 183, MODEL 15.
Priority agent task `late-version-claims`. Priority human task `provide-supply-source-access`.

The audit and its group heading left the plan, and 11 tasks no longer require it. Seven of them have
no other required task. Four tasks are new and required by `documented-limits-implementation-audit`:
`withdrawn-evidence-rebuild`, `withdrawn-content-recapture`, `identity-attribute-suppression` and
`inventree-company-roles`. `space-row-writer` got D-10. The capabilities affected are data
contracts, evidence model, ingestion engine, data interchange and InvenTree exchange. No commit or
push was made.
