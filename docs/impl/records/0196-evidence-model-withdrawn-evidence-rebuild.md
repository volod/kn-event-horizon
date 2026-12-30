# Withdrawn evidence after a rebuild

## Work contract

```markdown
#### withdrawn-evidence-rebuild

The live database and a rebuilt one disagree after a withdrawal, so a value can appear or disappear
without a new statement of its source.

- Serves: `evidence-model` -- [Evidence model](../design/spec.md#evidence-model)
- Agent status: CLEAR
- Discovered in: [Record 0187](records/0187-data-contracts-compact-keys-implementation-audit.md), D-5
  and D-6; [record 0188](records/0188-object-identity-late-version-claims.md), D-10;
  [record 0190](records/0190-object-identity-late-middle-versions.md), D-7
- Dependencies: The withdrawal receipts of `src/kn/engine/claim_withdrawals.py` and the rule
  that a [correction supersedes its predecessor](../design/spec.md#selection-at-a-valid-time) at every
  valid time, so a replaced value does not return.
  Observed:
  - A source stated 176.5 kg and then 177.5 kg, and the second capture was withdrawn. The live
    database has no current mass. After `kn db rebuild` the replaced 176.5 kg is current. A receipt
    keeps the withdrawn claim and not the claim that it superseded.
  - A page that left the mass empty was withdrawn, and then an older page with 1000 g arrived. The live
    database has no current mass, and after `kn db rebuild` the 1000 g is current.
  - A page that only repeated a value was withdrawn
    ([record 0189](records/0189-object-identity-declared-order-results.md), D-7). The live database
    keeps its confirmation, which now moves the time by which the value ranks. A rebuild loses the
    confirmation, so another source can win.
  - Pages of January and March stated 1000 g and were withdrawn, and then a page of February with
    2000 g arrived. The live database has no current mass, and after `kn db rebuild` the 2000 g is
    current. When the rebuild comes before the page of February, the late value gets no claim
    instead.
  - `kn lineage` shows the value and the evidence of a withdrawn claim like those of any other until
    the next rebuild, and it never says that the claim was withdrawn. `kn review list` reads the
    claims of an item in the same way.
- User-visible outcome: A withdrawal has the same effect at once and after every rebuild, and an operator
  sees that a claim was withdrawn.
- Scope boundary: What a withdrawal does to facts, exports, lineage and review items, and its replay.
  Content that arrives again belongs to `withdrawn-content-recapture`.
- Data and artifact paths: `src/kn/engine/claim_withdrawals.py`, `src/kn/evidence/`,
  `src/kn/identity/lineage.py`, `src/kn/review/`, `src/kn/contracts/resources/evidence/`, `generated/`,
  `tests/engine/test_retention.py`, `tests/integration/test_withdrawn_export.py`, whose test of a
  withdrawn correction does not rebuild yet.
- Execution path: List each reader of a claim with the promised result before, at and after a
  withdrawal and after a rebuild. Add the failing cases: a withdrawn first, middle and last version
  of a value, an empty statement withdrawn before and after its late value arrives, a scheduled
  change with a late value before it, a set member, a page that only repeated a value, also with a
  different value that arrives late before it, and an item whose
  candidate is withdrawn. Then keep the superseded claim and
  the time of recording in the receipt, and let one rule serve every reader.
- Acceptance gates: For each case the facts, exports, lineage and review items of the live database equal
  those after two rebuilds. A replaced value never returns. Lineage names a withdrawn claim, its record
  and the withdrawal time, and shows none of its content. A planted reader without the rule fails a test.
  `make ci` and `make ci-local` pass.
- Documentation target: [Evidence model](current/evidence-model.md).
```

## Readers of a claim

Before a withdrawal each reader shows the claim. The table gives the promised result at the
withdrawal, which is the same after every rebuild.

| Reader | Result once the capture of the claim is withdrawn |
| --- | --- |
| Fact refresh, `kn.review.facts` | No fact version, outcome or open review item names the claim. The value that it replaced ends when the claim was recorded and does not return |
| `claims_as_of` | The claim is not returned. The one that it replaced stays retired, for a scheduled change from its start |
| Export of facts, observations and relations | No reading of the claim, and none of the value that it replaced. An empty statement whose conditions went with the claim is a reported loss |
| `kn lineage` | The section `withdrawn` names the claim, its record, the capture and the withdrawal time, and no content |
| `kn review list` and `decide` | An answered item stays with its decision and names the withdrawn candidate without content. Such a candidate cannot be accepted |
| Ranking by repeats, `kn.review.repeats` | A repeat of a withdrawn page does not count |
| Partial-update tracking, `SqlClaims` | The identity of the claim is found, and its value and evidence are not |
| A stored InvenTree plan | Refused, as before |

## Failure cases

- Order and time: The first, a middle or the last version of a value is withdrawn. An empty
  statement is withdrawn before and after its late value arrives. A scheduled change is withdrawn,
  with a late value before it. A page that only repeated a value is withdrawn, also before a
  different value arrives late. The pages around a late value are withdrawn. A set member is
  withdrawn. Two sources compete and one loses its repeat.
  `tests/integration/test_withdrawal_rebuild.py`.
- Recovery: Two rebuilds give the rows, the export, the lineage and the review items of the live
  database. A sweep that stopped after the tombstone is completed by the next one, also for a page that
  made no claim. `tests/engine/test_retention.py`.
- Bad input: A receipt that is not complete is refused. An item with a withdrawn candidate cannot be
  answered with that candidate.
- Scale: A sweep reads the captures that the evidence still cites once, and deletes in bounded
  statements over indexed references. A second sweep finds nothing to do.

## Implementation and decisions

- Rule: a sweep deletes the claims, confirmations and evidence of the capture from the live database,
  so it holds what a rebuild gives. `withdrawn_claims` keeps the place of each claim without content.
  `kn.evidence.withdrawn` gives the places to fact refresh and, as one SQL relation, to
  `claims_as_of` and the export.
- Receipt: it now also states the object, the claims before and after, the revision kind, the start of
  validity, whether a later empty statement can depend on its conditions, and the recording time. The
  revision kind and the start are needed so a withdrawn scheduled change does not end its predecessor
  early. They are no content of the source value. The version stays 1, because no instance exists.
- Role: the project owner decided on 2026-12-30 that the loader stays append-only. `kn raw
  enforce-retention` connects as `postgres`. A load never deletes: `track` takes `leave_out`, which
  records a claim that cites a withdrawn page by its receipt and place before anything is written.
- `withdrawn_claims.supersedes` and `precedes` have no foreign key (`unlinked: retained`), because a
  rebuild restores a place before the claims around it. `review_decisions.selected_claim_key` points
  to `claim_evidence_status`, so a decision outlives its claim.
- Removed: matching a claim by fetch ID when its evidence names no archive record. Nothing wrote
  such a claim, and `Claim` now refuses it.
- The contract digest changed, so a local development database must be rebuilt.

## Discovered work

| ID and affected path | Trigger, evidence, expected and observed behavior, impact, root cause | Verified fix and check result or linked task ID and acceptance check |
| --- | --- | --- |
| D-1 `src/kn/evidence/planning.py` | A value is withdrawn, and a late value stands between it and an empty statement. Under a policy that clears, the field should stay cleared, and it had no fact at all. Root cause: `_cleared` read the claim that the empty statement names, not the one that stands before it. | Fixed. `test_an_empty_claim_clears_a_late_value_after_the_value_that_it_names_was_withdrawn` |
| D-2 `src/kn/identity/tracking/writer.py` | `track` wrote claims that cite an already withdrawn page, and only `load_records` marked them afterwards. Another caller kept the content: the case `3= -3 1=10` showed 10 as current. | Fixed in the writer with `leave_out`. The same case fails when it is taken out |
| D-3 `src/kn/engine/claim_withdrawals.py` | A sweep stopped after the tombstone of a page that made no claim. The next sweep found no new receipt, so the repeat counted until a rebuild. | Fixed. The evidence tells what is left. `test_an_interrupted_sweep_is_completed_by_the_next_one` |
| D-4 `src/kn/review/queue_store.py` | `kn review decide` could accept a candidate whose evidence was withdrawn. | Fixed. `test_a_withdrawn_candidate_cannot_be_accepted` |
| D-5 `src/kn/evidence/model.py` | A claim could cite evidence without an archive record, which no sweep can delete. Only three tests made one. | Fixed. Refused by `Claim`, and the match by fetch ID is removed |
| D-6 `src/kn/engine/http/network.py` | One database test of a full run failed with `transient_network` after all 167 bytes of the page had arrived. No change of this task is in that path, and 3,840 fetches under load did not repeat it. A fetch with a complete body should succeed. | Planned: `complete-response-failure`. A connection that is reset after a complete body gives a successful run |

## Acceptance evidence

Status: accepted.

- Cases: `tests/integration/test_withdrawal_rebuild.py` and `test_withdrawal_reviews.py` compare facts,
  export, lineage and review items of the live database with those after two rebuilds for each case of
  the contract. `tests/engine/test_late_pages.py` and `test_retention.py` do so through the commands.
- Rule: each of five pieces was taken out in a copy, and the cases then failed: the deletion (35
  failures), the export (10), `claims_as_of` (2), the refresh (1) and `leave_out` in a load (1).
- Planted reader: `tests/evidence/test_place_readers.py` finds a column, a row and an import of the rule.
  It also failed when `kn.review.facts` began to import the rule, until that reader was listed.
- Lineage: `test_lineage_names_a_withdrawn_claim_without_its_content`.
- Cost: `claims_as_of` reads 100,000 synthetic claims in 0.3 to 0.7 s. Both parts of the shared
  relation use their indexes.
- `make ci` passes with 5148 unit tests. `make ci-local` passes with 541 database tests, the recovery
  history and SKOS, and `make ci-task` passes. The first run of `make ci-local` failed in one test,
  D-6. Eleven heavy tests of rebuild, InvenTree import, review and snapshot pass.
- The database gates ran in a copy of the working tree with a database of its own, because the local
  development database holds the earlier contract. It was not changed.
- Not run: `make ci-release` and `make test-inventree`, which belong to the group audit.

## Task review

Not required, the group audit reviews it.

## Handoff

- `withdrawn-content-recapture` is ready. A new capture of withdrawn content finds the place of the old
  claim in `withdrawn_claims`, and the claim itself is gone from the live database.
- Run `make db-rebuild` before the next use of the local development database.
