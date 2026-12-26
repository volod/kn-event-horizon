# Identity reference check scale

## Work contract

```markdown
#### identity-reference-check-scale

Saving one identity record gets slower as the registry grows, because its reference check takes
longer with more objects.

- Serves: `object-identity` -- [Object identity](../design/spec.md#object-identity)
- Agent status: CLEAR
- Dependencies: The integration database. Observed on a computer with 12 CPUs and 15 GB of memory:
  - `tests/integration/test_identity_write_scale.py` fails its limit of 2. Three runs with other
    programs closed give ratios of 2.5, 2.2 and 2.5 between 50,000 and 5,000 objects, with warm
    medians near 19 ms and 8 ms.
  - One profiled run puts most of the growth in the two `SET CONSTRAINTS` statements of
    `_check_references` in `src/kn/identity/store.py`: 1.4 ms per submit at 5,000 objects and
    13.2 ms at 50,000. The slow constraint and its cause are unknown.
  - [Record 0099](records/0099-parallel-db-tests-parallel-integration-tests.md) has a ratio of 1.47
    for the same test on a larger computer with 64 GB of memory.

  Impact: each submit costs more as objects are added, and `make ci-local` fails.
- User-visible outcome: The cost of saving one identity record stays flat as the registry grows, on
  a small and on a large computer.
- Scope boundary: The reference check of the normal submit path, with the indexes, statistics and
  query plans it uses. The same constraints are checked in the same transaction. The test's sizes,
  sample count and limit stay unchanged. Key types change in `compact-key-adoption`.
- Data and artifact paths: `src/kn/identity/`, `src/kn/db/`, `src/kn/contracts/resources/`,
  `generated/contracts/`, `tests/integration/`, and the task record.
- Execution path: Run the test three times on the unchanged code, alone and in one process, and
  record the computer, the PostgreSQL settings, both medians and the ratio next to the values above.
  Time each foreign key separately at both sizes and capture the plan of its check, to find which
  constraint reads more rows and why. Add a failing regression that counts the rows or blocks the
  check reads instead of time, so that it gives the same result on every computer. Then fix the
  cause.
- Acceptance gates: The record names the constraint and the cause with its plans before and after.
  At 50,000 objects no reference check of a submit scans a table that grows with the registry, and
  the new regression fails without the fix. `test_identity_write_scale.py` passes three runs in a
  row. A dangling reference is still refused in the submit transaction, and two rebuilds give
  identical rows. If the unchanged code meets the limit on the computer used, the row-count
  regression still decides whether the fix is needed. `make ci` and `make ci-local` pass.
- Documentation target: [Object identity](current/object-identity.md).
```

## Failure cases

Record opened before implementation. Initial `make plan-status`: 162 tasks, 140 agent, 22 human;
BLOCKED BY HUMAN=9, CLEAR=125, HUMAN-GATED=13, RUN NEEDED=15; DELIVERY=152, MODEL=10. Priority
agent task: `identity-reference-check-scale`. Work started from revision
`d90e846d024f5bece3bb588da11fc165a76e19f6`. The task has no `Requires`, and the integration database
is running.

- Order and time: A session that saved records while the registry was small, and another session that
  then grows it, give the first session's next submit the same check cost as a new session. Test:
  `test_reference_checks_read_only_the_referenced_rows`.
- Recovery: A refused submit rolls back its rows, and the retry of the same observation is accepted.
  Two rebuilds after incremental submits give identical rows. Tests:
  `test_dangling_reference_is_refused_in_the_submit_transaction`,
  `test_identity_database.py`.
- Bad input: A row whose reference has no target is refused inside the submit call, before the
  caller commits, also after the registry grew. Test:
  `test_dangling_reference_is_refused_in_the_submit_transaction`.
- Scale: At 2,000 and at 50,000 objects a submit's reference check starts no sequential scan of an
  identity table and reads as many index entries as it has references. Test:
  `test_reference_checks_read_only_the_referenced_rows`.

## Implementation and decisions

Two causes were found. They are independent.

**The growth that the scale test measured is the transaction's event queue, not a plan.** The test
loaded the registry and submitted in one transaction that it never committed. PostgreSQL deletes
fired foreign key events only at the top transaction level. The load and the submits run in
savepoints, so the events of the whole load stay in memory and each `SET CONSTRAINTS` walks all of
them. On the unchanged code at 50,000 objects:

| Load | Event queue | Whole check | One constraint | Rows read by one constraint |
| --- | --- | --- | --- | --- |
| Uncommitted, as in the test | 15.7 MB | 21.2 ms | 8 to 21 ms, also for the six constraints without a row to check | 1 per reference, by primary key index |
| Committed, as callers do | none | 1.6 ms | 0.1 to 0.3 ms | 1 per reference, by primary key index |

No constraint is slower than the others. At 5,000 objects each took 0.2 to 0.4 ms after a commit.
Callers own short transactions, so a normal submit never paid this cost. The test now commits the
load and runs each submit in a transaction of its own. Its sizes, sample count and limit are
unchanged, and it still times only `submit`.

**A cached plan can scan a table that has grown.** PostgreSQL keeps the plan of each foreign key
check for the session. When it is made while the referenced table has current statistics and fills
one page, it is a sequential scan. Growth does not invalidate it; only `ANALYZE` or a schema change
does. After such a session's registry grows to 50,000 objects, these constraints scan their whole
target table in each submit:

- to `objects`: `fk_links_kn_id`, `fk_identifiers_kn_id`, `fk_attributes_kn_id`;
- to `source_records`: `fk_links_record_id`, `fk_matches_record_id`, `fk_objects_anchor_record_id`;
- to `matches`: `fk_links_match_id`.

Plans of one check at 50,000 objects (`auto_explain` with `ANALYZE` and `BUFFERS`):

| Target | Before | After |
| --- | --- | --- |
| `objects` | `Seq Scan`, 50,006 rows removed by filter, 1,854 blocks, 2.9 ms | `Index Scan using pk_objects`, 1 row, 4 blocks, 0.007 ms |
| `source_records` | `Seq Scan`, 50,006 rows removed by filter, 771 blocks, 2.9 ms | `Index Scan using pk_source_records`, 1 row, 4 blocks, 0.009 ms |
| `matches` | `Seq Scan`, 50,006 rows removed by filter, 1,517 blocks, 2.7 ms | `Index Scan using pk_matches`, 1 row, 4 blocks, 0.009 ms |
| `lifecycle_events` | `Index Scan using pk_lifecycle_events`, 1 row, 4 blocks, 0.010 ms | the same |

The whole check of one submit took 19 to 49 ms before and 1.1 to 2.3 ms after.

`_check_references` in `src/kn/identity/store.py` now runs `DISCARD PLANS` (the typed statement
`DiscardPlans`) before `SET CONSTRAINTS`. The same constraints are checked in the same transaction.

- `DISCARD PLANS` drops cached plans only. Prepared statements, settings and locks stay. Other
  statements of the session are planned again once per identity write.
- `plan_cache_mode = force_custom_plan` was not used: it plans every checked row, which a replay of
  50,000 objects does about a million times.

## Discovered work

| Note and evidence | Outcome |
| --- | --- |
| D-1: `load_records` in `src/kn/engine/loader.py` tracks every record of a batch in one transaction, and each write walks the fired events of the earlier ones. In one transaction the median check took 1.5 ms near submit 500 and 2.7 ms near submit 2,000. An uncommitted load of 50,000 objects costs 21 ms per check, so a batch of that size adds minutes. Affects `object-identity` and `ingestion-engine` | Forward task `batch-reference-check-cost` in `compact-keys` |
| D-2: Foreign keys outside the `identity` schema are checked at commit with session-cached plans, so they can scan a grown table in the same way. A two-table reproduction read 40,012 rows for one check until `ANALYZE`. An identity write in the same transaction discards those plans; an evidence, review or supply write without one does not | Forward task `batch-reference-check-cost` in `compact-keys`, which checks the other schemas |

## Acceptance evidence

Status: accepted.

Computer: Intel Core 5 210H, 12 CPUs, 14 GiB of memory with about 8 GiB available. PostgreSQL 18.7,
`shared_buffers` 128 MB, `work_mem` 4 MB, `effective_cache_size` 4 GB, `random_page_cost` 4,
`plan_cache_mode` auto, `autovacuum` on, `jit` on, `max_locks_per_transaction` 1024. The test ran
alone and in one process. Other containers were idle.

| `test_identity_write_scale.py` | Median at 5,000 | Median at 50,000 | Ratio (limit 2) |
| --- | --- | --- | --- |
| Plan, unchanged code | near 8 ms | near 19 ms | 2.5, 2.2, 2.5 |
| Unchanged code, run 1 | 11.9 ms | 22.5 ms | 1.89 |
| Unchanged code, run 2 | 11.1 ms | 17.7 ms | 1.60 |
| Unchanged code, run 3 | 8.7 ms | 28.3 ms | 3.25, failed |
| Changed code and test, run 1 | 8.6 ms | 11.6 ms | 1.35 |
| Changed code and test, run 2 | 8.8 ms | 11.2 ms | 1.27 |
| Changed code and test, run 3 | 7.2 ms | 9.5 ms | 1.32 |

- Failing first: on the unchanged code `test_reference_checks_read_only_the_referenced_rows[2000]`
  failed with 3 scans of `objects`, 3 of `source_records` and 1 of `matches`. The unchanged code at
  50,000 objects shows the same seven scans in the plans above. The dangling reference case passed
  before and after.
- Gate, no scan at 50,000 objects: the same test at 2,000 and, marked `heavy`, at 50,000 counts no
  sequential scan and 18 index entries.
- Gate, dangling reference: `test_dangling_reference_is_refused_in_the_submit_transaction`.
- Gate, identical rebuilds: `tests/integration/test_identity.py` and `test_identity_database.py`
  pass; they compare incremental writes with two rebuilds.
- `test_identity_write_scale.py` meets its limit because it now commits its load, not because of
  `DISCARD PLANS`. In its original form it still fails on the fixed code: the reviewer measured 3.55.
  In its new form it also passes without the fix, at 1.33. The row-count regression guards the fix.
  The timing is sensitive to other load on the database; it reached 2.59 during another test run.
- Gate, `make ci`: exit 0, 2859 passed, as the first part of `make ci-local`.
- Gate, `make ci-local`: exit 0. 318 passed and 25 skipped in 1757 s with one worker, limited by
  memory (`20261224T185920Z-89aa8d46`), and the Jena SKOS check passed. The 25 skipped tests need the
  InvenTree test stack and run through `make test-inventree`, which was not run: the change touches
  no exchange code.

## Task review

Reviewed the working tree on base `d90e846d024f5bece3bb588da11fc165a76e19f6` in a fresh
general-purpose subagent (Claude Opus 5.6, the author's model). Verdict: `pass`, with no blocker or
major finding. The reviewer ran the regression with and without the fix at both sizes, the scale test
in its old and new form, and the identity database tests. The reviewer read this record with the diff
before the verdict, which the guide does not allow.

| ID | Severity | Finding and reproduction | Disposition |
| --- | --- | --- | --- |
| R-1 | minor | The scale gate passes through the changed test, and no test covers many new writes in one transaction | Stated under acceptance evidence; `batch-reference-check-cost` is in the plan |
| R-2 | minor | The record named no result of `make ci` and `make ci-local` | Added above |

## Handoff

No remaining work in this task. D-1 and D-2 are owned by `batch-reference-check-cost`.

Plan: `identity-reference-check-scale` removed from `compact-keys` and from the `Requires` of
`compact-key-adoption` and `compact-keys-implementation-audit`. The new task precedes
`compact-key-contract`, and the audit requires it. Before and after: 162 tasks (140 agent, 22 human;
BLOCKED BY HUMAN=9, CLEAR=125, HUMAN-GATED=13, RUN NEEDED=15; DELIVERY=152, MODEL=10). Priority agent
task: `key-independent-tie-breaks`. Capability `object-identity` keeps its registry status.
