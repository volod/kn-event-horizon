# Development Guide

This guide describes the tooling, documentation checks, and agent adapters that came with the
project template. The project's own product behavior is indexed
under [current implementation](../impl/current.md).

## Setup

The development host needs the commands that `deploy/versions.yaml` lists under
`host_prerequisites`: Git, Make, uv, and Docker Engine with the Compose v2 plugin. Then run:

```bash
make bootstrap
make doctor
make run
```

`make bootstrap` (alias `make venv`) syncs `.venv` from `uv.lock` with the development extra,
then checks every prerequisite and fails with one message per missing command or too-old version
and its install hint; it never installs system packages. It also installs each archive listed under
`downloaded_tools` into `DATA_DIR/tools/`, only when the download matches the pinned SHA-512.
Today these are the Eclipse Temurin 21 JRE and Apache Jena 6.3.0, which
`make skos-reference-check` runs. A marker file records that checksum, and a directory without it
is never reused. `make doctor` repeats the checks without installing anything. GitHub Actions
installs with `uv sync` and runs only the unit gate, so it needs neither Docker nor Java.

`make skos-reference-tools` installs only the JRE and Jena, without the host checks, after
`make bootstrap` has created `.venv`. A rerun with both installed downloads nothing. The JRE
archive is pinned for `linux/amd64`. On another platform the installer reports the mismatch and
installs nothing. The reference check always runs RIOT on the pinned JRE, whatever Java the host
has.

To move Jena to a new release, verify the new archive against the release manager's key in
`https://downloads.apache.org/jena/KEYS` and its `.sha512` file. To move the JRE, take the
release from the Adoptium API (`https://api.adoptium.net/v3/assets/latest/21/hotspot`). Verify
its `.sha256.txt` file and its `.sig` signature against the Adoptium GPG key
`3B04D753C9050D9A5D343F39843C48A565F8F04B`. Then change `version`, `archive`, `sha512`,
`install_dir` and `pinned` together and run `make skos-reference-tools`.

The lockfile is committed. After changing dependencies in `pyproject.toml`, run `make lock` and
include the resulting `uv.lock` change.

## Quality workflows

`make ci` is the required merge gate. GitHub Actions runs its explicit alias, `make ci-github`, on
Python 3.12 and 3.13 after `uv sync --locked --extra dev`. It checks formatting, Ruff rules, mypy,
complexity, shell scripts, fixture sanitization, Markdown style, documentation links, specification
and plan integrity, message catalogs, and tests. `make catalog-check` checks interface key coverage
and CLI literals. See the [localization verification](../impl/current/localization.md#verification).
Ruff also refuses `print()` (`T20`), an `except` that swallows every exception (`BLE`), and dates
without a time zone (`DTZ`). mypy runs in strict mode; `pyproject.toml` names the third-party
packages whose untyped functions it accepts.

Start with a failure that matters to a user. Keep a direct check at the lowest level that can catch
it. Combine permutations of one rule. Keep separate tests for distinct risks such as a wrong owner
in the resolver and a second active owner under concurrent SQL writes. Avoid testing helper call
order without a behavioral reason. Retire a redundant case only after naming the surviving assertion
and showing that a representative defect still fails it.

| When | Required evidence |
| --- | --- |
| Editing | The smallest relevant example or regression |
| Finish a task | `make ci-task` plus named gates and any missing risk-specific checks |
| Merge | Complete service-free `make ci` on supported Python versions |
| Group audit | `make ci-release` on the audited inputs and the group's own boundary checks |
| Release | `make ci-release` plus installation, upgrade, recovery and environment evidence |

### How a task selects tests

`make test-task` runs the tests without the static checks. `make ci-task` adds static checks and
runs only Markdown, links and plan checks for prose alone. Both compare the working tree with HEAD,
including staged and untracked files. Use `BASE=<revision>` for an earlier starting point. The
selection includes any other pending work in that diff.

`src/kn/quality/task_policy.py` maps production paths to unit suites and named transaction cases.
Paths under `BOUNDARIES` also run the corresponding service-free domain suite. `tests/task_gate.py`
collects candidate files without starting services. It uses pytest markers after fixture resolution
to run ordinary changed tests and the required service cases once. Heavy tests in changed files run
separately. A missing case or a skipped required test fails the gate.

Use the selection as a minimum. Run the actual regression even when its file did not change. For
persistence, permissions or concurrency, verify the smallest real failure across that boundary.
Update the map when ownership changes. Unmapped inputs, shared fixtures, deleted tests, migrations,
shared contracts, journals and an empty diff select every unit test and every named transaction case.
The other service tests run in the group gate, at the group audit.

`make ci-local` records a successful run in `$DATA_DIR/cache/full-suite.json`, outside Git.
`make plan-status` reports whether the pass covers current inputs. The digest includes new files and
configuration templates under `docs/`. It excludes prose and owner helpers. A change to tested
inputs during the run prevents recording. A task with shared impact that a recorded pass covers runs
only the static checks. For changed services or environment, run the gate again. Each computer keeps
its own pass, and without one the gate runs.

### Group and release checks

`make ci-local` runs `make ci`, all ordinary database tests, `make test-history` and the Jena SKOS
check. The history deliberately runs alone on small hosts. It imports two synthetic producers,
interrupts a transaction after a durable append, retries, corrects and clears fields, merges
identities under review, and checks public output. It compares explicit expected claims, rights,
decision and lineage with the live projection and two clean rebuilds. The journals and archive must
stay byte-identical. The remaining boundary tests cover independent sessions, grants, constraints
and migrations. See [where tests run](../impl/current/runtime-platform.md#where-tests-run).

`make ci-dev` runs `make ci` and ordinary database tests. `make test-integration` runs just those
database tests. Use `TESTS=<path>` to narrow that command or `make test-heavy`. `make ci-release`,
for group audits and releases, runs the group gate unless its recorded pass covers the content, then
the remaining heavy checks and the seeded local InvenTree gate. Check
fresh installation, upgrade from the supported predecessor and restore on disposable data before
signing off a release. Record versions and actual outcomes, including every unresolved skip.

Mark a test `heavy` when one run takes about 10 seconds or more or needs large memory. Judge the
time in one process (`PYTEST_WORKERS=0`): parallel workers stretch each other's calls, so the
report of slow tests without the marker appears only in single-process runs. Mark a test `serial`
when it measures time; it then runs alone, after the other tests. Check scale with work counts where
possible: they do not depend on the computer.

Every tier runs in parallel processes (pytest-xdist). The worker count follows the computer at hand:
the CPUs, the available memory (or the room under a cgroup memory limit), and for database runs the
free connections and lock table entries of the server; the run prints the count and the resource
that limited it. Heavy tests run one at a time on a computer with less than 24 GiB of memory in
total. A database or heavy run that has no free memory for one worker stops before its first test
and names the memory it needs. When memory runs short during a parallel run, tests wait and go on
one at a time, and the run says how many waited. `PYTEST_WORKERS=<n>` overrides the count and
`PYTEST_WORKERS=0` runs one process, with the same results. Each database worker works on a clone of
its own, and the local targets record each run under `$DATA_DIR/test-runs/<run-id>/run.json`. See
[where tests run](../impl/current/runtime-platform.md#where-tests-run).

### Parallel runs

On a computer with at least 24 GiB of memory, two database or heavy test commands can run at the same
time. Each uses its own databases on the shared server. `make ci-release` does this for the heavy tests
and the InvenTree gate when each has room for one heavy worker, and otherwise runs them in turn.

To run two commands yourself:

1. Check `free -g` and the containers that run. Run `make db-up` first, so that no run owns the server.
2. Start each command with `PYTEST_SHARE=<percent>`, for example 50 and 50. Each then takes that
   part of the free memory, CPUs and connections. Without it both count the same free memory. Give
   the larger share to the command that gains from more workers.
3. Do not include a `serial` test. It measures time, and a run with a share refuses it.
4. Keep the checkout unchanged until both end, then run `make db-down`.

Do not run two InvenTree gates at once: they share one seeded stack.

### Database tests

Each test process creates its databases once and shares them between its tests:

- Use `seeded_connection` for ordinary checks. The worker clones a template with reviewed seeds.
  Each case gets a new transaction, rolled back on exit. Keep journals and archives under the case's
  own `tmp_path`.
- Use `rebuild_connection` to exercise a rebuild, specific contracts or custom input. It also rolls
  back after each case.
- `committed_engine` gives the one database of the process for tests that commit, such as CLI runs. The
  test starts with a rebuild, which empties the tables that an earlier test filled.
- `scratch_database` creates another database. Use it only in a `heavy` test that drops the schemas,
  kills a process or needs an empty server.

Write a unit test when the behavior does not need PostgreSQL. Put the cases of one rule in one test that
returns to a savepoint after each case, instead of parameters that each rebuild. A rebuild empties
intact schemas instead of recreating them; mark a test of the rebuild itself `full_rebuild`. See
[fast rebuilds](../impl/current/runtime-platform.md#fast-rebuilds).

`make test-inventree` runs the tests marked `inventree` against the seeded InvenTree test stack,
which it starts and stops like the database
([InvenTree instance setup](inventree-instance.md#test-runs)). Those tests are also `integration`
and `heavy`. Mapping cases use scripted responses. The task gate adds this stack for compatibility,
authentication and write paths in `LOCAL_ADAPTERS`. Run it at adapter group acceptance too. Missing
or skipped required cases fail. Follow the
[release verification rules](inventree-instance.md#test-runs) for the real installation.

The local tiers leave the services as they found them: a database that is not running is started
for the run and stopped when it ends, also after a failure or Ctrl-C; one started with
`make db-up` stays up. If the configured database has no password file, does not answer, or holds
another application's tables (such as InvenTree's), the run stops at the first integration test
with one message that names the fix.

`make fixture-check` scans fixture directories under `tests/` for credentials and personal data.
See the [fixture procedure](source-onboarding.md#4-build-and-sanitize-fixtures) for supported
formats, diagnostic rules, and manual review.

`make quality` adds branch coverage and source/wheel builds. Run it before release or after changing
project infrastructure. `make coverage` measures the unit and database integration tests together,
without the `heavy` ones, and requires 90%. It uses the database like the local tiers.
`make quality-report` reports files over the 250-line soft limit without turning cohesion into a
numeric failure.

### A work count test fails

The identity write and replay checks use worker-local counts. Their timing log is diagnostic, so
they can run on a worker alongside tests in other processes. Keep the entire failure of
`tests/integration/test_identity_write_scale.py` in the task record. Do not raise a limit or retry
until green.

1. Identify the failed check. The heavy check compares warm submits. Its log includes one ordinary
   warm submit per size with wall and client CPU time for context. The regular check also plants
   faults. If a plant reports no growth, check the measurement and the plant before investigating
   the write. The plant counts are the reads above an ordinary submit of that size.
2. For growth, start with the named small and large submits and their phases. Compare the other
   samples within each size. For `rows`, `scans` or `blocks`, inspect the listed relations and SQL
   inventory, including foreign key checks. An unchanged query can scan more rows. Check the plan
   and old row versions, especially of `projection_checkpoint`. Up to twice the blocks is allowed
   for index depth. A decrease alone is expected with a cheaper plan.
3. For `steps` or `elements`, inspect the named functions or collections. Check for lazy
   initialization and differences between the proxy and the real collection. Native serialization of
   guarded state or another connection means the measurement cannot cover that operation. Inspect
   its traceback. A missing warm cache means the sample was not a warm write. For `file_bytes`,
   trace reads on the submitting thread, starting with the journal. Linux `/proc/thread-self/io`
   counts other descriptors too. Missing proc access or no available `sys.monitoring` slot is an
   instrumentation failure.
4. Reproduce once in isolation using
   `make test-integration TESTS=tests/integration/test_identity_write_scale.py PYTEST_WORKERS=0` or,
   for the heavy check,
   `make test-heavy TESTS="tests/integration/test_identity_write_scale.py -rP"`. Verify the
   operation on ordinary data before attributing a difference to production. Add a failing
   regression and fix the cause in the write or the test.
5. For `tests/identity/test_replay_scale.py`, the report names the phase, replay or projection, and
   its largest sources at both sizes. A source that grows about sixteen times holds the repeated work.
   An `Unobserved` message means that the code no longer uses the watched input, state or rows:
   correct the measurement first. Reproduce with
   `make test-heavy TESTS="tests/identity/test_replay_scale.py -rP"`.
6. A passing second run leaves the first failure open. Preserve its evidence. If the cause remains
   unknown or lies outside this task, record [discovered work](planning-workflow.md#discovered-work)
   with the message and give it an owner in the plan.

## Direct uv commands

Make targets are the stable workflow. For one-off dependency debugging:

```bash
source scripts/shared/common.sh
kn_load_env
uv <command>
```

This resolves `DATA_DIR`, moves supported tool caches with it, and avoids cross-filesystem link
warnings.

## Owner helpers

Helpers that the project owner runs by hand live in `scripts/human/` and `make/human.mk`, travel
with the checkout and need nothing beyond Git, Bash and, for `agent` and `ask`, the `claude` or
`codex` CLI. Each one runs directly as `scripts/human/<name>.sh` as well. A typical task cycle is
`make gitnew <slug>`, `make agent`, `make review`, `make gitct "<task>"`.

| Command | Effect |
| --- | --- |
| `make gitnew <slug words>` | Update the default branch fast-forward only, delete local branches merged into it and start `<prefix>-<next number>-<slug>`; a full name such as `kn-30-slug` is used as given |
| `make agent` | Start an interactive `claude` session on the next ready plan task; the session stays open for follow-up. `A=codex` selects Codex and `L=human` the human lane |
| `make ask "<question>"` | Start a read-only agent session that answers with `file:line` evidence, records, spec sections and commits, and names three places to read next (`A=codex`) |
| `make trace <term>` | List where a task ID, file, symbol, error code or phrase appears: plan, records, specification, current state, other docs, code and tests, then its commits. `N` sets lines per area (15) |
| `make review` | Map the branch since it left the default branch: commits, files by area, new files, code over 250 lines, dependency changes, added `TODO`s, task record status and verdict, and `make plan-diff`. `BASE=<rev>` sets the start |
| `make gitct "<task name>"` | Stage the whole tree, commit `<PREFIX> \| implemented <task name>`, push with upstream tracking and print the GitHub pull request link |
| `make gitct <words>` | The same with the message as typed: `make gitct "finished audit" task-id` commits `<PREFIX> \| finished audit task-id` |
| `make helpers-sync` | Show how `scripts/human/` and `make/human.mk` differ from the template and copy its files after confirmation; local-only helpers stay. `HELPERS_TEMPLATE` names another source |

`gitct` takes `<PREFIX>` from the branch name: `kn-24-compact-keys` and `feature/kn-24-slug`
give `KN-24`. It refuses a branch without that identifier, a detached HEAD, an empty change
and staged whitespace errors. It lists the staged files and asks before it commits; an answer of
`n` keeps the changes staged. `GITCT_REMOTE` selects a remote other than `origin`. `gitnew` takes
the prefix and number from the newest `<PREFIX>-<N>` commit subject and branch names, and refuses
to start while the tree has changes.

`gitct`, `gitnew`, `trace` and `ask` take their words as arguments. When one of them is the first
goal, the root `Makefile` reads only `make/human.mk`, so words such as `lint` or `test` never start
those targets. For `gitct`, one argument, quoted or a single word, gets the default verb
`implemented`, and several arguments form the message as typed. Make itself reads a word with `=`
as a variable and a word that starts with `-` as an option; pass such a message as
`make gitct M="<task name>"`.

A new owner helper follows the same rules:

- It is a standalone executable script in `scripts/human/` that sources `lib.sh` for shared steps.
  It is general tooling, not project code: it uses plain names without the project function
  prefix, and it has no tests or coverage target. Check it by hand once when it changes;
  `make shell-lint-gate` still checks it.
- It shows what it will do and asks before an outward or irreversible action. An interactive
  helper refuses to run without a terminal on standard input, so agents cannot start it.
  Read-only helpers such as `trace` and `review` change nothing and need no terminal.
- Its Make target lives in `make/human.mk`, which the root `Makefile` includes before anything else.
  A helper that takes words joins `HUMAN_ARG_GOALS`. Read a command-line variable such as `M` in
  the recipe as `"$$M"` so that quotes in the value survive.

## Runtime artifacts

Write generated data under `$DATA_DIR/<method>/<run-id>/`. Use a stable method name and a unique run
id. Keep fixtures under `tests/` only when they are small, deterministic, safe to publish, and
required for CI.

`.env.example` declares `DATA_DIR=.data`, and relative values resolve against the project root.
A `DATA_DIR` in `.env` wins over the environment. The `Makefile` resolves it through `kn_load_env`,
so Ruff, mypy, pytest, and complexipy caches stay below the same root as the database volume, also
when the path contains spaces. `.gitignore` excludes runtime
artifacts, local environments, secrets, caches, and root build outputs without hiding same-named
source subpackages.

Because `.env` wins, a test that runs the shell helpers passes its own absolute `DATA_DIR` and does
not call `kn_load_env`. Otherwise it would act on the host's real data directory and instances.

### Test garbage guard

Tests leave nothing on the system. The `tests/garbage_guard.py` pytest plugin gives each session a
private directory, `<system temp>/kn-tests-<uid>/session-<pid>-<suffix>/`, outside the checkout:

- `tmp/` becomes `TMPDIR` for the tests and the programs they start. Anything left in it fails
  the session with `ERROR: temporary files left behind by the tests`, and is then removed. Fix the
  test or code that created it. A test that starts a subprocess with a scrubbed environment passes
  `**tmp_environment()` on; a test that starts a nested pytest session runs it inside
  `nested_session_environment()`, which also removes what a failed nested session keeps.
- `basetemp/` holds the `tmp_path` directories. A passed session removes its whole directory. A
  failed one keeps `basetemp/` for inspection until the next session starts, which removes the
  directories of sessions that no longer run. pytest's `/tmp/pytest-of-<user>` is never used.

The controller locks `owner.lock` before other sessions can see its directory. A second session
sharing the temporary root leaves locked directories alone even when its sandbox cannot see the
other controller's process ID. Older directories without a lock file still use the process ID check.
With pytest-xdist the workers inherit the controller's `TMPDIR` and keep their `tmp_path`
directories below its `basetemp/`.

At the end of a run, `tests/tier_report.py` lists every test whose call took 10 seconds or more
without the `heavy` marker. It never fails the run, because timings depend on the host; mark such a
test `heavy` or make it faster, so that `make ci-dev` stays quick.

Containers must not leave anonymous volumes. `deploy/versions.yaml` records every `VOLUME` of each
pinned image, `tests/deploy/test_compose.py` checks that the service mounts each path exactly, and
the local `tests/deploy/test_image_volumes.py` checks the record against the pulled image.

The shared raw archive uses `KN_RAW_ARCHIVE_DIR` for captures and tombstones and
`KN_RAW_INDEX_DIR` for the rebuildable index. Configure both roots explicitly for
`kn raw reindex`. See the [archive commands](../impl/current/raw-archive.md) and the
[storage root contract](../design/spec.md#storage-roots).

## Project identity

The distribution, import package, and commands are described in
[product core](../impl/current/product-core.md).

## Documentation checks

`plan_model.py` reads the capability registry and task metadata. `plan_integrity.py` checks group
placement, lane statuses, required metadata, human-lane registry order, and forward-only language.
`plan_dependencies.py` checks open task references across both lanes for unknown IDs, cycles, and
required work that depends on optional work. `plan_order.py` rejects prerequisites placed after
their same-lane dependents, including ancestors reached through the other lane. Each agent group
must end with an audit covering all open members. Cross-group consumers must wait for the producer audit.

`make plan-status` and `kn-plan` count tasks by lane, status and stage. They first filter
open prerequisites, then select required before optional work in written order. Contributors
verify external inputs and authorization. The [contract workflow](schema-first-development.md)
describes the per-group fixture and integrated release checks.

`make plan-status` also counts the open tasks with a `Discovered in` field. When one capability has
four or more in one group, it asks for a [design review](planning-workflow.md#find-the-root-cause)
before the next task there, and `make plan-task` repeats the note in the brief of each such task.
`plan_design.py` holds the number. It is a signal to look for a common cause, not a limit.

`make plan-status` ends with a session prompt for the next ready task in each lane, and
`make plan-prompt LANE=agent|human` (or `kn-plan prompt <lane>`) prints only that prompt for an
agent CLI. `plan_prompt.py` keeps one template per lane and fills in only the task ID, so a
hand-edited task cannot break it. Both prompts require a verified fix or a linked plan task with an
acceptance check for each [finding](planning-workflow.md#discovered-work), and collect related ones by
[root cause](planning-workflow.md#find-the-root-cause). A lane with no ready task
gets no prompt, and `plan-prompt` exits with status 1.

`make plan-diff` (or `kn-plan diff [BASE]`) compares the plan at a Git revision with the working
tree by task ID. `plan_diff.py` lists removed tasks with their task records, added tasks, and
changed tasks with the names of the fields that changed, after the before and after counts. The
default revision is where the branch left `main`; `BASE=<rev>` selects another, and an unknown
revision exits with status 1.

`make plan-task TASK=<id>` (or `kn-plan task <id>`) prints what is needed to start one open task,
so that nobody has to read the whole plan and specification. `plan_brief.py` renders it from the
current files:

- the plan text before the first task section, which holds the rules for every task;
- the task in full, with its line range in the plan;
- the open tasks of its delivery group, in full when the task is the group's audit;
- the open tasks it requires and the tasks that must be updated when it is accepted;
- the specification section that `Serves` links. A section over 10,000 characters that has
  subsections is printed up to the first one, followed by the line range of each;
- the other project links in the task, and its existing record or the next unused record name.

The brief goes to standard output. An unknown ID exits with status 1 and names close matches. A plan
with integrity findings is still printed, with a warning. `markdown_sections.py` splits a document
into headings and line ranges for this command and for the link check. The plan and documentation
commands read Markdown with the runtime dependency `markdown-it-py`.
`tests/test_installed_commands.py` fails when an installed command needs a package that only the `dev`
extra installs.

`make lint-spec-plan` also runs `research_register.py` over the
[closed-research register](../impl/future-research.md). It reports, with the register line:

- a `##` heading that is not a backticked task id followed by ` -- ` and the question;
- a section whose id is still an open task in the plan, or appears twice;
- a missing, repeated, out-of-order, or empty `Question`, `Answer`, `Reopening condition`, or
  `Do not re-run` part. Part headings match without case, and extra `###` subsections are allowed;
- a `- Reopening task:` line that is not a list of backticked IDs, or that names a task not open in
  either plan lane. When the owning task leaves the plan, the check fails until the section is
  updated.

Fenced examples are ignored, so the register header can show the section shape. The plan's
forward-language check does not read the register, which records history by design, and
`make plan-status` does not read it either. Reviewers judge whether a reopening condition is a
number or a change in the world.

`make lint-spec-plan` also runs `record_index.py` over the
[task records](../impl/records/README.md). It reports, with the record name:

- a record without an index row, and a row whose link is not a record;
- a sequence that two records or two rows use, a row whose sequence differs from its record, and a row
  out of sequence order;
- a record name without a four-digit sequence, and a row without a sequence or without exactly one
  link;
- an index without its table, and a numbered row outside it. Comments and fenced code do not count;
- a next unused sequence that is not one above the highest used one. `make plan-task` names a new
  record by the same rule.

`record_outcomes.py` runs with it. In every accepted record each row under **Discovered work** must
end with `Fixed`, `False alarm` or a task ID that the plan or another record knows, and findings
outside the table are refused. So an issue cannot stay only documented.

`known_limits.py` runs with it. On the [current-state pages](../impl/current.md) each entry of a section
about known limitations must name an open task of the plan. A true boundary goes to a section
`Boundaries`. When a task leaves the plan, the check points at the entries that it resolved.

A row can link its record inline or by reference. A number that no record and no row uses is not a
finding. The check does not read the records themselves.

`make format-md` uses `markdown_format.py` to rewrap long paragraphs in the Markdown files that
differ from the last commit, including new ones. `make format` and `make lint-md` run it, so
`make ci` does too. It never opens unchanged files, so a clean checkout such as the one in GitHub
Actions is only checked.

When a paragraph, list item, or quotation has a line over 100 characters, the whole paragraph is
wrapped again. Lines break only between words, and each code span and link stays on one line when it
fits. Everything else keeps its lines: paragraphs that fit, headings, tables, code, and blank lines.
A file is written only when the rendered document stays the same; otherwise the command logs a
warning and the lint reports the long line.

`make lint-doc-links` uses `doc_links.py` to validate relative links and heading anchors before a
Git commit is required. It reads each document as rendered Markdown and reports, with the document
and line:

- an inline link or image whose file or heading is missing;
- a link definition, `[label]: target`, whose file or heading is missing. It is reported once at its
  own line, whether or not a reference uses it;
- a reference, `[text][label]` or `[label][]`, without a definition in the same document;
- a code fence that never closes, at the line where it opens. It turns the rest of the page, list item
  or quotation into code. A closing line has the same mark as the opening one, is at least as long and
  has no other text.

External links are not checked. Code, comments and footnote marks give no finding, and neither does
a single bracketed word, which Markdown shows as text when nothing defines it. Brackets directly
after a word, as in `matrix[0][1]`, count as an index when their label has no definition.
Put other adjacent brackets that are not a link, such as `[a-z][0-9]`, in a code span.
`record_index.py` resolves the links of its rows by the same rule.

`markdown_fences.py` holds the one rule for fenced code: backtick, tilde and nested fences, as the
rendered document shows them. The link check uses it for headings, so a link to a heading in a fence
is a missing anchor. The plan, specification, register and index checks use it to skip fenced
headings, fields and rows. Fenced text still counts as the content of a register part.

Fixtures in `tests/quality/` exercise the failure cases of every check, including invalid task
graphs, cross-lane scheduling, and refused register shapes, rather than only asserting that the
repository passes.

## Agent instructions

[AGENTS.md](../../AGENTS.md) contains shared rules and points agents to the relevant workflow.
Use repository checks to enforce testable rules and keep detailed procedures in this guide.

- Codex discovers the root policy and supports discovery of narrower instructions along the
  working-directory path. [Codex instruction discovery](https://learn.chatgpt.com/docs/agent-configuration/agents-md)
- Claude Code expands the `@AGENTS.md` import in [CLAUDE.md](../../CLAUDE.md).
  Use `/memory` to inspect loaded instructions. [Claude Code memory](https://code.claude.com/docs/en/memory)
- Cursor Agent uses the root policy directly. Projects copied from the template can add scoped
  project rules for directory-specific guidance. [Cursor rules](https://cursor.com/docs/rules)
- [GEMINI.md](../../GEMINI.md) routes Gemini contributors to the shared policy.

## Contract and space example workflow

Run `make contract-check` to validate the bundled open contracts and compare the committed
`generated/contracts/` output byte for byte, and `make contract-compile` to refresh that output
(schemas, DDL, Pydantic models and dbt sources) after a contract or generator change. Review and
commit the `generated/` diff with the change.
The SATCOM example belongs to the existing space domain: `make satcom-validate` checks the
owner-provided package and `make satcom-import` archives and imports it into the governed database.

Development edits contract version `1.0.0` and one Alembic baseline in place. If a definition
changes, explicitly set `KN_ENVIRONMENT=development`, run `make db-rebuild`, and backfill with
`make satcom-import`. Rebuild recreates all KN schemas and removes obsolete KN tables; external
dependencies refuse atomically. See the [rebuild reference](../impl/current/data-contracts/rebuild.md)
for the reviewed seed hook and boundaries. `make seed-import` stages vocabulary changes for review;
`make seed-check` checks them against the packaged files and fixtures. See the
[seed reference](../impl/current/ontology-taxonomy/seeds.md). Released environments refuse rebuild.
First release
freezes the baseline;
later schema changes use reviewed Python Alembic revisions and separate contract versions.
See [data contracts](../impl/current/data-contracts.md) for preservation rules and current limits.

## Bilingual acceptance workflow

Run `make test-bilingual` for English CLI goldens, catalogs, multilingual selection, and lossless
source archive/import checks. Each run writes evidence under `$DATA_DIR/e2e/bilingual-<run-id>/`.
Run `make bilingual-acceptance` to require browser evidence for dashboards and maps in both
languages. See
[localization coverage](../impl/current/localization.md#bilingual-acceptance) for artifacts and
remaining paths. Both targets honor `.env` and `DATA_DIR` using the normal Make resolution.

Review expected output changes in `tests/e2e/fixtures/cli.json`; do not automatically regenerate
goldens to hide a regression. Keep fixture files and reports ASCII with escaped Unicode. Source
text decodes to Unicode and its original bytes must remain intact in archives. Missing data
translations exercise fallback; missing interface keys must still fail the catalog gate.
