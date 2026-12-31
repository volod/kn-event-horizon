# Exchange ledger history

## Work contract

```markdown
#### exchange-ledger-history

After KN has written one field twice, or has recorded an owner edit of a field that it wrote, every
later import of that InvenTree and every rebuild stops.

- Serves: `data-interchange` -- [Data interchange](../design/spec.md#data-interchange)
- Agent status: CLEAR
- Discovered in: [Record 0209](records/0209-inventree-exchange-inventree-gone-observations.md), D-1
- Dependencies: `kn.interchange.ledger.relations._receipt` requires each receipt to equal the
  `field_sync` row of its field. The journal keeps every receipt, but the fold keeps only the last sync
  row. Observed with the scripted write site and one company:
  - Two applies with the names `A` and `B`, or one apply and then an owner edit that the next apply
    records, give `$/receipts/0/base: version: keep the stored base comparison version`.
  - `kn.interchange.inventree.imports.ledger.record` then refuses each import, also one without a
    change, and `kn.interchange.ledger.project`, which a rebuild calls, refuses the whole journal.
  - After one apply both pass. No test has a second write or an edit before an import or a rebuild.
- User-visible outcome: An import and a rebuild accept every ledger that plans, applies and imports
  wrote.
- Scope boundary: The comparison of receipts with sync rows, the replay of a sync row that changed since
  an earlier replay, and the stated replay rule. No change of the journal lines, and a receipt that
  was changed by hand is still refused.
- Data and artifact paths: `src/kn/interchange/ledger/relations.py`,
  `src/kn/interchange/ledger/store.py`, `src/kn/interchange/sync/fold.py`, `tests/interchange/`,
  `tests/integration/`.
- Execution path: Add both observed histories as failing tests, over an import and a rebuild. Then settle
  what a receipt is compared with: the sync row that was appended together with it, or the last one only
  while it is the newest. Remove the workaround in `_bindings` of `test_gone_observations.py`.
- Acceptance gates: After two writes of one field, a recorded owner edit, a decision about it and a
  replaced price break, an import succeeds, a repeated one adds nothing, and two rebuilds are equal.
  A receipt that disagrees with its own sync row is refused with rule `version`. `make ci`,
  `make test-inventree` and the changed database tests pass.
- Documentation target: [Data interchange](current/data-interchange.md).
```

## Failure cases

- Order and time:
  - KN writes a field twice, or the owner edits a field that KN wrote and an apply records it: an
    import and a replay accept the ledger (`test_an_import_and_a_replay_accept_what_applies_wrote`).
  - A field returns to an earlier state, by the writes A, B, A, B or by the same edit after a rejection.
    The current sync row is the returned one (the same test, and
    `test_a_state_that_returns_is_the_current_one_again`).
  - An old plan is applied again after KN replaced the edit that it lists: nothing is recorded
    (`test_an_old_plan_does_not_bring_back_an_edit_that_kn_replaced`).
- Recovery:
  - An edit is recorded between a write that stopped and its receipt
    (`test_an_edit_recorded_before_a_stopped_write_resumes_does_not_replace_its_state`).
  - A repeated import and a repeated apply add nothing, and two rebuilds are equal
    (`test_an_import_and_two_rebuilds_accept_repeated_writes_and_edits`).
  - The journal grows after a rebuild: the next rebuild loads the new state, and a replay into the
    filled tables is refused and stores nothing (`test_a_changed_sync_row_is_loaded_only_by_a_rebuild`).
- Bad input: a first, middle or last receipt that was changed by hand is refused with rule `version`,
  also when it then agrees with another write. One without a sync row before it is refused with rule
  `reference` (`tests/interchange/test_sync_journal.py`).
- Scale: the fold looks up one row for each receipt, and the journal one for each sync line. Neither
  walks the history again.

## Implementation and decisions

- **What a receipt is compared with.** The sync row that was the last one of its field when the
  receipt was recorded. `perform` appends both under one lock, so that row is its own. The fold
  passes it on as `LedgerRows.receipt_sync`. A comparison with any earlier row of the field would
  also accept a receipt that was changed by hand to the values of another write.
- **A sync line is written again when its state returns.** The journal left out every line that it
  already had, so the third of the writes A, B, A, B had no sync row of its own, and the current state
  was wrong. The scope excludes a change of the journal lines. Their form and content are the same, and
  only this omission ended. No local exchange journal existed, so nothing had to be rebuilt.
- **A replay of a changed sync row stays refused.** The only caller is the rebuild, which starts with
  empty tables, and the loader may only insert. So `store.py` did not change. A test and the page now
  state the rule.
- **A conflict that a later write settled is left out of an apply.** Without this, the second decision
  would let an old plan bring its edit back as the current state.

## Discovered work

| ID and affected path | Trigger, evidence, expected and observed behavior, impact, root cause | Verified fix and check result or linked task ID and acceptance check |
| --- | --- | --- |
| D-1, `src/kn/interchange/sync/journal.py` | KN writes A, B, A and B, or the owner enters a rejected value again. The sync line of the last step equals an earlier one and was skipped, so `field_sync` kept the state before it, and the receipt had no row of its own. Expected: the current state. Root cause: a rule for lines that never return was used for a state. | Fixed: a sync line is skipped only while it is the last one of its field. `test_a_state_that_returns_is_the_current_one_again` and the cases `returned` and `edited-again` fail without it |
| D-2, `src/kn/interchange/inventree/export/apply.py` | A plan with a conflict is applied, a reviewer rejects the edit, KN writes its value, and the first plan is applied again. It reported one recorded claim about a value that was no longer there. Expected: nothing. Root cause: apply did not check whether KN had written the field since the plan. | Fixed: such a conflict is left out. `test_an_old_plan_does_not_bring_back_an_edit_that_kn_replaced` failed before |
| D-3, `tests/interchange/inventree/test_live_import.py` | `make ci-task` failed in `test_the_live_catalogue_imports_repeats_and_rebuilds` with 34 requests instead of 33, some minutes after `make test-inventree` had passed. The test stack held 106 companies, 4 of the seed and 102 that the import skips as `customer_only`. Each run of the live write tests adds six, and its accounts may not delete. So the list passed the page size of 100, and every later run would fail. The change of this task did not cause it. Root cause: the test expected one page for each list of a stack that grows. Record 0187 met the same test for other leftover data. | Fixed: the test counts the pages of each list on the stack and expects exactly those requests. It passes on the kept stack without a reset |

## Acceptance evidence

Status: accepted.

- On the code before the change, all six histories of `test_ledger_history.py` and the import after two
  writes failed with `keep the stored base comparison version`, as the task describes.
- The whole history of the gate passes with real imports and rebuilds in PostgreSQL: two writes, a
  recorded edit, its rejection, the same edit again and a replaced price break. A repeated import
  leaves both journals as they are, and two rebuilds give equal ledger tables.
- With each of three rules taken out in a copy, a test failed: the comparison with the row of that
  time, the sync line that returns, and the conflict that a later write settled.
- `test_gone_observations.py` now checks its ledgers with their receipts, without the workaround.
- `make ci`: passed, 5343 tests. `make test-inventree`: passed, 30 tests, none skipped. The ledger
  database tests passed, 10 tests. `make ci-task`: passed, 5385 tests with the ledger database
  tests, and the adapter gate with 30 tests. Its first run failed on D-3. `make ci-release` did not
  run: it belongs to the group audit.

## Task review

Not required, the group audit reviews it.

## Handoff

Nothing remains in this task. The plan had 199 tasks before and has 198 after. The group audit no longer
requires this task. No registry status changed, and no local database needed a rebuild.
