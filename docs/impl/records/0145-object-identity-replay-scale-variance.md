# Replay scale variance

## Work contract

```markdown
#### replay-scale-variance

The scale test of identity replay compares times, so a full release run can fail without a defect when
the computer changes the speed of its CPU cores.

- Serves: `object-identity` -- [Object identity](../design/spec.md#object-identity)
- Agent status: CLEAR
- Dependencies: [Record
  0143](records/0143-object-identity-identity-write-scale-variance.md), discovered work D-1, and the
  counters in `tests/identity/work_counter.py`. Observed for
  `tests/identity/test_replay_scale.py`, whose limit is a ratio of 8 between histories of 1,600 and
  400 records: eight runs gave 4.04 to 4.25, and 8.86 to 9.24 when the large history ran on slower CPU
  cores than the small one.
- User-visible outcome: The test fails when replay or row projection grows faster than the history,
  and only then.
- Scope boundary: How the test measures. The replay and the projection do not change. Do not raise the
  limit or repeat the test until it passes.
- Data and artifact paths: `tests/identity/test_replay_scale.py`, `tests/identity/work_counter.py`, and
  the task record.
- Execution path: Measure replay and projection separately. Count KN steps and reads of the input
  tuple and the state created inside replay. Verify that both histories are actually observed.
  Preserve the fourfold size change, the row correctness check and the existing upper bound.
- Acceptance gates: Counts repeat on both core types. A linear control passes. Plant a Python scan
  and a native bulk copy per event in each phase separately. Each regression must fail in its own
  phase. `make ci` passes and the test passes in `make test-heavy`.
- Documentation target: [Object identity](current/object-identity.md).
```

## Failure cases

Record opened before implementation. Initial `make plan-status`: 165 tasks, 143 agent, 22 human;
BLOCKED BY HUMAN=9, CLEAR=128, HUMAN-GATED=13, RUN NEEDED=15; DELIVERY=155, MODEL=10. Work started
from revision `49002f2`. The task has no `Requires`.

- Order and time: The CPU changes speed or the process moves to another core type between the two
  histories. The counts stay the same (two measurements of one history are equal in
  `test_replay_and_projection_work_grows_linearly_with_history`).
- Recovery: does not apply. Replay and projection do not change.
- Bad input: does not apply. The test takes no input. A measurement that does not see the history,
  because replay stops using the observed state or input, fails instead of passing.
- Scale: A Python scan or a native bulk copy per event fails in the phase that holds it and not in the
  other. Extra work of a fixed size per event passes
  (`test_work_that_grows_faster_than_history_is_found_in_its_phase`).

Added during implementation: a copy through the `copy` module returned a second proxy on the same
entries and counted nothing (`test_bulk_reads_visit_the_history`), and a collection that starts empty
or is stored in a watched mapping was not observed
(`test_a_whole_state_is_observed_from_creation`).

## Implementation and decisions

Only tests and documentation change. `src/` is unchanged.

- **Phases.** The test counts the KN steps and the elements read of `replay` and of `rows`
  separately. Each of the four counts has the earlier upper bound: below 8 times for 4 times the
  history. The sizes stay 400 and 1,600 records, and the row check stays.
- **Observed state.** `Work(whole=True)` wraps collections of any size, and lists and mappings that
  are stored later in a watched mapping. The test gives `replay` a watched input and replaces the
  `State` that `replay` creates with a watched one. The projected rows are watched too, because a copy
  of the growing result is the same defect as a copy of the state.
- **Observed history.** The replay must read the whole input. The projection must read the whole
  `events`, `objects`, `records` and `holdings`. After each phase no field of the state, and no list
  of rows except the redirects that the projection builds once, may hold a plain collection. Rows from
  the watched run must equal rows from an unwatched one.
- **Plants.** A plant adds one statement to the source of the real function and compiles it under the
  same file name, so its steps count as KN steps. The plants run in `make ci` with 25 and 100 records.
- **Markers.** The full-size check stays `heavy`. It is no longer `serial`, because it does not
  measure time.
- **Write scale.** `tests/integration/test_identity_write_scale.py` uses the same counter. Its counts
  did not change.

## Discovered work

| Note and evidence | Outcome |
| --- | --- |
| D-1: Replay is quadratic for histories that the fixture does not have. A chain of merges takes 0.17 s for 400 objects and 2.74 s for 1,600, and relinking one record takes 0.010 s for 400 rounds and 0.124 s for 1,600. Merges into one survivor stay linear. Affects `object-identity` | New task [`lifecycle-replay-scale`](../plan.md#lifecycle-replay-scale) in `compact-keys`, moved to `operations-hardening` in [record 0152](0152-adhoc-task-growth-control.md) |
| D-2: No test carries the `serial` marker now, while each test of a parallel database run still takes its lock. Affects `runtime-platform` | Task `unused-serial-test-lock`, dropped in [record 0152](0152-adhoc-task-growth-control.md): the lock causes no failure. Reopen when it does, or when a test needs the marker |

## Acceptance evidence

Status: accepted.

Counts of one run, equal in both measurements of each history:

| Count | 400 records | 1,600 records |
| --- | --- | --- |
| Replay steps | 137,602 | 550,402 |
| Replay elements | 5,599 | 22,399 |
| Projection steps | 131,260 | 524,860 |
| Projection elements | 4,800 | 19,200 |

| Gate | Evidence |
| --- | --- |
| Counts repeat on both core types | With both histories on CPUs 0 to 7, both on CPUs 8 to 11, and one on each in both orders, all counts equal the table above. The earlier time ratio in the same process was 4.04, 4.06, 9.33 and 1.78 |
| A linear control passes | The unchanged code, and eight extra reads per event in both phases, give 4.0 for every count |
| Each regression fails in its own phase | The table below. The regular test asserts the exact set of counts over the limit |
| `make ci` passes | Part of the final `make ci-task`, which widened to the group gate because a shared test file changed: 3,235 unit tests, 338 database tests, the recovery history and the SKOS check |
| The test passes in `make test-heavy` | `make test-heavy TESTS="tests/identity/test_replay_scale.py tests/integration/test_identity_write_scale.py -rP"` on the final code: 2 passed. All 20 measured writes used 16 statements, 27 scans, 22 rows, 2,160 steps and 14 elements, as in [record 0143](0143-object-identity-identity-write-scale-variance.md) |

Plants at the full sizes, on CPUs 0 to 7. The other phase stays at 4.0 in every row. The earlier limit
on the time of both phases together was 8, so it missed six of the ten plants:

| Plant, once per event | Steps | Elements | Earlier time ratio |
| --- | --- | --- | --- |
| Replay: scan of the events | 15.58 | 15.98 | 6.99 |
| Replay: loop over the event numbers | 15.58 | 4.0 | 9.37 |
| Replay: copy of the input | 4.0 | 15.99 | 4.09 |
| Replay: copy of the state events | 4.0 | 15.98 | 6.79 |
| Replay: copy of the attribute index | 4.0 | 15.89 | 4.81 |
| Projection: scan of the events | 15.8 | 15.99 | 9.53 |
| Projection: loop over the event numbers | 15.6 | 4.0 | 9.22 |
| Projection: copy of the state events | 4.0 | 15.99 | 11.49 |
| Projection: copy of the holdings, once per holding | 4.0 | 15.96 | 6.08 |
| Projection: copy of the rows | 4.0 | 15.99 | 6.18 |

Not run: the rest of `make ci-release` and `make test-inventree`. No gate names them.

## Task review

Reviewer: a fresh subagent, `claude-opus-5-6`, on the uncommitted tree over `49002f2`. First verdict:
fail, with one major and two minor findings. The first recheck passed and added F-4. The second
recheck passed without findings. The reviewer saw this record together with the diff before the first
verdict; its findings come from its own probes.

| ID | Severity | Finding and reproduction | Disposition |
| --- | --- | --- | --- |
| F-1 | major | Code that assigns a new collection to a state field or a row list leaves the measurement: `state.positions = {**state.positions, ...}` per event passed every test, while the last fourfold step took about 16 times as long | Fixed: the check fails and names the collection. `test_a_rebound_collection_does_not_leave_the_measurement` failed for all three cases before the fix |
| F-2 | minor | Entries that a list moves natively, such as `insert(0, pop(0))`, were not counted | Fixed: moved entries count. `test_moved_entries_are_counted` failed before the fix |
| F-3 | minor | `tests/parallel_runs.py` still said that `serial` tests measure scale | Fixed |
| F-4 | minor | `state.versions \|= state.versions` merged two watched mappings without a count | Fixed: the merge reads through the watched mapping. The new case of `test_bulk_reads_visit_the_history` failed before the fix |

## Handoff

No work remains in this task.

Plan: `replay-scale-variance` removed from `compact-keys` and from the `Requires` of
`compact-keys-implementation-audit`. `lifecycle-replay-scale` and `unused-serial-test-lock` added to
both. Before: 165 tasks, 143 agent, 22 human; CLEAR=128. After: 166 tasks, 144 agent, 22 human;
CLEAR=129. The other statuses did not change. Priority agent task:
`interchange-key-independent-order`. Capability `object-identity` keeps its registry status.
