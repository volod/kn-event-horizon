# SATCOM Investigations, Object Dossiers and Constraint Discovery Specification

## Work contract

Direct owner request, 2026-12-19. Extend the `space` domain so that KN can:

1. Offer SATCOM awareness comparable to the public [reference catalog][catalog], built on a
   universal ability to track the same facts for any object of interest.
2. Support deep investigations with mission insight, drill-down and knowledge gathering for:
   - Starlink terminals, direct-to-cell access, tariff management and operating know-how, such as
     a direct IPv6 peer path that can lower latency for a specific terminal;
   - frontier satellite input and output, such as the Astrolight portable optical station, the
     Hubble Network Bluetooth-to-space uplink and components designed with AI.
3. Provide a domain-independent abstraction for finding "the next big things", for example
   self-organizing autonomous networks.
4. Decide whether rewriting the core in Rust would cut CPU and memory enough to matter.

Follow-up directions in the same session:

- Audit the design another model had committed in `bda7bfb` and improve it rather than redesign.
- Track know-how as cited knowledge; KN never runs or collects tests.
- Make dossiers a universal capability for any object of interest.
- Build the NB-NTN and direct-to-device comparator source and the terminal-model dossier now.
- Allow geometric visibility over markets and add space weather to the scope.
- Keep the complete design, specification, tasks and development context in Git, because
  development continues on another host.

Before this work the plan had 137 tasks: 116 agent and 21 human.

## Implementation and decisions

The specification, plan and design pages carry the result. This record keeps the reasoning,
evidence and handoff that those pages do not repeat.

| Page | Content |
| --- | --- |
| [Specification](../../design/spec.md) | Architecture diagram, capabilities 33-35, selection at a valid time, Space ELT and dashboard changes |
| [Topic investigation method](../../design/topic-investigations.md) | Questions, know-how claims, review, replay, briefs |
| [Constraint discovery method](../../design/constraint-discovery.md) | Mechanisms, opportunity gaps, forecasts, backtest |
| [Object dossier method](../../design/object-dossiers.md) | Watch lists, profiles, the single projection |
| [Space design](../../design/domains/space.md) | Space tables, system dossier, visibility geometry, space weather, SATCOM investigations, decision cases |
| [Core efficiency study](../../design/core-efficiency.md) | Python versus a native stage |
| [Forward plan](../plan.md) | Groups `space-model`, `object-dossiers`, `topic-investigations`, `constraint-discovery`, `analyst-views`, `model-triage` and the space source tasks |

### Audit of the prior design

Commit `bda7bfb` passed `make lint-spec-plan`, `make lint-doc-links` and `make lint-md`. Its
probe artifacts in `$DATA_DIR/perf-rust-VWEfuWsi/` matched its stated versions. These parts held:

- The decision-case discipline matched real claims. The Hubble Network release of May 2, 2024
  reports satellites receiving a Bluetooth chip at more than 600 km, which is uplink reception
  only. The Astrolight release of December 3, 2026 reports a space-to-ground link at about
  2,000 km with no data rate. Both fit the cases "uplink reported, delivery unknown" and "one
  origin, no replication".
- The IPv6 section refused to infer an internal shortcut from ping or an address.
- The tariff rules matched class, market, tax basis, currency and interval.
- Python stayed the control plane, with a measured gate before any native stage.

| Defect | Resolution |
| --- | --- |
| Discovery was tested only on synthetic fixtures that plant the analogy | Forecast ledger and backtest research tasks |
| "Mission" collides with the space ontology class `Mission` | Capability renamed `topic-investigations` |
| Localization acceptance required the full discovery audit | Coupling removed; release waits only on evaluations that can close negative |
| Decision cases needed data no space table owned | `delivery_path_segment`, `maturity_assessment`, `system_band_assignment`; investigation tasks require the space model audit |
| A future-effective claim hid the current value (`claims_as_of`, selection) | Selection at a valid time with explicit revision kind |
| Contract location for `domains/space/contracts/` unresolved | Decided in `space-domain-contracts`; profiles are reviewed input files |
| A positive verdict could skip the contrary search | Contrary search required for `supported` |
| AND/OR verdict combination undefined | Combination tables in the method |
| Forecasts and decisions had no durable storage | Git files, decision journals and run manifests, all backed up |
| Review-budget comparison ignored setup cost | Backtest counts setup minutes for both arms |
| Frontier comparisons ignored standards-based IoT | Declared comparator set; `space-source-d2d-comparators` |
| No comparison with the reference catalog | Universal object dossiers with the space system profile |
| Latency compared only successful sessions | Joint success rule and median of paired differences |
| Maturity hid regressions | Configuration-bound `current` and `historical_peak` |
| Oscillating transitions undefined | A to B to A to B gives three transitions |
| Rust toolchain required for the performance gate | Closes on Python profiling when no stage set can reach the gate |

### Owner decisions

- Operating know-how is gathered knowledge. KN never runs or collects tests to establish it.
- Dossiers are universal. The space system watch list covers about 25 systems. Deep service and
  tariff coverage stays with Starlink, Eutelsat OneWeb, SES O3b mPOWER and Telesat Lightspeed.
  Terminal models are the second real class.
- The direct-to-device comparator source and the terminal-model profile are required work.
- Geometric visibility over reviewed markets is an approved derived method, labeled geometry and
  never coverage. Space weather is in scope as issued observations, forecasts and alerts.
- KN's discovery edge is prospective: forecasts frozen with a date and scored as outcomes arrive.
  A historical backtest is research. Importing a 2022 document today records it as known today,
  because knowledge time is the recording time.
- No full rewrite in Rust.

### Approaches considered

- Correction pass only: rejected; the first useful brief would stay behind the whole space chain.
- Thin decision slice plus constraint-gap engine: chosen. The Starlink brief needs only the space
  model and the imported SATCOM package, not live sampling or dashboards.
- Forecast ledger first, restructure later: folded in as the early `forecast-ledger` task.

### Engineering review decisions

| ID | Question | Choice | Why | Rejected |
| --- | --- | --- | --- | --- |
| D1 | Package structure | `src/kn/investigations/` with a `discovery` subpackage, and `src/kn/dossiers/` | One recompute and transition engine | Three packages duplicating that engine |
| D2 | Where know-how values live | Evidence-model claims in a platform observation contract in the `evidence` schema | One rights, withdrawal and origin path | A separate investigation table |
| D3 | Know-how intake | Curated rows in `curation/knowhow/`; capture where terms permit, otherwise `not_archived` | Widest coverage with weak evidence labeled | Capture required; onboarded sources only |
| D4 | Dossier production | One SQL projection compiled from profiles, read by the CLI and materialized by dbt; explanations through `kn lineage` | CLI and dashboard cannot drift | Two renderers with an equality test |
| D5 | Derived matrix columns | Domain-owned derived fields such as `ieee_band` | One owner per rule | Profile expression language |
| D6 | Forecast scoring | Brier and log scores by class, calibration table, reference forecast side by side | Pooled skill ratios are biased | Brier with skill ratios |
| D7 | Know-how trust labels | Verification state plus evidence class | One trust vocabulary | Separate four-label status |
| D8 | Correction or scheduled change | Explicit `revision_kind`; unknown means `correction` | Dates cannot tell them apart | Date inference |
| D9 | NB-NTN comparator values | Required `space-source-d2d-comparators` | Frontier thresholds need comparator values | Optional task; documented lead only |
| D10 | Second real dossier class | Required `terminal-dossier-profile` | Owner tracks know-how per terminal model | Optional task; fixture class only |

Common work carried with those decisions, each owned by a plan task:

| ID | Requirement | Owning task |
| --- | --- | --- |
| CW1 | Values derived from a restricted operand inherit the most restrictive rights | `investigation-brief-replay`, `dossier-cli` |
| CW2 | CI fetches default-branch history for the freeze lint and fails closed | `forecast-ledger` |
| CW3 | Dossier drill-through uses native filters and URL parameters, no Jinja | `dossier-dashboard` |
| CW4 | Typed dossier rows with validity intervals | `dossier-profiles` |
| CW5 | A check keeps the watch list and CelesTrak configuration in step | `space-system-crosswalk` |
| CW6 | Ambiguous watch-list identifiers are reported, never guessed | `dossier-profiles` |
| CW7 | Action terms use `kn vocabulary` | `investigation-evidence-review` |
| CW8 | The dossier page joins the performance gate; projection indexes | `performance-gate` |
| CW9 | Curated know-how rows set assertion type `reported`, evidence class and conditions | `investigation-evidence-review` |
| CW10 | The cited capture and `not_archived` flag are part of evidence identity | `investigation-evidence-review` |
| CW11 | Corroboration counts independent origins | `evidence-origin-corroboration` |
| CW12 | Briefs fix knowledge time and price each charge period at its own valid time | `investigation-starlink-decisions` |
| CW13 | Manifests record the identity-log position; replay pins identity | `investigation-brief-replay` |
| CW14 | Answers persist selected claim keys and rule per operand | `investigation-brief-replay` |
| CW15 | Watched systems resolve to KN IDs through reviewed decisions | `space-system-crosswalk` |
| CW16 | Forecasts merge before their resolution date; no deletion or replacement | `forecast-ledger` |
| CW17 | Backtest freezes document versions, methods, K and horizons first | `discovery-backtest` |
| CW18 | `approve-release` requires the constraint discovery audit | `approve-release` |
| CW19 | Dossier rows carry dimension and observation keys | `dossier-profiles` |
| CW20 | Paired savings use the median of paired differences | `investigation-starlink-decisions` |
| CW21 | A refresh with no new records detects dates, expiries and deadlines | `investigation-brief-replay` |

### Independent reviews

- An outside cold read proposed the counterfactual explorer that became the constraint-gap
  model. It showed that historical backtests are not cheap: `claims_as_of` filters on
  `recorded_at`, and a claim cannot be recorded before its evidence was fetched.
- Two adversarial specification review rounds raised the quality score from 4 to 6 out of 10.
  The fixes include the cross-group audit rule, the space model group, scheduled supersession
  across all readers, no owner-private bundle and Git storage for opportunities.
- An outside engineering review raised 14 findings. One became decision D8 and the others became
  CW9-CW21 after verification against the code.

### Core efficiency verdict

Keep Python as the control plane. The spec's starting budgets give KN's own processes only the
on-demand tools share (2-3 GB) and the Kestra runner, while PostgreSQL, Kestra and Superset hold
most of the 32 GB host. The only measured run peaked at 410 MiB. In the probe, a Rust growing set
used 22.5 percent more CPU than Python at one million keys with about equal memory, and about half
the memory at 200,000 keys. The fastest variant changed representation and input strategy. The
end-to-end gate in the core efficiency study decides any native stage.

### Sources consulted

- [Reference SATCOM catalog][catalog] and its [Starlink dossier][catalog-starlink], read
  2026-12-19: 25 systems, filed, authorized and on-orbit counts, a band-by-role matrix, visibility
  over Ukraine with a 25 degree mask, a space weather scale and a change log.
- [Astrolight release][astrolight], 2026-12-03, and [Hubble Network release][hubble], 2024-05-02.
- NB-NTN and direct-to-device status, leads to verify: [Iridium NTN Direct][iridium] and the GSMA
  NB-NTN implementation guidelines (November 2026).
- Starlink addressing, leads only: [carrier-grade NAT on Starlink][cgnat] and
  [NAT traversal through carrier-grade NAT][apnic].
- [OECD technology horizon scanning][oecd] for current practice.
- Forecast scoring: [skill score bias][skill], [pitfalls in evaluating forecasters][pitfalls] and
  [limits of the Brier score][brier].
- [Superset native filters][superset] for drill-through.

[catalog]: https://satcom.catalog.skylinker.io/
[catalog-starlink]: https://satcom.catalog.skylinker.io/starlink
[astrolight]: https://astrolight.com/astrolights-suitcase-sized-alternative-to-large-optical-ground-stations-connects-to-a-satellite-2000-km-away/
[hubble]: https://www.prweb.com/releases/hubble-network-achieves-first-ever-bluetooth-connection-to-space-302134952.html
[iridium]: https://satnews.com/2026/11/18/iridium-activates-commercial-service-on-standards-based-nb-iot-direct-to-device-network/
[cgnat]: https://www.twingate.com/blog/starlink-cgnat
[apnic]: https://blog.apnic.net/2022/05/03/how-nat-traversal-works-concerning-cgnats/
[oecd]: https://www.oecd.org/en/publications/building-capacity-in-technology-horizon-scanning_b4f0d383-en.html
[skill]: https://researchonline.lse.ac.uk/id/eprint/91134
[pitfalls]: https://arxiv.org/pdf/2506.00723
[brier]: https://arxiv.org/pdf/physics/0401046
[superset]: https://apache.googlesource.com/superset-site/+/317ed3ceeeb62ce2cee8786e68fb4603683ca176/docs/miscellaneous/native-filter-migration/index.html

### Code facts verified for implementers

- `src/kn/evidence/selection.py:107-123`: `select()` takes `knowledge_from` only, and any recorded
  successor supersedes its predecessor regardless of validity. `src/kn/evidence/asof.py`
  `claims_as_of` behaves the same.
- `src/kn/evidence/modes.py:52-56` and `src/kn/evidence/candidates.py:40-41`: `corroborated`
  means more than one source ID; syndicated copies are not detected.
- `src/kn/evidence/lineage.py:149-152`: lineage reads current facts only.
- `src/kn/engine/mapping/records.py:74-79`: mapping hardcodes `declared` and `primary`.
- `src/kn/identity/tracking/delivery.py:169-171,200-215`: curated evidence identity uses the cited
  URI and source, not the capture.
- `src/kn/quality/plan_order.py`: a task that depends on another group's agent task must also
  require that group's audit, and every member must be an ancestor of its group audit.
- The contract registry loads only package resources under `src/kn/contracts/resources/`, and the
  loader refuses a `kn.storageSchema` outside the platform policy list. A new `investigation`
  schema needs the policy list and role bootstrap.
- `.github/workflows/ci.yml:22` checks out a single commit by default.
- Existing CLI groups: `info`, `contract`, `db`, `identity`, `review`, `lineage`, `source`, `raw`,
  `space`, `book`, `vocabulary`, `interchange`, `inventree`. `kn investigate` and `kn dossier`
  are new.

## Acceptance evidence

Accepted for the specification and plan change. Results on the final tree:

- `make lint-spec-plan`: 0 findings; `make lint-doc-links`: 0 broken links; `make lint-md`: pass.
- `make ci`: pass, 2545 tests.
- `make plan-status`: 158 tasks, 136 agent and 22 human; priority agent task
  `space-domain-contracts`.

No product code changed. Every behavior described here is planned work with its own gates.

## Handoff

### Plan and registry changes

The plan moved from 137 to 158 tasks: 136 agent and 22 human. The 8 `mission-*` tasks were
replaced. New or moved work, in written order:

| Group | Tasks |
| --- | --- |
| `space-model` (new) | `space-domain-contracts` (moved), `evidence-scheduled-supersession`, `evidence-origin-corroboration`, `space-model-implementation-audit` |
| `space-elt` | adds `space-source-d2d-comparators`, `space-source-space-weather`, `space-visibility-geometry` |
| `object-dossiers` (new) | `dossier-profiles`, `dossier-cli`, `space-system-crosswalk`, audit |
| `topic-investigations` (new) | `investigation-contracts`, `forecast-ledger`, `investigation-evidence-review`, `starlink-subset-mapping`, `terminal-dossier-profile`, `investigation-starlink-decisions`, `investigation-satellite-io`, `investigation-brief-replay`, audit |
| `constraint-discovery` (new) | `constraint-gap-model`, `discovery-backtest-corpus-terms`, `authorize-discovery-backtest-corpus` (human), `discovery-backtest`, audit |
| `analyst-views` (new) | `dossier-dashboard`, `investigation-drill-down`, audit |
| `model-triage` (new, optional) | `model-assisted-triage`, audit |

Edited: `space-source-terms-review`, `space-source-celestrak-gp`, `space-elt-integration-gate`,
`space-elt-implementation-audit`, `space-dashboard-bundles`, `bilingual-acceptance-suite`,
`core-efficiency-comparison`, `backup-restore-drill`, `performance-gate`, `approve-release`,
`release-migration-mode` and `release-readiness-implementation-audit`.

Registry: `topic-missions` became `topic-investigations` (33); `constraint-discovery` (34) and
`object-dossiers` (35) are new; `evidence-model` (7) returned to planned while its two tasks are
open; the `space-elt` (16) evaluation adds visibility and space weather.

### Where to start

1. `space-domain-contracts`, then `evidence-scheduled-supersession`,
   `evidence-origin-corroboration` and `space-model-implementation-audit`. Each evidence change
   starts from failing regressions for the cases in the specification.
2. `space-source-terms-review`, which prepares the owner's `authorize-space-source-sampling`.
3. `dossier-profiles`, `dossier-cli` and `space-system-crosswalk`.
4. `investigation-contracts`, `forecast-ledger`, `investigation-evidence-review`,
   `starlink-subset-mapping` and `terminal-dossier-profile`, then the decision tasks.

Owner actions: authorize space sampling after the terms review; review identity decisions for the
Starlink subset and the system crosswalk; choose the visibility markets; add curated know-how
rows; decide the backtest corpus authorization; write the first forecasts.

### Owner assignment and success line

- By 2026-12-31, write 10 dated, falsifiable frontier forecasts with probabilities, resolution
  rules and resolution dates, covering Bluetooth-to-space, portable optical stations, NB-NTN
  module cost, carrier direct-to-cell messaging and one AI-designed component.
- Success by 2027-03-31: a `kn investigate` brief from the Starlink subset and a declared usage
  scenario lists applicable terminal know-how and answers stay, switch or pause for one plan with
  every operand cited and informs one real decision; `kn dossier show` renders the watched
  systems; at least 10 frozen forecasts exist.
- If no brief has informed a real decision by that date, stop constraint discovery work beyond the
  forecast ledger and revisit the investigation scope.

### Test requirements

Each requirement belongs to the acceptance gates of the named task. Integration tests that need
PostgreSQL or Superset carry the `integration` marker.

| Requirement | Protects | Owning task |
| --- | --- | --- |
| A query without a valid time is unchanged | Existing selection callers | `evidence-scheduled-supersession` |
| A future-effective claim from another source does not win early under `latest_observed` | Eligibility before ranking | `evidence-scheduled-supersession` |
| Correction, scheduled change, corrected date, postponement and no revival | Revision kind rules | `evidence-scheduled-supersession` |
| Copies and curated rows citing one origin stay `unreviewed` | Origin-aware corroboration | `evidence-origin-corroboration` |
| A `not_archived` row is never verified, canonical or measured | Weak evidence labeling | `investigation-evidence-review` |
| Withdrawing a cited capture hides the know-how claim | Rights and withdrawal | `investigation-evidence-review` |
| A watch-list identifier matching zero or several objects is reported | Identity safety | `dossier-profiles` |
| A non-additive sum or a two-cell matrix placement is rejected | Profile validation | `dossier-profiles` |
| A band range crossing an IEEE edge lands in one column | Derived band field | `space-domain-contracts` |
| A value derived from one owner-private operand shows as restricted | Rights inheritance | `investigation-brief-replay`, `dossier-dashboard` |
| A failed "by date" forecast resolves to its negative outcome and is scored | Honest scoring | `forecast-ledger` |
| A probability outside 0.01-0.99, a late merge or an edit fails the lint | Ledger integrity | `forecast-ledger` |
| Shallow CI history fails the lint closed | Freeze witness | `forecast-ledger` |
| A watched system missing from the CelesTrak configuration fails a check | List consistency | `space-system-crosswalk` |
| A to B to A to B gives three transitions; retries give none | Review queue | `investigation-brief-replay` |
| A horizon spanning a price change prices each period separately | Tariff calendar | `investigation-starlink-decisions` |
| Stale element sets give `stale_elements`; no statistic reaches coverage | Visibility boundary | `space-visibility-geometry` |
| A forecast never overwrites an observation | Space weather rules | `space-source-space-weather` |
| CLI and dashboard show the same dossier values in both locales | Single projection | `dossier-dashboard` |

### Pitfalls

- Cross-group prerequisites drag in the producing group's audit and its human gates.
- Fact history uses current identity resolution, so replay must pin the identity-log position.
- Corroboration and lineage need the changes above before investigations can rely on them.

No open questions remain from this session.
