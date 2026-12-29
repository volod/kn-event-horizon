# Late middle versions

## Work contract

```markdown
#### late-middle-versions

A version that arrives after its neighbors can still give another value than an arrival in order, because
it gets no claim.

- Serves: `object-identity` -- [Object identity](../design/spec.md#object-identity)
- Agent status: CLEAR
- Discovered in: [Record 0189](records/0189-object-identity-declared-order-results.md), D-4, D-5 and
  D-6
- Dependencies: The shipped [late versions](current/object-identity.md#partial-update-tracking),
  where a late value gets a claim only before a scheduled change. The owner chose this instead of a
  claim for every late value. Observed:
  - Version 1 states a price, version 2 schedules a new price or an end, and version 3 states a price
    again. When version 2 arrives after version 3 it gets no claim, so version 3 holds at every valid
    time. An arrival in order shows another value at some of them.
  - Versions 1 and 3 state the mass 1 and version 2 states 20 or leaves it empty. Another source
    states 2 between versions 2 and 3. Under `fixed` with observed time an arrival in order holds 2.
    When version 2 arrives last, the first observation of version 1 still counts and 1 holds. Ten
    supply fields have this policy, such as `mpn` and `sku`. A review is open in both cases.
  - Under `fetch` ordering a page fetched at 09:00 is seen again at 12:00. A page with another value,
    fetched at 10:00, then arrives late and becomes current, because the sighting did not move the
    place of the first version. An arrival in order makes it current only until 12:00.
- User-visible outcome: A version that arrives after both of its neighbors gives the same value at every
  valid time as an arrival in order.
- Scope boundary: The three observed cases for scalar fields and set members. Values that an arrival
  in order also replaces at once stay without a claim. No change of the update policies.
- Data and artifact paths: `src/kn/identity/tracking/`, `src/kn/evidence/supersession.py`,
  `src/kn/evidence/observations.py`, `tests/identity/test_late_schedules.py`, whose `CORRECTED`
  cases are left out, `tests/identity/test_repeated_values.py`, whose `INTERRUPTED` cases are left
  out, and `tests/identity/test_late_versions.py`.
- Execution path: Remove the two exclusions and add the sighting case as failing tests, in every order
  of arrival. Then settle one rule for the claim of a version whose newer neighbor made or repeated a
  claim, and for the place of a version that was seen again.
- Acceptance gates: No arrival order is left out of the two test modules, and the sighting case
  gives the same current value in all six orders. Two rebuilds give identical claims, confirmations,
  facts, review items and journal. `make ci` and `make ci-local` pass.
- Documentation target: [Object identity](current/object-identity.md).
```

## Failure cases

- Order and time: One record states a value, another one, an empty field or a scheduled change, for a
  scalar field and for a set member. Its versions arrive in every order, and each order gives the
  value of an arrival in order at every valid time (`tests/identity/test_late_schedules.py`).
- Order and time: Another source states a value between two repeats, and a different value of our
  source arrives late between them. It ranks as after an arrival in order under `latest_observed`,
  `priority` and `fixed` (`tests/identity/test_repeated_values.py`).
- Order and time: A page is fetched, another one, and the first one again. Under `fetch` and `updated`
  ordering all six orders give the same current value (`tests/identity/test_sightings.py`).
- Recovery: A repeated delivery, a retry after an interrupted load and two rebuilds add no event, claim
  or confirmation. A rebuild without the page of the late, the first or the repeating version stops
  nowhere and gives the late value no more weight than before.
- Bad input: A change set that names an unknown next observation, one of another record or one that
  states no value is refused in replay (`tests/identity/test_tracking_inputs.py`).
- Scale: A late value among thousands of sightings of one page writes a constant number of rows.

## Implementation and decisions

The contract contradicted itself for one arrival order. With an old plain value, a newest plain value
and then a scheduled one between them, the acceptance gate asks for the result of an arrival in order.
The scope boundary kept a value that a newer one replaces at once without a claim, so version 1 lost
its successor and the scheduled change had no place. The owner chose on 2026-12-29 "Claim every
late value": a late version gets the same claims, in the same places, as in an arrival in order. This
replaces the owner's decision of the same day in
[record 0189](0189-object-identity-declared-order-results.md), and the sentence of the scope boundary
"Values that an arrival in order also replaces at once stay without a claim" does not hold any more.

- One rule serves all cases: the claims of a field or set member stand in the declared order of the
  observations that state them. A late claim is inserted at its place and names the next one in `precedes`.
- When newer observations repeated the value before the late one, the late change set also states their
  reading again. That claim supersedes the older one and not the late one, so its key does not depend
  on a page that can be withdrawn.
- A sighting of a version that the source did not name has its own place in the declared order.
- The journal fields `before` and `restated_by` replace `emptied_by`, `compared_with` and the
  `scheduled` mark of a hash. No code reads the earlier form. The local journal is
  empty, so no data has to be built again.
- `claims_as_of`, `select`, the retirement time and the export read one order
  (`kn.evidence.supersession.followers`).

## Discovered work

| Finding | Evidence and impact | Disposition |
| --- | --- | --- |
| D-1, the contract | The acceptance gate and the scope boundary excluded each other for one arrival order. | Fixed: the owner decided the rule, see above, and the specification follows it. |
| D-2, `src/kn/evidence/supersession.py`, `asof.py` | The start of a scheduled change ignored a correction that follows it only through `precedes`, in Python and in SQL. | Fixed. `test_claims_as_of_and_select_agree_on_a_late_value_before_a_correction`. |
| D-3, `src/kn/evidence/projection.py` | A late claim moved the time at which the older claim was replaced to its own later load. | Fixed. `test_a_late_claim_does_not_move_the_time_at_which_an_older_one_was_replaced`. |
| D-4, `src/kn/identity/model.py` | A sighting did not record the updated time of its source, so its place under `updated` ordering was unknown. | Fixed: `record_seen` keeps it. The `updated` cases of `tests/identity/test_sightings.py`. |
| D-5, `src/kn/identity/tracking/delivery.py` | A delivery could name a version under `fetch` ordering. Its sightings then have no place, so the result depended on the arrival order. No source or importer does this, and the page described a digest of package imports that does not exist. | Fixed: such a delivery is refused, and the sentence is removed. `test_numeric_source_versions_order_before_fetch_time`. |
| D-6, `src/kn/engine/snapshot_state.py` | An operator replay of a failed older page replaces a value that an unchanged page confirmed later. Reproduced with a page of January, a failed one of February and an unchanged one of March: one claim, and the checkpoint moves from 1 to 2. | New task `unchanged-page-replay`: the replay reports `skipped` on each path. |
| D-7, `src/kn/engine/claim_withdrawals.py` | The pages before and after a late value are withdrawn. The live database has no current value, and after a rebuild the late one is current. The same cause as for an emptied field. | Task `withdrawn-evidence-rebuild`, which now names this case: live facts equal those after two rebuilds. |
| D-8, `src/kn/identity/tracking/chain.py` | The page that first stated a value is withdrawn, and a change follows the page that repeats it. A rebuild then finds the value nowhere when it needs it and drops the claim that states it again. 2 of 1,052 random set histories with withdrawn pages, none of 612 for a scalar. | Task `withdrawn-content-recapture`, which already keeps a value while one capture of it is kept and now names this case. |
| D-9, `src/kn/interchange/export/claim_read.py` | The conditions of an emptied claim were read from the claim that it supersedes, not from a late one that stands between them. | Fixed: the export reads the claim right before it. `test_an_empty_claim_names_the_conditions_of_the_late_one_right_before_it`. |
| D-10, `src/kn/identity/tracking/late.py` | Two late versions stood between three repeats of a value, and their pages were withdrawn. A rebuild wrote the last claim before the one that it follows, so it got another key than in the live database. 1 of 431 random histories. | Fixed: the claim waits for the page of the one before it. `test_a_rebuild_waits_for_the_page_whose_claim_another_one_follows` failed before. |

A person's acceptance of the older claim does not cover the claim that states its value again. An
arrival in order gives the same result, so this is no finding.

## Acceptance evidence

Status: accepted. D-6, D-7 and D-8 are left to the tasks that the table names.

- No arrival order is left out of `tests/identity/test_late_schedules.py` and
  `tests/identity/test_repeated_values.py`. Before the change 30 of the 78 orders that they left out
  gave another result.
- The sighting case gives the same current value in all six orders, under `fetch` and `updated` ordering,
  for all 27 combinations of three pages.
- Two rebuilds give identical claims, confirmations, facts, review items and journal bytes for every
  order of a value that is repeated around another one (`tests/engine/test_late_pages.py`).
- Random histories of three to five versions with a second source, on the final code: 1,172 arrival
  orders gave the claims in the same order and the same values at every checked valid time as an arrival
  in order, for scalar fields and set members. Their rebuilds gave identical rows. 776 rebuilds
  without some of the pages kept the other claims. D-8 is rarer than this sample shows.
- Test strength: the new tests failed on the code before the change, 14 in `test_sightings.py`, 4 in
  `test_late_schedules.py` and 2 in `test_repeated_values.py`. The test of D-10 fails without its rule.

| Gate | Result |
| --- | --- |
| `make ci` | Passed as part of `make ci-local`: all static checks and 5,010 unit tests |
| `make ci-local` | Passed: the same, 473 database tests, the recovery history and the SKOS check |
| `make ci-task` | Passed: 5,074 tests |
| `make test-heavy` for snapshots, rebuilds, review refresh, InvenTree import, identity database and integrity history | 11 passed |
| `make test-heavy` for the replay, identity write and reference scale checks, run alone | 3 passed |

After these gates only this record changed. `make ci-release` belongs to the group audit and did
not run. `make test-inventree` did not run: no adapter code changed, and the scripted imports passed.

## Task review

Not required, the group audit reviews it.

## Handoff

The plan had 198 tasks before (174 agent, 24 human, 159 CLEAR, 15 from discovered work) and has the
same counts after: `late-middle-versions` left it, and the bugfix task `unchanged-page-replay`
joined with D-6. `withdrawn-evidence-rebuild` got D-7 and `withdrawn-content-recapture` got D-8. The
group audit `documented-limits-implementation-audit` requires `unchanged-page-replay` instead of
this task. Human prerequisites and registry status are unchanged. The affected capabilities are
`object-identity`, `evidence-model` and `ingestion-engine`.
