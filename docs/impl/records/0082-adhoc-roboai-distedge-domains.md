# 0082 AI and Robotics and Distributed Edge Domains

## Work contract

Direct request from the owner, with no plan task: analyse the specification and the forward plan,
and add two knowledge domains to both, `roboai` (AI and robotics) and `distedge` (SIGINT and big
data on distributed edge devices). Update the documentation and create versioned seed and source
proposals for both domains under `domains/`.

New domains are new capabilities, so the work followed the
[specification extension lifecycle](../../design/spec.md#extending-this-specification): amend the
specification, declare evaluations and negative results, register planned capabilities, and plan
delivery groups before any production behavior. The request named no release scope; see the
release-scope decision below.

## Implementation and decisions

Specification ([spec](../../design/spec.md)):

- The domain table lists `roboai` fourth and `distedge` fifth, and the scope sequence places their
  ELT and dashboards after microelectronics.
- The product exclusions gain "no signal collection". The unit-of-analysis table gains one wrong
  join or count fixture per domain.
- Ontology and taxonomy accept agent-authored proposal sets on the same terms as converted
  workbooks, name the new official schemes to verify, and count nine proposal sets in the
  evaluation. Source management names the 35 + 35 authored candidate rows.
- Four capability sections, [AI and robotics ELT](../../design/spec.md#ai-and-robotics-elt),
  [AI and robotics dashboards](../../design/spec.md#ai-and-robotics-dashboards),
  [distributed edge ELT](../../design/spec.md#distributed-edge-elt) and
  [distributed edge dashboards](../../design/spec.md#distributed-edge-dashboards), each declare
  behavior, boundary, evaluation and negative result. Registry rows 28-31 are `planned`.
- Release readiness covers every domain's ELT and dashboards.

Design pages: [AI and robotics](../../design/domains/roboai.md) and
[distributed edge](../../design/domains/distedge.md), plus a note in the microelectronics
target-market policy section that the same dimension serves both new domains.

Proposals under `domains/roboai/seeds/proposals/` and `domains/distedge/seeds/proposals/`, each
with `ontology_and_tags_v1/` and `data_sources_v1/`:

| Set | Sheets | Table records | Notes rows |
| --- | ---: | ---: | ---: |
| `roboai/ontology_and_tags_v1` | 14 | 322 | 13 |
| `roboai/data_sources_v1` | 6 | 79 (35 sources) | 6 |
| `distedge/ontology_and_tags_v1` | 13 | 288 | 11 |
| `distedge/data_sources_v1` | 6 | 76 (35 sources) | 7 |

Decisions and tradeoffs:

- **Authored, not converted.** No owner workbook exists. Each manifest uses format
  `kn.seed-proposal.authored`, records the authoring method, date, basis and this record, and
  leaves out any workbook name or digest instead of inventing one. Sheets keep the converted
  formats (`kn.seed-proposal.table` and `kn.seed-proposal.notes`) and the `workbook.json` file
  name, so `tests/quality/test_seed_proposals.py` checks their digests, statuses and counts.
  `kn.semantic.proposals` still reads only the three converted domains; extending it is the first
  task of the new `domain-seeds` group.
- **Unverified content.** No source was fetched, sampled or contacted. Every URL, edition,
  licence, band edge and example is a proposal for the terms review and the seed import. Rows that
  name real products assert classes and tags only, never specification values. Hypothetical rows
  say so.
- **Distinct prefixes.** The authored codes (`RB.*`, `AI.*`, `RT.*`, `RAPP.*`, `RS*`, `REG.*`,
  `STD.*` and `DE.*`, `BAND.*`, `DT.*`, `DAPP.*`, `DS*`, `IF.*`) avoid the `S*` and `APP.*`
  collisions of the converted proposals. The import still qualifies them.
- **Domain schemas.** The runtime platform rule that domain schemas match the packages under
  `domains/` (`tests/deploy/test_compose.py`) required `roboai` and `distedge` in
  `src/kn/contracts/resources/platform.json`. Both schemas and their owner, loader and reader roles
  now exist without tables, as `gdelt` and `microelectronics` did before their contracts.
  `tests/contracts/test_platform.py` counts 12 schemas and 36 roles.
- **distedge boundary.** The domain is technology and market awareness. The specification, the
  design page and the `12_Content_Boundaries` proposal refuse signal recordings, communications
  content, emitter identifiers, locations and tracks, classified or leaked material, and operational
  procedures. Intake enforcement is a general engine rule over declared domain data, planned in
  `distedge-domain-contracts`. Live spectrum feeds, per-sensor crowd networks, station registers
  and position feeds are not source candidates.
- **Shared mechanisms.** Robot and RF hardware use the shared part and supply classes. Export
  control uses the microelectronics target-market policy dimension. MLPerf Inference extends the
  microelectronics MLPerf parser, and one collection serves the distedge candidate `E01` and the
  microelectronics candidate `D17` (MLPerf Edge). `E02` references MLPerf Tiny (`D16`) without a
  second collection. CORDIS rows reuse the microelectronics parser.
- **Release scope.** Both domains are required capabilities in the default release scope, like
  the first three domains. The integrated model baseline and the bilingual acceptance suite now
  require their audits. This lengthens the path to release approval. The owner can narrow the
  scope at `approve-release`; making the domains post-release extensions would instead move their
  groups to optional work and remove them from those prerequisites.
- **Source order.** distedge onboards the CNCF landscape, CEPT allocations and curated datasheets
  before MLPerf Inference, so only MLPerf and the export-control references wait on the
  microelectronics audit. The authored ingestion-order sheet keeps its own proposed waves.

## Acceptance evidence

Status: accepted for documentation, proposals and schema registration. Commands, run from the
repository root after `kn_load_env`:

| Command | Result |
| --- | --- |
| `uv run pytest -q tests/quality/test_seed_proposals.py tests/deploy/test_compose.py` before the schema change | The domain-package schema test failed for `roboai` and `distedge`, as expected |
| `uv run pytest -q tests/contracts tests/deploy tests/quality/test_seed_proposals.py tests/semantic tests/sources` | Passed |
| `make lint-spec-plan` | `[spec-plan] 0 finding(s)`, `[research-register] 0 finding(s)` |
| `make lint-md` | Passed |
| `make ci` (first run) | Failed at test collection: three book tests could not import `book_ocr.testing.scan_condition_pages`, because `.venv` held `book-ocr` 1.0.0rc1 while `uv.lock` pins v1.0.0 |
| `uv sync --locked --extra dev` (the `make bootstrap` sync step) | Installed the locked `book-ocr` v1.0.0; `uv.lock` unchanged |
| `make ci` (rerun) | Passed: format, lint, typing, fixture check, doc links, spec-plan, and 1753 tests passed, 241 deselected |

The live database gains the two schemas and their roles on the next `make db-upgrade`, which
converges the platform policy; no rebuild is needed.

## Handoff

`make plan-status` before: 98 tasks (agent 87, human 11; 55 agent tasks with human prerequisites;
MODEL 9, DELIVERY 89). After: 122 tasks (agent 109, human 13; 71 agent tasks with human
prerequisites; MODEL 12, DELIVERY 110). The priority tasks are unchanged:
`vendor-information-coverage` and `provide-inventree-instance-access`.

New groups and tasks:

- `domain-seeds`: `domain-seed-import`, `domain-seeds-implementation-audit` (serve
  `ontology-taxonomy`).
- `roboai-elt`: `roboai-domain-contracts`, `roboai-source-terms-review`, `authorize-roboai-sources`
  (human), `roboai-source-notable-models`, `roboai-source-model-hub`,
  `roboai-curated-robot-datasheets`, `roboai-elt-implementation-audit`.
- `roboai-dashboards`: `roboai-analytics-marts`, `roboai-comparison-dashboards`,
  `roboai-dashboards-implementation-audit`.
- `distedge-elt`: `distedge-domain-contracts`, `distedge-source-terms-review`,
  `authorize-distedge-sources` (human), `distedge-source-cncf-landscape`,
  `distedge-source-spectrum-allocations`, `distedge-curated-rf-datasheets`,
  `distedge-source-mlperf-inference`, `distedge-policy-references`,
  `distedge-elt-implementation-audit`.
- `distedge-dashboards`: `distedge-analytics-marts`, `distedge-comparison-dashboards`,
  `distedge-dashboards-implementation-audit`.

Dependency changes: `development-model-baseline` requires `roboai-elt-implementation-audit` and
`distedge-elt-implementation-audit`. `bilingual-acceptance-suite` requires
`roboai-dashboards-implementation-audit` and `distedge-dashboards-implementation-audit`. The
human prerequisites of `development-model-baseline`, `model-baseline-implementation-audit`,
`bilingual-acceptance-suite`, `localization-implementation-audit`, `release-migration-mode` and
`release-readiness-implementation-audit` gain `authorize-roboai-sources` and
`authorize-distedge-sources`. Registry rows 28-31 (`roboai-elt`, `roboai-dashboards`,
`distedge-elt`, `distedge-dashboards`) are `planned`.

Remaining work is owned by the tasks above. The first is `domain-seed-import`, which reads the
authored proposals.
