# Withdrawn book proposals

## Work contract

```markdown
#### withdrawn-book-proposals

A withdrawn or purged book leaves its review items in the queue and its text in a report file.

- Serves: `ingestion-engine` -- [Ingestion engine](../design/spec.md#ingestion-engine)
- Agent status: CLEAR
- Discovered in: [Record 0197](records/0197-ingestion-engine-withdrawn-content-recapture.md), D-6
- Dependencies: The load of an archived book writes evidence, a review item for each proposed relation
  and `reconciliation.json` under `$DATA_DIR/book-import/`. The sweep deletes the evidence and the rows
  of the package, and knows neither of the others. Observed with the fixture book and a policy that
  withdraws its source and names its deletion scope for a purge: 53 evidence records become 0, all 7
  review items stay open, and a rebuild removes them. The report with the proposed rows stays after the
  sweep and after the rebuild.
- User-visible outcome: Nobody reviews a proposal of a withdrawn book, and a purge leaves no text of
  the book under `DATA_DIR`.
- Scope boundary: What the load of an archived package writes besides its rows: review items, their
  recorded decisions and report files. The staged import of `kn.books.importer` reads no archive and
  stays as it is.
- Data and artifact paths: `src/kn/books/archive_load.py`, `src/kn/engine/packages/adapter.py`,
  `src/kn/engine/packages/withdrawals.py`, `src/kn/review/queue_replay.py`,
  `tests/books/test_archive_load.py`, `tests/engine/test_package_recapture.py`.
- Execution path: Add the observed case as a failing test, for a withdrawal and for a purge, with an
  open item and with a decided one. Then let the package adapter name what its load wrote for a
  capture, and let `withdraw_datasets` remove it, also when an earlier sweep stopped.
- Acceptance gates: After a sweep the live database holds the same review items as after two rebuilds,
  for an open and a decided item. No report of a purged capture is left. A new permitted capture gives
  new items and a new report. A decision of a withdrawn item stays in its journal and does not stop a
  rebuild. `make ci` and `make ci-local` pass.
- Documentation target: [Book sources](current/book-sources.md).
```

## Failure cases

The tests are in `tests/books/test_withdrawal.py`. Each one compares the live review items and the
applied decisions with those after two rebuilds.

- Order and time:
  - A book has an open and a decided item, and a decision about that decision. Its source ends: no
    item, no applied decision and no report of it is left.
  - The same with a purge.
  - The book was captured twice under two configurations, and one capture expires: only its items,
    decisions and report go.
  - A rule readmits the purged book: the next run gives new items and a new report.
- Recovery:
  - A sweep stops after its tombstones. The next one completes it.
  - A rebuild runs between the two: it leaves no report either.
  - A load stopped while it wrote the report. The sweep removes the partial file too.
  - A second sweep changes nothing. The journal of the decision stays as it was, and a rebuild that
    reads it passes.
- Bad input: The report was deleted by hand: the sweep still finds the items. A proposal without the
  capture that opened it is refused, because nothing could withdraw it.
- Scale: The sweep looks up the items by the withdrawn captures that the queue still cites. It reads
  the applied decisions, which persons wrote, only when it deleted an item.

## Implementation and decisions

Work started from revision `f7eefb5` with a clean checkout. No dependency was unmet.

- `make plan-status` named `ingestion-engine` for a design review. As in record 0198, the four open tasks
  have separate causes: what a package load writes besides rows (this task), imports that were not
  loaded, the time of an unchanged fetch, and an error while a connection closes.
- `review_items.archive_record_id` names the capture whose load opened the item. Rejected: to read the
  items from the report, because it can be missing, and to match `opened_at`, because two captures can
  share a time. The key recipe does not contain the column, so no key changed.
- The engine writes the report that an adapter returns, in one directory for each capture. The task
  proposed that the adapter names what it wrote. A purge deletes the package with the name of its
  adapter, so a later sweep could not ask it. The path changed from `book-import/` to
  `package-reports/`, because the engine owns it. The staged import still writes `book-import/`.
- A withdrawal removes the report also without a purge, as it removes the evidence.
- The sweep reports the items in `review_items_deleted`.
- `withdraw_datasets` is now `withdraw_packages`, because it removes more than datasets.
- The evidence contract changed, so a development database needs `make db-rebuild`.

## Discovered work

| ID and affected path | Trigger, evidence, expected and observed behavior, impact, root cause | Verified fix and check result or linked task ID and acceptance check |
| --- | --- | --- |
| D-1, `src/kn/engine/claim_withdrawals.py` | A person reviewed an evidence record or a claim without the queue, and its capture was withdrawn. The decision stayed applied until a rebuild, and a decision about that decision too. Root cause: a sweep deletes rows and not the decisions about them. | Fixed: `kn.review.deleted_rows`. `test_decisions_about_withdrawn_rows_end_with_them` and `test_only_what_a_withdrawn_capture_wrote_goes`. |
| D-2, `src/kn/engine/packages/runner.py` | A person reviewed a typed row of a package. The capture expired, a rebuild ran and a new capture brought the row back under its key. The decision was in the journal and not applied until the next rebuild. The SATCOM import applied its decisions after a load, and the package runner did not. Same root cause as D-1. | Fixed: the sweep ends the decision with the row, and the load that restores the row applies it. `test_a_decision_about_a_row_follows_the_row`. |
| D-3, `scripts/shared/common.sh` | `make db-rebuild` ended with a bare `E_INPUT` on a database from before the separate logins, because `loader-password` and `reader-password` did not exist. Only `make db-up` created them. | Fixed: an upgrade and a rebuild create missing default files, and never a configured one. `test_a_deployment_creates_the_login_passwords_that_it_applies`. |
| D-4, `tests/integration/test_identity_effects.py` | `test_a_merge_reads_only_what_the_two_objects_touch` failed in one `make ci-local` and passed alone and with its file. With `ANALYZE` before the merges it fails each time, also at revision `f7eefb5` with equal counts, so this change is not the cause. Root cause: the counted plans follow table statistics that autovacuum refreshes at any time. A small fix was tried and taken back. | Task `merge-read-count-check`, with the forced failure and a real full read as its acceptance checks. |

## Acceptance evidence

Status: accepted.

- After a sweep the live database holds the review items and applied decisions of two rebuilds, for
  open and decided items, for a withdrawal and for a purge. No report of a withdrawn capture is
  left. A readmitted capture gives new items and a new report. The journal of a withdrawn decision
  stays as it was, and each rebuild that reads it passes. `tests/books/test_withdrawal.py`.
- The three tests of that file failed on the earlier code for the expected reasons: open items after
  the sweep, and a report after the sweep and after a rebuild. The tests of D-1 to D-3 failed before
  their fixes too.
- `make ci-local` passes with 5161 unit tests, the database tests, the recovery history and SKOS. It
  contains `make ci`. Its first run stopped at the lineage golden, which prints each column of a
  review item. Only the new empty column was added to it. The next run
  failed in D-4, and the gate passed when it ran again.
- Seven heavy tests of the books, engine, review refresh, rebuild and integrity history pass.
- `make ci-task` passes on the closed record.
- The owner asked for a rebuild of the local development database. `make db-rebuild` and
  `make db-verify` pass. It held only reviewed seeds and the source catalogue.
- Not run: `make ci-release`, which belongs to the group audit, and `make test-inventree`, which this
  task does not name.

## Task review

Not required, the group audit reviews it.

## Handoff

- Before: 201 tasks, 177 agent and 24 human. After: 201 tasks, 177 agent and 24 human. This task
  left the plan, and `merge-read-count-check` came in. The group audit requires it.
- Affected: `kn raw enforce-retention`, archived books, package runs, the evidence contract and
  `make db-rebuild`.
- Another checkout with a development database needs `make db-rebuild`.
