# Current Implementation

This index describes behavior available now. For product intent read the
[specification](../design/spec.md); for work that remains read the [forward plan](plan.md). For
research questions that stopped, and what would reopen them, read the
[closed-research register](future-research.md).

## Documentation shape

Small areas stay as one page. When an area grows, its page becomes a short orientation and index,
and focused topics move under `current/<area>/`. New pages must be linked from their area in the same
change. Write behavior, modules, commands, and durable findings at the narrowest level.
[Task records](records/README.md) preserve acceptance evidence.

## Areas

Each page under [`current/`](current/README.md) is listed here with what it owns. The tooling and
documentation checks that came with the template are described in the
[development guide](../guide/development.md).

| Page | Owns |
| --- | --- |
| [Product core](current/product-core.md) | Distribution, `kn` import package, `kn` and `kn-plan` commands, and identity verification |
| [Runtime platform](current/runtime-platform.md) | Compose stack, the PostgreSQL and PostGIS service, `make db-*` targets, schemas, roles, the version manifest, the database integration test harness, and where each kind of test runs |
| [Localization](current/localization.md) | English CLI messages, dashboard and map catalog rules, CLDR formatting and source-text fallback |
| [Data contracts and space example import](current/data-contracts.md) | Pinned ODCS and KN extension lint, editable version 1.0.0 baseline, SQLAlchemy and Alembic governance, offline reference resolution, deterministic DDL/model/dbt artifacts, PostGIS templates, guarded all-schema rebuild and reviewed-seed hook, and lossless SATCOM example import within space |
| [Space domain model](current/space-domain.md) | Canonical `kn.space.model` tables, SATCOM field-ID boundary, coverage and availability vocabularies, IEEE band placement, maturity and visibility tables, space match profiles and mapping extension points |
| [Ontology and taxonomy](current/ontology-taxonomy.md) | Semantic contracts, qualified IDs, source-language labels with explicit fallback, hierarchy and mapping validation, verification evidence, tags and comparison policy definitions, reviewed vocabulary seeds, all-row proposal reconciliation and SKOS Turtle export |
| [Evidence model](current/evidence-model.md) | Claim, evidence, confirmation, alias, translation, relation, canonical fact, selection outcome and review contracts with null rules, deterministic keys, idempotent writes and as-of views; canonical selection through field update policies, origin-aware corroboration and knowledge-time fact projection; typed human verification decisions, trusted actor boundary, registered record and field projections, audience filtering, durable journal, causal conflicts and rebuild replay reports; operator review list/decide/replay, identity match/drift choices and source dispute rates |
| [Object identity](current/object-identity.md) | Identity registry, durable journal and rebuild, lifecycle commands, profile-driven matching, held-out match calibration, reproducible match decisions, partial-update tracking with claim times and set membership, and the rights-filtered lineage lookup |
| [Part and supply model](current/part-supply-model.md) | Fixed vendor information coverage matrix, the registered `supply` storage contract with selection policies, typed object, observation and declaration rows, the attribute dictionary, comparison profiles, offer series freshness labels, supply match profiles, studied channel classifications and licence findings |
| [Source management](current/source-management.md) | Reviewed source catalogue and lifecycle registry, qualified IDs, source listing and status, rank overrides, crawler validation and template, onboarding and fixture checks |
| [Ingestion engine](current/ingestion-engine.md) | Reviewed HTTP snapshots and pagination, curated observations, prefetched packages, offline rebuild from committed captures, configured mapping and quality rules, durable HTTP budgets and rate limits, run health, and transactional checkpoints |
| [Raw archive](current/raw-archive.md) | Atomic WARC 1.1 and blob capture, Parquet fetch ledger and scoped reindex with loss detection, archive-only lookup and replay, offline verification, redaction, limits, tombstones, restore order and known limitations |
| [Book sources](current/book-sources.md) | Verified book-ocr packages, page-and-span evidence and relation review, staged scheme proposals, local blob capture, and replay through source commands and development rebuild |
| [Data interchange](current/data-interchange.md) | Interchange contract `kn.interchange` at version `0.1.0`, contract and counterpart schema diffs, the version-bump gate, deterministic package export of objects, observations and relations, import and validation, the registered exchange ledger `kn.core.interchange`, and the append-only exchange journal with three-way sync and lineage receipts |
| [InvenTree exchange](current/inventree-exchange.md) | `kn inventree probe`, `schema capture` and `diff`, `profile`, `plan` and `apply`, `upgrade-check`, the reviewed API 570 snapshot, the adapter profile with its loss report and drift policy, the read import of an enabled instance profile through `kn source run`, native category and tag import with reviewed analyst crosswalks, the enabled owner `vl-itree` import, the write export of an approved plan, the accepted owner `vl-itree` write of the approved first plan, the owner's local `vl-itree` InvenTree instance from a vl-itree checkout, its write-approved instance profile, the `kn-exchange` account and token, the `make inventree-*` access targets, the local write-access grant, and the instance profile check for a local or separate node |
