# Record index check

## Work contract

```markdown
#### record-index-check

A task record can be missing from the records index, and the index can name a sequence number that is
already used, without any check noticing.

- Serves: `documentation-integrity` --
  [Documentation and planning integrity](../design/spec.md#documentation-and-planning-integrity)
- Agent status: CLEAR
- Dependencies: [Record 0135](records/0135-object-identity-uuid7-integer-timestamp.md), discovered
  work D-2. Observed: the index ended at 0127 and named `0128` as unused while records 0128 to 0134
  existed, and `make ci` passed.
- User-visible outcome: A reader finds every task record from the index, and the next sequence number
  is always free.
- Scope boundary: The record files, the index rows and the next unused sequence. Record content is
  out of scope.
- Data and artifact paths: `src/kn/quality/`, `tests/quality/`, `docs/impl/records/README.md`.
- Execution path: Add failing fixtures for a missing row, a row without a file, a duplicate or
  misordered sequence and a stale next sequence. Then add the check to `make lint-spec-plan` and
  reuse the sequence rule of `src/kn/quality/plan_brief.py`.
- Acceptance gates: Each fixture gives a finding with the record name, the current index passes, and
  `make plan-task` and the index name the same next sequence. `make ci` passes.
- Documentation target: [Development guide](../guide/development.md).
```

The work started from revision `79638e8`.

## Failure cases

The tests are in `tests/quality/test_record_index.py` unless another file is named. Each finding names
the record.

- Order and time:
  - A row below a row with a higher sequence is reported.
  - Two records or two rows with one sequence, as after a merge of two branches, are reported.
  - A next sequence that a record already uses, or that skips a free number, is reported.
- Recovery: does not apply. The check reads files and writes nothing.
- Bad input:
  - A record without a row and a row without a file are reported.
  - A row whose sequence differs from the number of its record is reported.
  - A record name without a four-digit sequence is reported.
  - A row without a sequence or without exactly one link is reported with its line.
  - An index that is absent, has no table, or does not state the next sequence once is reported.
  - A table without its delimiter row, in a comment or in fenced code is no table. A row outside the
    table is reported.
  - A directory without records passes when the index names `0001`.
- Scale: does not apply. The check reads the index and the names of the records, and no record text.

## Implementation and decisions

- `src/kn/quality/record_index.py` holds the check and runs as the third step of
  `make lint-spec-plan`, so `make ci` and `make ci-task` include it, also for a change of prose only.
- The sequence rule moved there from `plan_brief.py`. `make plan-task` and the index check call the same
  `next_sequence`.
- The check is a separate step and not a part of `integrity_findings`, so a stale index does not stop
  `make plan-status` from naming the next task.
- Rows 0073 to 0076 link their records by reference. The check resolves both link forms, and the rows
  stay as they were.
- The check reads the table that Markdown shows: comments and fenced code do not count, and the header
  needs its delimiter row. It uses the fence rule of `doc_links.py`, now public as `without_fences`.
- A free number between two records is not a finding, because a number is assigned for the life of its
  record and is not reused.

## Discovered work

| Note and evidence | Outcome |
| --- | --- |
| D-1: `make lint-doc-links` reads inline links only. A document with `[x][ref]` and `[ref]: missing.md` gives no finding for `missing.md`, while an inline link to a missing file does. `docs/impl/current/part-supply-model.md`, `docs/impl/current/ingestion-engine.md` and the records index link project files by reference. Affects `documentation-integrity` | Task `reference-link-check` |
| D-2: `test_every_scheme_is_validated_and_summarized` took 13.0 s in the reviewer's test run, above the limit of 10 s for a test without the `heavy` marker. Affects `runtime-platform` | Dropped: a database gate ran at the same time, and none of the three gate runs reports the test |

## Acceptance evidence

Status: accepted.

Against a stub that finds nothing, every case for a wrong index failed, and the cases for a valid index
passed. In a copy of the project, each of 28 single changes that disable or weaken a rule made a test
fail.

| Gate | Evidence |
| --- | --- |
| Each fixture gives a finding with the record name | `tests/quality/test_record_index.py` compares the exact findings for a missing row, a row without a file, a duplicate sequence of rows and of records, a misordered row and a stale next sequence |
| The current index passes | `make lint-spec-plan` gives no finding, and `test_the_repository_index_is_complete_and_names_the_next_sequence` checks it in the unit tests |
| `make plan-task` and the index name the same next sequence | `test_the_task_brief_and_the_index_name_the_same_sequence`. On the closing tree both name `0150` |
| `make ci` passes | Passed as part of `make ci-task`: 3,571 unit tests and no findings |

`make ci-task` widened to the group gate, because the `Makefile` changed: 3,571 unit tests, 339 database
tests, the recovery history and the SKOS check passed. After the plan and this record changed,
`make ci-task` reused that pass and repeated the static checks, and `make test` passed again.

Not run: `make test-inventree` and `make ci-release`, because no adapter changed and no gate names them.

## Task review

Reviewer: a fresh subagent, model `claude-opus-5-6`, on the uncommitted tree over `79638e8`.
Verdict: pass, with no blocker or major finding. Two rechecks of the fixes by the same reviewer
passed. The reviewer read this record before the first verdict, which the review guide advises
against, and based the findings on its own probes.

| ID | Severity | Finding and reproduction | Disposition |
| --- | --- | --- | --- |
| R-1 | minor | No test failed when a row with two links or with an extra cell was accepted, when a blank line did not end the table, or when the label case or the previous sequence was ignored | Fixed: a case for each |
| R-2 | minor | A table in fenced code, in a comment or without its delimiter row passed as the index, and a row below a blank line gave no finding | Fixed, starting from failing cases |
| R-3 | minor | From the first recheck: a numbered row above the table gave no finding, and the finding for one below it did not name the record | Fixed: a numbered row outside the table is reported with its record |
| R-4 | minor | From the first recheck: a table after an unclosed `<!--` or in a `~~~` fence passed, and three details had no test | Fixed for the comment and the tests. The `~~~` fence is rejected: no document uses one, and the shared fence rule is older than this task |

## Handoff

`reference-link-check` owns the discovered work. No other work remains.

Plan: `record-index-check` removed from `compact-keys` and from the `Requires` of
`compact-keys-implementation-audit`. `reference-link-check` takes its place in both. Before: 170 tasks,
148 agent, 22 human; BLOCKED BY HUMAN=9, CLEAR=133, HUMAN-GATED=13, RUN NEEDED=15. After: the same
counts. Priority agent task: `reference-link-check`.

Registry: `documentation-integrity` keeps its status `shipped`.
