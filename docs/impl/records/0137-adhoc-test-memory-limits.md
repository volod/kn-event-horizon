# Test memory limits

## Work contract

Direct request of the project owner: check the resources of the computer before heavy parallel tests
run. Computers have from 16 GB to 128 GB of memory, and heavy tests that use the service containers
fail on the small ones for lack of memory. Run them one after another there. During regular task work,
tell changes that can affect the database, large data structures and memory-consuming tests from
others, and run only a subset of the tests, to lower the memory load.

## Implementation and decisions

The worker rule in `tests/worker_sizing.py` already read the CPUs, free memory, connections and locks.
It gave heavy tests the 1 GiB budget of light ones, although the largest used 2.1 GB, and it started
with too little memory: a run with 1.3 GiB available ended with 3 failed tests
(`20261219T204420Z-18bc2de4`). The rule is extended, not replaced:

- Runs that can select `heavy` tests have a budget of 2.5 GiB for each worker, and one worker on a
  computer with less than 24 GiB in total.
- A database or heavy run without free memory for one worker and the controller stops before its first
  test. `PYTEST_WORKERS` overrides this.
- `make ci-local` runs the lighter database tests first and the heavy tests in a second run, so a small
  computer can still run the first part in parallel. A failure in the first part stops the target
  before the second.
- `make ci-task` runs `make ci` and the database and heavy tests that the change can affect
  (`src/kn/quality/affected_tests.py`). The choice follows the imports of the test files, so it needs
  no hand-written list of tests. It does not follow imports between production packages, because a
  rebuild reaches all of them. `make ci-local` stays the gate for closing tasks that name it.
- `AGENTS.md` holds the rule for agents.

The behavior is described in [where tests run](../current/runtime-platform.md#where-tests-run).

## Discovered work

None.

## Acceptance evidence

Status: accepted.

- `make ci-local`: exit 0 on a computer with 12 CPUs and 14.7 GiB of memory, with the InvenTree
  containers running. Unit tests: 2890 passed. Database tests: 299 passed with 6 workers in 316 s
  (`20261224T192940Z-ffedf331`). Heavy tests: 19 passed and 25 skipped with one worker, limited by
  `small host`, in 422 s (`20261224T193644Z-8eb7f0f6`). The Jena SKOS check passed.
- The two runs select the same 318 passing and 25 skipped tests as the single run before the change
  (`20261224T185920Z-89aa8d46`), which took 1757 s with one worker because less memory was free. The
  25 skipped tests need the InvenTree test stack.
- Memory check: a heavy run in a scope with `MemoryMax=2G` stopped before its first test with
  `not enough free memory for heavy tests: 1.9 GiB is available and one worker needs 3.0 GiB`.
- `tests/test_worker_sizing.py`, `tests/quality/test_affected_tests.py` and
  `tests/deploy/test_ci_workflow.py` cover the rule, the choice of tests and the targets.
- Not run: `make ci-task` from end to end. This change edits the `Makefile` and the test harness, so
  the target would select every local test, the same tests as `make ci-local`.

## Task review

Not required: a direct request outside the plan.

## Handoff

No plan task changes.
