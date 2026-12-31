# Failed fetch of a complete response

## Work contract

```markdown
#### complete-response-failure

A source run can fail although the whole page arrived, so a gate fails without a change and a source
waits for its next run.

- Serves: `ingestion-engine` -- [Ingestion engine](../design/spec.md#ingestion-engine)
- Agent status: CLEAR
- Discovered in: [Record 0196](records/0196-evidence-model-withdrawn-evidence-rebuild.md), D-6
- Dependencies: The fetch path of `src/kn/engine/http/`. Observed once in a full run of the database
  tests: `test_every_order_of_the_pages_is_restored_with_one_value[order1]` got `transient_network` from
  the loopback server. The run reported `bytes_received` 167, which is the whole page, and two of two
  requests used. 3,840 fetches of such a page by 28 processes did not repeat it. The cause is
  not proven. `kn.engine.http.network.exchange` turns an error while the connection closes into a
  failed fetch, also after a complete body, and no log names the error behind `transient_network`.
- User-visible outcome: A fetch whose body arrived in full succeeds, and a failed one names the kind
  of network error.
- Scope boundary: Errors of one HTTPS exchange after its headers arrived, and the report of a network
  failure. No change of retries, budgets or limits.
- Data and artifact paths: `src/kn/engine/http/network.py`, `src/kn/engine/http/client.py`,
  `src/kn/engine/http/session.py`, `tests/engine/conftest.py`, `tests/engine/test_http_usage.py`.
- Execution path: Add failing cases with a connection that is reset after a complete body, and with one
  that is reset inside the body. Name the class of the network error in the log without the address.
  Then keep a response whose declared length was read.
- Acceptance gates: A reset after a complete body gives a successful run with the claims of the
  page. A reset inside a body, and a body without a declared length, still fail. The log names the
  error class and no address or header. `make ci` and `make ci-local` pass.
- Documentation target: [Ingestion engine](current/ingestion-engine.md).
```

## Failure cases

- Order and time:
  - The time of the acquisition ends after the last byte was read, while usage is stored or the connection
    closes: the page is kept. This is the observed failure.
  - The time ends inside the body, or after a complete redirect or robots file: the fetch still fails.
  - A later page of the same acquisition makes no request once the time has ended.
  - A sampling decision ends in the same moment: the sample is still refused.
- Recovery:
  - The connection is reset after a complete body: the run succeeds with the claims of the page.
- Bad input:
  - The connection is reset inside the body, or after a body without a declared length: the fetch fails.
  - The response declares a length and is also chunked: the chunks count, and the page is not cut.
- Report: the log names the class of the error, also when a name does not resolve or the time ends. It
  holds no address, host, path or header.
- Scale: does not apply. The work for one response does not grow.

## Implementation and decisions

Work started from revision `475752a` with a clean checkout. No dependency was unmet.

- The cause is the end of the acquisition time and not a reset. A run stores the bytes of each chunk
  in PostgreSQL before it reads on. When that commit takes the rest of `timeout_seconds`, the next
  wait is the one for the connection to close, and there the page was given up. A run whose commit
  was delayed in this way gave the reported result: `transient_network`, all bytes and two of two
  requests.
- A reset after a complete body did not fail before the change. The HTTP library needs no further read
  for a declared length, and closing the connection raises no error. The case is kept as a test.
- `Fetcher` keeps the answer of the last request once nothing of it is left to read, and `Session` returns
  it when the time ends. A robots file or a redirect is not the page. The next request forgets the
  answer, so a later page never repeats an earlier one.
- Reading stops at the declared length. A chunked response that also declares a length is read to its
  last chunk.
- Rejected: ignoring the cancellation while the connection closes, because it would also hide Ctrl-C.
- The limits are unchanged: no request starts after the end of the time, and an ended sampling
  approval still refuses the sample.
- Each network error is logged by one function with the class of the error and of its first cause. This
  includes TLS refusals, names that do not resolve and the end of the time.

## Discovered work

| ID and affected path | Trigger, evidence, expected and observed behavior, impact, root cause | Verified fix and check result or linked task ID and acceptance check |
| --- | --- | --- |
| D-1, `src/kn/engine/http/session.py` | The task names an error of the closing connection as the likely cause. 15 of 15 exchanges with a reset after the body succeeded, while a time that ends after the last byte failed each time with the reported result. Expected: the page is kept. Root cause: the time limit also covered the closing of the connection. | Fixed: `test_a_run_keeps_the_page_when_its_exchange_ends_after_the_last_byte[time]` failed before the change and passes. |

## Acceptance evidence

Status: accepted.

- A reset after a complete body, and a time that ends there, each give a successful run with the three
  claims of the page: `tests/engine/test_http_usage.py`.
- `tests/engine/test_http_interruptions.py` checks the other failure cases without a database. A reset
  inside a body, and after a body without a declared length, fails with
  `ReadError, caused by ConnectionResetError` in the log. The whole log is searched for the host, the
  address, the path and header values.
- Before the change six of the ten interruption cases and one of the two run cases failed. Five
  failed for the missing report or the lost page. The redirect case failed for a mistake in its
  fixture. The others protect behavior that the fix could break.
- Each of six guards was taken out in a copy, and a case then failed. The guard that forgets the last
  answer was first not covered, so the case of the next page now stops in its name lookup.

| Gate | Result |
| --- | --- |
| `make ci` | Passed: all static checks and 5,185 unit tests |
| `make ci-local` | Its stages passed on unchanged content: `make ci`, 659 database tests, the recovery history and SKOS. The first three ran side by side with `PYTEST_SHARE` 25, 55 and 20 to save time. The pass was recorded with the command of that target |
| `make ci-task` | Passed |

`make ci-release` belongs to the group audit and did not run.

## Task review

Not required, the group audit reviews it.

## Handoff

- Before: 200 tasks, 176 agent and 24 human. After: 199 tasks, 175 agent and 24 human, with 160
  CLEAR and 16 from discovered work. The group audit no longer requires this task. No work remains
  from it.
- Affected: `ingestion-engine`, every fetch over HTTP. Registry status and human prerequisites are
  unchanged.
- No contract changed, so this task needs no `make db-rebuild`.
