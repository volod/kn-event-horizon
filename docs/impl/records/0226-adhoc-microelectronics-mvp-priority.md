# Microelectronics MVP priority

## Work contract

Direct request of the project owner: analyse the specification and the plan, and put a microelectronics
MVP first. The stated goals:

1. Usable microelectronics data and dashboards.
2. Human tasks in an order that first collects data without logins or accounts, such as manufacturer
   documentation. Credentials follow near the end, after the core platform and ETL work without
   known bugs.
3. A raw data layer that allows another import and experiments without another crawl.

The result has to let the owner investigate existing technologies and give early proof that KN is useful.
Tasks that affect data integrity or the data schema come first, then open sources and steps that need
only an approval. The topics that the owner named are examples and must not enter the plan as such. This
change covers planning only. No product code changes.

## Implementation and decisions

- The specification has a section [Microelectronics MVP](../../design/spec.md#microelectronics-mvp) with
  the goal, the delivery priorities and the conditions that end the MVP. The written order of the plan
  groups follows it, in eight groups up to the acceptance of the owner.
- The plan names these priorities in one sentence and links them. A first version held the whole
  section in the plan. The owner objected that it is not remaining work. `make plan-task` prints the
  plan header in every brief, so that version also put about 50 lines into tasks of every domain.
  Tasks that need the conditions link the section, and a brief of a source task prints the rule on
  open sources with its specification section. The paragraph of the header on contract versions now
  links the [development phase](../../design/spec.md#development-and-release-phases), which already
  held its text.
- What held an early MVP back in the earlier plan: the microelectronics dashboards waited for the space
  and GDELT dashboards and for the space programs. Schema and identity fixes shared one group and one
  audit with login work. Two shared changes, `parameter-version-and-missing-value` and
  `space-coverage-shape-key`, stood in space groups. The first ready human task asked for accounts.
- New groups: `open-source-approval`, `data-integrity`, `dashboard-platform`, `investigation-core`,
  `microelectronics-mvp`, `microelectronics-context` and `account-acquisition`. They mostly hold earlier
  tasks. The rest keep their order behind the MVP.
- Three owner tasks remain until the end of the MVP: one decision on all open sources, one review of
  all samples, and the acceptance. Inside two agent tasks the owner also confirms one reset of the local
  database (`space-coverage-shape-key`) and decides scored identity matches
  (`microelectronics-open-collection`). The review replaces `tune-supply-crawler-nxp`,
  `tune-supply-crawler-bosch-sensortec` and `tune-supply-crawler-sensirion` and keeps their gates.
- `provide-supply-source-access` and `provide-target-server-and-backup` wait for
  `review-microelectronics-mvp`.
- STMicroelectronics and Infineon stay out of the MVP, because their terms and pages need saved copies
  from the owner. The NXP crawler is split: static pages now, script-rendered tables and account content
  in `supply-crawler-nxp-captures`.
- The raw data layer exists: WARC records and content-addressed files with a Parquet index on local
  storage. An object store stays behind its measured condition. The open parts are the two findings
  below, file download (`permitted-file-capture`) and tools for list, export and trial
  (`raw-capture-workbench`).
- The [specification](../../design/spec.md#microelectronics-elt) has the new domain order, the open
  first wave, files, another reading of archived data, the shared dashboard service and
  [technology questions](../../design/domains/microelectronics.md#technology-questions).
- As before, the crawlers of the access stage do not gate the release.

## Discovered work

| ID and affected path | Trigger, evidence, expected and observed behavior, impact, root cause | Verified fix and check result or linked task ID and acceptance check |
| --- | --- | --- |
| D-1, `src/kn/engine/archived.py`, `src/kn/engine/replay.py` | A throwaway test on the mapped fixture loaded a page under a mapping without `mass` and then added that field. Replay with the new profile: exit 1, `integrity_lost`. Rebuild: exit 0, no `mass` and no report. A new fetch: success with `mass`, one request. The specification promises replay with the current parser. Root cause: a capture is bound to the configuration and code that fetched it. | `archive-reinterpretation`: an added field reaches the facts with zero requests |
| D-2, `src/kn/identity/tracking/changes.py` | The same change with `version_field`: a new fetch ends with exit 1 and `E_INPUT` without a reason, and nothing loads. A rebuild with a parser that changes the name: exit 1, `E_INPUT`. Such a source can never gain a field for a record version that it has loaded. Root cause: as D-1, a record version does not name its interpretation. | `archive-reinterpretation`: the cases with `version_field`, a changed parser and a named reason |

## Acceptance evidence

Status: accepted. The change is documentation only.

- `make lint-spec-plan` and `make plan-status` pass on the new order. The next agent task is
  `microelectronics-source-terms-review`, and no human task is ready before it.
- The acceptance task `review-microelectronics-mvp` has 51 tasks before it, directly or through others.
  All of them stand in the first eight groups, and no task of those groups is outside that set. Two are
  human tasks. None needs an account, a credential or a saved page.
- A comparison of the task IDs before and after shows that only the three merged review tasks left the
  plan.
- `make ci-task` passes. It reports prose changes only and runs no pytest.
- The evidence of D-1 and D-2 comes from throwaway database tests that were removed. The task starts
  by adding those cases as failing tests. `make ci-release` was not run, because no code changed.

## Task review

Not required: a direct request for planning without code. Each new group ends with its own audit.

## Handoff

Tasks: 194 before, 214 after (agent 170 and 190, human 24 and 24). 23 tasks are new, and 3 are
merged into `review-microelectronics-samples`. No capability changes its status. The changed
capabilities are `ingestion-engine`, `raw-archive`, `microelectronics-elt`,
`microelectronics-dashboards`, `space-dashboards`, `topic-investigations` and `part-supply-model`.

The next task is `microelectronics-source-terms-review`. `data-integrity` needs no owner decision to
start, so its first task can run beside it.
