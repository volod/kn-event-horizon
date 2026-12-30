# Withdrawn content that is captured again

## Work contract

```markdown
#### withdrawn-content-recapture

Content that was withdrawn never comes back when its source delivers the same content again, and the
run reports success.

- Serves: `ingestion-engine` -- [Ingestion engine](../design/spec.md#ingestion-engine)
- Agent status: CLEAR
- Discovered in: [Record 0187](records/0187-data-contracts-compact-keys-implementation-audit.md), D-7;
  [record 0190](records/0190-object-identity-late-middle-versions.md), D-8
- Dependencies: The [identifier design](../design/identifiers.md#corner-cases): a new capture
  derives its own keys, a withdrawal covers its own capture or source, and purged content stays out
  until a rule of the reviewed retention policy readmits it. The owner decided the last part.
  Observed:
  - A curated file and an HTTP snapshot whose only capture expired report `not_modified` at the next
    run, because the checkpoint still names the content. Their claims stay withdrawn, also after a
    rebuild and a further run.
  - When the page changed in between and returned, `kn.identity.tracking.changes.prepare` finds the
    version that it already knows and adds no claim. The package and InvenTree paths use the same
    function.
  - Two captures stated the same value, and only the first one expired. The value disappears
    although the second capture is kept, and a third fetch adds no claim. A value that a source
    repeats at each fetch is so lost when its first capture expires.
  - A set member was stated by the first page and repeated by the third, and the first one was
    withdrawn. A fourth page schedules a change of it, and the second page without the member
    arrived last. A rebuild drops the claim that states the member again after the second page: 2 of
    1,052 random histories with withdrawn pages.
- User-visible outcome: A value stays while one permitted capture of it is kept, a new permitted capture
  restores it with evidence of its own, and a run says when it leaves out purged content.
- Scope boundary: Captures of the same content before and after an expiry, an ended source rule and
  a purge. No change of what a withdrawal hides.
- Data and artifact paths: `src/kn/engine/snapshot.py`, `src/kn/engine/curated/`,
  `src/kn/engine/packages/runner.py`, `src/kn/identity/tracking/`, `src/kn/archive/sweep.py`,
  `src/kn/archive/purges.py`, `tests/engine/test_retention.py`, `tests/identity/test_tracking.py`.
- Execution path: Add the failing cases for each path: expired, expired with a later capture that
  confirmed the value, the same with a late version between the two captures and a change after
  them, source rule in force, source rule ended, purged, and purged with a rule that readmits its
  scope from a stated date. Then let a checkpoint and a known version count only while a capture
  behind them is available. Add the rule to the policy document of `kn raw enforce-retention`.
- Acceptance gates: Each case gives the promised result on the HTTP, curated, package and InvenTree
  paths. A new claim cites the new capture and has its own key. While a source rule is in force nothing
  returns. Purged content without a readmitting rule stays out, and the run reports it. A repeated run
  adds nothing. Two rebuilds give identical claims, facts and journal. `make ci`, `make ci-local` and
  `make test-inventree` pass.
- Documentation target: [Ingestion engine](current/ingestion-engine.md#capture-retention).
```

## Failure cases

"Gone" is a withdrawn capture. Each case also compares the live database with two rebuilds.

- Order and time:
  - The only capture is gone, and the same content is captured again: the value returns, with a claim
    of its own that cites the new capture. HTTP, curated, package and InvenTree.
  - The first capture is gone and a later one confirmed the value: the value stays, with the
    evidence of the later capture. The same with a late version between the two captures, with a
    change after them, with a scheduled change after them, for a set member and for an empty
    statement.
  - The page changed in between and returned.
  - The page did not change, so later captures were not loaded: the value stays while one is kept.
  - A set member is stated by pages 1 and 3, page 1 is gone, page 4 schedules a change and page 2,
    without the member, arrives last (record 0190, D-8).
  - A run repeats without a change: no claim, no journal entry.
- Recovery: A sweep stops after the tombstone, and the next one completes it. A load stops after the
  journal grew, and its retry completes it. A rebuild gives each value to the same capture as the live
  database.
- Bad input: A source rule is in force, so a run is blocked before its first request and a load that
  raced with the sweep stores nothing. The rule ends, and the next run restores the value. Purged content
  stays out and each run reports it, also in a page that changed elsewhere. A rule that readmits its
  scope from a stated date lets a capture from that date in, and not an earlier one. A rule without a
  UTC offset or with an unknown name is refused.
- Scale: A value that a source repeats each day gets one new claim for each retention period, not
  one a day. A lookup by place uses an index. A sweep reads only what cites the withdrawn captures.

## Implementation and decisions

Work started from revision `2d49819` with a clean checkout. No dependency was unmet.

- The order of claims is an order of places. A withdrawn claim keeps its place, and a claim that
  `renews` it stands there with the evidence of a kept capture. Neighbours always name the first
  claim of a place, so no stored key changes when a capture goes. Rejected: a second claim that
  supersedes the withdrawn one, because it would look like a change of the source.
- `renews` is a column and not a part of the claim key. The evidence already gives a stand-in a key of
  its own, so the key registry is unchanged.
- Only the last observation of a restated reading confirms its claim. The repeats between are found
  through the journal when the first one goes. Confirming each one wrote 104 rows where 8 are enough.
- A page counts as unchanged only while every capture of the last loaded batch is kept.
- A run that found an unchanged page archives it and loads nothing. The sweep loads the newest kept copy
  of a withdrawn page through the path of a rebuild, with the actor `engine:retention` in the journal.
  Rejected: a journal entry for each unchanged fetch, because a repeated run has to add nothing.
- A rebuild loads a batch only when the journal names it, or when it has no record to load. Before, it
  loaded an unchanged copy whose first capture was gone and so changed the journal.
- Purged content is judged by what a claim states and not by the bytes of its page, so a page that
  changed elsewhere does not bring it back. The decision is made once, at the load, and kept in the
  receipt of the withheld claim. A rebuild reads the receipt, because the rules can have changed.
- The sweep records the ended sources and the readmitted scopes in the archive. A run never sees the
  policy file, and a purge outlives the database.
- A package has no claims. Its capture key names its snapshot, so the archive knows purged content
  without the database, which a rebuild empties.
- A sweep loads a kept InvenTree import only when it is newer than every loaded one, because the exchange
  ledger takes imports in the order of their captures. An object that only an older kept import states
  returns with the next run, which lists its resource in full. A deleted object does not (D-7).

## Discovered work

| ID and affected path | Trigger, evidence, expected and observed behavior, impact, root cause | Verified fix and check result or linked task ID and acceptance check |
| --- | --- | --- |
| D-1, `src/kn/engine/packages/storage.py` | The rows of a withdrawn package stayed in the live database until a rebuild. A new capture of it then added no row, and `dataset_imports` kept the ID of the withdrawn capture. Root cause: the sweep knew only claims. | Fixed: `kn.engine.packages.withdrawals` deletes the rows, or lets them cite a kept capture of the same package. `tests/engine/test_package_recapture.py`. |
| D-2, `src/kn/engine/snapshot.py` | A rebuild loaded an archived page that no run had loaded when the first capture of its content was gone. It appended to the journal, so the next rebuild had another input. | Fixed with the rule for unnamed batches. The rebuild comparisons of `tests/engine/test_recapture.py`. |
| D-3, `src/kn/interchange/inventree/imports/load.py` | The load of an import did not know that it was part of a rebuild, so it could not follow a recorded decision. | Fixed: `load_import` passes `restoring` on. `tests/integration/test_inventree_recapture.py`. |
| D-4, `src/kn/archive/__init__.py` | `Archive.withdraw` writes a tombstone and no receipt. After a rebuild nothing knows the place of the claims, and each later sweep that loads a kept copy of the page ends with `E_INPUT`. No command calls the method. Root cause: two ways to withdraw a capture, of which one skips the receipts. | Task `withdrawal-without-receipt`, with the observed case as its acceptance check. |
| D-5, `src/kn/engine/quality/report.py`, `src/kn/i18n/output.py` | The text output of a run named no reason for `partial`, so an operator could not see that purged content stayed out. | Fixed: a line says so. `test_purged_objects_stay_out_until_a_rule_admits_them`. |
| D-6, `src/kn/books/archive_load.py` | A source rule withdrew the fixture book. Its 53 evidence records went, its 7 review items stayed open, and a rebuild removed them. `reconciliation.json` stayed after the purge and the rebuild. Root cause: the sweep does not know what a package adapter writes besides rows. | Task `withdrawn-book-proposals`, with the observed case as its acceptance check. |
| D-7, `src/kn/interchange/inventree/imports/recapture.py`, `kept.py` | A deleted offer lost its values with import 1, although the unloaded import 2 was kept and stated them. With an update cursor, four runs after an expiry each listed the resource of a deleted object in full. Root cause: only loaded imports are remembered. | Task `unloaded-instance-imports`, with both cases as acceptance checks. |

## Acceptance evidence

Status: accepted.

- Cases: `tests/engine/test_recapture.py` (HTTP and curated),
  `tests/engine/test_package_recapture.py` and `tests/integration/test_inventree_recapture.py` (full
  listing and cursor) hold each case of the contract. They compare claims, facts and journal with
  those after two rebuilds. The late version between two captures and the member of record 0190,
  D-8, are in `tests/integration/test_withdrawal_rebuild.py`.
- Races: `tests/engine/test_concurrent_withdrawal.py` runs an expiry and a new rule beside a load.
- Rules: each of five rules was taken out in a copy, and the cases then failed: a checkpoint counts
  only with its captures (6 failures), the purges are asked (6), a rebuild leaves out a page that no
  run loaded (2), an instance lists lost objects again (6) and the rows of a package go (3). The
  third rule had no failing case at first. `test_a_rebuild_leaves_a_kept_page_to_the_next_sweep` was
  added for it.
- Random histories with withdrawn pages, compared with a rebuild: all 400 agree. The test is not
  part of the repository.
- `make ci-local` passes with 5157 unit tests, 597 database tests, the recovery history and SKOS.
  `make ci` and `make ci-task` pass. `make test-inventree` passes with 26 tests on the pinned release.
  Fourteen heavy tests of the engine, books, identity, review, rebuild and InvenTree import pass.
- The database gates ran in a copy of the working tree with a database and an InvenTree test stack
  of their own, because the local development database held the earlier contract. The owner then
  asked for its rebuild. `make db-rebuild` and `make db-verify` pass, and each table has as many
  rows as before.
- Not run: `make ci-release`, which belongs to the group audit.

## Task review

Not required, the group audit reviews it.

## Handoff

- Before: 200 tasks, 176 agent and 24 human. After: 202 tasks, 178 agent and 24 human. This task
  left the plan, and `withdrawal-without-receipt`, `withdrawn-book-proposals` and
  `unloaded-instance-imports` came in. The group audit requires them.
- Affected: capture retention, `kn raw enforce-retention`, source runs, packages, the InvenTree
  import and rebuilds.
- The local development database has the new contract. Another checkout with an older one needs
  `make db-rebuild`.
