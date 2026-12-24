# Operator stream diagnostics

## Work contract

```markdown
#### operator-stream-diagnostics

Domain diagnostics print beside operator lines: a repeated book import prints its full
64-character identity above the abbreviated line, and `--json` stderr then holds a text line before
the JSON object.

- Serves: `localization` -- [Localization](../design/spec.md#localization)
- Agent status: CLEAR
- Dependencies: [Record 0130](records/0130-data-contracts-package-identity-display.md) discovered
  work. Observed: `kn.cli.main` calls `logging.basicConfig(level=logging.INFO, format="%(message)s")`,
  so INFO records of domain loggers share stderr with `kn.operator` lines. A repeated
  `kn --json book import` writes `book package <64 hex> is unchanged` and then the JSON result to
  stderr. `kn.interchange.export.package` and `kn.interchange.importer` log full package digests
  the same way, and `.env.example` sets `LOG_LEVEL=INFO`, which `kn` does not read.
- User-visible outcome: With `--json`, stderr holds exactly one JSON document per command. A human
  run prints only operator lines at the default level, and domain diagnostics stay available as
  structured English logs at a level the operator chooses.
- Scope boundary: The `kn` logging setup and the domain INFO records emitted inside `kn` commands.
  Operator message text, JSON keys and stored values do not change. No new log store.
- Data and artifact paths: `src/kn/cli.py`, `src/kn/`, `tests/`.
- Execution path: Add failing regressions that a repeated `kn --json book import` and a fixture
  `kn --json interchange export` give stderr that parses as one JSON document, then route domain
  diagnostics away from the operator stream.
- Acceptance gates: Both regressions pass. The human repeat of `kn book import` prints exactly its
  `cli.book_ok` line. A chosen diagnostic level shows the book record as structured English JSON.
  `make ci` passes.
- Documentation target: [Localization](current/localization.md).
```

## Failure cases

Record opened before implementation. Initial `make plan-status`: 163 tasks, 141 agent, 22 human;
BLOCKED BY HUMAN=9, CLEAR=126, HUMAN-GATED=13, RUN NEEDED=15; DELIVERY=153, MODEL=10. Priority
agent task: `operator-stream-diagnostics`. Work started from revision
`7fc697ee79a675168cc907adf569a8faa1256a4c`. Dependencies met: record 0130 discovered work names
this task, and no open task is required.

- Order and time: The second of two identical book imports emits the domain record
  `book package <64 hex> is unchanged`. Under `--json` its stderr must still parse as one JSON
  document, and the human repeat must print exactly its `cli.book_ok` line. Tests:
  `test_a_repeated_json_book_import_writes_one_document` and
  `test_a_repeated_human_book_import_prints_only_its_line` (subprocess `kn`).
- Recovery: An in-process `main` (tests, embedding callers) must leave logging as it found it, on
  success and on a reported error, so one command never changes the stream of the next. Test:
  `test_main_restores_logging_after_success_and_error`.
- Bad input: An unknown `LOG_LEVEL` value refuses the command with a stable code before it runs, in
  both formats; an empty value counts as unset. Test: `test_an_unknown_log_level_is_refused`.
- Bad input, machine stream: A domain warning (for example a stale InvenTree crosswalk) or a
  reported error under `--json` must not add a second document at the default level. Tests:
  `test_json_hides_domain_records_at_the_default_level` and the error case of
  `test_main_restores_logging_after_success_and_error`.
- Leakage: Choosing `LOG_LEVEL=INFO` or `DEBUG` lowers only the `kn` loggers. Third-party loggers
  such as `sqlalchemy.engine` (SQL and parameters) and `httpx` (request URLs) stay at their own
  level. Test: `test_a_chosen_level_lowers_only_kn_loggers`.
- Scale: A fixture `kn --json interchange export`, whose package writer logs the full digest, gives
  stderr that parses as one JSON document. Test:
  `test_a_json_interchange_export_writes_one_document`.

## Implementation and decisions

`kn.i18n.stream` owns the stderr stream of a `kn` command. `kn.cli.main` no longer calls
`logging.basicConfig`; after argument parsing it wraps the command in `operator_stream(level)`, which
adds one stderr handler to the root logger, sets `kn.operator` to `INFO` and the `kn` logger to the
diagnostic level, and restores all three on exit. `StreamFormatter` prints an operator record as its
own text and every other record as one ASCII JSON object (`level`, `logger`, `message`, `time`, and
the exception type only when a record carries one).

Decisions:

1. The diagnostic level comes from `LOG_LEVEL`, the knob that `.env.example` already documented but
   `kn` never read. Its accepted names are the five standard levels, case-insensitive; a blank value
   is unset, and Python's aliases `WARN` and `FATAL` are accepted (R-2). Any other value, `NOTSET`
   included, is refused with the new `cli.log_level_error` message and `E_INPUT`
   before the command runs, because silently ignoring a misspelt level would hide diagnostics the
   operator asked for. Operator message text, JSON keys and stored values are unchanged; the new
   key only reports the new refusal.
2. Unset, no diagnostic prints in either format, as the outcome promises: a human run prints only
   operator lines and `--json` writes one JSON document. Warnings such as a stale InvenTree
   crosswalk therefore appear only under a chosen level. The first version kept a `WARNING` default
   for human runs; review finding R-1 showed that it broke the outcome sentence. A machine consumer
   that wants diagnostics sets `LOG_LEVEL` and reads JSON lines, the result last.
3. `LOG_LEVEL` lowers only the `kn` logger. Lowering the root logger would enable
   `sqlalchemy.engine` statements with parameters and `httpx` request URLs at `INFO`.
4. `.env.example` now leaves `LOG_LEVEL` commented out at its default. A copied `LOG_LEVEL=INFO`
   would otherwise turn diagnostics on for every command run through `kn_load_env`.
5. The handler is installed per command and removed afterwards, so an in-process `main` (the test
   suite, embedding callers) writes operator lines to the current `sys.stderr` and never leaks
   levels or handlers into the next call. The suite unsets `LOG_LEVEL` in an autouse fixture and
   `tests.e2e.support.run_cli` drops it from the subprocess environment, because the local `.env`
   sets it.

## Discovered work

| Note and evidence | Outcome |
| --- | --- |
| Python `warnings` output (for example a SQLAlchemy `SAWarning`) still prints raw text to stderr, outside the logging stream, and would add a text line under `--json`. No warning was emitted anywhere in the 2719-test suite, and routing them through `logging.captureWarnings` changes how `pytest.warns` sees warnings raised inside `main`. Capability: localization (machine output) | Recorded drop: reopen when a `kn` command is seen to emit a Python warning, and route it through `kn.i18n.stream` then |
| `kn.interchange.inventree.upgrade_stack` logs `candidate stack: make <target>` progress at INFO during the long upgrade check; it no longer prints at the default level. The operator result and `E_INVENTREE` error still report the outcome. Capability: InvenTree compatibility | Recorded drop: intended by this task's outcome; `LOG_LEVEL=INFO` shows the progress. Reopen if operators need progress by default, as an operator message with a catalog key |
| `kn.engine.quality.report` logs `json.dumps(...)` as its message, so under `LOG_LEVEL=INFO` its record holds JSON inside the JSON `message` string. Still one valid JSON line. Capability: ingestion engine | Recorded drop: no consumer parses quality diagnostics; the quality report itself is the durable artifact. Reopen when a consumer reads them from the log |

## Acceptance evidence

Status: accepted.

- Failing first: with the regressions added and no code change, the three book tests and the export
  test failed. The `--json` cases raised `JSONDecodeError` on `exported interchange package <64
  hex>` / `book package <64 hex> is unchanged` before the JSON object; the human repeat printed
  `book package <64 hex> is unchanged` above `Book package e04507b63d4a: not_modified. Report: ...`.
  `tests/i18n/test_operator_stream.py` failed to import `kn.i18n.stream`. The review fixes R-1 and
  R-2 started from `test_a_human_run_prints_only_operator_lines_by_default` and the `warn` case
  failing.
- Gate, both regressions: `test_a_repeated_json_book_import_writes_one_document` and
  `test_a_json_interchange_export_writes_one_document` pass in a real `kn` process (`run_cli`; the
  export uses a fixture entry point around `kn.cli.main` that reads the fixture snapshot).
- Gate, human repeat: `test_a_repeated_human_book_import_prints_only_its_line` asserts that stderr
  equals the `cli.book_ok` line and its newline.
- Gate, chosen level: `test_a_chosen_level_shows_the_book_record_as_structured_json` runs with
  `LOG_LEVEL=INFO` and finds exactly one record `{"level": "INFO", "logger": "kn.books.importer",
  "message": "book package <identity> is unchanged", "time": "<UTC>"}` before the result.
- Manual check of the entry point with the local `.env` loaded: `kn --json info` printed one JSON
  object; `LOG_LEVEL=LOUD kn info` printed the `cli.log_level_error` line and exited 1;
  `LOG_LEVEL=LOUD kn --json info` printed `{"error": {"code": "E_INPUT"}}`; a blank value printed the
  info line.
- One existing test, `tests/sources/test_cli.py::test_empty_catalogue_and_missing_execution_argument`,
  read stderr cumulatively across two in-process commands; in-process operator lines now reach
  stderr as in a real process, so it reads the first line before the second command.
- `make ci` before the review: exit 0, 2716 passed; catalogs, spec-plan and research register 0
  findings. After the review fixes: exit 0, 2719 passed. Final `make ci` on the closed tree: see
  Handoff.

## Task review

Reviewed the working tree on base `7fc697ee79a675168cc907adf569a8faa1256a4c` in a fresh
general-purpose subagent (Opus 5.5, the author's model). Verdict: `pass`, with three minor findings;
the recheck of their fixes also gave `pass` with one new minor finding. The reviewer ran fourteen
mutation probes on a temporary copy (the old `basicConfig(INFO)`, removed level or filter, leaking
third-party records, wrong defaults, no case folding or trimming, exception text, unrestored state,
non-ASCII output, local time); each failed at least one test.

| ID | Severity | Finding and reproduction | Disposition |
| --- | --- | --- | --- |
| R-1 | minor | The default human run printed domain and third-party warnings and errors as JSON lines before the operator line, against "A human run prints only operator lines at the default level". Reproduced by an in-process `main(["info"])` whose command logs an ERROR on `upgrade_stack` and a WARNING on `sqlalchemy.pool` | Fixed: the default is silent in both formats; regression `test_a_human_run_prints_only_operator_lines_by_default`, and warnings show under a chosen level (`test_a_chosen_warning_level_shows_structured_records_before_the_line`) |
| R-2 | minor | Common names such as `warn` or `fatal` in the generic `LOG_LEVEL` made every command exit 1 with `E_INPUT` | Fixed: Python's aliases `WARN` and `FATAL` are accepted and named in the message, docs and `.env.example`; other names such as `trace` stay refused, because a misspelt level would silently hide diagnostics |
| R-3 | minor | The documentation table said human runs print operator lines, then diagnostics; diagnostics print as they occur, before the result | Fixed in [Localization](../current/localization.md#diagnostics) |
| R-4 | minor | Recheck: no test pinned the refusal of `NOTSET`; checking against `logging.getLevelNamesMapping()` would accept it and pass every test | Fixed: `NOTSET` added to the refused values of `test_an_unknown_log_level_is_refused`. The reviewer's notes were also applied: the default-line test builds its expectation from `project_info()`, and `.env.example` names the aliases |

## Handoff

No remaining work in this task. The three discovered notes are recorded drops with reopening
conditions; no forward task was added.

Plan: `operator-stream-diagnostics` removed from `compact-keys` and from the `Requires` of
`compact-keys-implementation-audit`. Before: 163 tasks (141 agent, 22 human; BLOCKED BY HUMAN=9,
CLEAR=126, HUMAN-GATED=13, RUN NEEDED=15). After: 162 tasks (140 agent, 22 human; BLOCKED BY
HUMAN=9, CLEAR=125, HUMAN-GATED=13, RUN NEEDED=15). Priority agent task: `exact-decimal-key-input`.
Capability affected: localization (CLI and machine output), with the book import and interchange
export commands as the observed paths.

Final `make ci` on the closed tree, after the review fixes and plan edits: exit 0, 2720 passed;
catalogs, format, Markdown, spec-plan and research register 0 findings.
