# Merge read count check

## Work contract

```markdown
#### merge-read-count-check

The check that a merge reads only the touched objects fails at random in the group gate.

- Serves: `object-identity` -- [Object identity](../design/spec.md#object-identity)
- Agent status: CLEAR
- Discovered in: [Record 0199](records/0199-ingestion-engine-withdrawn-book-proposals.md), D-4
- Dependencies: `test_a_merge_reads_only_what_the_two_objects_touch` compares the rows that each index
  returned for a merge beside 10 and beside 60 unrelated objects. It disables sequential scans and leaves
  the other plan choices to the table statistics, which autovacuum refreshes after any earlier test.
  Observed in one `make ci-local`: `pk_canonical_facts` returned 432 rows and then 11,919. One
  `make ci-task` of record 0203 failed in the same way. The test
  passed alone and with its file. `ANALYZE` of `evidence.canonical_facts`,
  `evidence.selection_outcomes` and `evidence.claims` before the merges makes it fail each time, with
  equal counts at revision `f7eefb5`. Two attempts did not make it stable: the statistics of a large
  table set in the transaction, and the same without hash and merge joins. The plan then still
  changed with the number of pages.
- User-visible outcome: The group gate fails only for a defect, and a merge that reads unrelated
  facts still fails it.
- Scope boundary: This check and the statements of `kn.review.settle` and `kn.review.facts` that it
  counts. No change of what a merge writes.
- Data and artifact paths: `tests/integration/test_identity_effects.py`,
  `src/kn/evidence/fact_store.py`, `src/kn/review/facts.py`.
- Execution path: Reproduce the failure with `ANALYZE` before the merges. Name the statement whose
  plan reads a whole index. If a large table can get that plan too, give the statement the keys
  instead of a subquery. Otherwise let the test compare something that no plan choice changes.
- Acceptance gates: The check passes ten times in a row with and without `ANALYZE` before and between
  the merges. It fails when a merge reads every fact, shown with a temporary change. `make ci` and
  `make ci-local` pass.
- Documentation target: [Object identity](current/object-identity.md).
```

## Failure cases

- Order and time: autovacuum refreshes the statistics of the evidence tables before, between or after
  the merges. The check gives the same result. `test_a_merge_reads_only_what_the_two_objects_touch`
  runs with and without `ANALYZE` before each merge.
- Recovery: an interrupted merge and a repeated request leave what they left before.
  `test_an_interrupted_change_leaves_the_old_data_and_the_next_write_finishes_it` stays unchanged.
- Bad input: does not apply. The statements take keys that KN stored.
- Scale:
  - The tables grow beside the merged objects. No index returns more rows for it. Same check.
  - An object has more facts than one statement can name. Every old version, outcome and unanswered item
    goes, and an answered item stays, as in a rebuild.

## Implementation and decisions

- The statement whose plan read a whole index is the delete of the old outcomes and fact versions in
  `delete_versions`. It named the facts by a subquery, and PostgreSQL may join that by a hash of the
  whole table. The delete of unanswered review items and the read of confirmations had the same shape.
- A large table gets that plan too. With 50,000 facts and outcomes and 500 facts in one statement,
  both deletes planned a hash join with a sequential scan of the table, before and after `ANALYZE`.
  With two or 50 facts they used the indexes. With the keys given, all of these cases use the index.
- So a merge, a split and a retention sweep now read the keys first and delete by key, in batches of
  `LOOKUP_BATCH`. The read of confirmations names the claim keys on both sides of its join. The
  lookup by confirmation, which only a load runs, is unchanged.
- A rebuild clears every history of the declared fields. It keeps the query for the facts, because
  there the whole table is meant and the keys would fill the memory of the client.
- The check counted index entries. Those include rows that earlier tests rolled back, and a bitmap
  scan returns them while an index scan can skip them. It now counts live rows by table.
- With keys alone the check was still not stable. One run read 17 claims instead of 4, and 55 later
  pairs of merges did not repeat it. The likely cause is that a scan of a whole index costs as
  little as a lookup when the statistics call a table almost empty. The check therefore sets a high
  row density in `pg_class` before each merge, inside its transaction. Then 55 pairs of merges gave
  equal counts.
- The order of the one join that is left can add two rows. The check therefore fails when a table
  gives as many more rows as there are more unrelated objects, not at any difference. It also
  refuses a query inside a statement on the evidence tables, which is the shape that caused the
  defect.
- What a merge writes did not change. No contract, table or journal format changed, so no database was
  rebuilt.

## Discovered work

| ID and affected path | Trigger, evidence, expected and observed behavior, impact, root cause | Verified fix and check result or linked task ID and acceptance check |
| --- | --- | --- |
| D-1, `src/kn/evidence/fact_store.py`, `src/kn/review/repeats.py` | A change that settles about 500 facts beside 50,000. Expected: it reads the touched facts. Observed: `EXPLAIN` shows a sequential scan of `canonical_facts` and `selection_outcomes`. Results stay correct, and only the time grows. Root cause: a query inside a delete leaves the choice of the join to the statistics. It is also the cause of the random failure of the check. | Fixed: the statements get keys. `test_a_merge_reads_only_what_the_two_objects_touch` fails on the earlier code in all four cases. |
| D-2, `tests/integration/test_identity_effects.py` | The check compared index entries for equality. Dead rows of earlier tests, almost empty tables and the join order each changed the count without a defect. | Fixed: live rows, fixed row density and a bound. Ten runs in a row pass. |

## Acceptance evidence

Status: accepted.

- The check passed ten times in a row. Each run has four cases: `ANALYZE` never, before the first merge,
  before the second, and before both. Only a type annotation in `fact_store.py` changed after these
  runs, and the gates below ran on the final code.
- On the earlier code all four cases fail. One of them read 75 more outcomes, and the others hold a
  query inside a delete.
- A temporary read of every fact failed all four cases, once as a query of its own and once inside a
  delete by key. Both changes were taken back.
- `test_a_merge_of_more_facts_than_one_statement_names_leaves_what_a_rebuild_gives` deletes in
  batches of one. It failed when only the first batch of facts or of items was deleted, and when an
  answered item was deleted too.
- `make ci-local`: passed, with 5252 unit tests, 687 database tests, the recovery history and SKOS. It
  contains `make ci`, and its pass covers the tested content.
- `make ci-task`: passed. Its first run stopped at a missing type annotation, which was added.
- Not run: `make ci-release`, which belongs to the group audit, and `make test-inventree`, which this
  task does not name.

## Task review

Not required, the group audit reviews it.

## Handoff

- Before: 200 tasks, 176 agent and 24 human, with 161 CLEAR and 17 from discovered work. After: 199 tasks,
  175 agent and 24 human, with 160 CLEAR and 16 from discovered work. This task left the plan and no
  task was added.
- `documented-limits-implementation-audit` no longer requires this task. Registry status and human
  prerequisites are unchanged.
- Affected: `object-identity`, and the facts that a merge, a split or a retention sweep selects again.
