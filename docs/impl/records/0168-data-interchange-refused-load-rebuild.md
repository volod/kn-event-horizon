# Refused load rebuild

## Work contract

```markdown
#### refused-load-rebuild

A package that is refused while it loads stays in the archive and stops every later rebuild.

- Serves: `data-interchange` -- [Data interchange](../design/spec.md#data-interchange)
- Agent status: CLEAR
- Dependencies: [Record 0166](records/0166-data-interchange-unknown-package-subject.md), discovered
  work D-6. Observed: an import whose object needs an identity review, one whose KN ID has another
  class here, and one whose merge has no shared identifier are refused with an `InterchangeError`
  after the archive holds the package. Each rebuild then stops with the same error.
  [Record 0167](records/0167-data-interchange-foreign-identity-attributes.md), discovered work D-3.
  Observed: a package with two parts of one manufacturer and one part number stops with
  `ValueError: link the record or its parent record before tracking its changes`. The archive holds the
  package, and the journal holds a review that nothing can decide.
- User-visible outcome: Every refused package leaves nothing behind, whatever the reason.
- Scope boundary: Refusals of `kn interchange import` that follow from the package and the journal.
  A failure of the database or an interruption keeps the package, because a repeated import
  completes it. The match rules do not change.
- Data and artifact paths: `src/kn/interchange/`, `src/kn/identity/matching/`, `tests/interchange/`,
  `tests/integration/test_package_subjects.py`.
- Execution path: Add a failing import and rebuild for each reason. Then resolve the identities and
  the lifecycle of the package against the journal before the archive is written, and define what a
  rebuild does with a package that an earlier version left.
- Acceptance gates: For each reason the archive and the journal stay as they were, and a rebuild
  after the refusal succeeds. Two objects of one package that match each other are refused with an
  `InterchangeError` in the same way. A rebuild with a package that an earlier version left
  completes and reports the package. An accepted package gives the same journal as before. `make ci`
  passes.
- Documentation target: [Data interchange](current/data-interchange.md).
```

## Failure cases

Opened at `6d63e3c` with 166 tasks (144 agent, 22 human), CLEAR 129, BLOCKED BY HUMAN 9, HUMAN-GATED
13 and RUN NEEDED 15. Both prerequisite records are accepted.

- Order and time. A part matches an earlier record or one still in the same package. Test both with
  the shipped profiles. A review refuses the package before any write. A repeat of an accepted
  package and its rebuild keep the journal byte for byte.
- Recovery. Test rebuild after every refusal, including a package already archived by an older
  importer. Report the capture, keep the accepted claims and leave the journal unchanged. An old
  missing subject can arrive later and complete its package. A database interruption after
  acceptance retains the capture and retry completes it.
- Bad input. Test a local KN ID of another class and a merge without shared proof, including objects
  new to the load. Both must give a value-free InterchangeError before writing anything.
- Scale. Exercise a multi-record package and the supply round trip. The check must use a single
  evolving view of the journal for the batch, without replaying its history for every record.
- A disconnected import still checks the package against the journal. Test a refused and an accepted
  import without database configuration.
- A package contains a value and a later empty statement of the same observation field. Both load
  and replay without a false withdrawal warning.
- Run the import and rebuild commands with LOG_LEVEL unset. Check for the identity refusal and the
  skipped capture in both human and JSON rebuild results.
- A restored object has lost the link of a past decision. Check a later delivery with the same
  identity, including an older capture left behind.
- A package that already wrote records on a deferred replay must still stop rebuild if the next pass
  fails. Check the deferred round in `test_replay_order.py`.
- A change of instance ID can make a previously loaded object reference fail. Ensure rebuild rolls
  back instead of reporting an earlier refusal and losing accepted claims.
- A capture awaiting database retry can conflict with an intervening import. Verify it still stops
  the rebuild instead of being skipped as an earlier refusal.

## Implementation and decisions

The importer acquires the database identity lock before reading the journal, and holds it through
preview, archive commit and load. It uses the archive's stable capture IDs and any earlier capture's
validity rule. If the database is unavailable, the same check still runs before the archive write
and the caller gets the database failure for a valid package.

`PackageLoad` runs the steps in one order for both targets. The preview mutates a private state from
one journal read. It does no SQL projection or durable append. The real load uses the existing
ingestion writer. This costs a second resolution pass for accepted packages. It keeps the journal
format, resumable writes, match rules and event order. Reusing journal validation, resolution and
version planning required small changes in the journal, engine loader and tracking modules outside
the paths in the plan.

Rebuild skips only an interchange refusal during the first preview of a capture from one of the
three earlier import rules. The new capture digest distinguishes an accepted load even if
interrupted before any journal event. It adds one integrity digest to the inventory and leaves the
evidence digest unchanged. An unresolved object value from a recorded delivery also stops replay of
an older capture. The original archive and any old journal entries stay intact. A later rebuild
tries again. Capture verification, reading the journal, post-acceptance failures and deferred replay
errors still fail the transaction. The engine, database operation and English CLI result pass
skipped IDs through because a warning alone is invisible by default.

## Discovered work

| ID and affected path | Trigger, evidence, expected and observed behavior, impact | Verified fix and check result or linked task ID and acceptance check |
| --- | --- | --- |
| D-1, `data-interchange`, `importer.py` | Record 0166 D-6 and the call to _commit before _apply show that a review, conflicting class or unproven merge leaves a capture. Rebuild repeats the refusal instead of recovering accepted data. | Fixed. The review, class and merge cases compare durable bytes before and after refusal and recover the same database rows. The older capture tests also pass. |
| D-2, `data-interchange`, `loader.py` | Record 0167 D-3. Two parts have one maker and part number. _prepare resolves against the initial state only. The second decision becomes a review at write time, leaving a partial journal and a tracking ValueError instead of refusing cleanly. | Fixed. The siblings cases pass for a fresh import and for the partial journal that includes the review. The CLI returns the identity diagnostic. |
| D-3, development test environment | The configured database started but governance failed. PostgreSQL reported that installed_contracts.key_registry_digest does not exist. The development baseline changes in place, so the old database cannot run these tests. | Fixed. After an initial isolated run the owner confirmed a reset. Ran make db-reset and make db-verify on the configured development database. Both passed. This is the expected baseline change in [record 0155](0155-data-contracts-rebuild-reader-deadlock.md), D-2. |
| D-4, `data-interchange`, `replay_interchange` | Both missing-subject tests still stopped with the reference error when the older archive held an observation. Rebuild must report it, continue and retry on a later rebuild. | Fixed. Both missing-subject cases report the capture and complete after the subject arrives, by repeat or rebuild. |
| D-5, `data-interchange`, `import_waiting.due` | An empty statement in the same package as an earlier value waits under the incoming capture ID. The archive lookup in due would misreport the new capture as withdrawn during a preview, because the ZIP has not been stored yet. | Fixed. Read that package from the open input. The same-package value and empty statement test passed before and after the change. |
| D-6, `data-interchange`, `import_bytes` | With KN_DATABASE_URL unset, the two-part refusal test got a connection configuration ValueError after archive commit. A disconnected import must still separate a package refusal from an accepted capture awaiting retry. | Fixed. The disconnected import test passes for both cases and the database failure test verifies retry and rebuild. |
| D-7, `import_waiting.due` | The first complexity check gave 17 for due after adding the incoming package case. | Extracted the collection of waiting captures. The complexity gate passed. |
| D-8, `data-interchange`, CLI output | `operator_stream` suppresses diagnostic warnings by default, so logging the older capture alone leaves an operator unaware that its claims are absent. Both normal and JSON rebuild results must identify the skipped package. | Fixed. The CLI regression initially received only verified status. Human output and JSON now name the refused capture with diagnostics off. |
| D-9, `data-interchange`, tracking after restore | Retirement ends a link, restoration reactivates only the object and a repeat of a saved match creates no link. A new delivery then reaches _owner without a parent link. This path must refuse cleanly and let older claims rebuild. | Both restored cases failed with the missing-link ValueError. Both now pass with a specific UnlinkedRecord error mapped to the package identity refusal. |
| D-10, `data-interchange`, `_accept` | The first `make ci-checks` rejected one new unregistered hash in _accept. It recalculated the run ID. | Reused the run ID from import_bytes. The contract check passed without adding a duplicate run ID derivation. |
| D-11, test setup | The extended integration run passed 128 and failed two older capture fixtures. The updated helper tried to enumerate a missing archive before the merge and siblings cases. | Used the capture ID of the original writer. All 130 tests passed. |
| D-12, record formatting | Markdown lint reported two blank lines before Task review. | Removed the extra line. Markdown lint passed. |
| D-13, local Python environment | The first `make ci` passed 4213 tests and failed both installed command tests. Installed project metadata omitted kn-ontology and listed markdown-it-py only for dev, unlike pyproject.toml. | Fixed. The locked offline sync refreshed the editable project. Both command tests and all 4215 unit tests passed. |
| D-14, `data-interchange`, producer at replay | A probe under DATA_DIR/test-runs/refused-load-rebuild/renamed imported a local part naming an unlisted local manufacturer. After changing KN_INSTANCE_ID the first skip implementation reported the accepted part as refused and rebuilt one claim out of three. A failed replay of an accepted reference must roll back. | Fixed the skip. Both old and new captures now roll back and retain all three claims in the rename regression. Restore the original producer under `import-producer-in-rebuild` and check all three claims with no refusals. |
| D-15, `import_bytes` | After adding the guard for accepted captures, ci-checks reported complexity 17. | Extracted the replay check. The complexity gate passed. |
| D-16, `import_bytes` | After the extraction mypy inferred PackageLoad from the live path and flagged the None branch as unreachable. | Declared the shared result type. All 494 source files passed mypy. |
| D-17, `replay._replay_packages` | Deferred rounds have already restored part of a package. Treating a later refusal like the first preview would commit part of a load. | A deferred refusal raises replay_predecessor. The additional round in test_replay_order passed. |
| D-18, `data-interchange`, interruption | A database outage can leave an acceptable package with no journal entry. Another import can then take its ID for another class. Earlier refusals and this accepted capture would look alike without the rule in the archive. | The new import rule makes the distinction. The class conflict after interruption now rolls back in test_refused_load. |

## Acceptance evidence

Status: accepted.

Both dependencies were met (0166 D-6 and 0167 D-3). The initial regression run had ten failures and
one pass, covering the four reported load failures, older rebuilds, and an interruption. Additional
red cases covered a disconnected import, default CLI output and a restored object.

The configured development schema lacked a baseline column, so the initial tests used a temporary
database. The owner subsequently confirmed dropping and recreating the local development database.
The remaining checks ran on the configured database. A final make db-verify passed and make db-down
stopped the service, keeping the recreated volume. Removed the temporary test volume and its
generated password. AGENTS.md records the confirmation rule for pre-release local databases and
datasets. Run evidence is under `$DATA_DIR/test-runs`.

| Check | Result |
| --- | --- |
| `make test-integration TESTS="tests/integration/test_refused_load.py --tb=short" PYTEST_WORKERS=3` | 12 passed. Includes an old partial journal, retry after database failure, and the ordinary import and rebuild commands. |
| `make test-heavy TESTS="tests/integration/test_interchange_import.py tests/integration/test_interchange_reorder.py tests/integration/test_rebuild_cli.py --tb=short" PYTEST_WORKERS=3` | 3 passed. Supply round trip, reordered delta and committed full CLI rebuild. |
| `make test-integration TESTS="tests/integration/test_refused_load.py tests/integration/test_package*.py tests/integration/test_foreign*.py tests/integration/test_interchange*.py tests/integration/test_emptied_observations.py tests/integration/test_import_validity.py tests/integration/test_rebuild_locks.py tests/engine/test_package_replay.py tests/engine/test_simultaneous_captures.py --tb=short"` | 133 passed on the reset service. Includes the 15 refusal and recovery cases and checks older validity rules, deferred replay, references and rebuild locks. |
| `make ci` | Passed the static checks and 4215 unit tests. |
| `make ci-task` | Passed the static checks, all 4215 unit tests and 90 service cases (4305 total). No changed heavy tests selected. |
| `make test-heavy TESTS="tests/integration/test_rebuild_interrupt.py tests/integration/test_identity_resolution.py tests/integration/test_identity_write_scale.py --tb=short" PYTEST_WORKERS=3` | 3 passed. Killed rebuild rollback, identity resolution across rebuilds and PostgreSQL identity write scale. |
| Accepted journal comparison | Ran the same own-package fixture from `test_interchange_observation_export._records` against the source at `6d63e3c` and this tree, each in a fresh rebuild transaction that was rolled back. Both loaded 14 records, 37 claims and 120 events. `cmp` on both events-v1.jsonl files exited 0. Evidence in `$DATA_DIR/test-runs/refused-load-rebuild/comparison-7OvDOj`. |

Skipped `make ci-local`, `make ci-release` and `make test-inventree`. This task names none of them
and changes no adapter.

## Task review

Not required, the group audit reviews it.

## Handoff

No work remains in this task. The plan went from 166 tasks (144 agent, 22 human, 129 CLEAR) to 165
(143 agent, 22 human, 128 CLEAR). The other counts stayed at 9 BLOCKED BY HUMAN, 13 HUMAN-GATED and
15 RUN NEEDED. Delivery went from 156 to 155 and model stayed at 10. The `data-interchange`
capability keeps its status.

Removed this task from the plan and from the prerequisites of `package-identity-decisions` and
`compact-keys-implementation-audit`. Updated `import-producer-in-rebuild` with the rename evidence
and a check of all three claims. The next agent task is `imported-object-merges`.
