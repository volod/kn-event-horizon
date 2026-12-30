# Late version claims

## Work contract

```markdown
#### late-version-claims

A value that only an older version of a source record states never reaches the object when that
version arrives late.

- Serves: `object-identity` -- [Object identity](../design/spec.md#object-identity)
- Agent status: CLEAR
- Discovered in: [Record 0176](records/0176-evidence-model-documented-limits-sweep.md), L-86 and L-26
- Dependencies: The owner decided the rule, and the specification holds it. Observed:
  `kn.identity.tracking.changes` stores a late version as history without a change set. Its fields
  get no claim, also when no newer version states them, so two arrival orders of the same deliveries
  give different objects.
- User-visible outcome: The current values of an object do not depend on the order in which the
  versions of its source records arrive.
- Scope boundary: Fields that no newer version of the record stated or emptied. The late version
  does not become current, and it changes no field that a newer one has. Selection rules do not
  change.
- Data and artifact paths: `src/kn/identity/tracking/`, `src/kn/engine/loader.py`,
  `src/kn/evidence/`, `tests/identity/test_tracking.py`, `tests/integration/`.
- Execution path: Add the failing case for every order of three partial versions, also with an emptied
  field and a merged object. Then give a late version a change set for the fields that are still
  open, with its own times.
- Acceptance gates: Every order of the same versions gives the same current claims and facts. A field
  that a newer version emptied stays empty. A repeated late delivery adds nothing. Two rebuilds give
  identical claims, facts and journal. `make ci` passes.
- Documentation target: [Object identity](current/object-identity.md).
```

## Failure cases

- Order and time: Three partial versions arrive in every order. Each version states a value for a
  field, states it empty, or omits it, and all 27 combinations run under version and fetch ordering.
  Every order must give the same current claims and the same fact, with the same open review
  (`test_late_versions.py`). The same holds for three statements of a set, for a record whose object
  was merged between two deliveries, and for a fragment that uses its parent's link.
- Order and time: A middle value arrives after an older value was already emptied. The middle value must
  become the one that the emptied claim holds, not the older one (`test_late_versions.py`).
- Recovery: A repeated late delivery appends nothing and writes nothing. A late version whose change
  set was not journaled is completed by its retry, also after a newer version arrived. A rebuild in
  the order of the loads and one in the order of the captures give the same claims, facts and
  journal (`test_late_versions.py`, `tests/integration/test_late_claims.py`,
  `tests/engine/test_late_pages.py`).
- Withdrawal: The page of the late value or the page of the empty statement is withdrawn, before or after
  the other one arrives. No available claim cites a withdrawn page, and a rebuild keeps the claim of
  the page that is left (`tests/engine/test_late_pages.py`). Found during the diff review.
- Bad input: A change set that names an unknown closing version, a version of another record, or one
  that states a value for the field is refused in replay (`test_tracking_inputs.py`). A late version
  that states a field as a set, when a newer one states it as one value, changes nothing.
- Scale: A late version reads only the versions of its own record, as the search for the current one
  does. The existing replay and write scale checks cover the history.

## Implementation and decisions

Decision of the owner, asked during the work: a late value for a field that a newer version emptied
gives **the same result in every order**. The late value becomes a claim that the newer empty
statement supersedes at once, so the open review shows the value as after an arrival in order. The
specification said before that such a value gets no claim, and it changed with this decision.

- Every version now gets a change set. `kn.identity.tracking.order` holds the declared order and
  finds the newer versions. `kn.identity.tracking.fields` gives a late field one of three results:
  compared as usual, `outdated`, or claimed with `emptied_by`.
- The claim that empties a late value belongs to the newer version and cites its page. The journal
  keeps the evidence of each empty statement in `blanks` for this. The change set of the late version
  makes both claims, so a version can now hold claims of several change sets.
  `evidence.claim_evidence_status` therefore stores the change set and finds a claim by it.
- `kn lineage` leaves `blanks` out, because they repeat what the claims show under their rights.
- The journal and storage formats changed. The local identity journal was empty, and `make db-rebuild`
  gave the local database the new column and all of its seed rows. No released instance exists, so no
  code reads the earlier format.

## Discovered work

| ID and affected path | Trigger, evidence, expected and observed behavior, impact, root cause | Verified fix and check result or linked task ID and acceptance check |
| --- | --- | --- |
| D-1, `src/kn/evidence/ranking.py` | Source A states price 1 at 09:00 and again at 11:00, source B states price 2 at 10:00. Under `latest_observed`, price 2 is current when version 1 of A arrives first and price 1 when version 2 does. The code before this task gives the same results. `data_time` reads the claim and never its confirmations, although the specification gives a confirmation the new observed time. | Task `declared-order-results`: a repeated value has the same data time in every order. |
| D-2, `src/kn/identity/tracking/claims.py` | Version 1 states a price valid from January, version 2 a `scheduled` one valid from June. When version 2 arrives first, its claim is `added` without its `revision_kind`, and version 1 gets no claim. No value is then valid before June. A claim keeps its kind only when it supersedes another one. | Task `declared-order-results`: every order gives the same value before and after the start. |
| D-3, `src/kn/engine/replay_order.py` | Numbered version 1 is fetched in March and version 2 in February, after the clock was set back. The load succeeds and `kn db rebuild` stops with `E_INPUT`. The code before this task raises the same `MissingPredecessor`. The replay keeps the capture order inside one source, because it skips a batch older than the checkpoint. | Task `declared-order-results`: such a source rebuilds, also with an unchanged page in between. |
| D-4, `src/kn/evidence/planning.py` | A source empties a field and then states it empty again in another context, such as another unit. The second empty claim supersedes the first one, which has no value, so the held value and its review ended. | Fixed: the retracted value is found through all empty claims in between. `test_a_field_that_is_emptied_again_in_another_context_still_holds_its_value` fails without the fix. |
| D-5, `src/kn/identity/tracking/changes.py` | A version was journaled, and its write stopped before the change set. A newer version arrived, and the retry then stored the first one as history without claims. | Fixed with the task: the retry compares it as a late version. `test_an_interrupted_version_is_finished_after_the_other_versions` covers all 27 combinations. |
| D-6, `src/kn/identity/lineage.py` | The new claim of a newer version cites the change set of the late one. The gap report expected the own change set of the claim's version and named a gap. | Fixed: a change set also makes the claims of the versions in its `emptied_by`. `test_a_claim_that_empties_a_late_value_traces_to_both_versions`. |
| D-7, `src/kn/identity/lineage_records.py` | `kn lineage` prints the fields of a version, so the new `blanks` would show conditions and original text to an audience without the rights of the claims. | Fixed: `blanks` stay out. The same test looks for the text in the restricted view. |
| D-8, `src/kn/identity/tracking/claims.py` | A page empties the mass, an older page with 1000 g arrives, and the older page is withdrawn. The live database keeps the emptied claim of the newer page. A rebuild lost it, because only the replay of the older page made it. | Fixed: the replay of the newer version makes the claim when only the identity of the late one is left. `test_a_rebuild_keeps_the_empty_statement_when_the_late_page_is_withdrawn` and a unit test failed before. |
| D-9, `src/kn/engine/loader.py` | The page that empties the mass is withdrawn first, and then the older page arrives. The new emptied claim cited the withdrawn page with the status `available`, and 1000 g was current until the next retention run. | Fixed: a load withdraws such a claim at once. `test_an_empty_statement_of_a_withdrawn_page_is_withdrawn_when_a_late_value_needs_it`. |
| D-10, `src/kn/engine/claim_withdrawals.py` | After D-9 the live database has no current mass, and a rebuild makes the 1000 g current. A receipt does not keep the claim that the withdrawn one superseded, as in D-5 of record 0187. | Task `withdrawn-evidence-rebuild`, which now names this case: live facts equal those after two rebuilds. |
| D-11, `tests/engine/test_late_pages.py` | The first archive test of this task compared canonical facts, but the rebuild had no policy for the mass, so both sides were empty. | Fixed: loads, sweeps and rebuilds of the test use one policy, and it checks the current fact and its open review. |

## Acceptance evidence

Status: accepted.

- Every order gives the same current claims and facts: all 27 combinations of a field that three
  versions state, empty or omit, in all six orders, under version and fetch ordering and under both
  empty-value policies. The same holds for 64 combinations of three set statements, a merge at each
  point, PostgreSQL and archived pages. Before the change the cases with a late value failed,
  because a late version made no claim. D-1 and D-2 are outside the scope boundary: a newer version
  states the field there, or another source competes under the unchanged selection rules.
- An emptied field stays empty: the last claim is `source_empty`, and the fact holds the latest value
  before it with one open `empty_claim` review.
- A repeated late delivery appends no event and writes no row, in memory and in PostgreSQL.
- Two rebuilds give identical claims, confirmations, claim statuses, facts, review items and journal
  bytes, also when the clock was set back between the loads.
- Test strength: nine planted defects in the new rules. Eight failed a test at once. The ninth, the
  recording time of a late claim, got its own test and then failed it.

| Gate | Result |
| --- | --- |
| `make ci` | Passed: all static checks and 4,528 unit tests |
| `make ci-task` | Passed: the same units and 46 service tests |
| `make test-integration` for `tests/engine`, `tests/integration`, `tests/interchange` and `tests/e2e` | 433 passed |
| `make test-heavy` for recovery history, identity rebuilds, InvenTree import, snapshot and prefetched runs, and review refresh | 10 passed |
| `make test-heavy` for the replay, identity write and reference scale checks, run alone | 3 passed |

`make ci-local` and `make ci-release` belong to the group audit and did not run. `make test-inventree`
did not run: the import only passes its archive on, and the scripted imports passed.

## Task review

Not required, the group audit reviews it.

## Handoff

The plan had 198 tasks before (174 agent, 24 human, 159 CLEAR, 15 from discovered work) and has the
same counts after: `late-version-claims` left it, and the bugfix task `declared-order-results` joined
with D-1, D-2 and D-3. `withdrawn-evidence-rebuild` got the case of D-10. The group audit
`documented-limits-implementation-audit` requires `declared-order-results` instead of this task.
Human prerequisites and registry status are unchanged. The affected capabilities are
`object-identity`, `evidence-model` and `ingestion-engine`.
