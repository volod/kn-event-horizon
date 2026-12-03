# Source sampling admission

## Work contract

```markdown
#### source-sampling-admission

The onboarding workflow captures an authorized sample into the raw archive before enablement, but
`kn source run` admits only `enabled` profiles. A `sampling_authorized` profile needs no approver,
reference, budget or expiry, so a sample can neither run through the engine nor be checked against
its authorization.

- Serves: `source-management` -- [Source management](../design/spec.md#source-management)
- Agent status: CLEAR
- Dependencies: The [HTTP acquisition controls](current/ingestion-engine.md#http-acquisition)
  and finding SMA-03 of the [source management
  audit](records/0061-source-management-source-management-implementation-audit.md#findings),
  the [reviewed lifecycle registry](current/source-management.md#reviewed-lifecycle-registry),
  and the [sampling authorization step](../guide/source-onboarding.md#2-obtain-sampling-authorization).
- User-visible outcome: A `sampling_authorized` profile records the owner's decision, approved
  endpoints, request and byte budget, and expiry. `kn source run` captures a sample within that
  decision into the raw archive and refuses it after the budget is used or the decision expires.
  Enabled profiles keep their current evidence rules.
- Scope boundary: The sampling declaration, its validation and admission, sampling budget
  accounting, and the archive locators the investigation report cites. No scheduled sampling.
- Data and artifact paths: `src/kn/sources/config/`, `src/kn/engine/`, `tests/sources/`,
  `tests/engine/`, `docs/guide/source-onboarding.md`, `docs/guide/templates/`.
- Execution path: Fixture-first against the loopback server: an authorized sample, a repeat after
  its budget is used, an expired decision, and a profile without a decision reference.
- Acceptance gates: The authorized sample commits its captures within budget. The repeat, the
  expired decision and the unreferenced profile make zero requests and report stable error codes.
  The crawler template names every sampling field. `make ci` passes.
- Documentation target: `current/source-management.md` listed in the
  [areas index](current.md#areas).
```

## Implementation and decisions

- The sampling profile names exact endpoints, total request and encoded body budgets, and an
  expiry. The run checks the approver and reference against the deployed lifecycle decision.
- Sample acquisition shares HTTP and WARC controls with enabled acquisition. It uses a separate
  attempt namespace, has no parser dependency, and returns the committed capture IDs.
- The archive-root SQLite ledger scopes usage to the source ID and reviewed reference, independent
  of the ingestion database. An exchange reserves a request and its body allowance before sending
  the GET. Closing the exchange returns unused bytes. A killed process can leave the allowance
  charged. A committed batch can be recovered without issuing a new GET.
- The first supported path is a single HTTP JSON endpoint with WARC storage. The origin's robots
  check and retries count toward the decision. Sampling disables redirects and conditional GETs.

## Acceptance evidence

Accepted. Evidence is under `$DATA_DIR/source-sampling-admission/`.

- `make ci` passed with 1,612 tests and 201 deselections. `make ci-checks` and `make lint-md`
  passed on the final implementation. The crawler template tests verify every sampling field.
- `.venv/bin/python -m pytest tests/sources tests/engine -m 'not integration and not heavy' -q`
  passed on the final implementation.
- The serial PostgreSQL run passed 42 tests, including all eight sampling cases. It selected
  `tests/engine/test_sampling.py`, `tests/engine/test_snapshot.py`,
  `tests/engine/test_http_fetch.py`, `tests/engine/test_http_usage.py`,
  `tests/engine/test_status_cli.py`, and `tests/sources` with `-m integration` after
  `kn_load_env` and `kn_db_test_env`. See `integration.xml`.
- The fixture capture used two GETs and returned the stored record ID. Exhausted requests,
  exhausted bytes after rebuild, expired authorization, missing reference, and an endpoint
  outside the scope all made zero extra GETs. Changing a spent decision's controls was refused.
  A redirect stopped at the authorized endpoint. An interrupted post-capture attempt resumed
  from the original WARC without issuing more GETs.
- Initial `make db-up` reached healthy PostgreSQL and returned `E_INPUT` during the default DB
  upgrade. The tests successfully used disposable rebuilt databases. Earlier overlapping
  integration runs hit PostgreSQL role update conflicts and were stopped. The serial run
  covers the task acceptance and engine regression suites. The full integration suite remains
  outside this task's gate.

## Handoff

The ingestion engine implementation audit checks the
[sampling contract and evidence](../current/source-management.md#sampling-authorization).
The capability registry entry for `source-management` moves to shipped. Removing the accepted
task from the plan changes the counts from 115 to 114 total, 102 to 101 agent, and 13 human.
