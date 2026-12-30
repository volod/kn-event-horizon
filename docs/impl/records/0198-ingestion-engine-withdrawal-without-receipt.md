# Withdrawal without a receipt

## Work contract

```markdown
#### withdrawal-without-receipt

A capture that is withdrawn through the archive API leaves no place for its claims when a rebuild runs
before the next sweep, and later sweeps of its source then stop.

- Serves: `ingestion-engine` -- [Ingestion engine](../design/spec.md#ingestion-engine)
- Agent status: CLEAR
- Discovered in: [Record 0197](records/0197-ingestion-engine-withdrawn-content-recapture.md), D-4
- Dependencies: `kn raw enforce-retention` writes the receipt of each claim before the tombstone, so
  its own withdrawals are safe, also when it stops. `Archive.withdraw` writes a tombstone alone.
  Only tests call it, and [Raw archive](current/raw-archive.md) offers it to a caller. Observed: a
  page is loaded and a second run finds it unchanged. `Archive.withdraw` withdraws the first capture
  and `kn db rebuild` runs. The database then knows neither the claim nor its place. The next
  `kn raw enforce-retention` loads the kept copy, finds no claim that it can follow and ends with
  `E_INPUT`, each time again.
- User-visible outcome: A capture can be withdrawn in one way only, and that way always keeps the places
  of its claims.
- Scope boundary: `Archive.withdraw` and its callers in the tests, and what a rebuild and a sweep do
  with a tombstone whose claims have no receipt. No change of the receipts.
- Data and artifact paths: `src/kn/archive/__init__.py`, `src/kn/archive/retention.py`,
  `src/kn/engine/retention.py`, `src/kn/engine/kept_copies.py`, `docs/impl/current/raw-archive.md`,
  `tests/engine/test_recapture.py`.
- Execution path: Add the observed case as a failing test on the HTTP and curated paths. Then remove
  the public method, or let it refuse a capture that the identity journal names. The tests withdraw
  through the sweep.
- Acceptance gates: No public call can leave a journaled capture withdrawn without the receipts of its
  claims. The observed case ends with the value of the kept copy, or the withdrawal is refused. Two
  rebuilds give identical claims, facts and journal. `make ci` and `make ci-local` pass.
- Documentation target: [Raw archive](current/raw-archive.md).
```

## Failure cases

"Known" is a claim that has a row in the database, live or withdrawn, or a receipt.

- Order and time:
  - A page is loaded and a second run finds it unchanged. The first capture expires: the value stays
    with the evidence of the kept copy. HTTP and curated. `tests/engine/test_recapture.py`.
  - A load stops after the journal grew, and a sweep would withdraw its capture before the retry: the
    sweep is refused and changes nothing, also no rule. The retry loads, and the same sweep then works.
  - A sweep that withdraws nothing of an unloaded source runs as usual.
- Recovery:
  - The database holds none of the claims that the journal names, as after a new installation: the
    sweep is refused before its first change. After a rebuild it gives the value of the kept copy.
  - The same after an earlier withdrawal with receipts, when nothing new expires.
  - A sweep stops between two tombstones and a rebuild runs before the next sweep: that sweep completes
    the withdrawal and two rebuilds agree.
- Bad input: Tombstones are restored without `claim-withdrawals/`: a rebuild is refused, names the
  capture and leaves the database and the journal as they were. With the receipts it succeeds.
- Scale: The check reads the versions of the claims once for each sweep. The captures are selected a
  second time only when a claim is unknown.

## Implementation and decisions

Work started from revision `6aa01fe` with a clean checkout. No dependency was unmet.

- `make plan-status` names `ingestion-engine` for a design review. The five open tasks have separate
  causes: a sweep without the claims (this task), what a package adapter writes besides rows,
  imports that were not loaded, the time of an unchanged fetch, and an error while a connection
  closes. Each stays a task of its own. For this one the design was settled, and not only the method
  removed.
- `Archive` has no withdrawal any more. `Archive.enforce_retention` was a second public way without
  receipts, because its callback was optional. `kn.archive.sweep.enforce` requires it and has one caller,
  `kn.engine.retention`. Rejected: a refusal inside `Archive`, because the archive does not know the
  identity journal.
- That alone did not meet the first gate. The sweep copies the receipts from the database, so the public
  command had the same defect on a database that does not know the claims (D-1).
- One rule covers each such state: a journaled version whose change set makes a claim has a row in
  `claim_evidence_status`, or a receipt that waits for its tombstone. Rejected: a comparison with the
  loaded batches, because a withdrawn batch is not loaded again, and one with the end of the journal,
  because the load of another source moves it.
- A sweep is refused only when it needs an unknown claim, so a stopped load of one source does not hold
  up the others. The refusal comes before the retention rules are recorded. A recorded rule would refuse
  the run that completes the load.
- A rebuild asks for the receipts of withdrawn versions only. The claims of the others are still to come.
- The policy models moved from `kn.archive.sweep` to `kn.archive.rules`, because the sweep records
  the rules.
- Removed with the method: the withdrawal of a single capture by its ID, its reason code, and the ledger
  lookup that let it pass a damaged batch of another source. No command used them.
- The tests withdraw through the sweep. `tests/archive/withdrawals.py` chooses the captures, and the
  rest is the code of the command.

## Discovered work

| ID and affected path | Trigger, evidence, expected and observed behavior, impact, root cause | Verified fix and check result or linked task ID and acceptance check |
| --- | --- | --- |
| D-1, `src/kn/engine/retention.py` | A page is loaded and a second run finds it unchanged. The database then holds none of the claims, as after a new installation. `kn raw enforce-retention` withdrew the first capture without a receipt, appended to the journal and ended with `E_INPUT`. After that each `kn db rebuild` failed with `E_INPUT` too. Root cause: receipts are copied from a database that nobody checked. | Fixed: `kn.engine.unknown_claims.require_loaded` refuses the sweep with `claims_not_loaded` before its first change. `test_a_sweep_needs_the_claims_that_it_withdraws` and `test_a_sweep_needs_the_places_of_earlier_withdrawals`. |
| D-2, `src/kn/engine/retention.py` | A load stopped after the journal grew, and a rule ended its source before the retry. The sweep withdrew the capture without a receipt, and the recorded rule refused the run that would have completed the load. Same root cause. | Fixed with D-1. `test_a_sweep_waits_for_a_load_that_stopped`. |
| D-3, `src/kn/engine/retention.py`, `restore_claim_status` | Tombstones came back from a backup without `claim-withdrawals/`. The rebuild reported `verified` although the values and places were gone. | Fixed: the rebuild is refused with `claim_withdrawal_missing` and names the capture. `test_a_rebuild_needs_the_receipts_of_withdrawn_claims`. |
| D-4, `src/kn/engine/loader.py` | A source run on a database without the earlier claims ended with a bare `E_INPUT`, each time again. A rebuild repairs it, and nothing said so. | Fixed: the reason is `earlier_claims_missing`, and the message names the rebuild. `test_a_run_names_the_claims_that_the_database_lacks`. |

## Acceptance evidence

Status: accepted.

- No public call withdraws without receipts: `Archive` has no withdrawal, and the sweep behind
  `kn raw enforce-retention` refuses unknown claims. The first eight cases of
  `tests/engine/test_unknown_claims.py` failed on the earlier code for the expected reason, and the
  four of D-4 before their fix. All run on the HTTP and curated paths and compare claims, facts and
  journal after two rebuilds.
- The observed case ends with the value of the kept copy after a rebuild, and is refused before it.
- The rule has no false refusal in the tests: a temporary check after each load (310) and each
  rebuild (202) of the engine, book and InvenTree import tests found no unknown version. It is not
  part of the repository.
- `make ci-local` passes with 5157 unit tests, 611 database tests, the recovery history and SKOS. It
  contains `make ci`. Its first run stopped at the catalog and complexity checks, and both findings
  are fixed.
- Ten heavy tests of the engine, books, rebuild, review refresh and InvenTree import pass, with the
  changed `test_a_withdrawn_page_takes_only_its_own_claims`.
- `make ci-task` passes on the closed record.
- Not run: `make ci-release`, which belongs to the group audit, and `make test-inventree`, which
  this task does not name.

## Task review

Not required, the group audit reviews it.

## Handoff

- Before: 202 tasks, 178 agent and 24 human. After: 201 tasks, 177 agent and 24 human. No task came
  in. The group audit no longer requires this one.
- Affected: `kn raw enforce-retention`, `kn db rebuild`, source runs and the `Archive` interface.
- No stored format changed, so no database needs a rebuild.
