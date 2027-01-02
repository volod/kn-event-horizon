# Task Records

Start with the [current implementation](../current.md) for behavior and verification, or the
[forward plan](../plan.md) for remaining work. Task records preserve the original work contract and
acceptance evidence.

## What stays here

A record stays while something relies on it. Current behavior belongs on the current-state pages.

- **Open work:** [bilingual acceptance](../plan.md#bilingual-acceptance-suite) and the
  [model baseline](../plan.md#development-model-baseline). Use the plan for their current prerequisites.
- **Evidence for an open task:** a record that the plan cites. Remove it when the task leaves the plan.
- **Decisions and sources:** approvals, source dossiers, research results, measurements and the
  origin of data files that a page or a file cites.
- **Groups without a closed audit,** and the newest changes of the process and the plan.

Before pruning a record, check incoming links and data references. Move durable findings, accepted
limits and verification steps to the owning current page, and confirm that Git contains the full
record. Remove its index row with the file. Keep the highest assigned sequence in the index and
never reuse gaps.

## Git history

A record that is not in the index below is in Git. Its number stays valid in text such as "record 0146".

| Records | Revision that has them all |
| --- | --- |
| 0001 through 0164 | `30a2c74382fa` |
| 0165 through 0239 | `fcb2930` |

Read one without changing the checkout. Links inside quoted work contracts use the plan paths from when
the task was written.

```bash
git show 30a2c74382fa:docs/impl/records/README.md
git show 30a2c74382fa:docs/impl/records/0055-raw-archive-warc-raw-store.md
git log --oneline -- "docs/impl/records/0146-*"
```

## Adding a record

Copy the [template](template.md) using the
[record file naming rules](../../guide/planning-workflow.md#record-file-naming). For planned work,
open the record before editing. Task IDs are stable and globally unique. Keep the original task
text and explain any later scope changes in the record. If a task spans multiple sessions, keep
the record open and name the remaining gate and the next action.

For direct requests, use a record when findings, tradeoffs, or verification evidence need a
durable handoff. Link records from the owning current-state page when they explain a durable
decision. A record can name a plan task by ID because plan headings disappear on acceptance.

## Retained records

| Sequence | Task | Record |
| --- | --- | --- |
| 0013 | `bilingual-acceptance-suite` (open) | [0013-localization-bilingual-acceptance-suite.md](0013-localization-bilingual-acceptance-suite.md) |
| 0022 | `verify-official-taxonomies` | [0022-ontology-taxonomy-verify-official-taxonomies.md](0022-ontology-taxonomy-verify-official-taxonomies.md) |
| 0023 | `oecd-official-product-scheme` | [0023-ontology-taxonomy-oecd-official-product-scheme.md](0023-ontology-taxonomy-oecd-official-product-scheme.md) |
| 0027 | `vocabulary-text-integrity` | [0027-ontology-taxonomy-vocabulary-text-integrity.md](0027-ontology-taxonomy-vocabulary-text-integrity.md) |
| 0030 | `development-model-baseline` (open) | [0030-data-contracts-development-model-baseline.md](0030-data-contracts-development-model-baseline.md) |
| 0041 | `decide-vocabulary-uri-namespace` | [Vocabulary URI namespace decision](0041-ontology-taxonomy-decide-vocabulary-uri-namespace.md) |
| 0054 | Raw archive design | [Design review](0054-adhoc-raw-archive-storage-design.md) |
| 0070 | `dataset-package-locations` | [Dataset package locations](0070-ingestion-engine-dataset-package-locations.md) |
| 0071 | `prefetched-dataset-method` | [Prefetched dataset method](0071-ingestion-engine-prefetched-dataset-method.md) |
| 0072 | `approve-satcom-source` | [Approve SATCOM source](0072-source-management-approve-satcom-source.md) |
| 0079 | `approve-book-source` | [Approve local book source](0079-book-sources-approve-book-source.md) |
| 0082 | `adhoc` AI and robotics and distributed edge domains | [0082-adhoc-roboai-distedge-domains.md](0082-adhoc-roboai-distedge-domains.md) |
| 0083 | `vendor-information-coverage` | [Vendor information coverage](0083-part-supply-model-vendor-information-coverage.md) |
| 0086 | `supply-model-contracts` | [Supply model contracts](0086-part-supply-model-supply-model-contracts.md) |
| 0101 | `provide-inventree-instance-access` | [InvenTree instance access](0101-inventree-exchange-provide-inventree-instance-access.md) |
| 0114 | `vl-itree-read-acceptance` | [vl-itree read acceptance](0114-inventree-exchange-vl-itree-read-acceptance.md) |
| 0115 | `approve-inventree-write-exchange` | [Approve InvenTree write exchange](0115-inventree-exchange-approve-inventree-write-exchange.md) |
| 0117 | `identity-match-calibration` | [Identity match calibration](0117-object-identity-identity-match-calibration.md) |
| 0118 | `vl-itree-write-acceptance` | [vl-itree write acceptance](0118-inventree-exchange-vl-itree-write-acceptance.md) |
| 0120 | `counterpart-acceptance-implementation-audit` | [Counterpart acceptance audit](0120-inventree-exchange-counterpart-acceptance-implementation-audit.md) |
| 0124 | `adhoc` compact key and digest study | [Compact key study](0124-adhoc-compact-key-study.md) |
| 0136 | `identity-reference-check-scale` | [Identity reference check scale](0136-object-identity-identity-reference-check-scale.md) |
| 0142 | `rebuild-autovacuum-deadlock` | [Rebuild and autovacuum deadlock](0142-data-contracts-rebuild-autovacuum-deadlock.md) |
| 0143 | `identity-write-scale-variance` | [Identity write scale variance](0143-object-identity-identity-write-scale-variance.md) |
| 0145 | `replay-scale-variance` | [Replay scale variance](0145-object-identity-replay-scale-variance.md) |
| 0170 | `own-package-known-objects` | [Own package known objects](0170-data-interchange-own-package-known-objects.md) |
| 0171 | `import-producer-in-rebuild` | [Import producer in rebuild](0171-data-interchange-import-producer-in-rebuild.md) |
| 0172 | `shared-identifier-issuers` | [Shared identifier issuers](0172-data-interchange-shared-identifier-issuers.md) |
| 0173 | `package-identity-decisions` | [Package identity decisions](0173-data-interchange-package-identity-decisions.md) |
| 0174 | `reexport-merge-proof` | [Reexport merge proof](0174-data-interchange-reexport-merge-proof.md) |
| 0175 | Direct request | [Scope control and exchange scope](0175-adhoc-scope-control-and-exchange-scope.md) |
| 0176 | `documented-limits-sweep` | [Documented limits sweep](0176-evidence-model-documented-limits-sweep.md) |
| 0177 | Direct request | [Space portfolio and programs](0177-adhoc-space-portfolio-programs.md) |
| 0179 | `instance-exchange-removal` | [Instance exchange removal](0179-data-interchange-instance-exchange-removal.md) |
| 0185 | `object-entity-classes` | [Object entity classes](0185-object-identity-object-entity-classes.md) |
| 0186 | `identity-effects-implementation-audit` | [Identity effects implementation audit](0186-object-identity-identity-effects-implementation-audit.md) |
| 0187 | `compact-keys-implementation-audit` | [Compact keys implementation audit](0187-data-contracts-compact-keys-implementation-audit.md) |
| 0189 | `declared-order-results` | [Declared order results](0189-object-identity-declared-order-results.md) |
| 0192 | Direct request | [Space mission engineering vocabulary](0192-adhoc-space-mission-engineering-vocabulary.md) |
| 0193 | Direct request | [Current space technology vocabulary](0193-adhoc-current-space-technology-vocabulary.md) |
| 0194 | `stored-value-guards` | [Stored value guards](0194-data-contracts-stored-value-guards.md) |
| 0213 | Direct request | [Test suite reduction](0213-adhoc-test-suite-reduction.md) |
| 0222 | `documented-limits-implementation-audit` | [Documented limits audit](0222-evidence-model-documented-limits-implementation-audit.md) |
| 0224 | `space-rows-implementation-audit` | [Space rows audit](0224-space-elt-space-rows-implementation-audit.md) |
| 0226 | Direct request | [Microelectronics MVP priority](0226-adhoc-microelectronics-mvp-priority.md) |
| 0228 | Direct request | [One data lake on several computers](0228-adhoc-data-lake-on-several-computers.md) |
| 0229 | Direct request | [Topics for periodic review](0229-adhoc-topic-watches.md) |
| 0231 | `microelectronics-source-terms-review` | [Microelectronics source terms review](0231-microelectronics-elt-microelectronics-source-terms-review.md) |
| 0232 | `vendor-search` | [Vendor search page](0232-adhoc-vendor-search.md) |
| 0233 | `open-source-approval-implementation-audit` | [Open source approval audit](0233-microelectronics-elt-open-source-approval-implementation-audit.md) |
| 0234 | `authorize-microelectronics-sources` | [Authorize microelectronics sources](0234-microelectronics-elt-authorize-microelectronics-sources.md) |
| 0235 | Direct request | [Decision on further source access](0235-adhoc-source-access-decisions.md) |
| 0236 | `object-classifications` | [Object classifications](0236-object-identity-object-classifications.md) |
| 0237 | `parameter-version-and-missing-value` | [Parameter version and missing value](0237-part-supply-model-parameter-version-and-missing-value.md) |
| 0238 | Direct request | [Milestone checks](0238-adhoc-milestone-checks.md) |
| 0239 | Direct request | [Post-release rules](0239-adhoc-post-release-rules.md) |
| 0240 | `superset-service` | [Superset service](0240-space-dashboards-superset-service.md) |
| 0241 | Direct request | [Superset test section](0241-adhoc-superset-test-section.md) |

Next unused sequence is `0242`.
