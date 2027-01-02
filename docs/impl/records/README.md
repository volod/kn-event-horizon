# Task Records

Start with the [current implementation](../current.md) for behavior and verification, or the
[forward plan](../plan.md) for remaining work. Task records preserve the original work contract and
acceptance evidence.

## What stays here

- Open work includes [bilingual acceptance](../plan.md#bilingual-acceptance-suite) and the
  [model baseline](../plan.md#development-model-baseline). Their records describe earlier runs. Use
  the plan for current prerequisites.
- Keep accepted members until their group audit closes. The audit of the compact keys closed with
  [record 0187](0187-data-contracts-compact-keys-implementation-audit.md). Its members from 0129 through
  0164 and the key study in 0124 stay until someone prunes them by the rules below. The group started
  after revision `090f003`. Records 0152 and 0159 explain changes to task scope and review requirements.
- The audit of the documented limits closed with
  [record 0222](0222-evidence-model-documented-limits-implementation-audit.md). Its members, 0176
  and the bugfix tasks from 0188 through 0221, stay by the same rules.
- The audit of the space rows closed with
  [record 0224](0224-space-elt-space-rows-implementation-audit.md). Its member 0223 stays by the same
  rules.
- Older records remain where an approval, source dossier, data file, research decision or future
  acceptance check relies on their evidence.

Before pruning a completed record, check incoming links and data references, move durable findings
and verification steps to the owning current page, and confirm Git contains the full record. Remove
its index row with the file. Keep the highest assigned sequence in the index and never reuse gaps.

## Git history

Revision `30a2c74382fa` contains the complete index and records 0001 through 0164 before pruning.
From the project root, look up a task or read a record without changing the checkout. Links inside
quoted work contracts use the plan paths from when the task was written. Look up any retired record
number in the historical index.

```bash
git show 30a2c74382fa:docs/impl/records/README.md
git show 30a2c74382fa:docs/impl/records/0055-raw-archive-warc-raw-store.md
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
| 0012 | `message-catalog-core` | [0012-localization-message-catalog-core.md](0012-localization-message-catalog-core.md) |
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
| 0116 | `adhoc` local InvenTree write access | [Local InvenTree write access](0116-inventree-exchange-inventree-write-access.md) |
| 0117 | `identity-match-calibration` | [Identity match calibration](0117-object-identity-identity-match-calibration.md) |
| 0118 | `vl-itree-write-acceptance` | [vl-itree write acceptance](0118-inventree-exchange-vl-itree-write-acceptance.md) |
| 0120 | `counterpart-acceptance-implementation-audit` | [Counterpart acceptance audit](0120-inventree-exchange-counterpart-acceptance-implementation-audit.md) |
| 0124 | `adhoc` compact key and digest study | [Compact key study](0124-adhoc-compact-key-study.md) |
| 0129 | `digest-display-policy` | [Digest display policy](0129-data-contracts-digest-display-policy.md) |
| 0130 | `package-identity-display` | [Package identity display](0130-data-contracts-package-identity-display.md) |
| 0131 | `operator-stream-diagnostics` | [Operator stream diagnostics](0131-localization-operator-stream-diagnostics.md) |
| 0132 | `exact-decimal-key-input` | [Exact decimal key input](0132-data-contracts-exact-decimal-key-input.md) |
| 0133 | `exact-unit-conversion` | [Exact unit conversion](0133-evidence-model-exact-unit-conversion.md) |
| 0134 | `exact-tolerance-comparison` | [Exact tolerance comparison](0134-evidence-model-exact-tolerance-comparison.md) |
| 0135 | `uuid7-integer-timestamp` | [UUIDv7 integer timestamp](0135-object-identity-uuid7-integer-timestamp.md) |
| 0136 | `identity-reference-check-scale` | [Identity reference check scale](0136-object-identity-identity-reference-check-scale.md) |
| 0138 | `key-independent-tie-breaks` | [Key-independent tie-breaks](0138-evidence-model-key-independent-tie-breaks.md) |
| 0139 | `same-instant-fact-projection` | [Same-instant fact projection](0139-evidence-model-same-instant-fact-projection.md) |
| 0142 | `rebuild-autovacuum-deadlock` | [Rebuild and autovacuum deadlock](0142-data-contracts-rebuild-autovacuum-deadlock.md) |
| 0143 | `identity-write-scale-variance` | [Identity write scale variance](0143-object-identity-identity-write-scale-variance.md) |
| 0145 | `replay-scale-variance` | [Replay scale variance](0145-object-identity-replay-scale-variance.md) |
| 0146 | `interchange-key-independent-order` | [Key-independent interchange order](0146-data-interchange-interchange-key-independent-order.md) |
| 0147 | `out-of-range-instants` | [Out-of-range instants](0147-evidence-model-out-of-range-instants.md) |
| 0148 | `out-of-range-source-instants` | [Out-of-range source instants](0148-data-contracts-out-of-range-source-instants.md) |
| 0149 | `record-index-check` | [Record index check](0149-documentation-integrity-record-index-check.md) |
| 0150 | `reference-link-check` | [Reference link check](0150-documentation-integrity-reference-link-check.md) |
| 0151 | `markdown-fence-rule` | [Markdown fence rule](0151-documentation-integrity-markdown-fence-rule.md) |
| 0152 | `adhoc` task growth control | [Task growth control](0152-adhoc-task-growth-control.md) |
| 0153 | `compact-key-contract` | [Compact key contract](0153-data-contracts-compact-key-contract.md) |
| 0154 | `compact-key-adoption` | [Compact key adoption](0154-data-contracts-compact-key-adoption.md) |
| 0155 | `rebuild-reader-deadlock` | [Rebuild and reader deadlock](0155-data-contracts-rebuild-reader-deadlock.md) |
| 0156 | `utc-database-sessions` | [UTC database sessions](0156-data-contracts-utc-database-sessions.md) |
| 0157 | `substitute-relation-grouping` | [Substitute relation grouping](0157-data-interchange-substitute-relation-grouping.md) |
| 0158 | `emptied-observation-conditions` | [Emptied observation conditions](0158-data-interchange-emptied-observation-conditions.md) |
| 0159 | Direct request | [Group review and task gate time](0159-adhoc-group-review-and-task-gate-time.md) |
| 0160 | `interchange-import-validity` | [Interchange import validity](0160-data-interchange-interchange-import-validity.md) |
| 0161 | `price-break-without-price` | [Price break without price](0161-inventree-exchange-price-break-without-price.md) |
| 0162 | `exchange-conflict-decision` | [Exchange conflict decision](0162-inventree-exchange-exchange-conflict-decision.md) |
| 0163 | `foreign-object-references` | [Foreign object references](0163-data-interchange-foreign-object-references.md) |
| 0164 | `unappliable-plan-objects` | [Unappliable plan objects](0164-inventree-exchange-unappliable-plan-objects.md) |
| 0165 | `stale-plan-owner-edits` | [Stale plan owner edits](0165-inventree-exchange-stale-plan-owner-edits.md) |
| 0166 | `unknown-package-subject` | [Unknown package subject](0166-data-interchange-unknown-package-subject.md) |
| 0167 | `foreign-identity-attributes` | [Foreign identity attributes](0167-data-interchange-foreign-identity-attributes.md) |
| 0168 | `refused-load-rebuild` | [Refused load rebuild](0168-data-interchange-refused-load-rebuild.md) |
| 0169 | `imported-object-merges` | [Imported object merges](0169-data-interchange-imported-object-merges.md) |
| 0170 | `own-package-known-objects` | [Own package known objects](0170-data-interchange-own-package-known-objects.md) |
| 0171 | `import-producer-in-rebuild` | [Import producer in rebuild](0171-data-interchange-import-producer-in-rebuild.md) |
| 0172 | `shared-identifier-issuers` | [Shared identifier issuers](0172-data-interchange-shared-identifier-issuers.md) |
| 0173 | `package-identity-decisions` | [Package identity decisions](0173-data-interchange-package-identity-decisions.md) |
| 0174 | `reexport-merge-proof` | [Reexport merge proof](0174-data-interchange-reexport-merge-proof.md) |
| 0175 | Direct request | [Scope control and exchange scope](0175-adhoc-scope-control-and-exchange-scope.md) |
| 0176 | `documented-limits-sweep` | [Documented limits sweep](0176-evidence-model-documented-limits-sweep.md) |
| 0177 | Direct request | [Space portfolio and programs](0177-adhoc-space-portfolio-programs.md) |
| 0178 | `exchange-free-coverage` | [Exchange-free coverage](0178-data-interchange-exchange-free-coverage.md) |
| 0179 | `instance-exchange-removal` | [Instance exchange removal](0179-data-interchange-instance-exchange-removal.md) |
| 0180 | `identity-change-effects` | [Identity change effects](0180-object-identity-identity-change-effects.md) |
| 0181 | `retired-record-loads` | [Retired record loads](0181-ingestion-engine-retired-record-loads.md) |
| 0182 | Direct request | [Object classes and classifications](0182-adhoc-object-classes-and-classifications.md) |
| 0183 | `public-identifier-spellings` | [Public identifier spellings](0183-object-identity-public-identifier-spellings.md) |
| 0184 | `natural-key-export` | [Natural key export](0184-data-interchange-natural-key-export.md) |
| 0185 | `object-entity-classes` | [Object entity classes](0185-object-identity-object-entity-classes.md) |
| 0186 | `identity-effects-implementation-audit` | [Identity effects implementation audit](0186-object-identity-identity-effects-implementation-audit.md) |
| 0187 | `compact-keys-implementation-audit` | [Compact keys implementation audit](0187-data-contracts-compact-keys-implementation-audit.md) |
| 0188 | `late-version-claims` | [Late version claims](0188-object-identity-late-version-claims.md) |
| 0189 | `declared-order-results` | [Declared order results](0189-object-identity-declared-order-results.md) |
| 0190 | `late-middle-versions` | [Late middle versions](0190-object-identity-late-middle-versions.md) |
| 0191 | `database-role-separation` | [Database role separation](0191-runtime-platform-database-role-separation.md) |
| 0192 | Direct request | [Space mission engineering vocabulary](0192-adhoc-space-mission-engineering-vocabulary.md) |
| 0193 | Direct request | [Current space technology vocabulary](0193-adhoc-current-space-technology-vocabulary.md) |
| 0194 | `stored-value-guards` | [Stored value guards](0194-data-contracts-stored-value-guards.md) |
| 0195 | `inventree-read-corrections` | [InvenTree read corrections](0195-inventree-exchange-inventree-read-corrections.md) |
| 0196 | `withdrawn-evidence-rebuild` | [Withdrawn evidence after a rebuild](0196-evidence-model-withdrawn-evidence-rebuild.md) |
| 0197 | `withdrawn-content-recapture` | [Withdrawn content that is captured again](0197-ingestion-engine-withdrawn-content-recapture.md) |
| 0198 | `withdrawal-without-receipt` | [Withdrawal without a receipt](0198-ingestion-engine-withdrawal-without-receipt.md) |
| 0199 | `withdrawn-book-proposals` | [Withdrawn book proposals](0199-ingestion-engine-withdrawn-book-proposals.md) |
| 0200 | `unloaded-instance-imports` | [Unloaded instance imports](0200-ingestion-engine-unloaded-instance-imports.md) |
| 0201 | `unchanged-page-replay` | [Unchanged page replay](0201-ingestion-engine-unchanged-page-replay.md) |
| 0202 | `complete-response-failure` | [Complete response failure](0202-ingestion-engine-complete-response-failure.md) |
| 0203 | `identity-attribute-suppression` | [Identity attribute suppression](0203-data-interchange-identity-attribute-suppression.md) |
| 0204 | `inventree-company-roles` | [InvenTree company role flags](0204-inventree-exchange-inventree-company-roles.md) |
| 0205 | `inventree-parameter-details` | [InvenTree parameter details](0205-inventree-exchange-inventree-parameter-details.md) |
| 0206 | `merge-read-count-check` | [Merge read count check](0206-object-identity-merge-read-count-check.md) |
| 0207 | `failed-package-rebuild` | [Failed package rebuild](0207-ingestion-engine-failed-package-rebuild.md) |
| 0208 | `failed-first-load-rebuild` | [Failed first load rebuild](0208-ingestion-engine-failed-first-load-rebuild.md) |
| 0209 | `inventree-gone-observations` | [InvenTree observations that are gone](0209-inventree-exchange-inventree-gone-observations.md) |
| 0210 | `exchange-ledger-history` | [Exchange ledger history](0210-data-interchange-exchange-ledger-history.md) |
| 0211 | `inventree-parameter-templates` | [InvenTree parameter templates](0211-inventree-exchange-inventree-parameter-templates.md) |
| 0212 | `inventree-edited-limits` | [InvenTree edited limits](0212-inventree-exchange-inventree-edited-limits.md) |
| 0213 | Direct request | [Test suite reduction](0213-adhoc-test-suite-reduction.md) |
| 0214 | Direct request | [Test rule for agents](0214-adhoc-test-rule-for-agents.md) |
| 0215 | `set-field-exports` | [Set field exports](0215-data-interchange-set-field-exports.md) |
| 0216 | `empty-page-rebuild` | [Rebuild after a page without valid records](0216-ingestion-engine-empty-page-rebuild.md) |
| 0217 | `unstated-load-order` | [The order of loads that state no record version](0217-ingestion-engine-unstated-load-order.md) |
| 0218 | `stopped-archive-rebuild` | [Rebuild after a stopped rebuild of a whole archive](0218-ingestion-engine-stopped-archive-rebuild.md) |
| 0219 | `inventree-refused-objects` | [InvenTree objects that are refused](0219-inventree-exchange-inventree-refused-objects.md) |
| 0220 | `inventree-partial-edits` | [InvenTree partial edits](0220-inventree-exchange-inventree-partial-edits.md) |
| 0221 | `inventree-moved-observations` | [InvenTree moved observations](0221-inventree-exchange-inventree-moved-observations.md) |
| 0222 | `documented-limits-implementation-audit` | [Documented limits audit](0222-evidence-model-documented-limits-implementation-audit.md) |
| 0223 | `space-row-writer` | [Space row writer](0223-space-elt-space-row-writer.md) |
| 0224 | `space-rows-implementation-audit` | [Space rows audit](0224-space-elt-space-rows-implementation-audit.md) |
| 0225 | `audit-rechecks` | [Rechecks of a group audit](0225-adhoc-audit-rechecks.md) |
| 0226 | Direct request | [Microelectronics MVP priority](0226-adhoc-microelectronics-mvp-priority.md) |
| 0227 | Direct request | [Request check rule for agents](0227-adhoc-request-check-rule.md) |
| 0228 | Direct request | [One data lake on several computers](0228-adhoc-data-lake-on-several-computers.md) |
| 0229 | Direct request | [Topics for periodic review](0229-adhoc-topic-watches.md) |
| 0230 | Direct request | [Waiting lane in the plan status](0230-adhoc-plan-status-waiting-lane.md) |
| 0231 | `microelectronics-source-terms-review` | [Microelectronics source terms review](0231-microelectronics-elt-microelectronics-source-terms-review.md) |
| 0232 | `vendor-search` | [Vendor search page](0232-adhoc-vendor-search.md) |
| 0233 | `open-source-approval-implementation-audit` | [Open source approval audit](0233-microelectronics-elt-open-source-approval-implementation-audit.md) |
| 0234 | `authorize-microelectronics-sources` | [Authorize microelectronics sources](0234-microelectronics-elt-authorize-microelectronics-sources.md) |
| 0235 | Direct request | [Decision on further source access](0235-adhoc-source-access-decisions.md) |
| 0236 | `object-classifications` | [Object classifications](0236-object-identity-object-classifications.md) |
| 0237 | `parameter-version-and-missing-value` | [Parameter version and missing value](0237-part-supply-model-parameter-version-and-missing-value.md) |
| 0238 | Direct request | [Milestone checks](0238-adhoc-milestone-checks.md) |
| 0239 | Direct request | [Post-release rules](0239-adhoc-post-release-rules.md) |

Next unused sequence is `0240`.
