# Test run time

## Work contract

Direct request of the project owner: shorten the database and heavy test runs on a computer with small
resources. Task work needs unit tests and a few end-to-end database tests. A test session creates its
databases once, as Django does. Heavy tests run through one command before a release or after a change
of the storage design, not during development. Small cases are not worth a rebuild each.

## Implementation and decisions

Measured on a computer with 12 CPUs and 14.7 GiB of memory, with 365 database tests on 2 workers:

- Rebuilds took 609 of 1034 s of test time. Two files that tested the test tooling took 250 s.
- 31 InvenTree tests took 215 s, most of it in the import, which takes about 2 s a run.
- About 120 tests created a database each.
- Of the 365 s of the heavy tests, two scale tests took 155 s.
- A commit costs 0.2% of the time, so a mock or a database in memory would save little and would hide
  the defects that these tests exist for. The tests stay on PostgreSQL.

Decisions:

- `make ci-task` runs the unit tests, six end-to-end tests, and the test files that the task changed.
  `make ci-local` runs every database test that is not heavy, at group audits and after five finished
  tasks. `make ci-release` adds the heavy tests.
- An effect on a database test that the task did not change therefore appears at the next
  `make ci-local`, at most five tasks later, and one on a heavy test at the next `make ci-release`.
- Tests that commit share one database for each test process. Only heavy tests create others.
- A rebuild in a test empties intact schemas instead of recreating them: 0.6 s instead of 3.2 s. A
  fingerprint of the catalog decides whether they are intact. Tests of the rebuild itself always use
  the full one.
- The test rebuild locks the KN tables first, which avoids the deadlock with autovacuum.
- Cases of one rule share a rebuild: 10 parameters of the late claims, 7 kinds of damage to a
  registered contract and 13 kinds of damage that the fast rebuild must notice. Every case is kept. The
  package correction tests rebuild once instead of twice, except one that proves the repetition.
- Three tests of the session databases, which start processes of their own, are heavy.
- The pass of the full suite is a committed file with a digest of the project content, so every computer
  sees the same state, and a pass holds until a file outside the documentation changes.
- The limit for a weak computer is 24 GiB. `internal-surrogate-evaluation` is marked `Host: STRONG`:
  it builds a corpus of 10 million claims.
- The project template has the same tiers and the same rules for tests that need a service. Its list
  of end-to-end tests is empty until a project adds a service.

The behavior is described in [where tests run](../current/runtime-platform.md#where-tests-run), and the
rules for new tests in [database tests](../../guide/development.md#database-tests).

## Discovered work

- `test_postgresql_submit_cost_stays_flat` compares two short times and can fail on a busy computer.
  Task `identity-write-scale-variance` fixed it in
  [record 0143](0143-object-identity-identity-write-scale-variance.md).

## Acceptance evidence

Status: accepted.

| Run on 2 workers | Before | After |
| --- | --- | --- |
| Database tests of `make ci-local` | 365 tests, 1159 s | 329 tests, 444 s |

- The free memory differed between the runs, so the times compare roughly.
- The 36 tests fewer are 33 cases that moved into shared tests or were replaced, and 3 tests that became
  heavy.
- The six end-to-end tests pass in 40 s in one process.
- `make ci-local`: exit 0, 3214 unit tests and 329 database tests passed, and the Jena SKOS check passed.
  `docs/impl/full-suite.json` records the pass.
- `make test-heavy`: 22 passed and 25 skipped in 433 s with one worker. `make test-inventree` ran
  the 25 tests that need the InvenTree test stack: all passed.

## Task review

Not required: a direct request outside the plan.

## Handoff

`make ci-release` can fail in `test_postgresql_submit_cost_stays_flat` until
`identity-write-scale-variance` is done.
