# Group review and task gate time

## Work contract

Direct request of the project owner: before a release the repository and its data need not be proven
correct after every task. Measure the current cost, start a review agent only for group audits, use
the computer better, and apply the useful changes here and in the project template.

## Implementation and decisions

Measured on 16 CPUs (4 fast cores with two threads, 8 slow cores) and 30.6 GiB of memory.

| Finding | Evidence |
| --- | --- |
| Task reviews are costly and find defects | 26 recorded reviews: 9 failed at first, 18 major and 62 minor findings. The last one took 20 minutes and 173,000 tokens |
| More test workers do not help on this computer | 15 or 16 workers keep the CPUs 80 to 90% busy, with no wait for the disk |
| Shared changes ran everything | Any path under `contracts/` or `src/kn/db/` widened `make ci-task` to the group gate |
| Each database worker repeated one proof | The first rebuild of each worker recreated and verified all schemas. The compact keys made that slower: the slowest calls of one file went from 14 s to 19 s on 8 workers |
| Static checks ran one after another | 21 s in sequence, of which `lint-md` and `contract-check` took 17 s |

Decisions:

- An ordinary task starts no review agent. A group audit starts one
  [group review](../../guide/task-review.md) of the whole group, with one recheck. The reviewer reads
  first and does not repeat a complete test tier. A defect can now stay until the audit; the owner
  accepts that before a release.
- For shared or unknown impact, `make ci-task` runs every unit test and every named transaction case.
  The other database tests run in the group gate.
- The template database of a test session carries the fingerprint of its verified schemas, so the
  workers use the fast rebuild from their first test. `test_fast_rebuild.py` compares that fingerprint
  with one of a full rebuild.
- The static checks run at the same time.
- A larger computer has to use its resources. Database and heavy runs stopped at 15 workers on every
  computer, because PostgreSQL allowed 100 connections and a worker needs up to 6. The limit now follows
  the CPUs (`kn_db_max_connections` in `scripts/shared/common.sh`), so the CPUs or the memory set the
  count. Unit runs already followed both.
- pytest-xdist's `worksteal` distribution was not faster (226 s against 211 s), so the default stays.
- The template has the review rule, the selection, the parallel checks and parallel unit tests that
  follow the CPUs and the free memory. Its 301 tests took 1.2 s in one process and 1.6 s in 16, so the
  gain comes only when a project grows. Its service tests stay in one process until a project gives each
  process its own databases.

## Discovered work

None.

## Acceptance evidence

Status: accepted.

| Run | Before | After |
| --- | --- | --- |
| `make ci-task` for a change under `contracts/` | about 9 min (tests alone 482 s) | 196 s, 4061 unit tests and 60 service tests |
| `make ci-checks` | 21 s | 12 s |
| All ordinary database tests | 304 s, 398 tests | 207 s, 398 tests |

- `make ci`: exit 0 in 140 s, 4061 unit tests passed.
- Template: `make ci`, `make ci-task` and `make coverage` passed, 307 tests each.
- Database workers that the rule gives, with the memory of the computer less 6 GiB:

  | Computer | Before | After |
  | --- | --- | --- |
  | 16 CPUs, 31 GiB | 15 | 16 |
  | 32 CPUs, 64 GiB | 15 | 32 |
  | 64 CPUs, 128 GiB | 15 | 64 |

  Calculated with `size_workers`. No run on a computer with more than 16 CPUs took place. A run with
  20 workers passed here, and a server with the limit for 64 CPUs started with 394 connections and
  323 MB of shared memory. All 398 database tests passed with the new limit.

## Task review

Not required: a direct request outside the plan.

## Handoff

Nothing is open. The first group audit under this rule is `compact-keys-implementation-audit`.
