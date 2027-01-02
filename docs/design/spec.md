# KN Event Horizon Specification

## Purpose

KN Event Horizon is a domain knowledge aggregator for industrial and technology awareness. It
collects evidence from public or legitimately licensed sources and normalizes it into domain
knowledge models governed by an explicit ontology and taxonomy. It preserves the provenance and
history of every claim. Every real-world object has one durable KN identity. Data about that
object from different sources is matched to it with explained, scored evidence, and its full
lifecycle and partial updates are tracked. Results are available through SQL, bilingual
English/Ukrainian dashboards and time-enabled maps, and read-only Obsidian vault exports.
Knowledge is exchanged with [InvenTree](https://inventree.org/) inventory instances through a
versioned interchange contract that tolerates InvenTree version changes. The first counterpart is
the owner's `vl-itree` instance. The design favors small-team maintenance, agent-assisted
development, and reproducibility.

It is not a general-purpose data lake, an autonomous agent framework, a media archive, a
real-time tracking or operations system, or an inventory, purchasing, or ERP system.

| Domain ID | Scope | Order |
| --- | --- | --- |
| `space` | Launchers, spacecraft, constellations, ground systems, terminals, satellite services, tariffs, coverage, geometric visibility over markets, space weather, product portfolios, programs with a common end result, technology requests, and the industrial ecosystem. Pilot: global SATCOM awareness. | Second: ELT, then dashboards |
| `gdelt` | Selective GDELT media signals for cross-domain discovery. A signal, never a factual authority. | Third |
| `microelectronics` | Low-power sensing, MCU/SoC, FPGA, edge AI, optics, RF, and power electronics. Prospective technology first, product baselines in parallel. | First: an MVP on open sources. Market policy and restricted sources follow later |
| `roboai` | AI and robotics: AI model releases and their lineage, benchmark results under matched settings, robot platforms and components, software and datasets, standards, regulatory categories, and the industrial ecosystem. Availability is kept apart from research and demonstrations. | Fourth |
| `distedge` | SIGINT-related RF sensing and big data on distributed edge devices: SDR and spectrum-monitoring products, edge compute and data platforms, interface standards, spectrum allocations, export-control references, and the industrial ecosystem. Technology awareness only, never signal collection. | Fifth |

Domain detail lives in the [space](domains/space.md), [GDELT](domains/gdelt.md),
[microelectronics](domains/microelectronics.md), [AI and robotics](domains/roboai.md), and
[distributed edge](domains/distedge.md) design pages.

The project is built on a small, production-shaped Python base developed with human and
coding-agent contributors. It makes product intent, forward work, current behavior, and quality
gates explicit enough that a fresh contributor can select and complete work without reconstructing
unwritten process.

The specification is living. A product need discovered during implementation expands this document
through [Extending This Specification](#extending-this-specification). It is not a fixed scope
fence, but behavior that has no specification, boundary, or evaluation is outside the product until
those are declared.

## Design principles

The trust chain is:

```text
domain problem -> bounded capability -> evaluation -> forward task
               -> code and tests -> current-state documentation
```

The product specification answers what and why. The plan answers what remains. Current-state pages
answer what exists. CI checks the joins so completion is a state transition, not a status note.

Product principles:

- **Contract first.** Git-managed ODCS contracts define every stored dataset. Reviewed seed files
  define ontology and taxonomy content. Generated artifacts are reproducible and never edited by
  hand.
- **Evidence over assertion.** Every claim keeps its origin, its original value, and the code that
  produced it. Conflicts are kept and reviewed, never overwritten.
- **Fetch once, transform many.** Source bytes are archived once. Every later transformation reads
  the archive.
- **Unknown is not zero.** A missing value carries a reason, and no default fills it.
- **Identity first.** Each object gets one KN ID that is minted once, never reused, and kept
  through rebuilds. Matching source data to an object is a recorded, scored, reviewable decision.
  It is never a side effect of loading. See [Object identity](#object-identity).
- **Partial is not absent.** Sources declare nothing about completeness. A field a record does not
  mention is "not stated", and absence never clears or deletes anything. KN decides how each
  incoming value updates an object through declared [update policies](#update-policy).
- **Disabled by default.** A source collects nothing until its terms, limits, and permission are
  documented and a maintainer approves it.
- **Bilingual dashboards and maps.** Dashboards and maps work in `en` and `uk`. Facts retain
  their original language and are never duplicated per locale.
- **Versioned at the boundary.** The interchange contract and every adapter for an external system
  are versioned and compatibility-tested from their first task. KN does not control the external
  versions. See [Data interchange](#data-interchange).
- **Versioned storage with a development baseline.** Internal contracts start at `1.0.0`, edited
  in place until release. SQLAlchemy and Alembic support later reviewed evolutions. See
  [Development and release phases](#development-and-release-phases).

## Scope

The repository foundation includes:

- a Python 3.12+ `src` layout with an importable package and CLI;
- locked `uv` dependency management and Make entrypoints;
- deterministic tests, formatting, linting, typing, coverage, complexity, shell, and docs checks;
- GitHub Actions using the same CI entrypoint as local development;
- shared instructions for Codex, Claude Code, Cursor, and Gemini;
- a living capability registry and forward-plan/current-state lifecycle.

The product includes a runtime platform, localization, data contracts, an
ontology and taxonomy model, object identity, a raw archive, an evidence model, a part and supply
model, source management, an ingestion engine, data interchange, InvenTree exchange, and Obsidian
export (the core engine). Across domains, [supplier inquiries](#supplier-inquiries) help an
operator find business contacts and evaluate evidence from responses.
Identity, partial-update tracking, interchange, and compatibility are
initial requirements, not later refinements. After the core comes a
[microelectronics MVP](#microelectronics-mvp) on open sources: ELT, the shared dashboard service,
comparison dashboards and technology questions. Then come space ELT, orchestration, and
space dashboards; then GDELT; then AI and robotics and
distributed edge ELT and dashboards; then sources that need an account or an owner-saved page; then
operations hardening and release readiness. Optional local AI extraction comes last.

Exclusions: no Kubernetes, Kafka, Elasticsearch service, graph server, vector database, distributed agents,
or full GDELT replication. No satellite tasking or operations control. No signal collection: KN
never captures, demodulates, or decodes radio signals, stores communications content, or
identifies, locates, or tracks emitters or devices. No public-facing custom
frontend; a minimal page is justified only where Superset, Kestra, and the CLI cannot meet
an acceptance test. No runtime dependency on a coding agent. No claims of comprehensive coverage or
ownership. No private customer data, private end-user terminal locations, or tracking of people.
No stock control, purchasing, sales, or build management inside KN. No real-time bidirectional
synchronization, and no deletion in a counterpart system. No personal contact data (people's
names, emails, phone numbers) is exchanged. KN can list published organizational channels for
manual inquiries. It never sends messages, submits forms, or reads a mailbox.

Target host: one Linux server with at least 32 GB RAM, 4 TB disk, and an NVIDIA GPU with 16 GB
VRAM used only by optional AI extraction. It runs Docker Engine with Compose v2. CPU is unspecified;
plan for 8-16 logical cores and confirm by measurement.

## Architecture

The [core efficiency study](core-efficiency.md) evaluates bounded compute stages independently
of orchestration and model choice. Contracts and replay fixtures define equivalent behavior
across runtimes. Python remains the supported implementation pending end-to-end evidence.

[Topic investigations](#topic-investigations) connect the domain overview to a decision.
Versioned question profiles in Git select existing domain identities, observations and evidence.
Review decisions go to the domain decision journals and run manifests to the run layout. dbt
projects permitted results into analytics for Superset. The CLI uses the same selection and
explanation rules. A new topic adds a profile and fixtures. New physical quantities or sources go
through the owning domain contracts and normal source onboarding.
[Constraint discovery](#constraint-discovery) keeps reviewed mechanisms, opportunities and
forecasts in Git and computes gaps from the same evidence. [Object dossiers](#object-dossiers)
render the same fields for every watched object of an entity class from one reviewed profile.
Operating know-how enters as curated, condition-bound evidence claims, so rights, withdrawal,
corrections and origin-aware corroboration apply to it unchanged.

```text
 reviewed Git inputs: profiles, watch lists,      durable runtime inputs: raw archive,
 dossier profiles, mechanisms, opportunities,     decision journals, identity log,
 forecasts, curation (including know-how rows)    investigation run manifests
            |                                                 |
            +--> evidence model: claims, know-how claims, rights, withdrawal, origins
                       |  selection at a valid time (explicit revision kind)
          +------------+---------------------------+
          v                                        v
 src/kn/investigations/ (briefs, answers,   src/kn/dossiers/ profile compiler
 discovery: gaps and forecasts; one         -> one SQL projection of typed, keyed rows
 recompute and transition engine)               |                    |
          |                                 kn dossier       dbt materializes the same SQL
 kn investigate briefs, investigation           |                    v
 schema (links, derived status, gaps)       kn lineage / "Why this fact?" -> Superset template
```

```text
 Git (reviewed)                                   Durable runtime inputs
 contracts, interchange contract versions,        $KN_RAW_ARCHIVE_DIR: captures, tombstones
 seeds, match profiles, crawler configs,          $DATA_DIR: decisions, identity, exchange
 adapter profiles, external schema snapshots          ^             |
        |                                             | fetch       | replay
        v                                     approved sources,     |
 kn compiler --> generated DDL and models     InvenTree instances   |
        |                                                           v
        +-----------> PostgreSQL + PostGIS, database `kn` <--- kn engine: parse, map, change set,
                      schemas: system, semantic, identity,     validate, resolve identity, load
                      evidence, supply, interchange,           (CLI; Kestra when scheduled)
                      <domain>, analytics
                               |
          +--------------------+----------------------+-------------------------+
          v                    v                      v                         v
   dbt Core marts      Obsidian export (ZIP)   interchange packages    InvenTree adapter: probe,
          |                                    (versioned contract)    schema diff, profile,
          v                                                            plan, apply, read back
   Superset: en/uk dashboards, maps, read-only SQL Lab                 (vl-itree and others)
```

| Component | Choice | Boundary |
| --- | --- | --- |
| Contracts | ODCS v3, exact minor and JSON Schema checksum pinned; SQLAlchemy and Alembic governance | Validate and export supported artifacts; never silently drop custom extensions |
| Ontology and taxonomy | Reviewed JSON seed files loaded into the `semantic` schema; SKOS Turtle generated with RDFLib | SKOS is an interchange export; typed relation rules live in the meta-model |
| Storage | PostgreSQL with PostGIS, newest major that has an official PostGIS image at pin time; one database `kn` with one schema per domain | ACID, constraints, geometry, time series; no cross-database transactions needed |
| Raw archive | WARC 1.1 (ISO 28500:2017) via `warcio`, or content-addressed blobs; derived Parquet fetch ledger | Committed evidence and versioned capture metadata are the replay inputs |
| Engine | Python 3.12+, HTTPX, parsel, Pydantic, psycopg 3 | Deterministic extract, parse, map, load; one acquisition path for APIs and permitted pages |
| Identity | KN identity registry and append-only identity event log; declared match profiles with Fellegi-Sunter style weights | Deterministic resolution and scoring; no machine-learned matcher without a calibration gate |
| Interchange | KN interchange contract (ODCS, semantic versions from `0.1.0`), JSON Lines packages, schema-diff classifier | Versioned external boundary; never a second internal storage schema |
| InvenTree adapter | Versioned adapter profiles over the InvenTree REST API, selected by the probed API version; the `inventree` Python client is not required | Reads through the engine; writes only by approved, dry-run plans |
| Orchestration | Kestra OSS standalone, Process task runner, own `kestra` metadata database | Schedules, retries, concurrency; introduced with scheduled ingestion |
| Analytics | dbt Core with dbt-postgres in an isolated, pinned tool environment | Reviewed marts, tests, freshness |
| BI | Apache Superset OSS with `en` and `uk` enabled; own `superset` metadata database | Read-only `analytics` access, dashboards, maps, SQL Lab |
| Export | Python Markdown and YAML generator | Read-only, allowlisted Obsidian vault ZIP |
| AI (optional) | `llama.cpp` server with CUDA under a Compose `gpu` profile | Candidate extraction, translation, role mappings and counterexamples only |
| Access | Caddy reverse proxy with TLS and authentication on a private network | No public database, Redis, or inference ports |
| Development | Git, Make, uv, pytest, Ruff, mypy, Docker Compose | English engineering artifacts |

Ready-made extract helpers, such as the dlt REST client and its paginators, may be adopted for HTTP
pagination when they leave original bytes in the raw archive. dlt pipelines that infer or evolve
schemas are not used, because contracts are authoritative.

General crawling frameworks such as Scrapy and Crawlee are not embedded. Each brings its own
scheduler, retry, throttling, robots, cache, and request queue. Those would duplicate the engine's
budget reservations, rate windows, retry classes, address pinning, WARC capture, and replay
digests, and a framework failure would not map onto the standard error codes. Permitted HTML
pages go through the same HTTPX acquisition path. Their parsers use `parsel` selectors, Scrapy's
standalone selector library. Reconsider a framework only if a reviewed source needs a crawl
breadth that bounded discovery cannot serve within its budget.

Production Python lives below `src/kn/`. CLI parsing stays at the boundary and domain logic moves
to focused modules. Local runtime artifacts resolve from `DATA_DIR`. The raw archive and its
fetch index each have a dedicated configured root. Keep runtime artifacts out of source packages.

### Replay and publication boundaries

The fetcher finalizes each permitted archive batch before the loader opens its SQL transaction.
The loader records the archive record IDs and commits the claims and cursor together. After a
crash between these steps, recovery reads the finalized batch and retries the load. An incomplete
archive file cannot advance the cursor. Curation enters at the evidence mapping step with a
reviewed locator. A review decision enters after identity resolution and cites its claim keys.
Identity events (mint, link, merge, split, retire) are appended to the identity log before the SQL
transaction that applies them commits. Replay applies the log before it replays raw records, so
every record resolves to the KN ID it received the first time. An outbound exchange writes its plan
to the exchange ledger before the first counterpart call, and its receipt after read-back. A
crash between the call and the receipt is recovered by reading the counterpart state, never by
blind resending.

At publication, each mart row or exported fact must have supporting evidence permitted for that
audience and use. This covers interchange packages and values written to a counterpart such as
InvenTree. Recompute the selection using eligible evidence. A restricted source cannot
supply the winning value through an unrestricted citation. Rebuild and restore apply the current
rights decisions and the current withdrawal and purge records before opening reader access.

| Domain | Unit of analysis | Fixture that detects a wrong join or count |
| --- | --- | --- |
| Space | Service offering in a market for a stated period and customer segment | Two offers use the same constellation. Count the constellation once and retain both offers. |
| GDELT | Document revision for provenance, story cluster for independent-story counts | Two outlets syndicate one story. Preserve both document locators and count one cluster. |
| Microelectronics | Measurement of a device configuration under a specified condition set | Two measurements share a part number and differ in power boundary. Keep both and rank only within compatible conditions. |
| AI and robotics | Model release (developer, exact name, version) or robot model, and a result under a benchmark version and settings | A base release and its quantized copy report one benchmark under different harness versions. Keep two releases and two results, count the family once, and rank neither result against the other. |
| Distributed edge | Device or software configuration under a stated condition set; spectrum allocation per jurisdiction, range, and effective interval | Two jurisdictions allocate an overlapping range to different services. Keep both allocations with their dates, never merge them into one band record, and tag both with the same derived band. |
| Supply (shared) | Orderable manufacturer part, and a supplier offer of it for a stated date and quantity | Two distributors sell one MPN, in tape-and-reel and cut-tape packaging. Keep one manufacturer part, two orderable variants, and two offers. Count the part once. |
| Interchange | Bound object pair (KN ID and counterpart object) and its field-level sync state | Two InvenTree parts are bound to two KN objects, and the objects are later merged. Report one redirect and one duplicate-binding conflict. Write nothing to either part until the owner resolves it. |

### Repository layout

```text
src/kn/                          core package: cli, compiler, archive, engine, semantic, identity,
                                 supply, interchange, export, i18n
src/kn/interchange/inventree/    InvenTree probe, schema capture, adapter, plan and apply
src/kn/domains/<domain>/         reviewed domain parsers and mapping helpers
contracts/core/                  core ODCS contracts: system, semantic, identity, evidence, supply,
                                 interchange ledger, export
contracts/core/identity/match-profiles/   reviewed match profiles per entity class
contracts/interchange/<version>/ versioned KN interchange contract (ODCS, semantic versions)
src/kn/db/                      Python platform policy and Alembic schema governance
interchange/inventree/schemas/<api-version>/   normalized InvenTree schema snapshots and digests
interchange/inventree/profiles/  adapter profiles, one per supported API version range
interchange/inventree/instances/ instance profiles (non-secret), such as vl-itree.yaml
domains/<domain>/contracts/      domain ODCS contracts
domains/<domain>/seeds/          reviewed seed data; seeds/proposals/ holds the converted workbooks
domains/<domain>/sources/        crawler configurations, one YAML file per source
domains/<domain>/curation/       analyst-curated observation files with evidence; know-how rows
                                 under curation/knowhow/
domains/<domain>/exports/        Obsidian export profiles
domains/<domain>/investigations/ reviewed topic investigation profiles
domains/<domain>/dossiers/       watch lists and dossier profiles per entity class
discovery/mechanisms/            reviewed mechanism cards, independent of domain
discovery/opportunities/         reviewed opportunity definitions with thresholds and next tests
discovery/forecasts/             frozen forecasts and appended outcome assessments
analytics/dbt/                   dbt project with one model folder per domain
analytics/dashboards/            semantic dashboard definitions and generated locale bundles
locales/en/, locales/uk/         message catalogs
deploy/                          Compose files and service configuration
generated/                       compiler output, committed and checked for drift
tests/fixtures/<domain>/<source-id>/   sanitized archive fixtures and expected outputs
```

Runtime data, relative to `$DATA_DIR`:

```text
decisions/<domain>/                  append-only review decision logs (JSON Lines)
identity/                            append-only identity event log (JSON Lines), never rewritten
identity/first-runs/                 runs before a first load, loads that stated nothing, and
                                     archived runs that a rebuild has still to load
exchange/<counterpart>/              append-only exchange ledger: bindings, plans, receipts
exchange/<counterpart>/<run-id>/     dry-run plans, change reports, and loss reports of one run
interchange/<run-id>/                interchange packages (ZIP) and manifests
runs/<run-id>/                       run manifests and redacted quarantine samples
investigations/<run-id>/             regenerated investigation brief artifacts
dossiers/<run-id>/                   rendered dossiers and change logs
exports/<profile>/<run-id>/          Obsidian vault ZIP and manifest
```

Raw storage uses [dedicated roots](#storage-roots).

| Path | Contents |
| --- | --- |
| `$KN_RAW_ARCHIVE_DIR/captures/<domain>/<source-id>/<run-id>/` | Committed batches |
| `$KN_RAW_ARCHIVE_DIR/tombstones/` | Retention and withdrawal records |
| `$KN_RAW_ARCHIVE_DIR/purges/` | Durable archive object removal records |
| `$KN_RAW_ARCHIVE_DIR/claim-withdrawals/` | Claim identities affected by capture withdrawal |
| `$KN_RAW_ARCHIVE_DIR/staging/` | Unpublished inputs and batches |
| `$KN_RAW_INDEX_DIR/` | Rebuildable Parquet fetch ledger |

## Development and release phases

The project has two phases. The switch between them is the
[release readiness](#release-readiness) capability.

**Development phase** (from now until release approval):

- Storage contracts declare version `1.0.0` from their first model. During rapid development this
  version and the single Alembic baseline are updated in place; every edit changes a canonical
  digest, without adding development revisions or backward-compatibility branches.
- SQLAlchemy metadata, strict Elasticsearch mappings, Avro schemas, and validation schemas derive
  from the same ODCS definitions and reviewed `kn.*` metadata. Elasticsearch and Avro outputs are
  portable artifacts; no additional service is introduced.
- Normal deployment checks the installed digest. A changed development contract requires an
  explicit guarded rebuild and backfill from durable inputs. Development test data is disposable.
- At the first release, freeze contract `1.0.0` and the Alembic baseline. Subsequent schema changes
  require new semantic versions and reviewed Python Alembic revisions from contract diffs. Refuse
  destructive or incompatible changes until a reviewed expand/backfill/contract migration exists.
- There are no handwritten SQL deployment files. Development keeps the same governance mechanism
  that release migrations use, without accumulating revisions for provisional models: a rebuild
  drops the KN schemas and runs the same Alembic upgrade.
- The raw archive, Git-managed seeds, curation, dossier, investigation and discovery files,
  decision logs, the identity event log, the exchange ledger and investigation run manifests are
  the durable inputs. The database is a reproducible projection of them.
- Review decisions re-attach after rebuild by deterministic claim keys. A decision that no longer
  matches is reported as orphaned and is never silently dropped.
- KN IDs survive every rebuild because they come from the identity event log, not from load order.
  Rebuild does not merge, split, or retire objects on its own. When current code would group
  records differently from the log, the difference is reported as identity drift and becomes a
  review candidate. A mint during rebuild is logged and reported.
- **Boundary exception.** The development-phase rule covers KN's own storage schemas only. The
  [interchange contract](#data-interchange) has semantic versions, and version `0.1.0` is also
  updated in place until the first release, with no reader of an earlier form.
  External adapter profiles, such as the [InvenTree profiles](#inventree-exchange), each declare the
  counterpart API versions they support. This code is required because counterpart systems change
  versions on their own schedule. Storage versions evolve independently.
- KN keeps no reader, codec, alias or migration of a replaced development format, in the archive,
  journals, ledgers, packages or tables. A format change replaces the code and its fixtures. Once a
  [data lake](#one-data-lake-on-several-computers) holds a capture of a real source, the change also
  converts it once.
- The ontology, taxonomy, and source-catalogue "data migrations" are the idempotent seed loads
  that every rebuild runs, using deterministic identifiers.
- Rebuild is refused in an environment marked as released.

**Release phase** (after release approval):

- Storage contracts stabilize at `1.0.0`, and datasets retain their versions and digests. The
  interchange contract is frozen at `1.0.0`. A later breaking change needs a new major version and a
  reviewed plan for packages of the previous one.
- Schema changes go through reviewed, versioned migrations generated from the contract diff. The
  migration tool is Alembic over contract-generated SQLAlchemy metadata. Release readiness verifies
  its safety on the full model. Destructive changes and incompatible releases are refused by default.
  Renames require stable field IDs and an alias plan, and changes follow
  expand -> backfill -> switch consumers -> contract.
- Seed changes become versioned data migrations.
- Rebuild stays available for disposable environments only.

### Microelectronics MVP

The first milestone of the development phase is a usable microelectronics domain, before any other domain.
An operator explores existing products and technologies in dashboards, asks a new
[technology question](domains/microelectronics.md#technology-questions) without a code change, and follows
each shown value to its archived source. The milestone shows whether KN is useful before the owner spends
effort on accounts, hosting and more domains.

Delivery priorities, in this order:

1. **One early trial, then integrity first.** One approved source goes once from a request to one
   simple dashboard, to show early whether the whole path works. The trial loads into a disposable
   database and keeps the archived response. After it, a change to a stored schema, a key, an
   identity rule or the way archived data is read again comes before the first real load of the
   domain.
2. **Fetch once.** Every permitted page, document and dataset enters the [raw archive](#raw-archive)
   before KN interprets it. A better mapping, a new parser, an experiment and a
   [change of the computer](#one-data-lake-on-several-computers) send no request.
3. **Open sources first.** The MVP uses only the [open sources](#microelectronics-elt) of the domain.
4. **Approvals early and together.** The owner approves, narrows or rejects prepared proposals. One
   decision covers all open sources, and one covers all their samples.
5. **Access last.** Accounts, credentials, owner-saved pages and the target server wait until the owner
   accepts the MVP.

Evaluation:

- Real data of at least one benchmark source, one research source and three manufacturers is loaded from
  approved open sources. Every value leads to an archived capture or a cited document page.
- The domain rebuilds from the archive without a network to identical rows, and a changed mapping reaches
  the facts without a new request.
- The dashboards work in `en` and `uk` and never rank products under different conditions.
- Each technology question of the owner has a cited answer, or a list of the missing evidence and the
  source that could supply it. No question, product or technology is named in code.
- No blocker or major finding of an MVP audit is open.

Negative result: a rejected source or a question without an answer is valid, and the MVP report
names the gap.

## Knowledge integrity rules

These rules bind every capability and every domain.

1. **Entity types stay distinct.** Organization, program, mission, product model, physical asset,
   constellation, service, contract, filing, document, manufacturer part, orderable variant, and
   supplier offer are different classes. Identifiers are qualified strings (namespace plus native
   ID). Resolution uses an exact authoritative key first, then an existing source-qualified link,
   then a scored match over the class's declared identity attributes. An alias is only one more value
   to find candidates by.
   Ambiguous matches go to review. Nothing merges by name alone. Split and merge history is kept.
2. **Relations stay distinct.** Legal ownership, operation, service provision and access,
   registration, launch event versus vehicle versus provider, program membership, partnership
   (MoU or LoI) versus contract or award, and filing versus licence versus deployment are separate
   relation types. Each declares allowed endpoints and minimum evidence in the ontology.
3. **Claim-level provenance.** Every claim records: origin URI, fetch time, fetch ID, native record
   locator, original value, original unit, conditions, normalized value and unit with the
   conversion rule, and the event, published, observed, valid-from, valid-to, and recorded times.
   It also records the parser code digest, the contract digest, the assertion type (declared,
   observed, derived, or reported), the extraction confidence, and the verification state
   (unreviewed, corroborated, verified, disputed, or rejected, as the
   [update policy](#update-policy) defines them).
4. **Origin on all data.** Source-derived rows carry their origin URI and fetch time, directly or
   through a non-null evidence reference. Seed rows carry their file path, SHA-256, sheet, and row.
   Curated observations carry the cited URI, capture time, and curator. Derived and aggregated rows
   carry lineage (model, inputs, window, filter) instead of a fake per-cell citation. Origin URIs
   are stored after credential redaction.
5. **Unknown is not zero.** Each value field holds either a value or a missing reason. No zero
   defaults, no clamping, no truncation. Lack of evidence is not absence of a capability.
6. **Conflicts are reviewed.** Contradictory claims are kept. Canonical selection uses the
   field's [update policy](#update-policy) (source rank, evidence class, data time, conditions),
   not the latest or most repeated value. High-impact facts (ownership, contracts, availability,
   product performance) require primary evidence or human review.
7. **Time semantics are explicit.** Times are UTC `timestamptz` with precision markers, and
   validity intervals are half-open. Effective time is never manufactured from publication time.
   Current views and `as_of(valid_time, knowledge_time)` views are deterministic.
8. **Signals are not facts.** GDELT and other media records are discovery signals. GDELT
   confidence, tone, and Goldstein values are never used as truth probability, and media never
   mutates canonical tables directly.
9. **Examples are fixtures.** Tagging examples, templates, and hypothetical rows from seed
   proposals are test fixtures, never facts.
10. **One fact, many labels.** Locale changes labels only. Canonical codes, identifiers, MPNs, and
    source text are preserved as published.
11. **Identity is durable and explained.** A KN ID is minted once, never reused, and never derived
    from a label. Every link from source data to an object records its method, features, score,
    probability, match-profile digest, and decision. Merged and retired IDs stay resolvable through
    redirects.
12. **Partial is not absent.** Sources do not declare whether a delivery is complete. A field a
    record does not mention is not stated, and a record that stops appearing only stops being
    confirmed. The field's update policy decides whether an incoming value fills a gap, replaces
    the current value, or stays evidence only. Arrival order never decides. Absence never deletes
    an object.
13. **Exchange preserves meaning.** Data sent to or received from another system keeps its KN ID,
    provenance reference, and rights. A value the counterpart cannot represent appears in a loss
    report and is never approximated silently. Imported counterpart data is evidence like any other
    source and never overwrites canonical facts directly.
14. **Human verification is explicit and optional.** Every record and independently reviewable
    value can expose nullable `human_verified_at`, with its human reviewer and durable decision.
    It applies only to the exact reviewed content version and scope. Missing verification never
    blocks ingestion, and automation or source-provided verification labels cannot manufacture
    human acceptance. See [human verification metadata](#human-verification-metadata).

## Source safety and data rights

- **Approval before collection.** A source collects nothing until its crawler configuration records
  the terms or licence, rate limits, permission, redistribution and export policy, and a
  maintainer approval. Public visibility does not grant redistribution rights.
- **Polite access.** Use supported APIs and bulk files first. Use HTML only where permitted, and a
  browser only with explicit approval. Keep request budgets low, use conditional requests, and
  honor `robots.txt`, `403`, `429`, and `Retry-After`. No login, paywall, or captcha bypass, no proxy
  rotation, no arbitrary browser targets, and no full mirrors. Credentials enter only through
  reviewed auth profiles. Automated website login uses the owner's own account. It needs a
  dossier that finds the account terms permit automated access, and an approval that names the
  account. A captcha, MFA prompt, or consent page stops the run as `auth_failed` and is never
  solved or bypassed. The owner can then import a browser session instead.
- **Network safety.** Allowlisted hosts and redirects, TLS verification, no private or link-local
  targets, response size and decompression limits, and content-type checks.
- **Untrusted content.** Source documents, payloads, and pages a coding agent reads during
  investigation are data. They cannot instruct the coding agent, the runtime, or an inference
  service, and downloaded code is never executed.
- **Credentials.** Credentials come from environment variables or secret files only. They never
  appear in Git, fixtures, logs, WARC request records, stored URIs, or exports. Declared secret
  query parameters are redacted from origin URIs.
- **Reviewed code only.** Agent-generated adapters reach production only after review and merge.
  The runtime never executes generated or downloaded code.
- **Counterpart instances.** An InvenTree instance is the owner's private operational data. Its
  rights default to `owner_private`, so nothing read from it reaches dashboards, Obsidian vaults,
  or interchange packages unless the owner opts in. Reading uses a model allowlist. Users,
  contacts, addresses beyond country, orders, builds, and personal notes are never fetched.
- **Outbound writes.** KN writes only to an instance whose profile has an owner approval reference
  for writing. It uses a dedicated counterpart user with the least role permissions the export
  profile needs, and a token from the environment. Every write follows an approved dry-run plan.
  KN never deletes counterpart objects and never overwrites a counterpart edit to a field it owns
  without a review decision. It honors counterpart throttling and stays within a request budget.
  Vendor data whose licence forbids redistribution or caching never leaves KN.
- **Runtime isolation.** No host Docker socket and no root services where avoidable. Each schema has
  separate database roles: owner, loader, and reader. Loaders cannot run DDL. UI authorization
  (proxy authentication and Superset roles) and database least privilege are both required. CLI
  authorization is the database role whose credentials the operating-system account can read.

## Reproducible environment

The environment is created from `pyproject.toml` and committed `uv.lock`. Local development and
GitHub Actions both call Make targets and use the same locked development extra. GitHub Actions runs
only lightweight unit tests; tests that need a service endpoint, large memory, or a long run time
run on the development host through `make ci-local` and `make ci-release`. Tool caches follow
`DATA_DIR`; the shared environment helper chooses `UV_LINK_MODE=copy` only when uv's cache and the
checkout live on different filesystems.

The version manifest `deploy/versions.yaml` declares the host prerequisites, with minimum versions
where they matter, and the tool archives the project downloads. `make bootstrap` (and its alias
`make venv`) syncs the locked environment, checks every prerequisite, and installs each declared
archive under `DATA_DIR/tools/` only when it matches its pinned SHA-512; `make doctor` repeats the
checks without installing.

Boundary: the skeleton controls Python dependencies, declared tool archives, and checks. It does not
install system packages, provision external services, or guarantee reproducibility for undeclared
tools.

Evaluation: a fresh copy reaches `make bootstrap` and `make ci` without manual repair once the
declared host prerequisites exist. A negative result names the missing command, too-old version,
unverified archive, stale lock, unsupported interpreter, or failing gate rather than silently
changing the environment contract.

## Project identity

The `kn-event-horizon` distribution installs the `kn` import package and two commands: `kn`, the
operator command, and `kn-plan`, the plan summary and task brief. The package exposes typed distribution,
import-package, and version metadata. The `kn info` command provides a minimal installed-path smoke
test and the seam where later operator subcommands attach.

Boundary: the command reports identity only. It does not define configuration, service health,
deployment readiness, or product-domain behavior.

Evaluation: package import and CLI tests verify the same identity, while the build target produces
both source and wheel distributions. A negative result retains the minimal identity seam and records
why the proposed product interface is not yet ready.

## Documentation and planning integrity

`AGENTS.md` defines contributor policy. The specification owns product promises, the plan owns
remaining work, and current pages describe available behavior. Task records preserve the work
contract and acceptance evidence after a task leaves the plan.

The closed-research register, `docs/impl/future-research.md`, owns research questions that were
investigated to a decision and then stopped. Each section is headed by the task id the question
carried in the plan and gives the question, the answer with links to its evidence, a reopening
condition, and the directions not to re-run. A reopening condition states what must become true,
such as a measured threshold or a change in available inputs, rather than further effort. When
reopening waits on an authorization or input, an open plan task can own that path and the section
names it. The register is not a backlog, a changelog, or a second copy of the evidence: open work
stays in the plan, available behavior in current pages, and measurements in task records.

An optional `Requires` field declares open task prerequisites across either lane. Plan summaries
skip tasks waiting on these prerequisites and rank the remaining tasks by required status, then
written lane order. Contributors verify external or manual prerequisites from the task.

Boundary. The checks establish structural agreement. Product value, the strength of acceptance
criteria, completion evidence, and external prerequisites require contributor judgment. The
register check sees section headings, parts, and task references. Whether a reopening condition is
a number or a change in the world, and whether a direction is closed by measurement rather than by
budget, stay reviewer judgment. The register is history by design, so the plan's forward-language
check does not apply to it.

Evaluation. Fixtures exercise broken links, unknown capabilities, missing fields, wrong lanes,
invalid order, unknown and cyclic prerequisites, and scheduling across lanes. A malformed plan
fails with actionable diagnostics and the summary withholds scheduling suggestions. A valid plan
can report that every task in a lane is waiting. Register fixtures reject malformed headings,
closed questions that are still open tasks, missing or empty parts, and reopening tasks that are
not open. An empty register and a complete register pass. A research task that closes negative
meets its gate when its record holds the evidence and its register section states what would
reopen the question.

## Product capabilities

Each capability below states its behavior, boundary, evaluation, and valid negative result. The
[capability registry](#capability-registry) orders them.

### Runtime platform

A Compose stack pinned by image tag and digest. The first service is PostgreSQL with PostGIS,
running database `kn` with schemas `system`, `semantic`, `identity`, `evidence`, `supply`,
`interchange`, one schema per domain, and `analytics`. Later services are added by their
capabilities: Kestra (orchestration), Superset and Redis if its profile requires it (space
dashboards), the reverse proxy (operations hardening), the optional inference server (AI
extraction), and a test-only `inventree` profile with pinned InvenTree releases and their own
databases (InvenTree exchange). The test profile never connects to an owner instance. Volumes
live under `DATA_DIR`, services have healthchecks, and services reach each other over internal
networks. The database port is published only on the host loopback address, on a configurable,
non-standard default port, so that another PostgreSQL on the same host keeps the standard port.
Every TCP login needs a password. Secrets come from a local
`.env` or secret files that are never committed. Role bootstrap creates owner, loader, and reader
roles per schema. A version manifest records every pinned image, schema, and tool. Integration
tests run against the Compose database on the development host. GitHub Actions runs no database
test.

Boundary: a single host, not high availability. No Kubernetes and no managed cloud services.

Evaluation: from empty volumes, `make db-up` reaches healthy, and a restart preserves data. The
database answers on the host loopback port only with a password. It does not answer on another
host address or to a container on another Docker network, and no default production password
exists. Integration tests pass on the development host, and the GitHub gate passes without a
database.

Negative result: a version conflict is recorded in the manifest with the compatible fallback chosen.
Floating `latest` tags are never used.

### Localization

Dashboards and map interfaces support English (`en`) and Ukrainian (`uk`). This covers their
controls, errors, statuses, chart titles, legends, tooltips, and descriptions. The `kn` CLI,
administration tools such as Kestra, export boilerplate, and documentation use English.

- Message catalogs with stable keys live in `locales/`. Dashboard and map keys must exist in both
  languages. CLI keys are English only. Machine-readable JSON keeps stable keys and codes.
- Dashboard and map formatting uses CLDR plural rules and locale-aware numbers and dates. Machine
  data uses ISO formats. Times display in UTC by default, with optional `Europe/Kyiv`.
- Vocabulary, entity labels, and text facts retain their exact original text, language tag (or
  `und` when unknown), and source provenance. Optional English or Ukrainian translations carry
  their own provenance and attach to the same fact. Display selects the requested language, then
  English, then the original, and reports the selected language, provenance, and fallback status.
  An original in the requested or fallback language is eligible in that order. Missing
  translations never block ingestion.
- Superset enables `en` and `uk`. Dashboards are generated as locale twins from one semantic
  definition over the same datasets and metrics. The export profile may select a language for
  fact text.
- A Ukrainian technical speaker reviews dashboard and map terminology before release.

Machine translation is optional derived text. The system has no runtime commercial translation
service. See [AI extraction](#ai-extraction).

Evaluation:

- CI checks dashboard and map message parity and English CLI key usage. Plural and formatting
  tests cover both display languages.
- Multilingual fixtures verify requested-language, English, and original fallback, retaining
  original text and translation provenance without mutation.
- CLI goldens cover English help and diagnostics and stable machine output.
- Browser screenshot smoke tests in both languages cover dashboards, filters, and the map.

Negative result: when a pinned Superset `uk` catalog misses critical strings, a pinned overlay
catalog fills them. If that is impossible, the screen is recorded as a release blocker. Core
product UI never falls back to English silently.

### Data contracts

ODCS v3 contracts, with the exact minor version and JSON Schema checksum pinned by the toolchain
task. The official current version at review time was v3.1.0. Contracts define every stored
dataset. KN semantics use ODCS `customProperties` with documented `kn.*` names, validated against
KN extension JSON Schemas. No top-level keys are added to ODCS. The extension families are:

| Extension | Required behavior |
| --- | --- |
| `kn.entityClass`, `kn.relation` | Resolve against the ontology; compile references and endpoint validation |
| `kn.fieldId`, `kn.identity` | Stable logical field identity; external key definition; identity strategy; source record key and version field; the class's identity attributes with their normalizer, comparator, and authority level; the match profile reference |
| `kn.key`, `kn.nestedKeys` | The identity role of a key, digest or identifier column, the registered kinds it accepts, and the recorded reason when a reference has no foreign key; the same for every key inside a canonical JSON column |
| `kn.updatePolicy` | Field update mode, priority criteria order, minimum source rank and evidence class, time basis, value tolerance, freshness threshold, and empty-value handling |
| `kn.interchange` | Interchange exposure, field compatibility class (`stable`, `experimental`, `deprecated`), aliases of renamed fields, and counterpart mapping references |
| `kn.units`, `kn.comparisonProfile` | Original and normalized unit, quantity type, conversion rule, comparison gate |
| `kn.temporalProfile` | Event, published, observed, valid, and recorded times; as-of behavior; null semantics |
| `kn.humanVerification` | Planned shared record/field review target, content version, optional human timestamp and projection coverage |
| `kn.spatialProfile` | Geometry type, SRID 4326, precision and coverage semantics, validity |
| `kn.evidence`, `kn.licensePolicy` | Evidence requirements, assertion type, rights and export restrictions |
| `kn.enumRef`, `kn.vocabularyRefs` | Controlled vocabulary and allowed tag schemes |
| `kn.index`, `kn.partition` | Reviewed physical design intent rendered as generated DDL |
| `kn.i18nKey` | Stable display key resolved through the message catalogs |
| `kn.lineageRefs` | Declared datasets and mappings, not observed runtime lineage |

The [contract workflow](../guide/schema-first-development.md) establishes shared keys and
validates each contract before its writer uses it. Each delivery group tests the registered
subset and its consumer boundary. The integrated `development-model-baseline` gate compiles
and rebuilds the complete set with deterministic fixtures before release approval. Changes
to shared keys, types or meanings require explicit model work and baseline revalidation.

The compiler (`kn contract lint|compile`) validates against a checksum-pinned ODCS schema and closed
KN extensions. It produces canonical digests, SQLAlchemy metadata and generated DDL, strict
Elasticsearch mappings, Avro schemas, JSON Schema validation, Pydantic models, dbt source
definitions, and contract documentation. Compile-time semantic references resolve against a local
reviewed catalog; no network lookup or runtime policy execution occurs during compilation. Decimal
values remain exact; partial dates stay strings with declared precision rather than invented days.
Unsupported types or metadata fail. A reviewed registry lists the deployed storage contracts in
deployment order, starting with the governance contract whose `system.installed_contracts` table
records the version and digest of each. Several contracts may share a KN schema, every table in a KN
schema belongs to a registered contract, and a contract outside the platform schemas is refused
before database access. SQL foreign keys stay within one contract; contracts refer to each other by
stable field IDs and KN IDs, whose integrity the owning engines check. Identifying values follow the
kn-ontology `3.1.0` identifier specification, which KN's [identifier design](identifiers.md) applies
to its stores. A content key is a 16-byte UUIDv8 of a registered kind, derived through kn-ontology's
key module from an explicit recipe that maps each `kn.fieldId` to a canonical member name, and
stored as a native `uuid`. KN registers its kinds in its range, `0x200` to `0x3FF`, and pins the
registry snapshot that derived them. Append-heavy kinds whose recipe already holds a retained,
immutable identifying instant use the day-bucketed layout T, so B-tree inserts and lake files stay
local. KN IDs (UUIDv7, written `kn:<uuid>`) and archive record and fetch IDs (name-based UUIDv5,
never used for precedence) keep their values and are stored as `uuid`. Integrity digests, version
digests, identity digests, and journal hash links are full SHA-256 values stored as 32 bytes.
Source-native identifiers keep their form. Every key column declares its role and accepted kinds.
The compiler checks each key column's kind code, version, and variant, with checks that stay
definite for required and optional columns. It adds a foreign key for each reference within one
contract unless the contract records why its target can be absent. The field's ODCS `physicalType`
selects the native form of its role, `uuid` or `bytea`; a field without one keeps text until its
producers write the native form. An authoritative table is unpartitioned or partitioned on its key
column, so uniqueness stays global. No decision, winner, or grouping depends on a key value.
Exports, journals, packages, and rebuild comparisons use the text forms of these keys. An internal
serial surrogate stays inside one contract, and only where a measured gate admits it. PostgreSQL
deployment is `alembic upgrade head`: Python Alembic revisions over contract-generated SQLAlchemy
metadata, whose environment converges a shared Python role/extension policy on every run. Every
database statement is a SQLAlchemy or Alembic construct; there are no handwritten SQL deployment
scripts, and no SQL text is executed. Generated artifacts, including generated DDL, are review
output and cannot redefine contracts.

SATCOM is the first prefetched source dataset: owner-supplied files from a real space source,
integrated as a data example. More prefetched datasets follow it, and each comes through the same
shared path as any `bulk_file` source, with its own contract and no dataset-specific engine code.
Its package is imported from local storage, as described under
[prefetched datasets](#ingestion-engine).
The initial SATCOM import contract preserves all 28 reference tables, native textual IDs,
composite keys, deferrable references, enums, decimal values, partial dates, claims, source
verification states, formulas and input claim references, aliases, and missing reasons. Source IDs
are scoped to this import and are not canonical KN UUIDs. Package bytes and raw CSV cells remain
immutable evidence; a typed projection does not promote assertions into verified facts. Workbook
formulas and charts remain in the archived workbook and are never silently flattened into facts.
The importer validates the complete package before one transactional load, is idempotent for
identical bytes, rejects conflicting records, and retains multiple source snapshots.

The KN interchange contract in `contracts/interchange/<version>/` is also ODCS. It compiles to
JSON Schema for packages and adapters, and to no DDL. Each interchange field references a storage
field ID. A storage field can change through rebuild without changing the interchange contract,
as long as its mapping is kept.

Boundary: not a general schema registry; no schema editing through a UI or a crawler.
The storage compiler accepts only its table profile and does not compile interchange.
Interchange version `0.1.0` has its own ODCS profile and compiles to JSON Schema only.
Ontology compilation remains separately planned.

Evaluation:

- Valid contracts compile byte-identically twice.
- A missing required field, an unknown extension, or a broken reference fails with an actionable
  diagnostic.
- Generated drift fails CI.
- `kn db rebuild` from empty creates every schema.
- A loader role cannot execute DDL.

Negative result: when the exporter cannot express a required ODCS feature, compilation fails or a
narrow, tested template fills the gap. A contract is never changed to fit a lossy exporter.

### Ontology and taxonomy

The ontology and taxonomy are data held in the `semantic` schema. Core contracts define the
meta-model (see [Data contracts](#data-contracts)), and reviewed seed files supply the content.
Meta-model datasets:

- namespace;
- entity class: domain-qualified, with parent, definition, per-locale labels, and the classes that it
  is disjoint with;
- relation type: allowed source and target classes, cardinality, minimum evidence, inverse label,
  and the common errors it guards against;
- concept scheme: origin (`official`, `kb_normalized`, `kb_extension`, `service_extension`, or
  `native`), publisher, edition, source URI, and verification state;
- concept: code as a string, parent, per-locale labels, and status (`draft`, `active`,
  `deprecated`, or `replaced`, with a replacement);
- concept mapping: `exactMatch`, `closeMatch`, `broadMatch`, `narrowMatch`, `relatedMatch`, or
  analyst crosswalk, with method and evidence;
- entity tag: entity, concept, method, evidence, status, and validity. It is the one relation for
  every [classification](#object-identity) of an object, and an object has any number of them;
- attribute definitions, observation condition sets, comparison profiles, and analyst rubrics
  (used by microelectronics).

How seed content moves:

- The converted workbooks in `domains/<domain>/seeds/proposals/` are inputs to a reviewed import.
  The import writes reviewed seed files in `domains/<domain>/seeds/` and a reconciliation report
  that classifies every proposal row as `accepted`, `duplicate`, `needs_mapping`, or `rejected`,
  with a reason. The report also lists the term IDs added, changed, and removed relative to the
  reviewed seeds, so a removed row never drops an ID unnoticed. A changed proposal always stages
  for review; a scheme whose content changed after its publication review stages `unverified`,
  with its new content digest, until a new comparison.
- Agent-authored proposal sets are inputs on the same terms. The space
  [mission engineering vocabulary](domains/space-engineering.md) and the `roboai` and `distedge`
  proposals have no owner workbook. Their manifests (format `kn.seed-proposal.authored`) record the
  authoring request and task record in place of a workbook digest, and every row keeps its file,
  SHA-256, sheet, and row locator. An authored proposal is never more authoritative than a
  converted one.
- A rights-limited reference work can guide authored vocabulary. The repository then holds only common
  terms, original definitions and section locators, never its text, tables or values. Values that
  change with time come from current sources.
- Owner-provided works and datasets guide the structure of a domain. They are not its final data.
  Each domain separates lasting structure from dated facts, as in the
  [knowledge layers](domains/space-technology.md#knowledge-layers) of the space domain. An older
  value is a lead until a current source confirms it, and it never replaces a newer one.
- A crosswalk between schemes or domains is a reviewed file with a reason per link. It is always an
  analyst crosswalk, never an equivalence. A link to a domain that is not loaded stays pending and
  is not stored as a mapping.
- Every rebuild loads the reviewed seed files with deterministic identifiers.
- Tagging examples and templates become fixtures. Unknown tags proposed by sources become pending
  suggestions, never automatic additions.
- All identifiers are qualified by domain and scheme. The proposals reuse `S01`-`S17` (space),
  `S01`-`S14` (microelectronics), and `S01`-`S13` (GDELT) with different meanings. `APP.*` means
  different things in GDELT and microelectronics. The authored `roboai` and `distedge` proposals
  use distinct local prefixes (`RB.*`, `RT.*`, `RAPP.*`, `RS*`, and `DE.*`, `DT.*`, `DAPP.*`,
  `DS*`) and are qualified the same way.
- Relation names and directions are normalized, with inverse labels. The space proposal mixes
  `operates` with `operated_by`, and `member_of_constellation` with `contains_spacecraft`.
- Official schemes stay `unverified` until checked against the official publication (edition, URI,
  and checksum). These include ESA Generic Product Tree Issue 1 Rev 1, ESA Technology Tree v4.1
  (STM-277), the NASA 2024 Technology Taxonomy, EUSPA EU Space Market Report 2026 segments, ECS
  SRIA 2026, OECD "Chips, nodes and wafers" Figure 9, and the GDELT CAMEO, GKG theme, and GCAM
  lookups. The authored proposals add ISO 8373:2021 robot terms, the IFR robot classes, the EU AI
  Act (Regulation (EU) 2024/1689) and Machinery Regulation (EU) 2023/1230 categories, the ITU Radio
  Regulations band nomenclature, and the IEEE Std 521-2019 radar letter bands.
- The OECD Figure 9 categories have a separate official scheme, with internal KN identifiers
  explicitly distinguished from source notations. The existing mixed product tree keeps its IDs
  and normalized origin. Reviewed crosswalks cite checksum-pinned publication and mapping-decision
  artifacts; unsupported equivalence and non-chip matches are never inferred.
- Analyst extensions are never presented as official. The GDELT and some space schemes in the
  proposals are explicit subsets, never complete dictionaries.
- Labels follow the [localization](#localization) data rules: each label carries the language of
  its text. Proposal labels are English; a `uk` label exists only as a reviewed translation, and
  display and exports fall back from `uk` to `en` and report the fallback. A definition is a
  definition or absent; proposal columns stay in provenance and the reconciliation.
- A drift check re-fetches the pinned publications on request and reports any whose bytes no
  longer match their recorded checksum. A drifted publication keeps its reviewed state, marked
  as drifted, until a new comparison; nothing is re-verified automatically.

SKOS Turtle export per scheme (`ConceptScheme`, `Concept`, `prefLabel` with language tags,
`altLabel`, `broader`/`narrower`, `notation`, `definition`, and mappings) is generated for
interchange. SKOS cannot enforce typed relations, so the meta-model enforces them.

Validation: unique identifiers; one preferred label per language per scheme; no cycles in a primary
hierarchy; parents exist; mappings don't conflict; relation endpoints exist; deprecated concepts
stay resolvable. A lifecycle report lists every deprecated or replaced concept that is still in use
(child concepts, mappings, entity tags, replacement links, and records of other engines such as
claims) with the end of its replacement chain. A content change is a reviewed edit to a seed file
followed by a rebuild (development) or a data migration (release).

Boundary: no OWL reasoning, and no taxonomy editing in a UI. The structural rules (see
Validation) are enforced in code, not by SKOS.

Evaluation:

- Importing every converted and authored proposal set classifies every row, and a
  changed proposal reports its added, changed, and removed term IDs.
- Identifiers are identical across runs.
- A deprecated or replaced concept in use is reported with each use and its successor.
- Fixtures with a cycle, a missing parent, a duplicate label, an identifier collision, or an
  unknown relation endpoint are rejected.
- The SKOS export parses with RDFLib and round-trips its labels.

Negative result: unmappable rows stay `needs_mapping`. A scheme whose official source cannot be
verified stays `unverified` and is labeled so in every interface.

### Object identity

Object identity is the core data model, and every other capability builds on it. Every real-world
object has one KN ID. Data about that object from any source, curated file, or counterpart system
is matched to that ID through recorded, scored decisions. The object's identity lifecycle and
every partial update of its data are tracked from the first load.

The `identity` schema holds:

- **object**: KN ID (a UUIDv7 minted on first sight, displayed as `kn:<uuid>`), identity lifecycle
  state, mint event, and current redirect;
- **object class**: one row for each entity class of an object and each source record that states it,
  with evidence and validity;
- **identifier**: namespace and native ID, issuing authority, authority level, validity interval,
  and evidence. The authority levels are `authoritative`, `source_qualified`, and `weak`.
  Examples: an LEI, a NORAD ID, or a legal manufacturer plus exact MPN (authoritative);
  `inventree:vl-itree:part:42` or a distributor product ID (source-qualified); a SKU without its
  supplier, or a name (weak);
- **identity attribute**: the original value, normalized value, and evidence of each attribute
  that the class's match profile declares. For a manufacturer part these are the resolved legal
  manufacturer, the exact and normalized MPN, the package code, the packaging suffix, and the GTIN.
  For an organization they are the LEI, tax ID, registrable web domain, normalized legal name, and
  country;
- **source record**: a source-qualified record key, its versions with content and per-field
  hashes, its `last_seen` time, and its link to an object;
- **link**: the method (`authoritative_key`, `existing_link`, `scored_match`, `review_decision`,
  or `minted`), score, probability, match-profile digest, and decision reference;
- **match record**: the candidate set, the feature values, each comparator outcome and weight, the
  total score and probability, and the decision;
- **lifecycle event**: `minted`, `linked`, `unlinked`, `merged`, `split`, `reclassified`,
  `retired`, or `restored`, with its actor (engine or reviewer), reason, evidence, and time.

The identity event log in `$DATA_DIR/identity/` is append-only and is a durable input. The tables
are its projection. Rebuild applies the log before it replays raw records.

**Lifecycle.** Identity lifecycle is about the record of an object, and it is separate from the
object's real-world lifecycle. Announced, active, NRND, end-of-life, launched, and decommissioned
are claims with evidence, not identity states. The identity states are:

| State | Entered by | Rules |
| --- | --- | --- |
| `active` | `minted`, `restored` | Accepts links, claims, and bindings |
| `merged` | `merged` into an active object without a disjoint class | Terminal; redirects to the survivor; its links and claims move with lineage |
| `split` | `split` into two or more active objects | Terminal; each link and claim moves to exactly one successor; a lookup by the old ID returns the successors for review |
| `retired` | `retired` (created in error, or the source asserts non-existence) | Still resolvable; no new links without `restored` |

Merges, splits, reclassifications, and restorations are review decisions. Two objects that share one
authoritative identifier go to review too. Redirect chains resolve in one step. KN IDs are never
reused or derived from labels.

**Entity classes.** An object has one or more entity classes, without a limit on their number. They
are a one-to-many relation of the object: each row holds the class, the source record that states it,
its evidence and its validity. The first record gives the object its first class, and every class has
the same rank. A new class is a reviewed ontology row and needs no code change. A class that is added
or ended never changes the KN ID, and it never removes another class.

**Classifications.** An object has any number of classifications, also as a one-to-many relation. A
classification says what the object is from one point of view, so one legal entity can be a
manufacturer, a publisher and a finance company at the same time. Each is an entity tag: the object,
a concept of a reviewed scheme, the source, the evidence and the validity. All domains use this one
relation, and no contract holds a fixed list of roles. A new kind of classification is a scheme, and
a new value is a concept: both are vocabulary rows. A source that stops or withdraws one
classification changes only that one.

**Routing by class.** The mapping of a source states the entity class of each record. That class, and
not the object, routes the record:

| Step | The class of the record selects |
| --- | --- |
| Matching | The match profile, and the objects that a score can compare: those that have the class |
| Loading | The contract fields that the record can state. Each field belongs to a class, so the facts of several classes stand side by side on one object |
| Exchange | The counterpart resource. An object has at most one binding for each resource of a counterpart |
| Reading | The dossier, dashboard or export profile. An object appears under each of its classes with one KN ID |

A record finds its object by an authoritative identifier or by its existing link, whatever classes the
object has. When the object lacks the class of the record, KN adds the class with the evidence of the
record and loads it. This needs no review and creates no second object. The ontology can declare two
classes as disjoint, such as an organization and a manufacturer part. A record that would give one
object two disjoint classes goes to review, and a merge that would do so is refused.

**Reclassification.** A `reclassified` event adds a class to an object, ends one, or does both. The KN
ID, the links and the claims stay. A later record that still states the ended class loads, and the
object then has that class again beside the others. It is neither left out nor a conflict.

**Effects of a change.** A reviewed change settles everything that depends on the object in its own
transaction, so the stored data equals that of a rebuild. An interrupted change leaves the old data,
and the next identity write finishes it. The work covers the changed objects, the objects that
redirect to the same successors, and the objects that name one of them.

| Dependent | Merge | Split | Reclassification | Retirement and restoration |
| --- | --- | --- | --- | --- |
| Entity classes and classifications | The survivor has those of both, each once | Each successor gets those that its links state | The class is added or ended. Classifications are unchanged | Unchanged |
| Claims | Keep their recorded KN ID and count for the survivor | Count for the successor that got the link of their record, or the parent link that their version names. Without one, the latest link that names a successor decides, also after it has ended. A link that ended before the split does not count | Unchanged | Unchanged |
| Facts and selection outcomes | Selected again for the survivor from the claims of both | Selected again for each successor | Unchanged. The facts of an ended class stay readable as history | Unchanged. The facts of a retired object stay readable |
| Values that name the object | Read as the survivor, and the facts that hold them are selected again | Name the split object, because nothing says which successor is meant | Unchanged | Unchanged |
| Record links, identifiers and attributes | Move to the survivor | Each moves to its assigned successor | Unchanged | Retirement closes the links. A restoration does not open them again |
| Later records of a source | Load for the survivor | Load for the successor that got the link of the record. Without a link a person chooses the successor, which then also gets the earlier claims of the record | Load for the object. A class that the object lacks is added | The record of a retired object stays out of the load, which reports it, and the other records load. After the restoration the next load links the record again, also from an unchanged page |
| Unanswered review items of a selection | Replaced by those of the survivor | Replaced by those of the successors | Unchanged | Unchanged |
| Decisions between claims | Stay in force, because they name claims and those do not change. The item that a decision answered stays with it. A name that nobody compared opens a new item | As for a merge | Unchanged | Unchanged |
| InvenTree bindings | An unbound survivor takes them over. When both objects are bound, the binding of the merged object is `redirected` and one `duplicate_binding` conflict names both counterpart objects | Move to the successor that holds the imported record. Without one, the binding closes with a `review` conflict | Stay with the object. The binding of a resource whose class ended closes with a `review` conflict, and opens again when a record states the class | Unchanged, so a restored object keeps its counterpart |
| Open conflicts of an exchange | Keep their item, and the next plan opens no second one about the same values. A decision still applies to the counterpart value | As for a merge | Unchanged | Unchanged |
| Export plans | A plan made before the change is refused. A new plan writes nothing about an object with an open conflict of its binding | As for a merge | A plan made before the change is refused, because the class selects the resources | A new plan leaves out a retired object, and a stored plan that names it is refused |
| Package export | Each object keeps the claims that were recorded about it. The merged object states its state and the survivor | As for a merge, with every successor | The object states each of its classes with its validity | States the current state |

A version of a fragment records the link of its parent, so a claim always has a link that a split
assigns. When a version names neither its own link nor a parent link, its claims belong to no
successor: lineage reports `claim_successor_missing`, and no fact uses them. No tracked delivery
writes such a version. Aliases, relation assertions and the `supply` tables have no production
writer, so an identity change has no effect on them.

**Matching.** Each entity class has a reviewed match profile in
`contracts/core/identity/match-profiles/`. A profile declares blocking keys and identity
attributes. Each attribute has a normalizer and a comparator (exact, normalized exact, graded
string similarity, numeric tolerance, date window, or set overlap). Each comparator's agreement
levels carry m and u probabilities in the Fellegi-Sunter sense. The profile also declares a prior,
a review threshold, a link threshold, and the attributes that discriminate. Resolution runs in
order:

1. An exact authoritative identifier links, whatever classes the object has.
2. A record already linked through its source-qualified key keeps that link, also when it states another
   class than before.
3. A scored match computes the summed log-likelihood weight and the posterior probability for
   each blocked candidate. It auto-links only when all of these hold: the probability reaches the
   link threshold, a discriminating attribute agrees and none disagrees, one candidate leads all
   others by the declared margin, and the profile is `calibrated`. A probability between the
   thresholds, or two close candidates, opens a review item. A lower probability mints a new
   object.

An alias or a brand is a value that finds candidates for a score. It never links by itself, and no
source names a KN ID as an alias.

Profile validation rejects a profile whose link threshold can be reached by name or description
similarity alone. Until a class's profile passes calibration, every scored match goes to review.
Calibration uses held-out ground truth: pairs proven by authoritative identifiers, with those
identifiers masked during evaluation, plus reviewer decisions. It reports precision and recall at
both thresholds and the calibration error per probability band. A profile becomes `calibrated`
when precision at the link threshold is at least 0.99 on at least 200 held-out positive pairs. The
owner may change this gate in this section.

**Partial-update tracking.** Sources declare nothing about how complete a delivery is, so KN never
infers clearing or deletion from absence. The crawler configuration mapping names each source's
record key and, when the source supplies one, its version or `updated` field. Versions of one
record are ordered by that field, or by fetch time otherwise. For each mapped record the engine
compares every field with the record's previous version:

| Change | Effect on claims |
| --- | --- |
| `added`, `changed` | New claim superseding this record's previous claim for the field |
| `unchanged` | Confirmation of the existing claim with the new observed time; no new claim |
| `emptied` | New claim with missing reason `source_empty`; it changes the object only as its update policy allows |
| `not_stated` | No effect |
| `outdated` | No effect: the version arrived late, and its value cannot be placed before a newer one |

Each record has a `last_seen` time. A record that stops appearing keeps its claims. Those claims
stop being confirmed and age against each field's freshness threshold, and the object is never
deleted. An older version that arrives after a newer one gets the claims that it has in an arrival in
order, at the same place between its neighbors, so the values of an object do not depend on the arrival
order at any valid time. The older version does not become current for a field that a newer one states.
A late version that states the same value as a neighbor confirms the claim of that value. When newer
versions repeated the value before the late one, or left a field or set member empty that had no value
before, they state their reading again after the late claim, each with its own evidence. The identity
journal keeps the evidence of each empty statement for this. Only two cases leave a late value without
a claim: a late set before a newer version that states the field as one value, and a field whose repeated
value lost its evidence in a withdrawal. Where the source names no version, a page that is seen again
holds at that later time too, and a late page between the two does not become current.

A fragment that carries only a weak key, such as a price break with a SKU, resolves through its
record's existing link or its parent record.
Weak keys alone never drive scored matching. Each change set records its record version, fetch ID,
archive record ID, and code digest. The change set decides which claims exist. The
[update policy](#update-policy) decides the object's current value for each field.

**Lineage.** `kn lineage <kn-id|qualified-identifier> [--field <field-id>]` returns the identity
history, the identifiers, every link with its match record, the record versions and change sets, the
claims, the selected canonical fact, and any outbound exchange receipts. It is the identity half of
"Why this fact?". An audience without the rights to a record sees no claim, attribute or feature
value of it, and withheld rows are counted. The key of the record and its archive ID stay visible to
every audience as references. An identity command that changes state writes a review decision and
the identity event that cites it.

Boundary: no object with two disjoint classes, no scored match between classes, and no matching of
people. No golden record overwrites
canonical facts, which still come from [fact selection](#evidence-model). No learned matcher
without the calibration gate.

Evaluation:

- Two rebuilds, and a rebuild after dropping the database, produce identical KN IDs, links,
  lifecycle states, and redirects.
- Fixtures cover one MPN from two manufacturers (two objects), packaging variants (distinct
  orderables), a renamed organization with a stable LEI (one object), name-only similarity
  (never auto-links), and permuted input order (the same objects and decision counts; only which
  of two similar records waits for review can change).
- A merge and then a split restores links deterministically with history. A merge of two
  objects with disjoint classes is refused, and a merge of two other classes keeps both. A redirect
  chain resolves in one step.
- One object gets a second and a third class, and several classifications, from different sources. It
  keeps one KN ID, shows each with its evidence, and appears under each class. A record that states an
  ended class loads. Every order of arrival gives the same classes, and a new class or classification
  needs only a vocabulary row.
- Partial-update fixtures cover a price-only record, an emptied field, a field a record omits, a
  record that stops appearing, an identical re-delivery, and three partial versions in every order of
  arrival, also with an emptied field and a merged object.
- A match record reproduces its score and probability from its stored features and profile.
- Each calibrated class has a report with precision and recall at both thresholds.

Negative result: a class whose profile cannot reach the precision gate stays review-only for
scored matches, and exact authoritative keys still link. A source with no stable record key
cannot be change-tracked. Each of its records is new evidence, and identity resolution alone links
it.

### Raw archive

#### Storage roots

Set `KN_RAW_ARCHIVE_DIR` for commands that read or write the durable local archive. Set
`KN_RAW_INDEX_DIR` to a distinct directory for publishing and querying the derived fetch index.
Configure the roots in `.env` or the process environment. Resolve relative paths from the project
root. Both roots require explicit configuration when used and have no `DATA_DIR` fallback.
Archive-only capture, verification and replay can run with the index root unset. A command that
requires a missing root reports the variable before accessing storage or fetching any source.
Archive locators stay relative to the archive root so a restore can use a different mount.

#### Capture and commit

Store approved HTTP captures in WARC 1.1 (ISO 28500:2017) via `warcio`, with one gzip member per
record. A request record holds redacted request metadata. A response record holds status, redacted
headers and the exact retained body bytes before HTTP content decoding. Redact credentials from URIs
and headers before persistence. The source approval must permit retention of the body as captured.
Use resource records for permitted curated evidence and manual files that fit the WARC limits.
Use the applicable standard WARC target URI, date, record ID and digest fields. An identical
response for the same request may use a standard `revisit` that resolves to a permitted retained
response. Reuse requires compatible access, expiry and deletion obligations for both captures.
KN also records the SHA-256 of each retained payload.

For large files, existing compressed packages or payloads that need independent physical deletion,
the reviewed crawler declares `raw.format: blob` and records the reason in the source investigation.
Stream these payloads to content-addressed files with SHA-256 and size verification. Isolate blob
storage where captures have independent deletion obligations. Keep archive record and fetch IDs
stable and independent of file paths, compression offsets, table snapshots and metadata schema
versions.

Each source run uses `captures/<domain>/<source-id>/<run-id>/` under the archive root. Publish
bounded batches before parsing or advancing a checkpoint. Each batch contains its WARC segments
or blobs and a versioned commit manifest with their relative paths, sizes and SHA-256 digests, the
batch time range, and locators for each capture and its metadata. Stage outside the visible batch
namespace on the same filesystem, sync files and directory metadata, atomically publish the batch
directory, and sync its parent. Readers discover committed manifests only. A retry after archive
commit reuses the committed batch with the same ID. Writers for different sources can publish
independently. Stream large payloads within the approved limits and bound the size of WARC segments.

#### Capture schema and fetch ledger

Capture metadata has an explicit KN schema version. Use a JSON metadata record linked to its WARC
capture, or a JSON descriptor in the committed blob batch. Store the archive record ID, fetch ID,
run, domain, source, redacted origin URI, UTC fetch time, status and MIME type where applicable,
payload SHA-256 and byte count, crawler configuration digest and code digest. Keep the metadata
needed to interpret it documented. Readers accept the current version and reject every other. Replay
source payloads using the current parser and data contracts. Native schema evolution needs no
archive rewrite.

`kn raw reindex` derives the Parquet fetch ledger under `$KN_RAW_INDEX_DIR` from committed
batches and tombstones. The ledger has a versioned logical schema and includes an archive locator
(backend, relative path, and offset and length for WARC) for each retrievable record. Stage index
updates on the index filesystem, publish them atomically, and expose the committed input coverage
of each published view.
Support bounded reads and rebuilds by domain, source and time range. Reindex uses the manifest
locators to read capture metadata directly without decompressing unrelated bodies. Archive-only
replay must work after the ledger is lost. A record lookup outside the index coverage uses the
committed archive. `kn raw verify` verifies manifests, archive objects, record digests and revisit
references. Resolve evidence and run replay through the archive interface using stable IDs.

Retention follows the source policy. Persist tombstones with affected record IDs, payload hashes,
reason and removed object references before deleting bytes. Apply them to reads, reindex, replay and
restores, and mark dependent claims `evidence_tombstoned`. Include affected revisits when their
target becomes unavailable. Keep immutable segments within a common retention and access scope.
Purge a segment or blob only when no retained capture still depends on it. Reindex must distinguish
a tombstoned removal from lost or corrupt evidence.

A withdrawal covers its own capture, or the source while a source rule is in force. The same content
in a new permitted capture is new evidence with its own keys. Purged content is the exception: it
stays out, and each run reports it, until a rule of the reviewed retention policy readmits its purge
scope from a stated date. The retention sweep is the only way to withdraw a capture. It keeps the
identity and place of each claim that cites it, and is refused while the database does not know
those claims.

#### Use without a new fetch

The archive is the raw data layer of KN. An operator can list captures by domain, source, time and media
type, and export chosen captures with their metadata to a working directory. Both are read-only. An
export keeps the rights of its source and never enters Git, a dashboard or a package. Withdrawn captures
are left out. The [ingestion engine](#ingestion-engine) reads retained captures again under a changed
mapping or parser.

#### One data lake on several computers

The data lake is what a rebuild needs and nobody can make again for free: the raw archive, and under
`$DATA_DIR` the identity event log with its first runs, the review decisions, the exchange ledger
and the investigation run manifests. These parts belong together. The archive alone gives every
object a new KN ID and loses the decisions. Everything else has another home:

| Data | Home |
| --- | --- |
| Mappings, curation, seeds, contracts, dashboard definitions | Git. A copy of the lake never brings them |
| Database, fetch ledger, analytics tables, reports | Derived. Built again and never copied |
| Secrets and `.env` | Stay on their computer |

A data lake has an ID and can have copies: on a computer, on an external disk and on a server. Work
moves from one computer to the next, so normally one copy is only older than the other. Two commands
cover this:

- **Status** changes nothing. It compares the checkout with the installed environment, the database,
  the local lake and the configured copy. It names what is missing, outdated or ahead, and the one
  command that repairs it. The start of a plan task shows its result only when something needs an
  action.
- **Sync** gives the local lake and the copy the same content and then brings the database up to
  date. It never sends a request to a source. It removes only what a retention rule has withdrawn.

Missing data comes back in this order: a rebuild from the local lake, then the copy, then a new
fetch. The fetch is the last choice and an operator starts it, because it spends the request budget
and cannot bring back what the source no longer shows. Status names the source runs for it.

Each kind of data has one rule when two copies join:

| Data | Rule |
| --- | --- |
| Captures | All are kept, and none is changed. One name with two contents stops the sync and is reported |
| The same content, fetched on two computers | Both captures stay, and the facts exist once |
| A newer state of a source | The newest state is current and the earlier one is history, by the time of the source or the fetch, not by the time of the copy |
| Withdrawn and purged captures | The removal always wins, also over a later copy. Removed content never comes back from a disk |
| Review decisions | All are kept. For one item the latest decision is in force, and the report names each item that both sides decided |
| KN IDs | One ID per object. An ID that only one side gave stays readable and leads to the object |
| Facts, and the order of loads | Never joined. They are computed from the rows above |

**Histories that parted.** When both sides loaded data after their last common event, the identity
log of the copy leads, because other computers took theirs from it. KN replays the captures of this
computer onto it, each at its own time, and then applies its decisions. It never joins two identity
logs line by line, and it never joins two databases.

**A server.** The lake of a released instance leads, and the instance never rebuilds from a sync: new
captures and decisions load into the running database. A computer gets only what its user may read.
Dashboards follow the database, and their definitions come from Git.

**Protected formats.** From the first capture of a real source, a format change of the archive or a
journal comes with a conversion that every copy runs once. The code for it leaves the repository
after that. Until then a reader refuses the other version and names the conversion.

Boundary: no work on two copies at the same time as a normal way of working, no background service,
no join of two lakes with different IDs, and no exchange of [packages](#data-interchange).

Evaluation:

- On an empty computer, sync from a copy gives the rows, KN IDs and decisions of the first computer with
  zero requests. Work there and a sync back give the same on the first one.
- Histories that parted give the same facts in both directions. No capture, decision or KN ID is
  missing, no fact exists twice, and a second sync changes nothing.
- A withdrawn capture on an older copy stays withdrawn and leaves that copy.
- An interrupted sync, a full disk and a removed disk leave both sides readable, and a repeat
  completes it.
- A copy works on the common file systems of external disks.
- A sync refuses to rebuild while the database holds data that the lake lacks.

Negative result: two exchange ledgers that both grew for one counterpart are not joined. The report names
them, and a person decides.

#### Scale and evaluation

The initial archive is local filesystem storage. Parquet is the initial metadata projection.
Consider an Iceberg metadata table when measured file planning, index query or recovery time exceeds
an agreed budget, or the deployment requires concurrent commits from independent hosts to a shared
metadata table. Compare partitioned Parquet with Iceberg on the measured workload, including catalog
recovery, compaction and snapshot expiry. Populate any new index from the committed archive and
compare logical rows and record resolution before switching readers. Large payload volume can also
justify moving immutable objects to object storage with an equivalent commit manifest contract.
Measure those storage and restore requirements independently. See the
[storage design review](../impl/records/0054-adhoc-raw-archive-storage-design.md).

Boundary: no replay UI, shared catalog or object-store implementation in the initial archive.
Retain only approved inputs, including selected bulk files. Commit sanitized archive fixtures under
`tests/fixtures/`.

Evaluation:

- WARC and blob round trips preserve exact retained bytes and SHA-256 digests.
- Missing roots fail before use. A restored archive at a different path replays with the same IDs,
  and reindex writes to the separately configured index root.
- A killed writer leaves no partial committed batch. Concurrent source writes and retries leave
  complete batches without duplicate fetch IDs.
- A reader accepts capture metadata of the current version and refuses every other version before it
  changes anything.
- Losing the ledger and rebuilding it reproduces the same logical rows and replay order.
- Redaction keeps credentials out of archives, ledgers and diagnostics.
- Revisit resolution and tombstones still agree after reindex and restore.
- Verification rejects unexpected missing objects, truncated records and digest mismatches.
- A listing is the same with and without the ledger, and exported bytes match their digests.

### Evidence model

Core and domain contracts define the datasets below. Objects, identifiers, identity attributes, and
links come from the [identity registry](#object-identity), and every claim refers to a KN ID.

- alias (language and normalized key; not unique), as a weak identifier of an object;
- claim: immutable, holding the [integrity-rule](#knowledge-integrity-rules) fields plus
  `supersedes`, the claim that a late value `precedes`, the source record version, and the change
  kind that produced it;
- claim confirmation: a re-observation of an unchanged value, with its observed time and fetch ID.
  Where the newest observation wins, a claim ranks by its newest confirmation. Where the first value
  holds, it ranks by its first observation, so a repeat changes nothing;
- evidence: fetch ID, origin URI, fetch time, locator (JSON pointer, row, page, or offset), excerpt
  only when licensed, rights, and code and contract digests;
- relation assertion: subject, relation type, object, qualifiers, validity interval, evidence, and
  review state, with no active duplicates;
- canonical fact: the selected claim, the policy that selected it, and its intervals, held as a
  projection;
- review item: candidates, conflicts, and quarantine, with append-only decisions recording
  reviewer, reason, and time.
- human verification decision: typed record/field target and content version, verification purpose,
  authenticated human reviewer, performed and recorded times, outcome and reason; a shared nullable
  timestamp projection over all registered data, independent of source verification labels.

Domain tables extend entity with strictly typed attributes for frequently queried facts. Each
selected value links to a claim. Condition-dependent metrics use bounded observation tables keyed
by approved field IDs and condition sets, not a generic entity-attribute-value store.

Claim keys are deterministic, so re-running the same raw record with the same code creates no
duplicates. Fact selection follows [rule 6](#knowledge-integrity-rules) through the
[update policy](#update-policy), and unresolved fields stay null or conflicted with a reason.
Each decision submitted through `kn review list|decide` is appended to the decision log and replayed
by rebuild.

In the first release, an analyst can open "Why this fact?" from a canonical value in any domain
dashboard. The view preserves the dashboard snapshot and shows the selected value and unit, the
selection rule and reason, supporting source and locator, permitted competing claims, and the
applicable review decision. For unresolved fields it shows the conflict or missing-data reason.
Both locales read the same rights-filtered analytics projection as the displayed fact.
Human verification shows its optional time, reviewer, scope/version and decision independently
of observation dates or source verification labels, including unreviewed and stale states.

Boundary: no automatic truth from repetition or media volume. Cross-domain links between separate
entities are reviewed candidates, never merges.

Evaluation:

- Fixtures distinguish organization, model, spacecraft, constellation, program, and service.
- Two aliases resolve to one entity only with evidence.
- A contradictory ownership claim is kept, not merged.
- Event, observation, and effective times stay separate.
- A provenance lookup returns the native locator, origin URI, fetch time, code digest, and contract
  digest.
- A rerun creates no duplicates, and decisions survive a rebuild.
- Human verification covers every registered dataset, including semantic and prefetched data,
  with null defaults, independent record/field scope, version invalidation, reviewer provenance
  and durable replay. Source assertions and automated checks never create a human timestamp.

Negative result: a field with no defensible selection policy stays conflicted with its reason
recorded. The model never picks a winner arbitrarily.

#### Selection at a valid time

Claim reads and canonical selection accept an explicit valid time. Fact projection, its
one-current-version index and current-view readers keep the latest-recorded view without a valid
time. A consumer that compares values over time, such as a topic investigation brief, passes its
decision date as the valid time.

1. **Eligibility.** At an explicit valid time a claim is eligible only if its own validity covers
   that time. The filter runs before ranking, so a future-effective claim from any source cannot
   win before its `valid_from`.
2. **Revision kind.** Each successor declares `revision_kind`: `correction` or `scheduled`. The
   mapping rule, the curated row or a review decision sets it; dates alone never decide it. An
   unknown kind means `correction`.
3. **Correction and scheduled change.** A `correction` supersedes its predecessor at every valid
   time. A `scheduled` successor does not retire its predecessor for valid times before the
   successor's `valid_from`.
4. **No revival.** After a successor's `valid_to` the predecessor does not return. The value is
   unknown until another claim covers that time.
5. **No valid time.** A query without a valid time keeps the latest-recorded behavior.

| Case | Valid time | Selected |
| --- | --- | --- |
| A valid from January; B (`scheduled`) valid from March, recorded in February | Mid-February | A |
| Same | Mid-March | B |
| A valid from January; B (`correction`) with null `valid_from` | Mid-February | B |
| A valid from January; B (`correction`) valid from January | Mid-February | B |
| A valid from January; B (`correction`) moves the effective date to March | Mid-February | None (unknown) |
| A valid from January; B (`scheduled`) valid from March; C (`correction` of B) valid from April | Mid-March | A |
| Same | Mid-April | C |
| A valid from January; B (`scheduled`) valid from March to April | Mid-May | None (unknown) |
| Row 1 at a knowledge time before B was recorded | Mid-March | A |
| A valid from January (source 1); C valid from March (source 2, newer data, `latest_observed`) | Mid-February | A |
| Same | Mid-March | C |

#### Human verification metadata

Every piece of data can be checked by a human without becoming mandatory to check. The shared
read metadata is optional `human_verified_at` (UTC `timestamptz`), `human_verified_by` and
`human_verification_decision_id`. Active acceptance supplies all three or none, bound to the exact
record or field content version and verification purpose. Source, publication, terminology and
factual verification remain distinguishable. A field review never approves its whole record,
and changed content never silently inherits an old timestamp.

The [human verification design](human-verification.md) defines coverage of current and future
data, typed targets, append-only history, reviewer authority, time and null semantics, stale and
revoked decisions, replay, projections and exchange. When a person decides the opposite of an
earlier decision about the same claim in another review item, KN first shows the earlier decision
and the effect. The decision is recorded when it names the one that it reverses, and then the latest
decision wins. Original archives and CSV payloads stay
unchanged; no existing row is automatically marked human-verified. Legacy verification statuses
without an attributable exact human review time keep a null timestamp. Initial implementation is
the metadata and replay foundation; queues and other human workflows build on it later.

#### Update policy

Sources declare nothing about their deliveries. KN therefore decides, field by field, how a new
claim changes an object. Each contract field declares an update policy through `kn.updatePolicy`.
The canonical value is computed over all eligible claims with a total order, so the result never
depends on arrival order and a rebuild reproduces it. Claims whose values agree within the field's
tolerance support one candidate value. Two texts agree when Unicode defines them as canonically
equivalent and their language tags differ at most in letter case. Candidates are ranked, and
repetition never adds rank. Each change is explained by one of these outcomes:

| Outcome | When |
| --- | --- |
| `filled` | The field had no eligible value, and the new claim is eligible |
| `replaced` | The new claim's value outranks the current winner under the priority rule |
| `ignored` | The new claim's value ranks lower; it stays visible as competing evidence |
| `corroborated` | The new claim supports the winning value; a confirmation from the same record never counts as independent support |
| `conflict` | The top candidates tie on every criterion and differ beyond tolerance, or a `fixed` field receives a different value; a review item opens |

A claim is eligible when it meets the field's minimum source rank and evidence class, is permitted
for the audience, matches the field's condition set, and is not rejected. High-impact fields
require primary evidence or a review decision ([rule 6](#knowledge-integrity-rules)). Signals and
AI candidates are never eligible for canonical fields.

**Source rank.** Each claim takes its rank from the reviewed source rank table
`contracts/core/policies/source-ranks.yaml`. The rank classes, highest first, are:

| Rank class | Sources |
| --- | --- |
| `owner_entered` | The owner's own entries, such as values typed into the owner's InvenTree instance, and every review decision |
| `first_party` | The source that issues the fact: a manufacturer for its part specifications, a distributor for its own prices and stock |
| `authorized_channel` | Authorized distributors and official registries reporting facts they do not issue |
| `third_party` | Aggregators, other databases, and other reports |
| `unranked` | Sources the table does not list yet |

A curated observation takes the rank of the source it cites. The table may override the class of
a single source or field group. A source's dispute rate, measured from review decisions, is
reported to support those overrides, and it never changes a rank by itself.

**Priority rule.** A candidate value's rank is the highest rank among its supporting claims. A
value that a higher-ranked source verifies therefore wins. The default criteria, in order:

1. **Source rank** of the candidate's best supporting claim.
2. **Evidence class** of that claim: a primary declaration or measurement, then a secondary report,
   then a derived value, then an extracted candidate.
3. **Data time**, using the field's time basis (valid-from, published, or observed). A newer value
   wins only over an older value from the same source, such as a newer datasheet revision.
4. **Tie.** Candidates from different sources with equal rank and evidence class, whose values
   differ beyond tolerance, give `conflict`.

**Verification states.** The verification states of [rule 3](#knowledge-integrity-rules) are
derived labels for display and filtering. They are not separate ranking criteria.

| State | Meaning |
| --- | --- |
| `unreviewed` | Supported by one source and no review decision |
| `corroborated` | Supported by two or more independent sources; confirmations, syndicated copies, and curated rows citing the same source are not independent |
| `verified` | Accepted by a human review decision for this claim version; it ranks through the decision's `owner_entered` class |
| `disputed` | Part of an open conflict |
| `rejected` | Rejected by a review decision; never eligible |

**Owner overrides.** When an `owner_entered` value wins over a `first_party` value that differs
beyond tolerance, the canonical fact is flagged `owner_override`. `kn review list --overrides`
lists these, so a typing error can be found and corrected at its source.

Each field uses one mode:

| Mode | Fields | Rule |
| --- | --- | --- |
| `priority` | Default; descriptive and technical facts | The priority rule above |
| `latest_observed` | Prices, stock, lead time, declared lifecycle status | Claims below the field's minimum rank are skipped. Data time decides first, then source rank, then evidence class. A winner older than the freshness threshold shows as `stale` with its age, never as current. |
| `accumulate` | Aliases, identifiers, documents, tags, substitutes, categories | The union of eligible items. A record's latest version replaces only that record's own earlier set. An item leaves only by a rejecting review decision or when no record still supports it. |
| `fixed` | Identity attributes such as legal manufacturer and exact MPN | The first authoritative value holds. A different value opens a review item and is never applied automatically. |

An empty claim (`source_empty`) never fills a field. By default, an empty claim that outranks the
current value opens a review item and does not clear it. A field may allow clearing only through
its `kn.updatePolicy`. Each canonical fact records its policy, mode, outcome, deciding criterion,
and the criteria values of the winner and the runner-up. "Why this fact?" shows them.

Evaluation:

- The first eligible claim fills an empty field (`filled`). A higher-ranked value replaces it
  (`replaced`). A lower-ranked value is ignored (`ignored`) and stays visible.
- An owner-entered value outranks a manufacturer value and is flagged `owner_override`. A
  third-party value that a first-party source also supports outranks an `authorized_channel`
  value.
- Two claims for one value from the same source, or a confirmation, never outrank one claim from
  a higher-ranked source.
- Under `latest_observed`, a newer price wins, and an old winner shows as `stale`.
- Different values from two sources of equal rank and evidence class give `conflict`. A newer
  datasheet revision from the same manufacturer replaces the older one. A different value on a
  `fixed` field opens review.
- An outranking empty claim opens review and does not clear the value.
- Every permutation of the claims' arrival order gives identical canonical values and outcomes.
- A signal never fills a canonical field.

Negative result: a field whose sources cannot be ranked defensibly uses `priority` with every
source at the same rank. Its disagreements then surface as conflicts rather than silent choices.

### Part and supply model

The `supply` schema is a cross-domain model of manufactured items and their supply. It serves
microelectronics, space components and terminals where needed, and InvenTree exchange. It holds as
complete a set of the information vendors deliver as permitted sources can supply. Every value is
a claim with the same provenance as any other fact.

Classes: organization, product family, product model, manufacturer part (legal manufacturer plus
exact MPN), orderable variant (packaging or ordering suffix), supplier offer (supplier plus SKU for
one orderable variant), document reference, and typed substitute and cross-reference relations. The
roles of an organization, such as manufacturer, brand owner, distributor, authorized reseller,
contract manufacturer or publisher, are [classifications](#object-identity) from an open scheme. The
[microelectronics domain](#microelectronics-elt) extends these classes and does not redefine them.

Vendor information coverage:

| Group | Content |
| --- | --- |
| Organization | Legal name, brands, aliases, LEI, tax or VAT ID, website, country, roles, parent or control |
| Part identity | Legal manufacturer, exact MPN, normalized MPN, family, series, model, revision, package or case code, ordering suffix, GTIN or EAN where published, vendor category with native code |
| Description | Short and long text in the original language, keywords, vendor last-updated time |
| Declared lifecycle | Preview, active, NRND, last-time-buy with dates, end-of-life, obsolete; product change and discontinuation notices with dates and documents |
| Technical parameters | Attribute-dictionary field IDs with raw value, unit, min, typical, max, qualifier, and condition set |
| Physical and packaging | Package type, pin count, dimensions, weight, moisture sensitivity level, packaging type, standard pack quantity, minimum order quantity, order multiple |
| Compliance and trade | RoHS status and directive version, REACH SVHC, halogen-free, conflict-minerals report, declared country of origin, ECCN, HTS or customs code, each per jurisdiction and cited |
| Documents and models | Datasheet, errata, application notes, reference manual, PCN or PDN, CAD symbol, footprint, and 3D model, each with URI, revision, publication date, hash, and rights |
| Supply offer | Supplier, SKU, packaging, pack quantity, minimum order quantity, multiple, price breaks (quantity, unit price, currency, customer class, tax basis, observed time), stock on hand, factory lead time, ship-from region, authorized-channel flag, product URI |
| Alternates | Manufacturer, distributor, or analyst substitutes, typed as drop-in, functional equivalent, upgrade, or cross-reference |
| Media | Product images and diagrams, link and hash only unless the licence permits copies |

Rules:

- The coverage matrix `contracts/core/supply/coverage.yaml` maps every group to contract field IDs
  or records an exclusion reason. A source's investigation report classifies every native field it
  delivers as mapped, kept raw-only with a reason, or excluded with a reason. Nothing a vendor
  delivers is dropped without a recorded reason.
- Prices, stock, and lead times are observations with an observed time. They never overwrite each
  other, and they are not shown as current past their source's freshness threshold.
- Declared lifecycle status is a cited claim, separate from [identity lifecycle](#object-identity).
- Country of origin and trade classifications are cited per jurisdiction and never inferred.
- Parameters use the attribute dictionary and observation model. A distributor's parametric value
  and a datasheet measurement are compared only under the comparison rules.
- Substitutes and cross-references are relations with their declaring source and never merge
  identities.
- Documents and media are link-and-hash references. Bytes are copied only where the licence
  permits.

Boundary: no pricing engine, quoting, purchasing, stock control, or BOM costing. No distributor
site scraping. Distributor data comes only through permitted APIs under their account terms, or
through curated observations. Pricing and stock licence limits, such as no caching or no
redistribution, are enforced through `kn.licensePolicy`.

Evaluation:

- A test fails when any coverage group has neither field IDs nor an exclusion.
- Fixtures: one MPN from two manufacturers is two parts. Packaging variants form one manufacturer
  part, two orderable variants, and two offers, and the part is counted once. A price break
  without quantity, currency, or observed time is rejected. Stock observations form a time series
  with stale labels. A substitute does not merge. Origin is never inferred.
- An interchange round trip preserves every mapped supply field.

Negative result: a group that no permitted source delivers stays in the matrix as
`no_permitted_source` with the reason. A group the contracts cannot type safely stays raw-only
with the reason.

### Vendor search

An engineer looks for a part at several vendors. Each has its own search, and most terms forbid a
program to collect the results. One local page forms the request once, explains which vendors fit it,
and opens the search of each vendor in the browser of the operator.

- KN sends no request to a vendor. The operator opens each search and reads the results there.
- A reviewed vendor list holds the search address, the terms and what they allow. A vendor that
  permits links only to its home page gets no search link. The page copies the request instead.
- The operator notes values with part, parameter, unit, condition, basis and address. Two parts are
  compared only when parameter, unit, condition and basis agree. Every other value is listed with
  what it lacks.
- Notes stay in the browser. Notes from a distributor or a directory are never stored or exported,
  because their terms forbid a database made from their content.
- The page works in `en` and `uk`.

Boundary: no result is fetched, stored in the database or ranked. An approval for this page permits
no collection and changes no lifecycle state. Results inside KN need the accepted terms and the key
of the vendor API, which the account-based crawlers own.

Evaluation: every listed vendor has a search or a copy action that its terms permit. The page loads
nothing from a network. Values under different conditions never share a comparison, and distributor
notes never reach storage or export.

Negative result: a vendor whose terms forbid even a link stays out of the list, with the reason in its
dossier.

### Supplier inquiries

An operator investigating a product, company, or topic needs to know whom to ask, why that
organization is relevant, and what its answer establishes. The CLI generates a reviewable
contact list for a request for information (RFI), request for proposal (RFP), or request for
quotation (RFQ). Each inquiry has a stable ID, a versioned brief, and a target list.

**Select recipients.** Resolve products and companies to KN IDs and topics to reviewed
taxonomy concepts. Show ambiguous matches for operator selection. For a product, follow cited
manufacturer and supplier links. For a company, stay with the selected organization. For a
topic, show organizations with evidence of relevant capabilities or linked products. Preserve
the evidence path for each match. Apply the requested market, role and language filters.

| Request | Prefer channels designated for | Record from a response |
| --- | --- | --- |
| RFI | General or technical inquiries about the open questions | Answers by question, specifications, conditions and document references |
| RFP | Proposals for the stated scope and requirements | Proposed approach, requirement coverage, deliverables, schedule and exceptions |
| RFQ | Sales or quotation requests for the specified item, quantity and market | Supplier, exact variant, quantity break, unit price, currency, lead time, delivery terms and validity |

Map published role email addresses and official inquiry forms from approved captures or
curated observations to the organization, purpose, market, language and supporting evidence.
Require permission for the intended use. Never guess addresses, harvest personal details, use
counterpart contacts or treat a media mention as authorization. Exclude expired, stale,
withdrawn, bounced and do-not-contact channels. Hold uncertain ownership or purpose for review.
Prefer an exact purpose and market match over a permitted general channel. Break ties by
freshness, then stable ID.

**Review the list.** Group by organization and normalized channel, retaining all matched
targets and citations. A shared inbox must not merge companies or produce duplicate addresses
in an email list. Show the company, role, channel, request type, matched targets, reason,
source locator, last confirmation and freshness. Report excluded counts by reason without
revealing restricted values. Let the operator select recipients and save a private list or
an email-only subset. Keep form-only matches visible in the review. Require operator approval
of the exact brief and selection before export. Record the actor and time. Recheck permissions,
freshness and suppression at export and return any changed list for review. The operator
handles delivery outside KN.

**Record outcomes.** Track each recipient separately. An operator can record external
dispatch, a bounce, opt-out, decline, no response by a deadline or a reply, with event time.
Suppress further use of an opted-out channel within the requested scope across inquiries.
Silence or refusal says nothing about capability, price or availability.

Import only authorized, sanitized observations as a private prefetched package through the
[ingestion engine](#ingestion-engine). Link each response revision to the inquiry version, respondent
organization, relevant targets and questions, receipt time, curator, evidence locator and
rights. Keep correspondence, signatures, personal addresses and attachments outside KN.
Refuse unpermitted inputs before staging. Route ambiguous links and conflicting assertions
to review. Repeated imports are idempotent and corrections retain their history.

Apply the [evidence model](#evidence-model) using the respondent's source rank. A proposal is
a declaration, never an award. Record quoted terms as dated, conditional
[supply observations](#part-and-supply-model). An incomplete price break stays out of the price
series. Never generalize a private quote to a market price or show an expired offer as current.
Preserve missing reasons and compare only compatible conditions. KN neither issues quotes nor
chooses suppliers or places orders.

**Access and retention.** Default briefs, lists, outcomes and replies to `owner_private`.
Require explicit rights for retention, use and any further disclosure. Keep private inputs
and generated lists out of Git and their contents out of logs. Exclude inquiry records from
dashboards, vaults and interchange. Recompute any publishable facts from evidence permitted
for that audience. Enforce retention deadlines and withdrawals on inputs, stored observations
and managed outputs, including on replay and restore. Retain only permitted audit and
suppression metadata after purge.

**Evaluation.** Offline fixtures for all three target types and request types reproduce the
expected ordered lists and citations, with zero ineligible addresses. A shared inbox and a
form-only supplier exercise both outputs. An opt-out after review blocks export. Replay a
duplicate reply, a correction, a conflicting answer and an expired quote. Verify exact
lineage, no duplicate observations and no private values in unauthorized outputs after restore.

**Negative result.** Return an empty list with reasons when no eligible channel exists.
An unresolvable or unusable reply yields a reason and no new fact.

### Source management

Sources are managed in two layers.

1. **Source catalogue (data).** Every candidate source in the seed proposals is loaded into
   `system.source_catalogue` by rebuild: 37 space, 65 microelectronics, and 17 GDELT rows from the
   converted workbooks, and 35 `roboai` and 35 `distedge` rows from the authored proposals once
   their reviewed import exists. Each
   keeps its original identifier, priority, cadence, and access notes, which stay marked
   unverified. Lifecycle states are `candidate`, `investigating`, `sampling_authorized`,
   `approved`, `enabled`, `paused`, `retired`, and `rejected`. Reviewed Git inputs
   register sources outside the proposals and record lifecycle decisions with an approver,
   reference, and date. Rejections keep their reason. Rebuild and upgrade apply these inputs.
   Running a source also requires a crawler configuration matching the deployed decision
   for enablement or bounded sampling.
2. **Crawler configuration (Git, reviewed).** One YAML file per runnable source,
   `domains/<domain>/sources/<source-id>.yaml`, validated by a JSON Schema. Mapping, error
   handling, and monitoring are declared here. Code covers only parsing the configuration cannot
   express. The blocks are:

| Block | Content |
| --- | --- |
| identity | Catalogue reference, labels in `en` and `uk`, owner |
| access | Method (`http_json`, `http_csv`, `http_xml`, `feed`, `bulk_file`, `curated_file`, `html_permitted`, `adapter_api` with a named reviewed adapter such as `inventree`), endpoints, allowed hosts, redirect policy, auth profile, request templates over a reviewed key list, bounded discovery scope for `html_permitted`, request budget, rate limits, conditional requests |
| schedule | UTC cron with a default freshness threshold of twice the schedule interval, or operator-initiated runs with an explicit freshness threshold |
| cursor | `snapshot_hash`, `updated_since`, `id_range`, or `window` with overlap; separate backfill namespace |
| raw | Format (`warc` or `blob`), retention, redistribution |
| parse | Parser entry point under `kn.domains.<domain>`, native schema or codebook edition, schema fingerprint |
| mapping | Native field -> contract field ID; units; native code -> concept with mapping type; class and relation mapping; source record key and version field; identifiers with authority level and identity attributes; time-field semantics |
| quality | Required fields, ranges, expected volume, quarantine limit, batch-stop conditions |
| errors | Source conditions -> standard error codes and retry class |
| monitoring | Freshness SLA, alert thresholds, expected record counts |
| rights | HTTPS terms URI or a local prefetched package dossier, reviewer and review time, licence, export policy, retention |
| approval | State, approver, approval reference, and approved endpoints, total requests, total body bytes and expiry for sampling |

`kn source validate` refuses an enabled configuration that lacks a rights review, an approval
reference, fixtures, or passing tests. Standard error codes include `transient_network`,
`rate_limited`, `auth_failed`, `permission_denied`, `not_modified`, `payload_invalid`,
`schema_drift`, `integrity_lost`, and `budget_exhausted`. Each has a retry class, and permanent
errors are never retried.

**Onboarding workflow** (coding-agent investigation, then implementation):

1. The agent builds a terms dossier from documentation only: terms, licence, rate limits, native
   schema or codebook, edition, cadence, and redistribution.
2. The owner authorizes bounded sampling (a human-lane task).
3. The agent captures a sample within a declared request budget into the raw archive and writes an
   investigation report: native keys, gaps, proposed mappings, and risks.
4. The agent writes the crawler configuration, parser, sanitized fixtures from the archive,
   and tests. Engine changes this source needs go into the core with tests. The milestone
   audit reruns the suite of every source.
5. Review and merge.
6. The owner approves enablement (a human-lane task).
7. Runs follow the approved cron schedule or start on operator request for a manual profile.

Status monitoring covers, per source: last success, last attempt, state, a stale flag, record,
claim, reject, and quarantine counts, bytes, requests used against the budget, cursor lag, and the
last error code. It is available through `kn source status` and the operations mart.

Boundary: no generic web crawler, no discovery beyond allowlisted scope, and no source enabled
from a catalogue row alone.

Evaluation:

- The catalogue loads every proposal row and applies reviewed registrations and lifecycle
  decisions consistently across rebuilds and upgrades.
- The schema rejects an enabled configuration without rights and approval.
- Error-code mapping tests cover every code.
- Status figures computed from run fixtures match expectations.

Negative result: a source whose terms or permission cannot be confirmed stays `candidate` or
becomes `rejected` with the reason. Scraping never substitutes for it.

### Ingestion engine

Each run executes these steps:

1. Take an advisory lock per source and scope, and register the run.
2. Discover requests.
3. Commit a capture to the raw archive, or read a committed capture in replay.
4. Parse native records with locators, and check the native schema fingerprint.
5. Map them to candidate objects, claims, relations, and tags through the crawler configuration.
   Compute each record's field-level change set against its previous version.
6. Validate against the compiled models and the ontology rules.
7. Resolve identities through the [identity registry](#object-identity) and match profiles, and
   append identity events.
8. Load in one transaction with the checkpoint, record quality results, and write a run summary.

Run statuses are `success`, `partial`, `not_modified`, `blocked`, `failed`, and `skipped`. A run with
incomplete or invalid data is never `success` without a recorded reason. Quarantine works per
record. A batch stops when key, time, or schema integrity is lost. Partial successes are kept.
Watermarks never advance past an unprocessed interval, and backfill uses its own cursor namespace.
Delivery is at least once with idempotent effect.

Commands: `kn source run` (fetch and transform), `kn source replay` (transform from the archive
only), and `kn db rebuild` (everything). Adapters return records and claims. They never run DDL or
write outside the engine loader.

Parsers are chosen in this order: structured API, CSV, JSON, XML, and feeds first; permitted HTML
tables and JSON-LD second; a browser only with approval; document extraction last.

**Acquisition profiles.** These extend the single endpoint without a second fetch path.

- Auth profiles: `bearer`; `api_key` in a named header or query parameter; and
  `oauth2_client_credentials`, whose token endpoint must be an allowlisted host. Each profile
  names environment aliases, never values. Token requests count against the budget. Tokens stay
  in memory, refresh once on expiry or `401`, and are redacted with every other secret before
  archiving. A token response is never archived.
- Login profiles: `form_login` and `session_import`.
  - `form_login` fetches a reviewed login page and reads its form tokens with selectors. It posts
    the account's credentials from environment aliases to a reviewed login URL, and checks a
    reviewed success condition.
  - `session_import` reads a session that the owner exported from a browser into a secret file
    named by an environment alias. It is the route for logins that need JavaScript, MFA, or
    single sign-on.
  - Session cookies live in a per-run jar, limited to the profile's allowlisted hosts. A detected
    expiry triggers one fresh login; a second expiry is `auth_failed`. A wrong password is a
    permanent `auth_failed` and is never retried.
  - Login traffic, credentials, and cookies are never archived or logged. Replay needs no login.
- Request templates: a reviewed template runs once per key of a reviewed key list, such as an
  authorized MPN list. It may be a `POST` with a fixed body template, such as a GraphQL query or
  a search body. Each key has its own capture, outcome, and error code.
- HTML pages: `html_permitted` fetches listed or templated pages. Optional discovery follows
  links only when they match reviewed URL patterns, within a depth and page cap.
- Files: documents that a permitted page links, a reviewed document list, or a published dataset.
  Each is streamed into a content-addressed capture within the approved hosts, media types, count
  and sizes. When the approval does not permit retention, only the address and hash are kept. A file
  is never executed, and its text is not extracted here.

**Integrity and error propagation.** These rules hold for every acquisition profile.

- Every response, including each page of an HTML set, is a WARC record. Each claim keeps a
  locator to its record: a JSON Pointer, or the page URL and selector.
- The page template fingerprint is the native schema fingerprint. A changed fingerprint is
  `schema_drift` and stops the batch.
- A missing required selector value quarantines the record as `payload_invalid`.
- A key or page that fails after retries keeps its standard error code. The run ends `partial`,
  with per-key counts and the failed keys listed. When no key succeeds, the run ends `failed` or
  `blocked`.
- Failure codes reach the run summary, `kn source status`, and the command's exit status. A
  success never hides a failed key.

**Another reading of archived data.** A reviewed change of a mapping or parser applies to the retained
captures of a source without a request. The facts are then those of a first load under the new revision.
The earlier claims stay as history, captures never change, and a rebuild gives the same result. A
withdrawn capture is not read. A trial runs an unreviewed draft over archived captures, reports the
differences to the loaded values, and changes nothing.

The curated source method reads analyst-curated observation files from
`domains/<domain>/curation/`. Each row carries its cited URI, capture time, and curator, and a WARC
capture of the cited page is stored where that is permitted. The rows go through the same mapping
and validation. This method is required where no permitted machine-readable source exists, such as
tariffs, coverage statements, and operator disclosures.

A curated row can cite an owner-supplied document, such as a PDF without a public address, or an
archived file of a source, in place of a URI. The source configuration registers each document by
title, SHA-256 and the name of the environment variable that holds its location. The run archives
the exact bytes once, and each row names its page and section. The origin URI is
`urn:kn:document:<sha256>`. A missing file or a different digest fails before any row loads. Rights
default to `owner_private` until the owner records another export policy.

**Prefetched datasets.** An owner-supplied dataset arrives as a package of files prepared outside
KN, as the SATCOM package did. It is a `bulk_file` source whose configuration declares a package
profile (expected files and headers, CSV dialect, and dataset contract), limits, and the name of the
environment variable that holds the package location. Each machine sets that variable in `.env`, so
a copy can move without a Git change. Unset, the location is the configured default directory under
`DATA_DIR`.

| Location | Value | Access |
| --- | --- | --- |
| Local directory | A path | Read in place |
| Local archive | A path ending in `.zip` | Unpacked into the run directory |
Staging writes package runs under `$KN_RAW_ARCHIVE_DIR/staging/<domain>/<source-id>/<run-id>/`.
ZIP readers enforce limits on archive size, unpacked bytes and member count, and refuse absolute
and parent paths, links and duplicate names. Snapshot identity covers the unpacked files, so
repacking identical files preserves the snapshot. Changed snapshots import beside earlier ones.

Network acquisition fetches approved remote source sites and APIs under the source onboarding and
safety rules. Google Drive publication and package import are possible future extensions.

**TDD growth rule.** The engine starts as a skeleton proven on a synthetic fixture source. Each real
source then adds a failing fixture test of its main path first, then the general engine change that
makes it pass. The core never branches on a source ID. For changes to source processing, `make ci-task`
runs every unit test and an appropriate ingestion or recovery path. All source suites run together at
the audit of the milestone. `make ci-local` verifies the ordinary suites and a synthetic history across
transactions and clean rebuilds. At each group audit and before release, `make ci-release` adds the
remaining heavy checks, full fixture replay and the pinned disposable adapter. Logs are structured
English JSON with secrets redacted.

Boundary: no exactly-once network claim, and no per-source special cases inside the core.
Prefetched datasets use local paths.

Evaluation:

- A rerun after an interrupted run resumes from the committed checkpoint without duplicates.
- A bad row, a malformed response, `429`, partial pagination, a schema change, and an unavailable
  source each produce the declared status, with no cursor jump and with secrets redacted.
- Existing good facts are kept and marked stale.
- Two rebuilds produce identical canonical tables by row hash.
- An added field, a corrected unit and a changed parser reach the facts from the archive with zero
  requests, also for a source that numbers its record versions.
- The same package files give the same snapshot identity from a local directory and a local ZIP.
- A ZIP with a parent path, a link, a duplicate name, or too many or too large files is refused
  before import.

Negative result: when a source cannot be expressed by configuration plus a parser, the engine gains
a general mechanism with tests, or the source stays disabled.

### Book sources

A reference book, such as a spacecraft engineering handbook, supplies documents, terminology, and
source statements for a domain. It is evidence to cite, never an authority that writes facts.
KN never recovers a scan itself. The owner recovers it with
[book-ocr](https://github.com/volod/book-ocr) and supplies its knowledge package: a deterministic
directory or ZIP of projected Markdown documents with page citations, the book's own ontology and
SKOS scheme, taxonomy mapping proposals, a knowledge graph, a review summary, and a manifest of
member digests. The [book-ocr integration design](integrations/book-ocr.md) records the contract.

A book is a `bulk_file` source whose package profile pins the book-ocr package contract and its
schema digests. `kn book import` admits it as `kn source run` admits a source: an enabled
configuration with its rights review and evidence. It then:

- verifies every member against the manifest, refuses a missing, changed, or unlisted member, a
  link or unsafe path, a contract or key registry digest KN has not reviewed, and a member that
  records another class or book than the manifest, before anything is staged;
- holds the corpus to the package's publication history: each part's publications form one chain,
  and the documents are exactly the current publications, with the recorded text digests and keys;
- keeps every document's evidence as a PDF page and character span of the document its `book` key
  names, with origin
  `urn:sha256:<book>`, the capture time, the importer's code digest, and the citation contract
  digest; a span that touches an uncertainty marker is refused as evidence;
- stages the book's ontology as a `native`, `unverified` concept scheme and classifies every
  proposed concept, typed term, open proposal, mapping, and relation as `accepted`, `duplicate`,
  `needs_mapping`, or `rejected` with a reason. A mapping is never accepted on import, a relation
  is a reported assertion awaiting review, and a label equal to a reviewed KN concept is a mapping
  question, never a merge;
- binds the declared class to the source's reviewed rights. `local-only` requires a `forbidden`
  or `owner_private` export policy, so nothing from the book reaches dashboards, Obsidian
  exports, or interchange packages unless the owner opts in. `redistributable` is only the
  operator's declaration, and KN's own export policy still decides;
- reports the book's open review work (queue entries and open markers per page) as a quality
  result, never a silent drop.

KN reads the package version of its pinned release only. A package of another version is refused,
and the owner writes it again from its recovery run.

The same package under the same configuration and code is `not_modified`, whether it arrives as a
directory or a rebuilt ZIP. A book-ocr review decision is a transcription decision about the
scan: it never becomes a human verification of a KN fact. KN mints its own IDs and records the
book's concept IDs as source-qualified identifiers.

Boundary: no recovery, OCR, or model inside KN; no book content in the repository; no automatic
promotion of a book concept, mapping, or relation to reviewed vocabulary or canonical fact.

Evaluation: at a pinned book-ocr release, the fixture package imports with page-and-span evidence
for every document, a reconciliation report that classifies every proposed row with a reason, no
export audience for `local-only`, and `not_modified` on repetition. Tampered, unlisted, hostile,
drifted, and wider-rights packages are refused with stable reasons. Through the engine, the
package is archived as a blob snapshot and replays to the same evidence and proposal keys.

Negative result: a package whose evidence cannot be held as a page and span is refused rather than
imported without locators.

### Data interchange

Interchange separates three layers so that a change in one is absorbed by one mapping:

```text
KN storage schemas          KN interchange contract           counterpart adapter profiles
(rebuild-evolved,     <-->  (semantic versions from     <-->  (one per counterpart API
 internal only)              0.1.0)                            version range, e.g. InvenTree)
```

Adapters never read KN tables directly. KN tables hold counterpart-shaped data only in the raw
archive and the exchange ledger.

**Interchange contract.** Each object record carries its KN ID, class, identity lifecycle state and
redirects, identifiers with authority level, and identity attributes. It also carries fields keyed
by interchange field ID with a value or missing reason, unit, qualifier, condition set, validity,
provenance reference (claim key, origin URI, fetch time, licence), and record version. Relations are
records too. Retired and merged objects are exported as state, never as deletions. Identity
attributes and identifiers follow their evidence like field values: the audience must have the right
to read their source, and their capture must not be withdrawn. An object without a complete key left
is not exported, and the loss report names it. Optional human-verification metadata retains its
reviewer, decision, purpose and exact target version. Untrusted foreign review metadata remains an
attributed external assessment; it never creates local human acceptance automatically. A
counterpart's inability to carry it is a reported loss, governed by the
[human verification design](human-verification.md#rebuild-ingestion-and-exchange).

**Package.** `kn interchange export` writes a ZIP with `manifest.json` and one JSON Lines file per
class in deterministic order. The manifest holds the contract version, producer instance ID, as-of
snapshot, watermark, scope and filters, counts and excluded counts, per-file SHA-256, rights
profile, and generator digest. The scope names every class the export covered, including a class
with no records. A package is a full export of its scope, is written atomically and verified, and is
never partial. `kn interchange validate` checks a package against its declared version. It refuses a
package whose members, hashes, or record counts disagree with its manifest, or that lists an object
twice.

**Boundary: no exchange between KN instances.** Copies of one
[data lake](#one-data-lake-on-several-computers) are one instance, and their sync reads no package.
No second instance exists before the first release,
so KN does not import packages and writes no deltas, and it keeps no code that reads an earlier
development version. The contract keeps the package kind `delta` and the watermark, which is null in
a full package, for an exchange after the release. An exchange needs settled rules for identities,
issuers, corrections and the order of packages before any code. The first release does not include
it.

**Contract versioning.** `kn interchange diff` compares compiled contract versions field by field:

| Class | Examples | Required version change |
| --- | --- | --- |
| Compatible | Documentation; a constraint clarification that accepts the same packages | Patch |
| Additive | New optional field or class; new value in an open enum; rename that keeps the field ID and an alias; deprecation | Minor |
| Breaking | Removal; type, unit, or meaning change; optional to required; closed enum narrowed | Major (minor while `0.x`) |

CI fails when a version bump is smaller than its classification. Validation accepts its own version
and a newer minor, and reports the fields and classes that the newer minor added. An older version and
a newer major are refused with a diagnostic, and the producer exports the package again. KN has no
upgrade steps and writes only the current version.

**External schema evolution.** Counterpart API schemas are captured and normalized into schema
facts: resource, operation, method, field, type, format, required, read-only, nullable, enum,
filter, pagination, and authentication. Reviewed snapshots are keyed by the counterpart API
version and carry a digest. The contract diff classifier also compares two snapshots, limited to
what an adapter profile maps, and reports `compatible`, `compatible_with_review` (for example, a
new required-on-create field or a new enum value), or `breaking` (a field removed, renamed, moved,
retyped, or made read-only; a filter renamed; an endpoint moved or its method changed).

**Adapter profiles.** Each profile maps counterpart resources and fields to interchange field IDs
for a declared API version range, with capability flags. The probed API version and schema digest
select the profile. For a version that no profile covers, reads proceed only when the mapped
subset's diff against the nearest reviewed snapshot is `compatible`. Writes need a reviewed
profile that covers the exact version. Anything else stops with `schema_drift` and the
compatibility report.

**Exchange ledger.** The append-only ledger in `$DATA_DIR/exchange/<counterpart>/` is a durable
input. It records bindings (KN ID to counterpart instance, resource, and key, with binding time
and redirect state), per-field sync state, plans, and receipts. Sync state holds the last value KN
wrote and its hash, the last counterpart value seen and its hash, and the field owner. Each mapped
export field is owned by `kn` (KN may write it) or by the `counterpart` (KN only reads it). One KN
object can be bound to several resources of one counterpart, once to each. An observation of that
object, such as one price break or one parameter, is bound beside that KN ID by the series of its
conditions, so several observations of one subject each bind once. A parameter template has no KN
ID. It is bound by the attribute-dictionary field it stands for, and it does not redirect. The
binding of a parameter names the template that KN gave to it.
Ownership is declared per counterpart resource, and no field of a resource has two owners.

**Echo suppression.** When an import reads a counterpart value equal to the last value KN wrote to
that bound field, the value is an echo of KN's own data. It confirms the binding and creates no
claim. Equality allows for the counterpart's representation: a number with other trailing zeros, in
another unit of the same quantity, or rounded to the scale the adapter profile declares for that
counterpart field, and text whose whitespace the counterpart trimmed or collapsed, are the same
value. A read-back after a write uses the same equality. Only values that differ from KN's last
write are counterpart claims, at the counterpart's source rank. KN's own exports therefore never
come back as owner entries that would freeze them. One exception holds for a price break and a
parameter that KN wrote, because each is one reading. The parts of a price are its amount, quantity
and currency. The parts of a parameter are its value, its name, its unit and its details: a
qualifier, conditions or a limit. When the counterpart changed, added or removed one part, every
part that it shows is a claim, also those that equal KN's last write. The same holds when the
counterpart moved it to another object or gave it another template: the whole reading is then about
the new place, and nothing of it stays at the old one. A merge or a split in KN moves nothing. When
every part is KN's last write again and stands where KN put it, that reading ends and none of its
parts is a claim any more. The details are read in turns, so an edit of them, and the end of a
reading, can wait for the next turn. Until then the reading stays whole as it was last known, with
the parts that each import lists.

A three-way comparison of base, KN current, and counterpart current gives:

| State | Action |
| --- | --- |
| `in_sync` | Nothing |
| `kn_changed` | Update when KN owns the field |
| `counterpart_changed`, `both_changed` | Import the counterpart value as a claim. When it wins under the update policy, nothing is written back. When it loses on a KN-owned field, a review item opens, and KN does not overwrite it. |

Boundary: not a message bus and not real-time synchronization. No deletion is propagated. KN
storage is never generated from counterpart schemas. The contract is the only interchange format.

Evaluation:

- Contract versions compile deterministically. Diff fixtures cover each change class, and CI fails
  on an undersized bump.
- Two exports of one snapshot are byte-identical. The records of a package equal the objects, KN IDs,
  values, missing reasons, and provenance references of the instance, also after a rebuild.
- A package with a member, hash, or count that disagrees with its manifest is refused by validation.
- Unknown fields and classes of a newer minor are reported. An older version and a newer major are
  refused.
- Restricted-rights fields are absent and counted as excluded in the manifest.
- Snapshot diff fixtures classify each external change type correctly.
- Three-way fixtures cover every sync state, and the ledger replays to identical bindings. An
  echoed value creates no claim, including one that differs only by rounding, unit, or whitespace.

Negative result: a counterpart version whose diff breaks a mapped field gets a new
profile, or it stays blocked for that field with the report.

### InvenTree exchange

KN exchanges part, supply, and parameter knowledge with [InvenTree](https://inventree.org/)
instances. The first counterpart is the owner's `vl-itree` instance
([repository](https://github.com/volod/vl-itree)), which runs on the KN host from a local checkout
of that repository. It is released together with KN on one pinned
InvenTree release, the newest stable release at release time, so no earlier InvenTree release is
supported. InvenTree is still a third-party application. Its releases, API, and schema change
outside KN's control, and any instance can be upgraded on its own. Each instance has a non-secret
instance profile at `interchange/inventree/instances/<instance-id>.yaml`. The profile uses the
crawler configuration blocks plus an `exchange` block: direction, export profile, field ownership,
and write approval reference. The [InvenTree design](integrations/inventree.md) holds the model
mapping and the `vl-itree` deployment facts.

**Target release.** Each joint KN and `vl-itree` release names one target InvenTree release, by
exact image tag and digest, and the `vl-itree` release tag that pins it. The KN test service, the
reviewed schema snapshot, the adapter profile, and the `vl-itree` image reference all name the
same release, and `deploy/versions.yaml` records all three values. The current target is
InvenTree `1.7.6` (API version 570), pinned by the `vl-itree` release `v2.1.0`. The
[target release](integrations/inventree.md#target-release) table lists its image digests. That
release meets the [vl-itree requirements](integrations/inventree.md#vl-itree-requirements): exact
image pins, TLS, and a password guard. A later target passes the upgrade check first, and the owner
then creates the next `vl-itree` release tag.

**Probe and capture.** Every session starts with `GET /api/`, which returns the software `version`
and the integer `apiVersion`. It then captures the instance's OpenAPI schema. Both responses are
archived to WARC. The schema is normalized, and its digest is compared with the target release's
reviewed snapshot. A mismatch means the instance changed outside the joint release. Reads continue
only when the diff of the mapped subset is `compatible`, writes stop, and the compatibility report
is raised to the operator. A snapshot is reviewed when an adapter profile names its digest, and a
capture never replaces it. The command `kn inventree probe` only reports and archives nothing.
Earlier InvenTree API changes serve only as diff-classifier fixtures.

**Upgrade check.** A new InvenTree release is adopted only after
`kn inventree upgrade-check --release <tag>` passes. The check starts the candidate release in the
test service, seeds the synthetic catalogue, and captures and diffs the schema against the current
target. It then runs the import and export suite and writes a compatibility report. A profile is
extended, or a new profile replaces it, before `vl-itree` moves to the candidate. The candidate then
becomes the next joint target.

**Mapping.** The entity class of an object selects the InvenTree resource, and an object with several
classes can have a binding for each resource. Companies with manufacturer and supplier roles map to
organization role classifications, and the loss report lists the other roles. Manufacturer
parts map to manufacturer parts (legal manufacturer plus MPN). Supplier parts and their price
breaks map to supplier offers and price observations. Generic parameters and parameter templates
map to attribute-dictionary field IDs with units. Part categories map to a KN classification
scheme through analyst crosswalks. Attachments map to document references, as links by default,
and tags map to tag concepts. An InvenTree part is the owner's internal part. It binds to a
product model or manufacturer part, and its fields are counterpart-owned by default. Stock is an
optional, read-only aggregate availability. Values that InvenTree cannot represent are listed in
the profile's loss report.

**Binding.** The exchange ledger is authoritative. Where the target release exposes model metadata,
KN also writes its KN ID and binding version under a `kn` key in the object's metadata. A metadata
KN ID with no matching ledger binding, such as on an object copied together with its metadata, is a
conflict. A copy without metadata is found by its natural key.

**Import.** An instance is an `adapter_api` source with `owner_private` rights. Values the owner
entered in InvenTree take the `owner_entered` source rank, the highest one, so they win over vendor
data and are flagged `owner_override` where they differ from first-party values. Values KN wrote
earlier come back as echoes and create no claim. The source has a resource allowlist and required
`limit` pagination. It uses
`updated_since` cursors where the profile declares them, and otherwise full listings compared by
record hash. Identity resolves by binding first, then by `inventree:<instance>:<model>:<pk>`,
then by a natural key (MPN and manufacturer, supplier and SKU, or a document's URI), then by scored
match. Imported values change
KN objects only through their update policies. A bound InvenTree object that disappears marks its
binding `counterpart_missing`, and the report names it. KN does not delete its own object, and it
does not recreate the InvenTree object without an approved plan. The binding of a price break, a
parameter or a parameter template ends when an approved plan replaces the deleted object.

**Export.** `kn inventree plan --instance <id> --profile <id>` writes a dry-run plan. The plan lists
creates and updates per object and field, with before and after values, owners, conflicts, the
loss report, and the request estimate. `kn inventree apply --plan <id>` runs an approved plan in
dependency order: companies, parameter templates, manufacturer parts, supplier parts, price breaks,
then parameters. Each write is idempotent through bindings, read back, and compared, and a receipt
is appended. InvenTree has one parameter template of a name and one parameter of a template and
object. The plan gives such a place to one reading, the same in each plan, and blocks the others
with the reason. An instance can have rules that a plan does not know. An object that it refuses is left
out with what refers to it and named, and every other object is written. A repeated apply tries it
again. Creating internal parts and categories is off by default. The owner can enable it per
export profile.

**Connectivity.** The `vl-itree` instance listens on loopback and serves HTTPS as
`https://inventree.localhost:18443`, with a certificate from a CA that is generated on the host and
trusted there. Another instance can run on another machine. KN reaches either only over HTTPS with
certificate verification. The instance profile may name a non-secret CA certificate file, such as
the root of the instance proxy's internal CA, and verification is never disabled. KN connects by
the host name of the instance's site URL, which is the name the certificate covers. Plain HTTP is
allowed only over loopback or a private Docker network on the same host, and `vl-itree` only
redirects it to HTTPS. A token never crosses a
network in plain HTTP.

**Test service and fixtures.** The Compose `inventree` profile runs the target release, and the
upgrade check runs a candidate release beside it. A seed script loads one synthetic catalogue.
Recorded WARC fixtures from the target release keep CI network-free, and `make test-inventree` runs
the live suite.

Boundary: no stock, order, build, or BOM-costing management in KN. No support for InvenTree
releases before the target. No InvenTree plugin is required; an optional read-only panel belongs to
the `vl-itree` repository. No write without an approved plan. No deletion and no personal data. KN
does not deploy or upgrade `vl-itree`. It prepares the version change and the compatibility report.

Evaluation:

- Probe and capture on the target release give a reviewed snapshot with a stable digest.
- The synthetic catalogue imports to the same KN objects, IDs, and claims on every run, and a
  second import is idempotent. Replay without network reproduces it.
- A plan is deterministic. A second apply is a no-op. Every written value reads back equal. An
  owner edit in InvenTree to a KN-owned field is imported as an owner claim and never overwritten.
  A value KN wrote is not re-imported as an owner claim. A value with a no-redistribution licence
  never leaves KN.
- A connection to a non-loopback instance over plain HTTP, or with a certificate that fails
  verification, is refused.
- An instance whose schema digest differs from the target allows reads only on a compatible diff
  and refuses writes. Planted removals, renames, read-only changes, and endpoint moves are
  classified `breaking`.
- The upgrade check reports a candidate release's differences and runs the exchange suite on it.
- `vl-itree` on the target release, reached over verified TLS, passes a read import and an
  approved write exchange with read-back.

Negative result: when the upgrade check finds that a needed field became read-only or disappeared,
the new profile marks that resource read-only and the loss report names it. The joint target stays
on the current release until the owner accepts the loss. An instance that cannot be reached or
authorized stays disabled with the reason.

### Obsidian export

`kn export obsidian --profile <id>` writes a read-only, allowlisted subset of
canonical knowledge as a ZIP that opens as a vault without plugins. Profiles in
`domains/<domain>/exports/` select:

- domain, entity classes, primary classification, and tag filters;
- time window and allowed statuses and fields;
- link depth, entity and byte limits, and evidence detail;
- attachments and the preferred language for exported fact text.

The export reads one `REPEATABLE READ` snapshot of database `kn` with an explicit as-of time.
By default it includes only accepted, export-permitted facts. Unverified candidates go in a
separate folder only when the profile opts in.

Notes:

- Note paths are stable, derived from immutable IDs and not from localized names.
- Frontmatter is flat YAML. Relations are labeled wikilinks.
- Targets outside the selection become explicit references, not broken links.
- Source and evidence notes carry URI, publisher, date, and rights.
- Pipes and unsafe HTML are escaped, and executable content is never written.
- Path normalization blocks traversal and reserved names.

`manifest.json` records the profile hash, locale, snapshot and watermarks, counts, excluded counts,
file hashes, contract digest, and generator digest. The vault is written to a temporary directory,
its links and hashes are verified, and it is zipped atomically. The same snapshot, profile, and
locale produce identical content hashes.

The default limit is 5,000 entities or 100 MB. An oversized selection is rejected, and an export
is never partial. Exports never overwrite an existing vault and never write back. Credentials, raw
caches, private URIs, and content not licensed for redistribution are always excluded.

Boundary: no synchronization, no Obsidian plugin, and no export server.

Evaluation:

- A fixture profile produces a ZIP whose manifest hashes verify.
- Every internal link resolves or is an explicit reference.
- Exported fact text preserves the original language and applies the profile's language preference.
- Restricted rights are excluded, and secrets and traversal are absent.
- A repeated export is logically identical.

Negative result: a profile that cannot stay within limits or rights is refused with an English
explanation.

### Space ELT

The space domain package, with the global SATCOM awareness pilot. The [space design](domains/space.md)
defines its contracts, rules, and sources. Sources are onboarded in this order:

1. CelesTrak GP (OMM JSON) for catalog identities and snapshot counts.
2. Launch Library 2 for agencies, launcher configurations, launch events, and pads.
3. Natural Earth for reference country boundaries.
4. Operator disclosures, through the curated method, for at least two of Starlink, Eutelsat
   OneWeb, SES O3b mPOWER, and Telesat Lightspeed.
5. Direct-to-device comparators, through the curated method, for declared NB-NTN and carrier
   direct-to-cell services and NB-NTN module prices.
6. NOAA Space Weather Prediction Center products for space weather scales, indices, forecasts
   and alerts.

The [visibility geometry method](domains/space.md#visibility-geometry) derives satellites in view
over each reviewed market from the CelesTrak element sets and Natural Earth boundaries.

Account-based or regulatory sources (Space-Track, ESA DISCOS, UNOOSA, ITU Space Explorer) are
optional refinements. Other catalogue sources stay candidates for later onboarding through the same
workflow.

Boundary: public, aggregate awareness only. No real-time tracking, no orbit-derived coverage or
availability, no address-based availability checks, and no private pricing endpoints. Visibility
geometry is a reviewed derived statistic labeled "geometry, not service": it never becomes a
coverage observation or an availability status, and propagated positions are not stored. Space
weather is awareness of issued observations, forecasts and alerts; KN never issues its own
forecast or infers a specific system's outage from an index.

Evaluation:

- Permitted live samples exist for launches, a catalog snapshot, and at least two provider
  disclosure scopes.
- Planned and actual launches, cataloged and operational spacecraft, and declared and planned
  counts are never conflated.
- Tariff comparisons keep recurring and one-time amounts, country, currency, customer class, tax
  basis, and date separate.
- Unknown values display as unknown.
- Visibility statistics reproduce from pinned element sets, market geometry, mask, grid and method
  version; a stale element set gives a missing reason, and no statistic reaches coverage.
- Space weather forecasts keep their issue time and never overwrite observations.
- A rebuild from the archive reproduces the domain.

Negative result: an inaccessible source gets a documented blocker and either an approved substitute
or an explicit deferral. Data is never invented to pass a test.

### Space programs and product portfolio

Analysts need to see which products an open space ecosystem needs, which programs combine them into
one end result, and which requests, partners and funding move them forward. This capability extends
the space domain. All existing space classes, axes, tables and sources stay as they are, and any of
their objects can take part in a portfolio or a program. The
[design](domains/space.md#product-portfolio-and-programs) gives the meaning, sources and first
content, the HSN open ecosystem summary supplied by the owner. The
[data structures](domains/space-portfolio.md) define the records.

- **Product portfolio.** A portfolio groups product categories by domain in a reviewed concept
  scheme. An entry links a category to any product, launcher, spacecraft, terminal, facility,
  software or service, with its offering organization. A category without an entry shows as an open
  need. One item can belong to several categories and portfolios. Each product keeps its manufacturer,
  version and specifications with unit, conditions and source. Specifications use the shared attribute
  dictionary and parameter observations, extended with space attributes.
- **Open product list.** The list of products is never closed. Any new product that relates to a
  portfolio domain joins it as data, from a known source, a new source or a curated row. A product
  that fits no category yet is listed directly under its domain, and a category can follow later.
- **Current technology.** Versions, physical units, tests, milestones and production rates are dated
  records beside the products and programs. A program that depends on an unproved technology shows it.
  The [current technology design](domains/space-technology.md) defines them.
- **Programs with a common end result.** A program states its end result, components, participants
  with roles, budget, dependencies and measurable outcomes. A component names a product category and,
  once known, the product that fills it. Outcomes keep the target apart from the achieved result.
- **Interfaces and interoperability.** Interface specifications have editions. A test result names
  the implementations, the interface edition, the conditions and the outcome.
- **Technology requests.** A request runs from user need and gap to the required product and
  interfaces, measurable outcome and TRL, partner contribution, experiment, budget and timeframe, and
  data, IP and security conditions. An answered request links to its joint work package.
- **Funding opportunities.** Calls, challenges and competitions keep their publisher, native ID,
  dates, budget and conditions, and link to the requests and programs that they can support.

Categories, roles and statuses are reviewed vocabulary. A new one is a seed row, not a contract
change. The owner's document supplies the portfolio and program structure. Product data comes from
[sources that describe specific products](domains/space.md#product-data-sources), each through normal
onboarding. Program and funding pages that the document cites stay reference links, not data sources.

Boundary: KN records and explains programs. It does not run them: no task assignment, approval flow,
budget control or submission of proposals. A plan, target or potential partner is shown as such and
never as an achieved result or a confirmed commitment.

Evaluation:

- The HSN document loads all six portfolio domains, all five programs with every named component, and
  the three coordination routes. Every row resolves to its page and section.
- A fixture program from another publisher and a second portfolio load with seed rows and data only,
  with no code or contract change.
- A target without an achieved result shows as not demonstrated. A potential partner never appears as
  confirmed. A measure without a stated value keeps its missing reason.
- A program dossier shows components, open needs, participants, outcomes, dependencies, requests and
  funding in the CLI and both dashboard locales.
- A specification keeps its original and normalized unit, conditions and version. An expected
  attribute without a value shows its missing reason.
- A proposed entry never shows as confirmed, and a rejected one does not return after a rebuild.
- A recovery, a reflight, a design goal and an achieved rate never show as one another. A value of one
  design version never shows for another version.
- Every portfolio category lists named products with manufacturer, cited specifications and source, or
  shows as an open need with the sources that were searched. One product from two sources is one object.
- A product that appears in a later source edition, and one that fits a domain but none of its
  categories, join the portfolio with no code, contract or vocabulary change. Neither is dropped.
- Existing space vocabulary IDs, tables and fixtures are unchanged, and two rebuilds are identical.

Negative result: a product source whose terms forbid collection gets a documented blocker and the
curated method where permitted. A category that no permitted source covers stays an open need.

### Orchestration

Kestra OSS runs standalone with a PostgreSQL backend in its own `kestra` database. It uses the
Process task runner inside a dedicated non-root image that contains the pinned `kn` package and
runs `kn source run`. No host Docker socket is mounted.

Flows are generated from enabled crawler configurations with an approved cron schedule. They use
namespace `kn.<domain>`, the source slug as flow ID, UTC cron, concurrency 1, and retries only
for transient error classes. They are
deployed through the Kestra API with scoped credentials, and a check detects drift. dbt refreshes
are debounced. The engine stays fully usable without Kestra through the CLI. Kestra's native
administration UI uses English.

Boundary: Kestra metadata is never a business data model, and no flow runs shell built from
external input.

Evaluation:

- Flow generation is deterministic and selects only enabled sources with a cron schedule.
- A scheduled run over a declared window records correct statuses within request budgets.
- A worker killed mid-run retries without duplicates.
- A restart resumes from the committed checkpoints.

Negative result: when the pinned Kestra release lacks a working Process runner, a dedicated
constrained worker service takes its place. The Docker socket is still never mounted.

### Space dashboards

dbt models build the `analytics` marts listed in the [space design](domains/space.md#analytical-marts),
including `data_freshness`, `run_quality`, and `fact_evidence_lookup`. Superset reads only
`analytics` through a read-only role. SQL Lab is restricted to permitted schemas. The database role
limits the time, the temporary disk space and the sessions of its queries. PostgreSQL has no row
limit for a role, so the Superset server configuration caps the rows, and no user can raise it.

The dbt project, Superset, the dashboard generator and "Why this fact?" form one service for every domain.
It is built and audited on fixtures before the first domain uses it, and a domain adds only marts and
dashboard definitions.

Dashboards are code. A semantic definition generates locale twins (`en` and `uk`) with stable UUIDs
over the same datasets and filters, and a drift check compares exports with the generated bundles.

The dashboards are:

- Global SATCOM Overview, including a space weather panel;
- Service and Tariff Comparison;
- Market Coverage and Availability (map);
- Launchers, Launches and Satellite Models;
- Portfolio and Programs (product categories, open needs, end results, requests and funding);
- Acquisition and Operations (source status, freshness, run quality, review queue).

[Object dossiers](#object-dossiers) add one System Dossier page per watched satellite system,
following the [space system profile](domains/space.md#system-dossier), and one Program Dossier page
per watched [program](#space-programs-and-product-portfolio).

[GDELT dashboards](#gdelt-dashboards) later adds the technology watch section. Every business
dashboard shows freshness and staleness. Maps use validated PostGIS GeoJSON and work without a paid
or external basemap.

Boundary: no custom BI frontend, and no hidden manual-only dashboard state.

Evaluation:

- Bundles deploy reproducibly in both locales with identical filter results.
- Point and MultiPolygon layers render with real licensed boundaries and labeled observations, and
  tooltips show source and time.
- Date filters change rows.
- SQL Lab cannot read `raw`, `evidence`, or restricted data.
- Screenshots in both locales show Cyrillic, missing-value labels, and freshness.

Negative result: if a Superset chart cannot render mixed layers, synchronized per-layer charts
replace it. If polygons cannot render, map acceptance is blocked and the chart choice goes to the
owner.

### Object dossiers

An analyst tracking a technology wants the same facts for every object of interest, such as every
satellite system, terminal model or chip family, without designing a new page each time. A
reviewed watch list names the objects of an entity class, and a reviewed dossier profile declares
the fields, relations, matrices, milestones and change window shown for that class. Follow the
[object dossier method](object-dossiers.md). The space system profile covers about 25 satellite
systems as its first use.

A profile compiler turns each profile into one SQL projection of typed rows keyed by object,
field, dimension and observation keys, with validity intervals. `kn dossier show` and
`kn dossier changes` query that projection; dbt materializes the same SQL for one generic
Superset template keyed by entity class and object ID, with native filters and URL-parameter
drill-through. Value explanations reuse [lineage](#object-identity) and "Why this fact?". A new
class needs a profile and fixtures, not dashboard code. The terminal-model profile is the
second real class. Watched systems resolve to KN IDs through reviewed identity decisions.

Boundary: read-only. Profiles reference registered field IDs and relations only and never derive
values; derived columns such as a frequency band are reviewed fields of the owning domain. A
watch-list identifier that matches no object or several objects is reported, never guessed.
Every value carries its claim or missing reason. Values without permitted evidence show as
"not loaded" or "restricted".

Evaluation:

- A fixture class and the space system profile render from one engine with no class-specific
  code, in the CLI and in both dashboard locales with the same values and labels.
- Unknown field IDs, sums over non-additive fields and matrix values landing in two cells are
  rejected.
- Every shown value explains to its claim. The change log lists only changes in its window, and
  output is identical across two rebuilds and at a fixed as-of date.

Negative result: a field that no approved source populates stays visible with its missing reason;
a class whose profile cannot be validated is not rendered.

### Topic investigations

An analyst following a technology needs to decide what changed, what works under which conditions,
and what observation could change that decision. A topic investigation is a saved, reviewed
question profile within a domain. It is distinct from the space ontology's `Mission` class. Keep
the overview usable without selecting one.

Implement the [investigation method](topic-investigations.md) with both
[space profiles](domains/space.md#satcom-investigations). Support question and baseline editing
by reviewed profile revision, evidence gathering and gap review, matched comparisons, dated
briefs, change detection and bilingual drill-down to permitted evidence and back. Briefs select
evidence at an explicit [decision-date valid time](#selection-at-a-valid-time).

A [technology question](domains/microelectronics.md#technology-questions) asks which existing products
and technologies could meet a stated need. It is a profile like any other: the need, the requirements
with units and conditions, the lowest accepted maturity and the candidate rule are reviewed data. The
answer lists candidates, evidence, unknown values and the source that could fill each gap.

Operating know-how is knowledge to gather, not an experiment to run. A know-how claim states
that an action or configuration on a subject changes a quantity under stated conditions, such
as enabling a direct IPv6 peer path on a satellite terminal model to lower latency. Know-how
claims use a platform observation contract in the `evidence` schema, so rights, withdrawal,
corrections and origins apply as for any claim. Analysts add them as curated rows with a cited
capture, or flagged `not_archived` when the site's terms forbid one. Trust is the claim's
verification state plus its evidence class. A `not_archived` row is never verified or canonical,
a reported effect never becomes a measured value, and KN never runs or collects tests.

Boundary: advisory only. No automatic source enablement, active network tests, account changes,
prediction of deployment, or publication of model inference as verified evidence. Owner-private
evidence appears only in CLI briefs and shows as restricted in every dashboard bundle. A value
derived from any restricted operand inherits the most restrictive rights class.

Evaluation:

- Replay both profiles from pinned fixtures. Every conclusion resolves to its inputs, conditions,
  review and method. A revision preserves the earlier answer. Duplicates generate no new signal.
- Know-how claims keep their condition set and evidence class. Two copies of one report count as one
  origin, and a reported effect never satisfies a measured threshold.
- Pass every [space decision case](domains/space.md#decision-cases) with zero unsupported
  promotions. A counterexample reopens only affected answers. A third fixture profile reuses
  the same engine without a schema or dashboard fork.
- Three technology questions for unlike needs build with the same code, and a fourth needs only a
  profile. A candidate without a value for a requirement is unresolved, and a project or publication
  never counts as an available product.
- Both locales return identical IDs and preserve date and market through drill-down and return.
  Withdrawing permission removes protected content from every served surface, including history.
- Replay pins identity resolution at the manifest's identity-log position, so a later merge or
  split cannot change an earlier answer. A refresh with no new records detects effective dates,
  expiries and deadlines.

Negative result: an inconclusive or contradicted answer is useful when the brief identifies
the limiting evidence and next discriminating check. Missing provenance or leaked data fails.

### Constraint discovery

Analysts need to notice when independent changes make an earlier-rejected opportunity viable, and
to keep an honest record of what they predicted. Follow the
[constraint discovery method](constraint-discovery.md). Reviewed mechanism cards describe how
something might work independently of products and domains. Reviewed opportunity files state the
thresholds a candidate must cross to beat the best evidenced option in a declared candidate set.
Gaps recompute from evidence, and frozen forecasts are scored when their outcomes arrive.

Boundary: advisory only. Opportunities, mechanisms and forecasts are reviewed records. No
automatic promotion. Mechanisms never merge entities or transfer verification. Every frozen
forecast that reaches an outcome is scored, and none is hidden after resolution.

Evaluation:

- Recover a cross-domain analogy without shared keywords. Reject a same-label decoy and
  distinguish local adaptation from a fixed central schedule.
- Explain every opportunity through its thresholds, operands, counterexample and next test.
  Future observations cannot change earlier rankings.
- Forecast scores reproduce from the ledger: Brier and log scores by forecast class with a
  calibration table, the frozen reference forecast scored alongside, and the unscored share.
  A forecast merged after its resolution date is rejected.
- A reconstructed-corpus backtest compares yield with a keyword watch at equal total reviewer
  minutes, including setup for both arms.

Negative result: a backtest that is infeasible, not authorized or not independently judged
closes negative in the [closed-research register](../impl/future-research.md) with its reason.
A discovery advantage that does not hold is reported as unproven. Release readiness accepts a
recorded negative for the backtest, and a narrowed release scope can defer the capability.

### GDELT ELT

GDELT is a discovery layer; see the [GDELT design](domains/gdelt.md). The full official
dictionaries (CAMEO event codes, actor types, countries, GKG themes, GCAM codebook) are imported as
sources with edition and checksum. The proposal workbook holds only subsets of them. DOC 2.0 API
watch manifests, with `en` and `uk` aliases, cover approved space and microelectronics technology
topics.

Queries split time windows when a result cap is reached, record truncation, deduplicate by
normalized URL, and keep metadata and permitted excerpts only. Candidate links to space and
microelectronics entities go to review. Selective GKG, Events, and Mentions import from the
15-minute files, filtered by watch criteria, is an optional refinement. BigQuery is used only with
an explicit budget approval.

Boundary: no full archive mirror, no claim of exhaustive coverage, and no paywalled full text. News
never updates truth, ownership, or lifecycle automatically.

Evaluation:

- Fixture and approved live-smoke queries handle pagination and truncation.
- Signals stay unverified, with their original source and native field semantics.
- Coverage statistics name the watch filters, the window, and missing intervals.

Negative result: if the current DOC API limits make a watch unusable, the limitation is recorded and
the watch is narrowed, or the optional selective file import is used instead.

### GDELT dashboards

The `technology_signal_daily` mart (date x domain x topic x unique source document) and the
technology watch section of the acquisition dashboard, in both locales. They label the monitored
sample and the review state of candidate links.

Boundary: no global event-frequency claims. Volume charts state their denominator and watch scope.

Evaluation: dashboard bundles deploy in both locales. Signal counts match fixture expectations, and
syndicated duplicates are counted once per story cluster.

Negative result: a metric whose denominator cannot be established is not shown.

### Microelectronics ELT

Low-power sensing, compute, FPGA, edge AI, power, and RF. Prospective technology comes first, with
product baselines in parallel; see the [microelectronics design](domains/microelectronics.md).

- Products, families, models, MPNs, dies, IP blocks, and development kits are typed separately.
  Families, models, manufacturer parts, orderable variants, and supplier offers are the shared
  [part and supply model](#part-and-supply-model) classes. The domain adds dies, IP blocks, kits,
  facilities, projects, benchmarks, and condition-bound observations.
- Condition-bound observations follow the attribute dictionary and comparison profiles.
- [Technology watches](domains/topic-watches.md) combine existing technology and application tags
  with narrower search terms. A phrase match is a candidate for review. It cannot establish a
  classification by itself.
- Legal manufacturer, design location, wafer fab, assembly and test site, and parent ownership are
  separate facts.

The domain starts as an [MVP](#microelectronics-mvp) that uses only open sources: no account, no
login and no page saved by the owner. They are MLPerf Tiny results, CORDIS project records, open
publication metadata, public manufacturer pages and files, and curated datasheet observations. Every
permitted response and file is archived first, so that later extraction needs no second collection.
Distributor APIs and restricted vendor content follow after the owner accepts the MVP. The
[target-market policy dimension](domains/microelectronics.md#target-market-policy) adds dated, cited
trade and export-control information alongside technical comparisons. Selecting a market changes the
policy detail only. Technical rank, score, and membership depend solely on the comparison profile
and its measurement conditions.

Boundary: no ranking on headline TOPS, and no origin inferred from headquarters. An announcement is
not availability.

Evaluation:

- MPN identity requires the legal manufacturer and the exact MPN.
- The domain rebuilds from its archive without a network, and a coverage report shows known and unknown
  values by product class and comparison profile.
- A record with unknown required comparison fields is excluded from matched ranking but stays
  visible.
- Units and conditions round-trip.
- Benchmark versions and power boundaries are kept.

Negative result: a profile whose required conditions no source supplies stays unranked with the
missing fields listed.

### Microelectronics dashboards

Bilingual comparison dashboards that compare only matched condition sets, a technology scouting view
that shows the analyst rubric as an editable policy (not a prediction), a technology landscape over
products, projects, publications and benchmark results, a data coverage view, and the technology
watch. For a selected topic and period the watch shows newly seen records and source revisions
across those four classes, with the source date, evidence and coverage of each approved source. The
MVP answers reviewed [technology questions](domains/microelectronics.md#technology-questions) from
the same data.

Boundary: no ranking across comparison groups, and no comparison of advertised peak values against
measured results without a label.

Evaluation: bundles deploy in both locales. Fixtures prove that incomparable records never share a
ranking. A record or revision that matches several topics appears once in the combined view.
Replaying the same archive leaves its review period unchanged.

Negative result: a comparison that cannot be matched is shown as a list of candidates with their
missing conditions. An MVP whose questions need no second source, or find no evidence, is reported
as such. The watch distinguishes a period with no matches from missing or incomplete coverage.

### AI and robotics ELT

AI model releases, robots and their components, and the evidence about them; see the
[AI and robotics design](domains/roboai.md).

- AI model family, model release, dataset, benchmark, and benchmark result are separate classes. A
  release is identified by its developer, exact name, and version, plus the weights digest where
  weights are published. Quantized, distilled, merged, and fine-tuned derivatives are separate
  releases linked by typed lineage. Nothing merges on a family name.
- Robot families, models, and components are the shared
  [part and supply model](#part-and-supply-model) classes. The domain adds robot systems,
  conformity claims, regulatory classifications, aggregate deployment statistics, and incident
  reports. Robot identity requires the legal manufacturer and the exact model designation.
- Results are condition-bound observations: benchmark version, harness version, prompting,
  decoding, tool use, and evaluator, and for robot policies the embodiment, simulation or real
  hardware, trial count, and autonomy mode. Rated robot values keep their test conditions.
- A maturity ladder separates announcement, research result, recorded and independent
  demonstration, pilot, commercial availability, and fleet deployment. Only the last two count as
  available.
- Legal categories (EU AI Act, Machinery Regulation) are cited by provision and application date.
  An analyst classification is a reviewed claim, never a legal determination. Incident reports and
  preference leaderboards are signals under [rule 8](#knowledge-integrity-rules).

The first sources are structured: the Epoch AI notable-models dataset, then Hugging Face Hub
model and dataset metadata, then curated robot datasheet observations for the watchlist families.

Boundary: public or licensed technology and market evidence only. KN stores metadata, links, and
hashes, never model weights, training data, dataset episodes, or robot telemetry. No tracking of
individual robots or people, no ranking on a single headline benchmark, and no compliance
determination.

Evaluation:

- Release identity requires the developer, exact name, and version, and a derivative never merges
  with its base.
- Results with different benchmark or harness versions, settings, or embodiments never share a
  comparison group. A success rate without its trial count is excluded from ranking but stays
  visible.
- An announcement or a demonstration never sets commercial availability.
- Units and test conditions round-trip.

Negative result: a profile whose required conditions no source supplies stays unranked with the
missing fields listed. A source whose terms forbid keeping its metadata stays a candidate or is
rejected.

### AI and robotics dashboards

Bilingual dashboards: a model release landscape with access, licence, and lineage; benchmark
comparisons that group only matched settings; a robot platform comparison per profile with
maturity levels; and a regulation and standards view of cited categories and editions.

Boundary: no ranking across comparison groups, no single overall model score, and no availability
shown below the commercial maturity level.

Evaluation: bundles deploy in both locales. Fixtures prove that results with different settings
never share a ranking and that the maturity filter changes rows.

Negative result: a comparison that cannot be matched is shown as a list of candidates with their
missing settings.

### Distributed edge ELT

Technology awareness for SIGINT-related RF sensing and for big data on distributed edge devices;
see the [distributed edge design](domains/distedge.md). The domain covers software-defined radios,
receivers, spectrum monitoring and direction-finding products, timing, edge compute nodes, data
links, edge data and learning software, interface standards, spectrum allocations, export-control
references, research, and the industrial ecosystem.

- Hardware families, models, and parts are the shared supply classes. RF and compute parts that the
  microelectronics domain owns are linked, never redefined. Software projects and releases,
  interface standards, equipment authorizations, spectrum allocations, benchmark results, datasets,
  and aggregate occupancy statistics are domain classes.
- RF parameters are condition-bound observations: tuning range per path, instantaneous bandwidth at
  a sample rate and converter mode, noise figure at a frequency and gain, scan speed at a
  resolution bandwidth, and bearing accuracy in a stated test environment. Frequency coverage is a
  numeric range; ITU and IEEE band labels are derived tags with their rule.
- Spectrum allocations keep their jurisdiction, numeric range, service, primary or secondary
  status, footnotes, effective interval, and source table. Export-control entries are cited through
  the shared [target-market policy dimension](domains/microelectronics.md#target-market-policy) and
  never inferred from technical parameters.
- Edge software keeps its release, licence, and delivery semantics. Benchmark results keep their
  harness, message size, durability setting, and hardware.

The first sources are the CNCF landscape data, the CEPT European frequency allocation
information, curated datasheet observations for watchlist SDR, receiver, and edge products, and
MLPerf Inference edge results through the microelectronics MLPerf parser.

Boundary: KN is not a SIGINT, surveillance, or electronic-warfare system. It never captures,
records, demodulates, or decodes radio signals. It never stores communications content,
emitter-level identifiers, emitter, sensor, or device locations or tracks, classified, leaked, or
unlawfully obtained material, or operational procedures for interception, jamming, or evasion.
Intake refuses these content classes, declared as domain data and checked by a general engine
rule. Aggregate spectrum occupancy published by a regulator or researcher is allowed as a cited
observation. Datasets are metadata only unless their licence permits copies and they contain no
third-party communications. KN never decides whether a transaction is lawful.

Evaluation:

- A fixture of each refused content class, such as an I/Q recording, a decoded payload, or an
  emitter identifier with a location, is refused before staging with a stable reason.
- Product identity requires the legal manufacturer and the exact model, and observations under
  different conditions never share a comparison group.
- Overlapping allocations in two jurisdictions stay separate with their dates, and a superseded
  allocation stays as history.
- No product receives an export-control entry that no source states.

Negative result: a source whose content cannot be separated from the refused classes is rejected.
A profile whose required conditions no source supplies stays unranked with the missing fields
listed.

### Distributed edge dashboards

Bilingual dashboards: RF product comparisons per profile within matched conditions, an edge
platform landscape with releases, licences, and benchmark results, a spectrum allocation view by
jurisdiction, range, and date, and a technology watch of research and funding signals. Allocation
and export-control panels show cited measures beside technical comparisons and never change a
rank.

Boundary: no map or display of emitters, sensors, or devices, no live spectrum display, and no
ranking across comparison groups.

Evaluation: bundles deploy in both locales. Fixtures prove that incomparable records never share a
ranking, that switching jurisdiction changes only the cited allocation and policy detail, and that
band filters select by numeric range.

Negative result: a comparison that cannot be matched is listed with its missing conditions.

### Operations hardening

- **Access.** A reverse proxy with TLS and authentication fronts Superset and Kestra on a private
  network. Superset roles are `analyst_read`, `dashboard_author`, and `admin`.
- **Backups.** Nightly compressed per-database backups plus globals, committed batches and
  withdrawal and purge records from `KN_RAW_ARCHIVE_DIR`, decision logs, the identity event log,
  the exchange ledger, investigation run manifests,
  and Git release artifacts. Rebuild the fetch index in `KN_RAW_INDEX_DIR` after restoring the archive.
  Copies are kept for 7 days daily and 4 weeks weekly. Proposed objectives are RPO <= 24 h and
  RTO <= 8 h, validated by a restore drill. An off-host encrypted destination is required beyond
  development. The off-host backup of the durable inputs is a copy of the
  [data lake](#one-data-lake-on-several-computers).
- **Disk.** Logical quotas over 4,000 GB:

| Use | GB |
| --- | ---: |
| PostgreSQL data and WAL | 1,200 |
| Raw archive | 1,000 |
| Export, cache, temp | 200 |
| Local rolling backups | 600 |
| Images, models, logs | 300 |
| Free reserve | 700 |

Non-essential ingestion stops at 80% usage, and non-critical writes stop at 90%.

- **Memory.** Starting budgets at 32 GB, to be replaced by measurements:

| Service | Budget |
| --- | --- |
| PostgreSQL | 9 GB |
| Kestra | 4 GB, JVM capped near 2 GB |
| Superset web | 3 GB |
| Redis | 0.5 GB, if required |
| Superset worker (optional) | 2 GB |
| Proxy | 0.25 GB |
| On-demand tools | 2-3 GB |
| Optional inference | 4-6 GB host RAM |
| OS reserve | at least 5 GB |

  Heavy jobs (dbt, export, inference, document extraction) never run concurrently when their
  measured sum breaks headroom.

- **Core efficiency.** Compare equivalent pipelines under the [efficiency
  protocol](core-efficiency.md#architecture-options-and-experiment). Record a decision including
  parity, whole-job resource use and adoption costs. Retaining Python is a valid result.
- **Performance.** On the target server, with 50k catalog rows, 100k article rows, and 1M
  observations, a warm aggregated dashboard and a map of up to 5k features each reach p95 <= 5 s,
  with 2 readers and 1 ingest running. Ingestion stays bounded with no out-of-memory failure.
- **Security.** The suite proves:
  - schema isolation between domains;
  - no DDL by loaders;
  - denied restricted facts and unauthorized users;
  - secrets absent from logs and ZIPs;
  - SSRF, archive-traversal, and decompression-bomb limits;
  - no counterpart write without an approved plan, and no personal data in counterpart reads.

Boundary: no high availability and no promise of zero downtime.

Evaluation: a restore into an isolated instance passes hash, constraint, and dashboard checks with
the achieved RPO and RTO recorded. The performance and security suites pass on the target host.

Negative result: an objective that is not met is recorded with its measured value. The owner then
adjusts the objective or the hardware.

### Release readiness

The owner approves a release scope, which by default covers the core engine (including object
identity, data interchange, and InvenTree exchange), every domain's ELT and dashboards,
Obsidian export, localization, and operations hardening.

- **Migration tool.** SQLAlchemy metadata and Python Alembic revisions generated from reviewed
  contract diffs; no handwritten SQL deployment scripts.
- **Baseline.** Freeze the existing editable development contracts and baseline at `1.0.0`.
  Dataset version and digest recording already exists; later versions get separate revisions.
- **Interchange freeze.** The interchange contract is frozen at `1.0.0`. The joint release names its
  target InvenTree release, and `vl-itree` pins the same image tag.
- **Switch.** The environment is marked released, which refuses rebuild.
- **Checklist.** Every capability's evaluation has evidence.

Boundary: no compatibility promises before this switch.

Evaluation: migrating an empty database and a `1.0.0` -> `1.1.0` additive change preserves records,
identifiers, and provenance. A breaking change without a migration plan is refused. Drift is
detected. Rebuild is refused in the released environment.

Negative result: if an evolution cannot be generated safely, refuse it until a reviewed Python
expand/backfill/contract migration and preservation tests cover the gap.

### AI extraction

An optional local `llama.cpp` server with CUDA under the Compose `gpu` profile proposes candidate
claims and translations from permitted text. For [constraint discovery](#constraint-discovery)
it can also propose candidate mechanism role mappings and counterexamples, which stay candidates
with input IDs and model revision and replay without inference. The model and quantization are
chosen by benchmark and licence within the measured 16 GB VRAM. Prompts and schemas are
versioned in Git, and the model digest, prompt revision, and settings are recorded.

The service has no tools, network, SQL, secrets, or write access. Its output is validated for type,
unit, source span, and uncertainty. Critical facts need human review. Translations are derived text
with provenance, and the original is kept.

Boundary: never a truth authority, DDL engine, or orchestration agent. The CPU path and all
structured ingestion work without it.

Evaluation: against manually labeled fixtures, precision, recall, coverage, and hallucinated-evidence
counts are reported, with zero unsupported published claims. Ingestion is unaffected when the
service is down.

Negative result: a model that cannot meet the gate within the VRAM budget is not enabled.

## Capability Registry

Every product capability appears here exactly once. Status is `planned` when the capability is
specified and has open plan work, or `shipped` when current-state documentation describes its
available implementation. Capabilities that the starter template provides are described in the
[contributor guide](../guide/README.md) instead, so the current-state area holds only this
project's own product behavior. A shipped capability may still have optional extension work.

Registry rows identify capability owners. The agent lane orders delivery groups by their
prerequisites and the result each group supplies. Each group is a milestone and ends with an
implementation audit.
The human lane retains registry grouping. MODEL and DELIVERY classify task evidence. Select
ready required tasks in written order before optional work.

| # | Capability | Status | How it is evaluated | Implementation |
| --- | --- | --- | --- | --- |
| 1 | `reproducible-environment` | shipped | A fresh locked environment reaches the complete CI gate without manual repair | [Development guide](../guide/development.md) |
| 2 | `project-identity` | shipped | Import, CLI, and distribution-build tests agree on the `kn-event-horizon` identity | [Product core](../impl/current/product-core.md) |
| 3 | `documentation-integrity` | shipped | Link, registry-plan, task-lane, delivery-group audit gates, metadata, ordering, prerequisite, forward-language and closed-research checks pass over fixtures and the repository tree | [Documentation checks](../guide/development.md#documentation-checks) |
| 4 | `runtime-platform` | shipped | Pinned Compose database reaches healthy from empty volumes, keeps data across restart, publishes its port on loopback only, and serves integration tests on the development host | [Runtime platform](../impl/current/runtime-platform.md) |
| 5 | `data-contracts` | planned | Contracts compile deterministically, invalid contracts fail, drift fails CI, rebuild creates every schema, loaders cannot run DDL; the integrated core/domain baseline passes before release approval | [Compiler and development rebuild](../impl/current/data-contracts.md) |
| 6 | `ontology-taxonomy` | planned | Every proposal row is classified, identifiers are stable, invalid hierarchies are rejected, SKOS round-trips | [Semantic model, reviewed seeds and SKOS export](../impl/current/ontology-taxonomy.md) |
| 7 | `evidence-model` | shipped | Conflict, time, provenance, update policy, selection at a valid time and replay pass; optional version-bound human verification covers every registered dataset | [Evidence contracts, canonical selection, review queue and human verification](../impl/current/evidence-model.md) |
| 8 | `object-identity` | planned | KN IDs survive rebuilds; lifecycle, matching, partial-update, and lineage fixtures pass; calibrated classes meet the precision gate | [Registry, lifecycle, matching and change tracking](../impl/current/object-identity.md) |
| 9 | `raw-archive` | shipped | WARC and blob round trips, compatible metadata reads, atomic commit, index recovery, redaction, retention, and integrity checks pass | [Archive, fetch ledger, verification and restore](../impl/current/raw-archive.md) |
| 10 | `part-supply-model` | shipped | Every vendor coverage group maps or records an exclusion; part, variant, offer, price, and substitute fixtures pass | [Coverage matrix, supply contract and attribute dictionary](../impl/current/part-supply-model.md) |
| 11 | `source-management` | shipped | Catalogue import, lifecycle decisions, bounded sampling, enablement validation, error mapping and onboarding fixture checks pass; run status matches fixtures | [Catalogue, crawler validation, onboarding and status](../impl/current/source-management.md) |
| 12 | `ingestion-engine` | planned | Failure-mode fixtures yield declared statuses without cursor jumps; two rebuilds produce identical canonical tables; a prefetched package gives one snapshot from every location; auth profiles, keyed request templates, HTML pages and files report each failed key with its code and replay from the archive; a changed mapping or parser applies to archived captures without a request | [HTTP and curated snapshots, replay and checkpoints](../impl/current/ingestion-engine.md) |
| 13 | `data-interchange` | shipped | Contract diffs enforce version bumps; packages reproduce and equal the instance; three-way sync fixtures pass | [Data interchange](../impl/current/data-interchange.md) |
| 14 | `inventree-exchange` | shipped | The target release imports deterministically; approved plans apply idempotently with read-back; schema drift blocks writes; the upgrade check classifies candidate releases; `vl-itree` passes read and write exchange | [Schema registry, adapter profile, read import, write export and upgrade check](../impl/current/inventree-exchange.md) |
| 15 | `obsidian-export` | planned | Fixture vault verifies hashes and links, excludes restricted rights and secrets, and reproduces identically | - |
| 16 | `space-elt` | planned | Permitted live samples load; launch, catalog, count, and tariff semantics are never conflated; visibility geometry never becomes coverage; space weather forecasts keep their issue time; rebuild reproduces the domain | [Space domain model](../impl/current/space-domain.md) |
| 17 | `orchestration` | planned | Generated flows are deterministic; a scheduled window respects budgets; killed runs retry without duplicates | - |
| 18 | `space-dashboards` | planned | Bilingual bundles deploy reproducibly with equal filter results; maps render licensed boundaries; SQL Lab stays read-only | - |
| 19 | `gdelt-elt` | planned | Dictionaries carry edition and checksum; DOC queries handle caps and truncation; signals stay unverified | - |
| 20 | `gdelt-dashboards` | planned | Watch dashboards deploy in both locales with stated denominators and story-level counts | - |
| 21 | `microelectronics-elt` | planned | MPN identity, condition-bound observations, and matched-comparison exclusion fixtures pass; the open sources rebuild from the archive without a network | - |
| 22 | `microelectronics-dashboards` | planned | Bilingual comparison bundles never rank incomparable records; the MVP answers the owner's technology questions with cited evidence or named gaps | - |
| 23 | `localization` | planned | Dashboard and map keys, formatting, and screenshots pass in `en` and `uk`; text facts retain original language and optional translations | [Catalog core](../impl/current/localization.md) |
| 24 | `operations-hardening` | planned | Core efficiency decision, restore drill, performance gate, and security suite pass on the target host with measured objectives | - |
| 25 | `release-readiness` | planned | Migration mode preserves data, refuses breaking changes and rebuild, freezes the interchange contract, and every evaluation has evidence | - |
| 26 | `ai-extraction` | planned | Labeled fixtures show zero unsupported published claims within the VRAM budget; ingestion is unaffected without it | - |
| 27 | `book-sources` | shipped | The pinned fixture package imports with page-and-span evidence and a classified reconciliation, `local-only` has no export audience, repetition is `not_modified`, and hostile packages are refused | [Book sources](../impl/current/book-sources.md) |
| 28 | `roboai-elt` | planned | Release identity, derivative lineage, matched-setting result and maturity fixtures pass; announcements never set availability | - |
| 29 | `roboai-dashboards` | planned | Bilingual bundles never rank results with different settings, and maturity filters hold | - |
| 30 | `distedge-elt` | planned | Refused content classes are rejected before staging; condition-bound RF observations, allocation history and cited export references pass | - |
| 31 | `distedge-dashboards` | planned | Bilingual bundles never rank incomparable records, and a jurisdiction switch changes only cited detail | - |
| 32 | `supplier-inquiries` | planned | RFI, RFP and RFQ fixtures reproduce eligible contact lists, trace answers to requests, protect private replies and exclude expired quotes from current offers | - |
| 33 | `topic-investigations` | planned | Replay two SATCOM topic investigations with cited decisions, matched comparisons, no unsupported promotions and equal bilingual drill-down | - |
| 34 | `constraint-discovery` | planned | Constraint gaps recompute and explain from fixtures, frozen forecasts are scored with a proper scoring rule, and a reconstructed-corpus backtest reports yield against a keyword watch or closes negative | - |
| 35 | `object-dossiers` | planned | Watch lists and dossier profiles render every watched object of a class from one engine in the CLI and both dashboard locales, with cited values, missing reasons and no class-specific code | - |
| 36 | `space-programs` | planned | The HSN document loads every portfolio domain, program, component and coordination route with page evidence; a second portfolio and program need data only; every category lists cited products or an open need; targets and potential partners never appear as achieved or confirmed | - |
| 37 | `vendor-search` | shipped | Each listed vendor opens only in a way its terms permit; the page loads nothing from a network; unequal conditions are never compared; distributor notes are never stored or exported | [Vendor search](../impl/current/vendor-search.md) |

## Extending This Specification

A capability gap is a product discovery, not an automatic refusal and not permission for silent
scope growth. Use this lifecycle in order:

1. State the problem in operator or domain terms.
2. Amend the owning section of this specification, including what the capability does not do.
3. Declare the measurement, acceptance signal, and valid negative result before implementation.
4. Add a `planned` registry row with that evaluation.
5. Place tasks in delivery groups, declare the owning capability in `Serves`, and include the
   closing audit and consumer prerequisites.
6. Build and evaluate, document available behavior under current state, remove finished plan scope,
   and change the registry row to `shipped` with its implementation link. Follow the
   [completion workflow](../guide/planning-workflow.md#completion-transition) for the evidence and
   dependency handoff.

When implementation reveals that an existing capability has the wrong boundary, update its section
instead of creating an implementation workaround that the specification cannot explain.

## Specification and plan integrity

The registry and [implementation plan](../impl/plan.md) are two views of one product. The executable
contract requires:

- every task serves a registered capability and identifies its delivery group or human-lane capability;
- every capability declares an evaluation;
- every planned capability has at least one open task;
- every shipped capability links to its current-state documentation, or to the contributor guide
  when the template provides it;
- human-lane groups follow registry order; each agent delivery group is contiguous;
- every task declares the required outcome, boundary, execution, and acceptance fields;
- lane statuses match whether an agent can finish independently or a human action gates acceptance;
- required agent tasks precede all optional agent refinements; within the human lane this applies
  within each capability;
- explicit task prerequisites identify open tasks, form no cycles, and keep required work
  independent of optional refinements;
- execution stages are MODEL or DELIVERY (the default);
- same-lane prerequisites precede dependents, including ancestors reached through another lane;
- each agent group ends with an audit that requires all members and gates downstream consumers;
- every closed-research section names a task that is no longer open, carries its four parts in
  order, and names only open tasks as reopening paths.

The check is structural by design. Product priority changes use explicit task prerequisites
and written delivery-group order. Contributors review the product rationale for that order.

## Success criteria

The foundation succeeds when a team can create a locked environment, run a tested package, and use
any supported agent without duplicating project policy. A maintainer can determine what the
product promises, what work remains, which research questions were closed and what would reopen
them, which task is next in each lane, what behavior exists, and how every capability is evaluated
from repository files alone.

The product succeeds when an operator can see, in either language, what is publicly known about a
domain (for example, SATCOM systems, launches, services, tariffs, and coverage) and where each
value came from. They can see when each value was fetched, which values are unknown or disputed,
and how fresh each source is. They can do this without the system ever presenting a signal,
example, or unverified proposal as a fact.

For any object, the operator can see its one KN ID and every source record matched to it, with
the match method, score, and decision. They can see its identity history and each partial update
as it arrived. The same part knowledge moves between KN and the owner's InvenTree instance in both
directions with its identity and provenance intact, across InvenTree upgrades, and nothing is
overwritten or lost without a report.
