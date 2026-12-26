# Same-instant fact projection

## Work contract

```markdown
#### same-instant-fact-projection

A second value of a record that was fetched at the same instant as the first cannot be loaded.

- Serves: `evidence-model` -- [Evidence model](../design/spec.md#evidence-model)
- Agent status: CLEAR
- Dependencies: [Record 0138](records/0138-evidence-model-key-independent-tie-breaks.md), discovered
  work D-4. Observed: claims are recorded at their fetch time, so that a replay reproduces them. The
  history then selects both claims at one instant, the fact version stored by the first load is not
  in it, and `write` in `src/kn/evidence/projection.py` refuses with "stored fact versions differ
  from the projection". The archive and the journal already hold the new version
  by then, so every later `kn db rebuild` fails too.
- User-visible outcome: A package that corrects a value of the same capture, and two captures of one
  record at one instant, load and give the later journaled value, and a rebuild gives the same.
- Scope boundary: Fact history and its stored versions for claims recorded at one instant. A stored
  version that no claim or decision explains is still refused.
- Data and artifact paths: `src/kn/evidence/projection.py`, `src/kn/review/facts.py`,
  `src/kn/engine/loader.py`, `tests/evidence/`, `tests/integration/`.
- Execution path: Add failing database tests that load two values with one fetch time in two loads,
  through the engine and through two packages. Decide how a history represents an instant whose
  selection changed between loads, then change the projection.
- Acceptance gates: Both loads succeed, the current fact is the later journaled value, and a rebuild
  gives the same facts and versions, also when the packages were imported in the reverse order of
  their dates. Knowledge history never shows two versions of a fact in force at
  one instant. A stored version that the claims do not explain is refused. `make ci` passes.
- Documentation target: [Evidence model](current/evidence-model.md).
```

## Failure cases

Record opened before implementation. Initial `make plan-status`: 164 tasks, 142 agent, 22 human;
BLOCKED BY HUMAN=9, CLEAR=127, HUMAN-GATED=13, RUN NEEDED=15; DELIVERY=154, MODEL=10. The project owner
chose this task to close finding R-1 of
[record 0138](0138-evidence-model-key-independent-tie-breaks.md). Work started from revision
`9dbea0ac7e93ea336dcc94ea705140a2b5ff5ac5` with the uncommitted changes of record 0138.

- Order and time: A second value of a record at the instant of the first one loads, and the later
  journaled value is current, for every order of fetch IDs, version names and package dates.
  - A claim of another source that arrives late, at the same or an earlier instant, gives the history
    that an in-order load gives.
  - A claim that moves the value to another condition set at the same instant leaves no fact under the
    first set.
- Recovery: A rebuild gives the same claims, fact versions and outcomes, once and again. It also
  works for an archive and journal that hold a version whose load was refused.
  - A package whose claim supersedes a claim of a package with a later date is restored, and so is an
    interrupted import that was repeated after another package.
  - A field that a package left out because it was empty on first sight stays left out, and the
    journal does not grow.
  - A decision about a package value stays applied after a correction dated before the reviewed
    captures.
- Bad input: A stored version that the claims before the load do not explain is refused, also when the
  load brings a new claim at its instant, and nothing changes. A live import with a missing
  predecessor is still refused.
- Scale: A load replays one more history only for a fact whose stored rows differ. A rebuild repeats
  only packages with records left out, and stops when a round restores none.

## Implementation and decisions

- One instant has one version, because knowledge intervals are half-open and never empty. The version
  states the selection over every claim recorded by then. A history therefore depends only on claims
  and decisions, and a rebuild reproduces it.
- `kn.evidence.fact_store` (split from `projection.py`) stores histories. A stored version outside the
  new history is deleted only when the history without the arrived claims explains every stored
  version of the fact. Then the rows are those that an ordered load gives. Any other difference is
  refused as before.
- `load_records` passes the claims that it stored to `refresh(..., arrived=...)`. `write` also gets
  the fact key, so a subject whose history becomes empty at its only instant loses its stored fact.
- The same rule covers a claim of another source that arrives after a later instant was projected.
  This was refused with the same error, and a rule limited to one instant would need an extra
  condition to keep that refusal.
- `kn.engine.replay_order` replays batches in the order of their loads, by the first journal
  position of each batch. Capture times do not give that order: a package carries its producer's
  date, a curated page copy the time of the copy, and an archived batch can be loaded late. An
  import supersedes the values of the captures loaded before it, and load order opens the same
  review items again, so decisions about them attach. The batches of one source also keep their
  capture order, because the runners skip a batch older than the checkpoint, and dropping a loaded
  batch would lose claims. The two rules differ only when the clock was set back between two runs of
  one source.
- An import leaves out a field that is empty on first sight. `kn.interchange.import_known` repeats that
  choice in a replay: the field is delivered when the journal holds that delivery, or when its record
  had a version before the package recorded one. A live import keeps the rule that any earlier version
  counts, so a second import of a delta still adds its empty statement.
- An interrupted import that was repeated after another package has records before and after that
  package. `load_records(..., defer=True)`, used only by the rebuild, leaves out a record without its
  predecessor before the journal changes, and the package replays again. A round that restores
  nothing refuses the rebuild.
- Rejected: a version without duration, which the model and the database forbid; an invented recording
  time, which a replay would not reproduce; and an unconditional rewrite, which would hide stored
  versions that nothing explains.
- Review items of a deleted version stay, as those of a replaced version do.

## Discovered work

None.

## Acceptance evidence

Status: accepted.

| Gate | Evidence |
| --- | --- |
| Both loads succeed and the later journaled value is current | `test_the_later_of_two_values_of_one_instant_is_the_fact` through the engine with a field policy, for both fetch ID orders; `test_the_last_imported_value_of_one_capture_is_current` with three packages, in three orders of dates and two of names |
| A rebuild gives the same facts and versions | Both tests compare claims, fact versions and outcomes after two rebuilds; the package test also compares review items and checks the replay order. `test_a_rebuild_restores_an_import_repeated_after_another_package` covers records on both sides of another package |
| Never two versions at one instant | `test_a_late_claim_gives_the_history_of_an_ordered_load`: five late claims of other sources, at the same and at an earlier instant, equal an ordered load, with distinct starts and one open version |
| An unexplained stored version is refused | `test_a_version_that_the_claims_do_not_explain_is_refused`, with and without an arrived claim; the rows are unchanged |

- Failing first: with the earlier refusal in `refresh`, both engine cases, the seven package cases
  that load two values and the change of conditions fail, each because the second load is refused
  with "stored fact versions differ from the projection".
- Each of these changes to the source fails a test: refusing a record without its predecessor during
  a rebuild, replaying packages by date, and keeping outcomes that are no longer in the history. The
  six orders of an empty field failed before `import_known`.
- The parts of `make ci`, run as `make ci-checks` and `make test`: exit 0, 3176 unit tests passed.
- `make test-affected BASE=472d4ec65c12c7635da3667407e1ce80cfee4311`, which covers this task and record
  0138: exit 0. 259 database tests passed in
  618.73 s and 18 heavy tests in 369.99 s.
- Not run: `make ci-local` and `make test-inventree`. No gate names them.

## Task review

Reviewer: a fresh subagent, `claude-opus-5-6`, on the uncommitted tree over
`9dbea0ac7e93ea336dcc94ea705140a2b5ff5ac5`. It opened this record before its verdict and says so; its
findings come from the code and its own probes. The project owner allowed up to ten rechecks for this
task and record 0138. First verdict: fail. First recheck: fail, with S-2
open; the others closed. Second recheck: pass, with S-5 as a new minor finding.

| ID | Severity | Finding and reproduction | Disposition |
| --- | --- | --- | --- |
| S-1 | major | A rebuild delivered a field that the import had left out as empty on first sight, and wrote an "emptied" claim to the journal. Package with an empty name, package with a name of the same capture, rebuild | Fixed. `test_a_rebuild_leaves_out_a_field_that_was_empty_on_first_sight` failed first |
| S-2 | major | A rebuild lost an accepted decision when the correcting package was dated before an HTTP capture: the reviewed item was never opened. The first fix still failed when a curated page copy dated early was loaded late | Fixed. All batches replay in load order: `test_batches_of_different_sources_replay_in_the_order_of_their_loads`, `test_batches_of_one_source_keep_their_capture_order`, `test_a_page_fetched_with_the_clock_set_back_is_restored_and_moves_no_package`, `test_a_rebuild_keeps_the_order_of_a_package_and_a_page` |
| S-3 | minor | A value stated again by a third package does not become current, and the page said that the last import does | Fixed in the page; `test_a_value_stated_again_is_a_sighting_and_not_a_correction` |
| S-4 | minor | No test needed the removal of outcomes from a version that stays | Fixed. `test_a_late_claim_replaces_an_outcome_of_a_version_that_stays` |
| S-5 | minor | After a load that stopped before the journal and was never repeated, the first rebuild opened review items that the second did not. Facts and the decision were the same | Accepted and stated in [Rebuild from raw](../current/ingestion-engine.md#rebuild-from-raw). Running the source again completes the load first. Reopen when a stopped load must be restored without that run |

## Handoff

No remaining work in this task.

Plan: `same-instant-fact-projection` removed from `compact-keys` and from the `Requires` of
`compact-keys-implementation-audit`. Before: 164 tasks (142 agent, 22 human; BLOCKED BY HUMAN=9,
CLEAR=127, HUMAN-GATED=13, RUN NEEDED=15; DELIVERY=154, MODEL=10). After: 163 tasks (141 agent, 22
human; CLEAR=126, DELIVERY=153, the other counts unchanged). Priority agent task:
`key-independent-tie-breaks`. Capability `evidence-model` keeps its registry status.
