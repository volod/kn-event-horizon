# Identity write scale variance

## Work contract

```markdown
#### identity-write-scale-variance

The scale test of identity writes sometimes fails on unchanged code, so a full local run can fail
without a defect, and a real slowdown can be taken for noise.

- Serves: `object-identity` -- [Object identity](../design/spec.md#object-identity)
- Agent status: CLEAR
- Dependencies: The integration database and
  [record 0138](records/0138-evidence-model-key-independent-tie-breaks.md), discovered work D-5.
  Observed for `tests/integration/test_identity_write_scale.py`, whose limit is a ratio of 2 between
  the medians of five writes at 50,000 and 5,000 objects:
  - 3 of 11 runs failed, with 2.36, 2.52 and 2.76; the others gave 0.87 to 1.26. Two failures came at
    the end of a run of the affected tests, one with this test alone.
  - The first samples at 50,000 objects are slow, 15 to 22 ms against about 7 ms, and later ones
    faster.
    Eight runs on revision `472d4ec65c12c7635da3667407e1ce80cfee4311` passed with 1.00 to 1.54, and
    two of them also start with a sample above 20 ms.
  - In a trace with registries of 200 and 2,000 objects, a write after the first makes the same 497
    KN function calls and 16 SQL statements at both sizes and on both revisions. The sizes of the test
    were not traced. Autovacuum was not active during the slow samples of the failed run that was watched,
    and it was active during the samples of a run that passed.
- User-visible outcome: The test fails when a write reads more as the registry grows, and only then.
- Scope boundary: The cause of the slow samples and how the test measures. If a write does more work
  after a bulk load, fix the write. Do not raise the limit or repeat the test until it passes.
- Data and artifact paths: `tests/integration/test_identity_write_scale.py`,
  `src/kn/identity/store.py`, and the task record.
- Execution path: Split the time of each sample into statements, commit and client work, and record
  the buffers read, the WAL written, checkpoints and garbage collection for slow and fast samples.
  Name the cause, then measure work that grows with the registry instead of time that the cause
  disturbs, or remove the cause from the measured interval.
- Acceptance gates: The record names the cause with measurements of a slow and a fast run. Twenty runs
  in a row pass, ten of them right after the database tests. A planted scan of a registry table in the
  write path fails the test. `make ci` and `make ci-local` pass.
- Documentation target: [Object identity](current/object-identity.md).
```

## Failure cases

Record opened before implementation. Initial `make plan-status`: 165 tasks, 143 agent, 22 human;
BLOCKED BY HUMAN=9, CLEAR=128, HUMAN-GATED=13, RUN NEEDED=15; DELIVERY=155, MODEL=10. Work started
from revision `e8944f4`. The task has no `Requires`, and the integration database is running.

- Order and time: The CPU slows down, or autovacuum analyzes a table between two samples. The counters
  of a write stay the same (`test_postgresql_submit_work_stays_flat` samples before and after an
  `ANALYZE`).
- Recovery: does not apply. The write path does not change; its retries keep their tests.
- Bad input: does not apply. The test takes no input.
- Scale: A write that scans a registry table, replays the journal, copies its events or reads its
  file is found, and the normal write is not (`test_work_that_grows_with_the_registry_is_found`).
  Bulk traversal and bounded access are distinguished (`tests/identity/test_work_counter.py`).

### Reopened after adversarial review

The owner requested corrections on the same uncommitted tree over `e8944f4`. The original task has
already left the plan. Use its work contract above and the owner's five-run gate. The correction
changes test instrumentation only.

- Scale: serialization of all event IDs, an in-place sort and a table scan through a second
  connection must be detected. A normal warm write must use the watched history.
- Empty and partial reads: comparisons with an empty container and early matches must stop without
  copying history. A decrease in reads must not be reported as growth.
- Order and recovery: unrelated thread activity must not change the count. An occupied monitoring
  slot, a missing Linux counter or an exception must not leak a listener or disable another tool.
- Diagnosis: show the samples that break the limit, their SQL inventory and phase, and the expected
  counter when a planted read disappears.

## Implementation and decisions

**CPU placement affects latency.** The computer has 8 logical CPUs of up to 4.8 GHz and 4 efficiency
cores (CPUs 8 to 11) of up to 3.6 GHz, with the `powersave` governor. The governor and affinity
observations do not establish the clock or placement of both processes during each slow sample.

A probe split each sample of the earlier test. Two samples of one run at 50,000 objects:

| Measure | Fast sample | Slow sample |
| --- | --- | --- |
| Whole submit | 9.39 ms | 37.72 ms |
| SQL statements, 16 in both | 4.79 ms | 21.15 ms |
| Client work | 4.59 ms | 15.94 ms |
| Garbage collection | 0 ms | 0.61 ms |
| Journal `fsync` (temporary directory in memory) | 0.00 ms | 0.01 ms |
| Commit, outside the timed interval | 0.59 ms | 1.21 ms |
| Buffers found and read | 557 and 11 | 559 and 11 |
| Time to read buffers | 1.01 ms | 2.86 ms |
| WAL records, bytes | 47, 61,298 | 47, 63,566 |
| Checkpoints, autovacuum workers | 0, 0 | 0, 0 |

- Client and SQL time stretch together while the work is the same. A fixed loop without I/O takes 0.6
  ms near 3.7 GHz and 1.3 ms or more near 2 GHz or on an efficiency core. Its time correlates with the
  time of the submit next to it (0.67 over 60 samples).
- With the client bound to CPUs 0 to 7, the median of 25 submits at 8,000 objects was 10.1 ms and the
  largest 12.6 ms. Bound to CPUs 8 to 11 they were 14.2 ms and 24.8 ms, with the same 16 statements,
  47 WAL records and about 525 buffers.
- The medians of five samples in two runs were 8.96 and 12.45 ms, and 8.42 and 12.08 ms, at 5,000
  and 50,000 objects. The warm large sample has a measurable cost from buffer misses. The probe does
  not separate filesystem caching from physical storage.
- The independent review observed 46 and 462 MiB of identity relations against 128 MiB of shared
  buffers. The median misses were 0 and 11. At 8,000 objects the median of 25 warm submits on CPUs 0
  to 7 was 11.03 ms (7.16 ms client CPU), against 13.88 ms (10.22 ms client CPU) on CPUs 8 to 11. A
  fixed loop correlated at 0.608 over 70 samples. Scheduling, waits and storage remain possible
  contributors. No growing history scan was found in the production path. `src/kn/identity/store.py`
  is unchanged.

**The test counts work.** After each committed load, an ordinary cold and warm submit use the
production containers. The warm submit logs elapsed time and client thread CPU. Profile and input
preparation are outside measurement. Five measured submits precede explicit `ANALYZE` and five
follow it. They share their worker's committed test database.

The owner reduced the original twenty-run gate to two runs alone and three after the database tests.
Each run compares the smallest baseline with the largest sample at scale. Counts may decrease. The
block limit stays at twice the baseline. Counts cover statements, scans, rows and blocks in the
submit transaction, KN steps and reads on the submitting thread, and elements accessed on the
watched history. The [current state](../current/object-identity.md) describes the scope and limits.
The separate [batch cost task](../plan.md#batch-reference-check-cost) covers the walk over fired
foreign key events.

### Correction after the second review

The review over `e8944f4` failed with three major and six minor findings. Before the fixes six
counter tests failed, and the planted secondary scan raised no error. The review also rechecked F-4
through F-6. The planted mismatch printed its costs, `-rP` printed the passing samples and the guide
kept an intermittent failure open.

| Finding | Reproduction and correction |
| --- | --- |
| R-1, major | Hashing a Pydantic serialization of every event ID passed both checks. The old timing ratio was 6.93. The history proxy now uses composition. The native read is refused explicitly. Tests cover that path, an in-place sort and ordinary serialization with a real list. |
| R-2, major | A table scan through the same engine on a second connection left 16 statements and 22 rows. During a submit the test rejects another checkout and observes SQL on the engine. It removes both listeners on exit. The regular check plants this operation. |
| R-3, major | A comparison with an empty list reported 3,015 to 9,020 reads. List and mapping equality now stop for unequal lengths and early mismatches. Equality of aliased containers still walks the contents. The sequence counts indexed reads, including short searches. |
| R-4, minor | With session `random_page_cost=12` the normal row count fell from 2,026 to 22 and the test failed. Compare growth in one direction. Subtract the ordinary write at each size for the planted operations, so cheaper foreign key plans cannot hide the planted scan. The regular test passes with that setting. |
| R-5, minor | An unrelated thread added two steps. Monitor only the submitting thread. |
| R-6, minor | With small samples 205 and 100 and a large sample 209, the old report compared 205 and 100. Use the violating pair, show the phase and the SQL inventory, and identify a missing increase in a planted check. |
| R-7, minor | Occupied slot 4 stopped the test. Reserve a free slot, release it on failure, and require Linux thread I/O counters explicitly only where file reads are measured. |
| R-8, minor | The measurements above support CPU placement as one cause, with other contributors unresolved. Keep latency as a diagnostic. |
| R-9, minor | The group audit now applies the same bounds as the test. The replay task requires separate phase checks and an observed input and state. The review reproduced four unbound ratios from 4.00 to 4.25 and four mixed-core ratios from 8.94 to 9.28. |

## Discovered work

| Note and evidence | Outcome |
| --- | --- |
| D-1: `tests/identity/test_replay_scale.py` compares times too, with a limit of 8 for four times the history. Eight free runs gave 4.04 to 4.25. With the small history on CPUs 0 to 7 and the large one on CPUs 8 to 11 the ratio was 8.86 to 9.24, so it can fail without a defect. Affects `object-identity` | New task [`replay-scale-variance`](0145-object-identity-replay-scale-variance.md) in `compact-keys`, required by the group audit |
| D-2: The first submit of a `Journal` instance validates the whole journal: 1.3 to 1.5 s at 5,000 objects and 11.9 to 13.4 s at 50,000, of which garbage collection takes 3.2 to 4.4 s. Each command that writes identity pays it. Affects `object-identity` | Accepted: the full validation is a [known limitation](../current/object-identity.md#known-limitations), which now has the measured cost and a condition to reopen it |
| D-3: A write waits for a running autovacuum of `identity.lifecycle_events`, because `LOCK TABLE` conflicts with it. One cold submit waited 39 ms | Dropped: PostgreSQL cancels the automatic worker after `deadlock_timeout` (1 s), so the wait is bounded |

## Acceptance evidence

Status: accepted.

### Evidence for the corrections

- `.venv/bin/python -m pytest tests/identity/test_work_counter.py` passed all eight checks,
  including the combined collection cases. The initial run had six failures. The original
  second-connection plant failed with `DID NOT RAISE`. The corrected regular check passed with
  session `PGOPTIONS='-c random_page_cost=12'`, after first demonstrating that the cheaper plan
  masked the table-scan plant in the aggregate.
- Two runs of `make test-heavy TESTS="tests/integration/test_identity_write_scale.py -rP"` passed.
  Three more runs passed with `make test-heavy PYTEST_WORKERS=0
  TESTS="tests/integration/test_identity.py tests/integration/test_identity_database.py
  tests/integration/test_identity_write_scale.py::test_postgresql_submit_work_stays_flat -m
  integration -rP"`. Each of those ran 11 database tests and then the heavy submit check in the same
  process. No failed run was discarded.
- All 100 measured writes used 16 statements, 27 scans, 22 rows and 14 elements, with zero file
  bytes after moving the profile load outside measurement. The sequence proxy includes indexed
  reads. Steps were 2,159 in one process and 2,160 in a worker, constant per run. Blocks ranged from
  184 to 236. Logs for the correction are under `$DATA_DIR/identity/write-scale-0143/`.
- After the alias correction the same five-run sequence passed again, with the same count ranges.
  The final logs are in `$DATA_DIR/identity/write-scale-0143/alias/`. The reference check that
  shares the submit fixture passed separately with
  `make test-heavy TESTS=tests/integration/test_identity_reference_check.py`.
- `make ci-local ci-task` passed on the corrected code. The shared `make ci` prerequisite checked
  3,223 service-free tests. All 337 regular database tests, the Apache Jena SKOS check and the nine
  task-level database checks passed. The counter tests group related collection operations in one
  test. The remaining release tests and the live InvenTree suite were outside this task.

### Original evidence before the second review

| Gate | Evidence |
| --- | --- |
| The record names the cause with a slow and a fast run | The table above: 9.39 ms and 37.72 ms with the same work; client bound to fast and to slow CPUs |
| Twenty runs in a row pass, ten right after the database tests | Reduced to five by the project owner: on the original implementation, three runs after `test_identity.py` and `test_identity_database.py` in the same process and two alone passed. An earlier version without the counts of elements and file bytes passed ten runs alone, `make ci-local`, and ten runs after the same database tests |
| A planted scan of a registry table fails the test | `SELECT count(state) FROM identity.objects` in `_project` of a copy of `store.py` failed the regular and the heavy check of the earlier version on `rows`. The regular check plants the same scan in each run, and the reviewer's scan in `store.apply` failed it |
| `make ci` and `make ci-local` pass | `make ci-local` on the original implementation: exit 0, 3247 unit tests, 337 database tests and the Jena SKOS check |

- Counts of a warm submit in the original five runs: 16 statements, 27 scans, 22 rows, 5 elements
  and 2,646 file bytes, which are the match profile that the fixture loads. All 100 submits agree.
  The blocks were 184 to 237.
- The steps were 2,525 in one process and 2,526 in a worker process of a parallel run. `Journal` checks
  each level of its path for symbolic links, and the temporary directory of a worker is one level
  deeper. The steps are the same in every submit of a run.
- Failing first: the five operators of F-3 and the reviewer's hash of the journal file.
- Not run: the rest of `make ci-release` and `make test-inventree`. No gate names them.

## Task review

Reviewer: a fresh subagent, `claude-opus-5-6`, on the uncommitted tree over `e8944f4`. First verdict:
fail, with one major and one minor finding.

| ID | Severity | Finding and reproduction | Disposition |
| --- | --- | --- | --- |
| F-1 | major | A submit that hashes the whole journal file passed the test, while the earlier timing test failed on it with a ratio of 6.73. Slices, unpacking, `copy`, `extend`, `in` and `reversed` of the journal events passed too | Fixed: the elements read from the state and the bytes read from files are counted. The regular check plants a file read and a slice, and `tests/identity/test_work_counter.py` covers the other forms. The reviewer's hash of the file fails the regular check on `file_bytes` |
| F-2 | minor | The record had no evidence for the repeated runs, `make ci` and `make ci-local` | Fixed: recorded under acceptance evidence |
| F-3 | minor | `[] + events`, `events * 1`, `events != other`, reads of sets and reads of collections inside a large dictionary count no element | Fixed: the three operators count, with a test for each. Sets and collections inside a large dictionary are named as a limit in the module and in the current state |

Recheck of F-1: pass, with F-3 added. The reviewer's hash of the file fails the regular and the heavy
check, and every form of F-1 is found in a real submit.

Recheck of F-3 and of the failure report: pass, with three more minor findings. The reviewer ran no
database test in this recheck. The second review above rechecked F-4 through F-6.

| ID | Severity | Finding and reproduction | Disposition |
| --- | --- | --- | --- |
| F-4 | minor | A planted case that fails for another reason did not print the report | Fixed: the message holds the report |
| F-5 | minor | A passing release run does not print the counts that the group audit must record | Fixed: the audit names the command that prints them |
| F-6 | minor | The guide had no step for a failure that does not repeat, and its heading captured other text | Fixed: a failure that does not repeat stays open, and the section has its own place |

### Recheck of the corrections

A fresh Codex reviewer rechecked the fixes over `e8944f4`. The first recheck failed on one major
finding and identified one minor limitation.

- Major: CPython 3.12 equality walks a container even when both operands alias it. The proxy skipped
  this work. With 100 colliding dictionary keys the native comparison made 4,950 key comparisons,
  the proxy none. The new aliased-list case failed first (`0 >= 201`). Remove the container identity
  shortcut for both proxies. Retain the shortcut for unequal lengths and stop at the first differing
  entry.
- Minor: Python dispatches equality to the proxy even with a plain dictionary on the left. With a
  reversed insertion order the proxy may encounter a mismatch later. Accepted under
  [known limitations](../current/object-identity.md#known-limitations). The warm path has no mixed
  whole-map comparison.

The focused recheck passed. Aliased sequences of 100 and 200 items recorded 200 and 400 reads across
both operands. Aliased dictionaries recorded 100 and 200 visits. An unequal length took zero visits
and a first-element mismatch took one. Restoring either old shortcut independently failed the new
regression. The production write is unchanged. The correction added no forward task.

## Handoff

Review corrections accepted. D-1 is owned by `replay-scale-variance`.

Plan: `identity-write-scale-variance` removed from `compact-keys` and from the `Requires` of
`compact-keys-implementation-audit`, and `replay-scale-variance` added to both. The audit also records
the counts of this test from its release run. Before and after: 165 tasks (143 agent, 22 human;
BLOCKED BY HUMAN=9, CLEAR=128, HUMAN-GATED=13, RUN NEEDED=15; DELIVERY=155, MODEL=10). Priority agent
task: `replay-scale-variance`. Capability `object-identity` keeps its registry status.
