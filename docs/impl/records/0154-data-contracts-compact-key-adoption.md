# Compact key adoption

## Work contract

```markdown
#### compact-key-adoption

Registered tables still store 64-character keys and UUIDs as text, so every key index and
reference is two to four times wider than needed, and a misplaced reference goes unnoticed.

- Serves: `data-contracts` -- [Data contracts](../design/spec.md#data-contracts)
- Agent status: CLEAR
- Dependencies: [Record 0124](records/0124-adhoc-compact-key-study.md) and the key-independent
  outcomes of [record 0146](records/0146-data-interchange-interchange-key-independent-order.md). The
  declared roles, recipes and transitional derivations are in the
  [key reference](current/data-contracts/keys.md), and
  [record 0153](records/0153-data-contracts-compact-key-contract.md) names five findings for this task.
  KN has no release and no data to keep, so the switch replaces the 64-hex forms and leaves no reader
  of them.
- User-visible outcome: Every registered schema stores keys as native `uuid` and digests as 32
  bytes, with the generated checks and foreign keys. Exports and commands use text forms. Journals,
  ledgers, interchange packages and archived book packages written with the new keys replay to
  identical rows and decisions.
- Scope boundary: The switch covers these parts:
  - registered contracts with their producers and consumers;
  - `kn.interchange` 0.1.0, changed in place, with claim provenance as a reference to the
    producer instance, key and record version;
  - the key of a KN source kind in place of the 16-digit checksum in the book scheme namespace;
  - staged book fetch references, and typed fetch and archive record IDs in identity events;
  - the registry snapshot digest beside the installed contracts;
  - the empty `kn_id` of a parameter template in the exchange ledger, which becomes null;
  - the fetch ledger's binary key columns, in place of its text columns;
  - review and identity command input;
  - removal of every transitional derivation allowance and every 64-hex key pattern.

  A crosswalk, a migration tool and any reader of the 64-hex forms are out of scope, as the
  [identifier design](../design/identifiers.md#durable-inputs) states.
  Integrity digests, hash links, journal event identities, archive files and pinned contract digests
  keep their values. KN IDs and archive record and fetch IDs keep their values. No internal
  serials.
- Data and artifact paths: `src/kn/evidence/`, `src/kn/supply/`, `src/kn/identity/`,
  `src/kn/review/`, `src/kn/interchange/`, `src/kn/books/`, `src/kn/archive/`, `src/kn/domains/`,
  `src/kn/contracts/resources/`, `generated/`, `interchange/`, `tests/`,
  `$DATA_DIR/compact-keys/<run-id>/`.
- Execution path: First add failing regressions that write and replay with the new keys:
  - a decision journal and an exchange ledger;
  - an interchange package, with a claim from another producer;
  - an archived book package with its proposals and relation review items;
  - a withdrawn claim kept without full content.

  Add a journal, a ledger and command input that hold a 64-hex key, a reference of the wrong kind
  that the database refuses, and a review whose target text changed. Switch contracts and producers
  together, and rewrite the fixtures. Rebuild the development database twice from the fixture inputs.
  Measure heap and index bytes of keyed tables before and after on the same fixture load.
- Acceptance gates: All of these hold:
  - Two rebuilds give identical keys, rows and decisions.
  - A 64-hex key in a journal, ledger, package or command is refused with a named error, and no code
    path reads, maps or translates one.
  - A claim key from another producer round-trips as that producer's reference and is never replaced
    by a local key.
  - Archive-only and ledger-backed replay agree.
  - Claims, selections, winners, conflicts, supersession paths, review outcomes, lineage, identity
    assignments and exchange bindings match the reviewed key-independent baseline.
  - The changed-target review turns stale.
  - A rebuild under another key registry snapshot is refused before it changes a row.
  - One KN object in conflict on two counterparts that use the same native ID gives two review items.
  - A parameter template binds and replays without a KN ID, and an identity event with a malformed fetch
    or archive record ID is refused.
  - The database refuses different content under one key, a key of the wrong kind, and a dangling
    reference that a foreign key covers.
  - The record lists key index bytes before and after.
  - `make ci` and `make ci-release` pass.
- Documentation target: [Data contracts](current/data-contracts.md),
  [Evidence model](current/evidence-model.md), [Object identity](current/object-identity.md),
  [Data interchange](current/data-interchange.md) and [Book sources](current/book-sources.md).
```

The work started from revision `4ca5b2b`. No `Requires` task was open. Records 0124, 0146 and 0153, which
the task names as dependencies, are accepted.

## Failure cases

- Order and time:
  - Two rebuilds of one input give equal keys, rows and decisions:
    `test_two_rebuilds_reattach_the_original_queue_decision`,
    `test_review_decisions_reproduce_canonical_facts_after_two_rebuilds` and
    `test_identity_replay_twice_and_database_drop_preserve_all_rows`.
  - Other key values and another capture order give the same outcomes: the existing
    `tests/*/test_*key_independence.py` and `tests/archive/test_capture_order.py`. Their second scheme
    now salts the registry keys too.
  - A review whose target changed after the decision turns stale and is not applied:
    `test_a_target_that_does_not_match_the_stored_claim_is_stale` and
    `test_pending_old_identity_choice_is_reported_stale`.
  - A retry after a crash reads back under the same operation key and does not write again:
    `test_a_retry_after_a_crash_reads_and_does_not_write_again`.
- Recovery:
  - A decision journal and an exchange ledger with new keys replay into an empty database:
    `tests/integration/test_review_recovery.py`, `tests/integration/test_exchange_ledger.py` and
    `tests/integration/test_exchange_sync.py`.
  - A rebuild under another key registry snapshot is refused before it changes a row:
    `tests/integration/test_registry_snapshot.py`.
  - A withdrawn claim keeps its key, record and field without its content, and survives a rebuild:
    `test_retention_survives_rebuild_with_a_retained_successor`.
  - A parameter template binds, and its ledger replays, without a KN ID:
    `test_two_breaks_and_two_parameters_bind_and_replay` and
    `test_rebuild_projects_each_observation_once`.
  - The exchange writer refuses a line that its reader would refuse, before it writes the line:
    `test_a_key_that_no_reader_accepts_is_refused_before_it_is_written`.
- Bad input:
  - A 64-hex key in a decision journal, an identity journal, an exchange ledger, an interchange package
    and a review command is refused by name: `tests/keys/test_retired_keys.py`.
  - PostgreSQL refuses a key of another kind, a dangling reference that a foreign key covers, and other
    content under a stored key: `tests/integration/test_compact_key_storage.py`.
  - An identity event with a malformed fetch or archive record ID is refused:
    `tests/identity/test_event_references.py`.
  - A claim of another producer keeps that producer's instance, key and version through import and
    export: `tests/interchange/test_foreign_claims.py`.
  - One KN object in conflict on two counterparts with one native ID gives two review items:
    `tests/interchange/inventree/test_conflict_items.py`.
  - A package or book whose capture time, or a package whose provenance size, gives no evidence key is
    refused before anything is stored:
    `test_a_provenance_that_derives_no_key_is_refused_before_anything_is_stored` and
    `test_a_capture_time_that_no_evidence_key_can_hold_is_refused`. Found by the task review.
  - A source text longer than the 65,536 bytes that kn-ontology accepts still has a key:
    `test_a_text_longer_than_a_canonical_input_still_has_a_key`.
- Scale: keys are derived once per row, so a load stays linear. The load of the size measurement has
  10,000 claims.

## Implementation and decisions

The [key reference](../current/data-contracts/keys.md) describes the result. The decisions behind it:

- Domain code, journals, ledgers, packages and exports hold text forms. Only the SQLAlchemy column types
  in `src/kn/contracts/key_storage.py` and the fetch ledger convert to native values, so no caller
  handles two forms of one key.
- One error, `KeyFormError`, names each refused key. A command reports it as `E_KEY_FORM` with a hint.
  The error does not repeat the value.
- Long source texts enter a recipe by their digest, because kn-ontology refuses an input over 65,536
  bytes.
- `system.installed_contracts` holds the registry snapshot digest. A rebuild compares it under the
  platform lock, before it drops anything, and reports `E_KEY_REGISTRY`. A database from before the
  column existed holds no compact key, so it is rebuilt.
- The unique index over exchange bindings treats two nulls as equal, because the KN ID of a parameter
  template is null now. `kn.indexes` has the option `nullsNotDistinct` for this.
- The fetch ledger has version 3. An older index is refused until `kn raw reindex` rebuilds it.
- The exchange writer decodes each new line before it appends it. A binding with a malformed claim key
  was written before, and its ledger could not be read afterwards.
- The derivation inventory has no entry for a key any more, and refuses a new one.
- The space fixtures derive their keys from their rows, so they pass the generated checks.

### Sizes

Bytes for one load of 10,000 claims, 4,000 facts, 4,000 prices and 2,000 identity records, on the same
PostgreSQL before (`4ca5b2b`) and after this task:

| Table | Rows | Heap before | Heap after | Indexes before | Indexes after |
| --- | --- | --- | --- | --- | --- |
| `evidence.canonical_facts` | 4,000 | 2,187,264 | 1,310,720 | 1,417,216 | 606,208 |
| `evidence.claim_evidence_status` | 10,000 | 2,646,016 | 1,261,568 | 2,965,504 | 1,540,096 |
| `evidence.claims` | 10,000 | 5,464,064 | 3,039,232 | 5,087,232 | 2,531,328 |
| `evidence.evidence_records` | 10,000 | 4,317,184 | 2,646,016 | 1,441,792 | 557,056 |
| `identity.attributes` | 2,000 | 548,864 | 368,640 | 270,336 | 163,840 |
| `identity.change_sets` | 2,000 | 655,360 | 532,480 | 573,440 | 327,680 |
| `identity.identifiers` | 2,000 | 434,176 | 319,488 | 278,528 | 163,840 |
| `identity.lifecycle_events` | 12,000 | 10,928,128 | 9,830,400 | 1,818,624 | 1,302,528 |
| `identity.links` | 2,000 | 450,560 | 221,184 | 573,440 | 262,144 |
| `identity.objects` | 2,000 | 614,400 | 319,488 | 417,792 | 172,032 |
| `identity.source_records` | 2,000 | 253,952 | 155,648 | 376,832 | 188,416 |
| `identity.source_versions` | 2,000 | 1,097,728 | 655,360 | 548,864 | 294,912 |
| `supply.price_observations` | 4,000 | 1,490,944 | 770,048 | 786,432 | 352,256 |
| Total | | 31,096,832 | 21,438,464 | 16,572,416 | 8,478,720 |

Indexes are 49 percent smaller and tables 31 percent. The measurements are in
`$DATA_DIR/compact-keys/0154/`.

## Discovered work

| Note and evidence | Outcome |
| --- | --- |
| D-1: the review queue can neither accept nor reject an exchange conflict. `review_items` in `kn.interchange.inventree.export.review` gives a `fact_conflict` or `owner_override` item whose candidate names a counterpart value. `validate_item` in `src/kn/review/queue.py` asks for a stored claim behind each candidate and raises "review item has orphaned claim candidates". A probe that recorded one such item and submitted each outcome failed both times, and `4ca5b2b` has the same check. Affects `inventree-exchange` | New task `exchange-conflict-decision`. Threshold: the promise that conflicts are reviewed is broken for items that the InvenTree apply command produces |
| D-2: a scoped reindex over an index of an older ledger version keeps the old partitions, and later reads report `index_schema` until a full reindex. Affects `raw-archive` | Dropped: the error names the state, `kn raw reindex` repairs it, and record 0146 describes it. A wrong result in place of the error would reopen it |

## Acceptance evidence

Run on 2026-12-26 on the final uncommitted tree over `4ca5b2b`, on a computer with 16 CPUs and 30.6 GiB,
with a separate database and InvenTree test stack. Logs: `$DATA_DIR/compact-keys/0154/`.

| Gate | Result |
| --- | --- |
| `make ci-release` | exit 0 in 11 min 17 s (`release4.txt`) |
| Static checks and unit tests (`make ci`) | 3,951 passed |
| Ordinary database tests | 357 passed |
| `make test-history` and the Jena SKOS check | 1 passed; every export passed |
| Remaining heavy tests | 22 passed |
| InvenTree gate | 25 passed |
| `make ci-task BASE=4ca5b2b` | exit 0; it reused the group pass and repeated the static checks and the InvenTree gate (`citask7.txt`) |

No gate was skipped.

## Task review

Reviewer: a fresh subagent, model `claude-opus-5-6`, on the uncommitted tree over `4ca5b2b`. It did not
read this record. First verdict: fail, with two major and three minor findings.

| ID | Severity | Finding and reproduction | Disposition |
| --- | --- | --- | --- |
| R-1 | major | A package with a fetch time before 1970, or with an origin URI of 70,000 characters, was archived and its identity events were written before the key derivation refused it. The import failed, and so did every later rebuild. `4ca5b2b` accepts both | Fixed, starting from three failing cases. Validation refuses both before the archive commit. The book reader had the same gap for the capture time and is fixed too |
| R-2 | major | `review decide --select`, the `identity` commands and `lineage` refused a 64-hex key with `E_INPUT`, although the gate and the documentation promise a named error | Fixed, starting from 14 failing cases. Every KN ID check now raises the key form error |
| R-3 | minor | No test failed when the review queue bound an exchange candidate as a claim key | Fixed: `test_an_exchange_conflict_is_listed_beside_the_claims` |
| R-4 | minor | No test failed when a retired key in a direct decision was reported as an orphan | Fixed: `test_a_direct_decision_on_a_retired_key_is_refused_and_not_an_orphan` |
| R-5 | minor | A review item with 1,700 claim candidates has no key, because its canonical input is too large. 1,500 work | First left as a documented limit, then reopened as R-8 |
| R-6 | major | First recheck: a curated row with a capture time before 1970 archived its file, then stopped the source and every rebuild, also after a correction | Fixed. The row is quarantined as `citation_invalid`. `Delivery` derives its evidence key before the journal, and a native key without a KN key is `value_invalid`. Tests: `test_a_capture_time_without_a_key_quarantines_its_row_only`, `test_a_delivery_whose_evidence_has_no_key_is_refused_before_the_journal`, `test_a_native_key_too_long_for_a_kn_key_quarantines_its_record` |
| R-7 | minor | First recheck: no test failed when an identity item no longer accepted a KN ID as its choice | Fixed: `test_only_an_identity_item_accepts_a_kn_id_as_its_choice` |
| R-8 | major | Second recheck: a curated file with 1,700 conflicting values, all valid, stopped the source and every rebuild. This reopened R-5 | Fixed. The candidates enter the `reviewitem` key as one digest, which changes its recipe, vectors and the registry digest. The case with 1,700 rows runs and rebuilds with 3,400 claims and one item. Test: `test_a_review_item_has_a_key_for_any_number_of_candidates_in_any_order` |
| R-9 | major | Second recheck: a book row ID of 66,000 characters was archived and then stopped the source and every rebuild | Fixed. Every row ID passes `fits_key` before the archive. Test: `test_a_row_id_that_no_proposal_key_can_hold_is_refused` |
| R-10 | minor | Second recheck: `Delivery` checked only its first locator, and no unit or language | Fixed. Test: `test_a_delivery_checks_the_keys_of_every_statement` |
| R-11 | minor | Second recheck: a review request ID of 66,000 characters was journaled before its key failed | Fixed. Test: `test_a_request_id_that_no_request_key_can_hold_is_refused_before_the_journal` |
| R-12 | minor | Third recheck: a long concept ID in the SKOS member gave a generic error and left the attempt open | Fixed. Test: `test_a_long_skos_concept_id_names_the_skos_member` |
| R-13 | minor | Third recheck: no test covered a long language tag or a set item in the delivery check | Fixed: both are cases of `test_a_delivery_checks_the_keys_of_every_statement` |

First recheck: fail, with R-6 and R-7. Second recheck: fail, with R-8 to R-11. Third recheck:
**pass**, with the two minor findings R-12 and R-13. Their fixes came after the last recheck, and
each new test fails without its fix. R-6, R-8 and R-9 are one defect: outside data was stored before
its key was derived. The [limits](../current/data-contracts/keys.md) now name every input and its
refusal.

## Handoff

The task left the plan, and `compact-keys-implementation-audit` no longer waits for it. Tasks
before: 166 (144 agent, 22 human). Tasks after: 167 (145 agent, 22 human). Two tasks were added:

- `exchange-conflict-decision`, from D-1.
- `model-baseline-coverage`, split from `development-model-baseline` when the project owner added
  the rule to [split wide tasks](../../guide/planning-workflow.md#split-wide-tasks). It is not
  discovered work.

The same change set holds the owner's new gate rules: `make ci-release` reuses a recorded group
pass, is required only at group audits and releases, and runs heavy and adapter tests
[together](../current/runtime-platform.md#shared-runs) when memory allows it.

An existing development database holds keys of the old form. Run `make db-reset` before the next use.
Nothing is committed.
