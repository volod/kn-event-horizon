# Current Implementation

KN runs locally through the English `kn` CLI with structured JSON output. PostgreSQL and PostGIS
store the current projections. The [specification](../design/spec.md) defines product intent, the
[forward plan](plan.md) tracks open work and the [closed-research register](future-research.md)
explains when to revisit earlier decisions.

## How data moves

1. A reviewed [source profile](current/source-management.md#reviewed-lifecycle-registry) controls
   admission. The [engine](current/ingestion-engine.md) captures HTTP snapshots, curated
   observations and local packages. A checkpoint advances with its database batch.
2. [Identity matching](current/object-identity.md#match-resolution) links authoritative keys and
   sends uncertain matches for review.
   [Selection policies](current/evidence-model.md#canonical-selection) project claims into facts.
   The [lineage lookup](current/object-identity.md#lineage-lookup) follows a fact back to the
   evidence an audience can see.
3. [Development rebuild](current/data-contracts/rebuild.md) recreates registered tables and restores
   reviewed seeds, committed captures and journaled decisions.
   [Key roles](current/data-contracts/keys.md) distinguish native UUID keys from integrity digests.
   The [model baseline](current/data-contracts/model-baseline.md) checks two rebuilds with fixtures.

## Delivery boundaries

- SATCOM imports preserve the source snapshot. The canonical space and supply tables have fixture
  writers. The planned task `supply-row-writer` maps the first sources into the supply tables, and
  `space-source-celestrak-gp` those into the space tables.
- [Packages](current/data-interchange.md#package-export) export objects, observations and relations.
  KN does not import them, and exchange between KN instances is out of scope before the first
  release. The planned tasks of `data-lake` move the data of one instance between computers.
- [Bilingual acceptance](current/localization.md#bilingual-acceptance) still needs browser evidence
  for dashboards and maps. The [integrated baseline](plan.md#development-model-baseline) and release
  migration are open.

## Documentation shape

Small areas stay as one page. When an area grows, its page becomes a short orientation and index,
and focused topics move under `current/<area>/`. New pages must be linked from their area in the
same change. Write behavior, modules, commands, and durable findings at the narrowest level. The
[records index](records/README.md) lists active evidence and explains how to retrieve older work
from Git.

## Areas

Each page under [`current/`](current/README.md) is listed here with what it owns. The tooling and
documentation checks that came with the template are described in the
[development guide](../guide/development.md).

| Page | Owns |
| --- | --- |
| [Product core](current/product-core.md) | Package, CLI and plan commands |
| [Runtime platform](current/runtime-platform.md) | Compose, roles, database commands and test isolation |
| [Dashboard platform](current/dashboard-platform.md) | Superset service, roles, query limits and interface languages |
| [Localization](current/localization.md) | CLI output, catalogs, formatting and source-language fallback |
| [Data contracts and SATCOM](current/data-contracts.md) | ODCS registry, compiler, keys, migrations, rebuild and snapshot import |
| [Space domain model](current/space-domain.md) | Canonical tables, bands, visibility, coverage and match profiles |
| [Ontology and taxonomy](current/ontology-taxonomy.md) | Reviewed seeds, labels, mappings, publication checks and SKOS export |
| [Evidence model](current/evidence-model.md) | Claims, as-of facts, human verification, review decisions and replay |
| [Object identity](current/object-identity.md) | Lifecycle, matching, calibration, partial updates, journal and lineage |
| [Part and supply model](current/part-supply-model.md) | Vendor coverage, typed rows, comparison policies, offers and licence findings |
| [Microelectronics domain](current/microelectronics-domain.md) | Source dossiers, proposed routes, decision sheet and watch topics |
| [Vendor search](current/vendor-search.md) | Local page that opens vendor searches and compares noted values |
| [Source management](current/source-management.md) | Catalogue, onboarding, lifecycle, sampling, status and crawler validation |
| [Ingestion engine](current/ingestion-engine.md) | HTTP and package runs, mapping, quality checks, budgets, checkpoints and replay |
| [Raw archive](current/raw-archive.md) | WARC, blobs, Parquet ledger, verification, retention and recovery |
| [Book sources](current/book-sources.md) | book-ocr packages, span evidence, proposal review, replay and export rights |
| [Data interchange](current/data-interchange.md) | Package export and validation, exchange ledger, journal and receipts |
| [InvenTree exchange](current/inventree-exchange.md) | API profiles, read import, write plans, conflicts, instance access and upgrades |
