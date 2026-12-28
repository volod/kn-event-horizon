# KN Event Horizon

A domain knowledge aggregator. KN Event Horizon is intended to collect evidence about industrial
and technology domains from public or legitimately licensed sources, normalize it into domain
knowledge models, and keep the provenance and history of each fact. Product capabilities enter
through the [specification](docs/design/spec.md) before they are planned and built.

The repository currently provides the typed `kn` package and its `kn` command, a local PostgreSQL
and PostGIS service, a locked development environment, and shared rules for planning,
implementation, and verification.

The ingestion engine runs reviewed HTTP snapshots, curated observations and local dataset
packages. Use `kn source run` to acquire a snapshot, `kn source replay` to reprocess its
archive, and `kn source status` to inspect the last attempt and checkpoint.
[Ingestion commands and recovery](docs/impl/current/ingestion-engine.md)

## Setup

With Git, Make, uv, Docker Engine with Compose v2, and Java 21 or newer installed (the
[development guide](docs/guide/development.md#setup) lists them):

```bash
git clone https://github.com/volod/kn-event-horizon.git
cd kn-event-horizon
make bootstrap
make doctor
make run
make plan-status
```

`make run` calls `kn info`, which reports the installed distribution, version, and import package.
`make plan-status` (or `kn-plan`) counts open work, shows the next task in each lane, and prints a
session prompt for it. `make agent` starts an interactive agent session on the next agent task.

## Daily commands

| Command | Purpose |
| --- | --- |
| `make help` | List supported workflows |
| `make bootstrap` | Create or update the locked development environment |
| `make run` | Run `kn info` |
| `make test` | Run the lightweight unit tests in parallel, the set that GitHub Actions runs |
| `make test-integration` | Run the database integration tests that are not heavy; a database the run starts is stopped when it ends |
| `make test-heavy` | Run the heavy tests (long runs, scale, large memory) |
| `make test-inventree` | Run the InvenTree tests on the seeded test stack; a stack the run starts is stopped when it ends ([setup](docs/guide/inventree-instance.md#test-runs)) |
| `make coverage` | Run the unit and database integration tests that are not heavy with the coverage gate |
| `make format` | Apply Ruff formatting and format changed Markdown |
| `make format-md` | Rewrap long paragraphs in the Markdown files that differ from the last commit |
| `make ci` | Minimal tier: run the required checks and unit tests, the GitHub Actions gate |
| `make test-task` | Run affected tests for changes since the last commit (`BASE=<revision>` compares with another revision) |
| `make ci-task` | Check affected behavior and static rules, widening to the group gate for shared or unknown impact |
| `make ci-dev` | Development tier: run `make ci` and the integration tests that are not heavy |
| `make ci-local` | Record the group gate with `make ci`, ordinary database checks, `make test-history` and SKOS |
| `make ci-release` | For group audits and releases: the group gate or its recorded pass, remaining heavy tests and the pinned InvenTree test stack |
| `make skos-reference-tools` | Install the pinned Java 21 runtime and Apache Jena that `make skos-reference-check` runs |
| `make skos-reference-check` | Validate every SKOS export with the pinned Apache Jena RIOT |
| `make quality` | Run CI checks, coverage, and package build |
| `make db-up` | Start the local PostgreSQL and PostGIS service on `127.0.0.1:15432` and wait until it is healthy |
| `make db-down` | Stop the database service and keep its data |
| `make db-reset` | Delete the local database volume and start from empty |
| `make db-verify` | Probe the database schemas, roles, and privileges |
| `make plan-status` | Count tasks, show lane priorities, and print a session prompt for each ready lane |
| `make plan-task TASK=<id>` | Print one open task with its rules, dependencies, and specification section |
| `make plan-prompt LANE=agent` | Print only the session prompt for the next agent or human task |
| `make gitnew <slug>` | Owner helper: update the default branch, delete merged branches and start the next numbered branch |
| `make agent` | Owner helper: start an agent session on the next plan task (`A=codex`, `L=human`) |
| `make review` | Owner helper: map the branch changes, task records and plan tasks for review |
| `make trace <term>` / `make ask "<question>"` | Owner helpers: find where something appears, or ask a read-only agent with cited evidence |
| `make gitct "<task name>"` | Owner helper: commit the whole tree as `<PREFIX> \| implemented <task name>`, push after confirmation and print the pull request link |
| `make plan-diff` | List plan tasks removed, added and changed since the branch left `main` |
| `make lint-spec-plan` | Check the capability registry, plan, closed-research register, and records index |
| `make lint-doc-links` | Check relative Markdown files, anchors and code fences |
| `make quality-report` | Report files over the soft size limit |

Use Make targets for repeatable workflows. Direct `uv` debugging should first source
`scripts/shared/common.sh` and run `kn_load_env` so cache and link behavior follows `.env`.

## Documentation model

| What you need | Where to look |
| --- | --- |
| Product intent, capability boundaries, and evaluation | [Specification](docs/design/spec.md) |
| Remaining work, ordered by capability | [Forward plan](docs/impl/plan.md) |
| Available behavior and how to verify it | [Current implementation](docs/impl/current.md) |
| Original task contracts, decisions, and acceptance evidence | [Task records](docs/impl/records/README.md) |
| Research questions already closed, and what would reopen them | [Closed-research register](docs/impl/future-research.md) |

Define new capabilities and their evaluation in the specification before adding plan tasks.
For planned work, check the prerequisites and open a record with the original task before editing.
At acceptance, capture the check results and before and after plan counts in that record, update
the owning current-state page, and remove the accepted task from the forward plan. Update the
capability registry and any dependent tasks as needed. [Planning workflow](docs/guide/planning-workflow.md)

## Agent support

Keep shared rules for starting work, editing code, and verifying changes in the root policy.
Codex and Cursor read it directly. [AGENTS.md](AGENTS.md)

Claude Code imports the root policy, and Gemini's entry file directs contributors to it.
Keep these files focused on their integration. [CLAUDE.md](CLAUDE.md), [GEMINI.md](GEMINI.md),
[Agent integration details](docs/guide/development.md#agent-instructions)

## Layout

```text
src/kn/                    production package and kn CLI
tests/                     unit, governance, and database integration tests
domains/                   domain packages; seeds/proposals/ holds the converted workbooks
deploy/                    Compose stack, service configuration, and the version manifest
docs/design/               product specification and domain design pages
docs/impl/plan.md          forward-only work
docs/impl/current/         delivered behavior
docs/impl/records/         task contracts and acceptance evidence
docs/guide/                contributor workflows
scripts/shared/            shared shell environment helpers
.github/workflows/         required CI
```

Local runtime output uses `$DATA_DIR/<method>/<run-id>/`, which defaults to `.data/` and is ignored
by Git. The raw archive and fetch index use explicitly configured storage roots. See the
[archive specification](docs/design/spec.md#storage-roots).

## License

MIT. See [LICENSE](LICENSE).
