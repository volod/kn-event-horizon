# HTTP Fetch Safety

## Work contract

```markdown
#### http-fetch-safety

Every fetch must be safe and polite by construction.

- Serves: `ingestion-engine` -- [Ingestion engine](../design/spec.md#ingestion-engine)
- Agent status: CLEAR
- Dependencies: HTTPX as the justified dependency. Findings SMA-08 and SMA-09 of the
  [source management audit](records/0061-source-management-source-management-implementation-audit.md#findings).
- User-visible outcome: The engine fetches only allowlisted hosts and redirects over verified TLS,
  within byte and request budgets. It uses conditional requests, honors `robots.txt`, `429`, and
  `Retry-After`, and injects credentials from the environment with redaction.
- Scope boundary: The HTTP client, SSRF guard, limits, backoff with jitter, error-code mapping, and
  budget accounting. No browser automation.
- Data and artifact paths: `src/kn/engine/http/`, `tests/engine/`.
- Execution path: Use fixture servers for redirects, private-IP targets, oversized and compressed
  bodies, `429`, `403`, and non-JSON `200` responses, a `robots.txt` that disallows the endpoint,
  a second run inside the declared rate window, and an interruption after the first request.
- Acceptance gates: Each hostile fixture produces its declared error code without a request to a
  disallowed target. A path that `robots.txt` disallows receives no request. Consecutive runs stay
  within `rate_limit`. Requests made by an interrupted attempt count toward its run's budget and
  appear in `kn source status`. No secret appears in logs or WARC files.
- Documentation target: `current/ingestion-engine.md` listed in the
  [areas index](current.md#areas).

```

## Implementation and decisions

The ordinary `kn source run` path uses HTTPX over a vetted numeric address with the reviewed
hostname retained for TLS and HTTP. The runner checks robots policies for each origin and
applies the same target validation and accounting to redirects, conditional GETs, and retries.
Bearer tokens are scoped to the initial data origin. Recognized secret query parameters are
excluded from profile endpoints and redacted from retained redirect targets.

The editable ingestion contract adds `system.source_http_requests`. Each GET receives a
committed reservation before dispatch, and bytes are measured as wire chunks are read.
Reservations count against the logical run across attempts. The database clock drives the
source-wide sliding window and stored cooldowns. The archive retains the final response and
the encoded body of a 200, while loading and replay use bounded decoding.

## Acceptance evidence

Accepted. The HTTP fixtures and both the required CI and documentation gates pass.

- The original `test_reviewed_https_endpoint_can_use_auth_and_conditionals` failed with
  `unsupportedProfile` on the old runner. The TLS mismatch fixture initially blocked HTTP
  but spent retry budget and returned `transient_network`. Following the exception context
  preserves the certificate-verification failure as `permission_denied` without retrying.
- `make contract-compile` built the updated `kn.system.ingestion_state` artifacts.
  The contract digest is `30561830107a4ed455668342f0323f54a299699e7ddec8a646c8e75eb8d997e9`.
- After loading `kn_load_env` and `kn_db_test_env`,
  `.venv/bin/python -m pytest tests/engine tests/integration/test_ingestion_state.py`
  passed 97 tests. The JUnit report is
  `$DATA_DIR/ingestion-engine/http-fetch-safety-w6wcoVLH/engine.xml`.
  Fixtures checked exact outbound paths and counts, body and decompression limits, 403 and 429,
  persisted cooldown, solicited and unsolicited 304, redaction at debug level and in WARC,
  interrupted requests and bytes, offline replay, and deterministic fixture claim restoration.
- The later IPv6 regression reproduced two reserved address forms that Python 3.12 treated
  as global. Rejecting reserved addresses made all 43 policy tests pass.
- The generated contract digest initially failed the CLI output golden. The fixture was updated
  for the new digest. The CLI golden and crawler configuration suite passed 71 tests.
- `make lint-md`, `make plan-status`, and `git diff --check` passed.
- Final `make ci` passed 1,574 tests. The log is
  `$DATA_DIR/ingestion-engine/http-fetch-safety-w6wcoVLH/ci-final.log`.
- `make ci-local` ran 193 local tests. It passed 191 and found two failures. The combined rebuild
  fixture lacked rows for the new request table. After adding those rows, `make model-baseline`
  passed both rebuilds and compared all 78 tables. Its report is
  `$DATA_DIR/model-baseline/check-dYmFsvpz/results.xml`. The identity timing benchmark
  reproduced ISC-04 at 2.431x against its 2.0x threshold. The
  [performance gate](../plan.md#performance-gate) retains that work and threshold.
- `make ci-local` stopped before its SKOS step. The separate `make skos-reference-check` passed.
- `make db-up` started PostGIS and returned `E_INPUT` during the upgrade of the existing
  development database. The HTTP suite used disposable databases, and the combined baseline
  used its rollback-only integration harness.

## Findings

| ID | Severity | Evidence and consumer | Disposition |
| --- | --- | --- | --- |
| SMA-08 | minor | The loopback server recorded only `/robots.txt` for a disallowed path and zero GETs for the second run in a full rate window. | Fixed in the ingestion engine. |
| SMA-09 | minor | The CLI reported the first interrupted GET, and the resumed run could not exceed its original budget. Status retained wire bytes after an interruption before archive publication. | Fixed in the ingestion engine. |
| HFS-01 | minor | HTTPX and HTTP Core wrapped TLS hostname mismatches through exception context. The first integration run retried a permanent refusal. | Fixed and verified with the wrong-host certificate fixture. |
| HFS-02 | minor | Two reserved IPv6 address forms qualified as global in Python 3.12. The address policy tests reproduced the false admissions. | Fixed by requiring a nonreserved address. |
| HFS-03 | minor | The combined baseline found an empty `system.source_http_requests` table in its first snapshot. | Fixed by replaying representative reservations and a cooldown in both rebuilds. |

## Handoff

The plan moves from 107 to 106 tasks and from 95 to 94 agent tasks. The human lane remains
at 12. The ingestion engine's HTTP controls are available. Source management status now
shows durable logical-run usage. Both capabilities remain planned while their remaining
work is open. `source-sampling-admission` is the next ready agent task and links to the
HTTP controls. The ingestion engine audit retains its remaining dependencies.
