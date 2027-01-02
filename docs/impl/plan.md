# KN Event Horizon Implementation Plan

Forward-only: this file describes work that remains. Available behavior and durable results belong
in [current-state documentation](current.md). Product behavior and evaluation belong in the
[specification](../design/spec.md). Research questions that stopped, with what would reopen them,
belong in the [closed-research register](future-research.md).

Tasks share one dependency-ordered sequence. `Lane: HUMAN` identifies work that needs a
person's input or decision. Agent tasks list every open human task they depend on directly or
through another task under `Human prerequisites`. `Requires` defines scheduling gates.
Choose the first ready required task in each lane, checking its external dependencies.
Optional extensions follow required agent work. The order follows the [rules for sequence and test cost](../guide/planning-workflow.md#sequence-and-test-cost).

Delivery groups describe outcomes a consumer can use. Each group's agent work ends with its
implementation audit. `Serves` identifies the specification owner. Human tasks appear where
their inputs and decisions fit in the sequence.

Follow the [contract and fixture checks](../guide/schema-first-development.md) for each group.
The integrated model and backfill audit gates release approval. A consumer can start as soon as
its own producers pass their audits. Run `make plan-status` for lane counts and next candidates.
Record findings during implementation and at each handoff under the
[planning workflow](../guide/planning-workflow.md#implementation-audits).

The [delivery priorities](../design/spec.md#microelectronics-mvp) decide the order of the groups:
first whatever can change stored data, keys or identity, then open sources, then sources that need
access. No task of the microelectronics MVP needs an account, a credential or a page saved by the
owner. Storage contracts, versions and rebuilds follow the
[development phase](../design/spec.md#development-and-release-phases). Exchange between separate
KN instances is outside every required task. So is compatibility with earlier development formats, until
the [data lake](../design/spec.md#one-data-lake-on-several-computers) holds a capture of a real source.

Source tasks follow the [onboarding workflow](../guide/source-onboarding.md) and the
[TDD growth rule](../design/spec.md#ingestion-engine). Each source adds failing fixtures first, then
general engine changes, and reruns every earlier source suite plus a rebuild from the fixture
archive.

## Implementation Tasks

### Data integrity before collection -- `data-integrity`

#### object-classifications

An organization can hold only five supply roles, so KN cannot say that one legal entity is also a
publisher or a finance company.

- Serves: `object-identity` -- [Object identity](../design/spec.md#object-identity)
- Agent status: CLEAR
- Discovered in: [Record 0181](records/0181-ingestion-engine-retired-record-loads.md), D-1
- Dependencies: The owner asked for it. Observed: `organization.role` already holds several
  values for one object, but `kn.supply.objects.Role` and the interchange contract fix them to
  `manufacturer`, `brand_owner`, `distributor`, `authorized_reseller` and `contract_manufacturer`.
  `space.organization_role` has a list of its own. No production writer fills either table. Entity
  tags already give any object several concepts with evidence and validity.
- User-visible outcome: One object shows all that it is from every point of view, each with its source
  and validity, and a new kind of classification needs only vocabulary rows.
- Scope boundary: The [classification rule](../design/spec.md#object-identity): entity tags are the one
  relation from an object to any number of classifications, for all domains. One open role scheme
  replaces both fixed lists, and the two role tables are removed. Sources, curated files and the
  InvenTree import write the tags. The [entity classes](current/object-identity.md#entity-classes) are
  available.
- Data and artifact paths: `src/kn/supply/objects.py`, `src/kn/semantic/`, `src/kn/engine/`,
  `src/kn/domains/space/`, `src/kn/contracts/resources/`, `contracts/interchange/`,
  `interchange/inventree/profiles/`, `tests/supply/`, `tests/integration/`.
- Execution path: Add the failing load of one organization that three sources describe as a manufacturer,
  a publisher and a finance company. Then write the tags, replace the fixed lists by the scheme, and
  rebuild the local data after the owner confirms it.
- Acceptance gates: The organization keeps one KN ID and shows the three roles, each with its evidence.
  A source that stops or withdraws one role changes only that role. An unknown role is reported and
  creates no term. A new role and a second scheme load from fixture rows without a code or contract
  change. A merge keeps the roles of both objects once. InvenTree still maps the two company
  flags and reports the roles that it cannot hold. A rebuild gives the same rows. `make ci` and
  `make ci-local` pass.
- Documentation target: [Object identity](current/object-identity.md).

#### parameter-version-and-missing-value

A parameter observation cannot say which product version it applies to, and it cannot record that a
source leaves an expected value out.

- Serves: `part-supply-model` -- [Part and supply model](../design/spec.md#part-and-supply-model)
- Agent status: CLEAR
- Execution stage: MODEL
- Dependencies: The
  [specification design](../design/domains/space-portfolio.md#product-specifications). Observed in
  `src/kn/supply/parameters.py`: `raw_value` is required and no column names a version.
- User-visible outcome: A specification of any domain keeps the product version that it applies to,
  or the reason why its value is missing.
- Scope boundary: The optional columns `subject_version` and `missing_reason` of the shared
  `parameter_observations`, their part in the row key, the row checks, the comparison rule, and the
  description of the subject, which can be any KN object. No new table and no domain attribute.
- Data and artifact paths: `src/kn/supply/`, `src/kn/keys/kinds/supply.py`,
  `src/kn/contracts/resources/supply/`, `contracts/core/supply/`, `tests/supply/`,
  `tests/integration/test_supply.py`.
- Execution path: Add failing row, key and comparison tests, change the contract, then rebuild the fixtures.
- Acceptance gates: A row with a value and a missing reason, or with neither, is refused by the row
  type and by PostgreSQL. Two versions of one product give two rows and are not compared as one. A
  missing value is never compared or read as zero. The reasons are those of evidence claims, from
  one definition. Existing readings keep their meaning. `make model-baseline` and `make ci-local`
  pass.
- Documentation target: [Part and supply model](current/part-supply-model.md).

#### space-coverage-shape-key

A reported coverage area with a detailed outline gets no row, because its key holds the whole shape.

- Serves: `space-elt` -- [Space ELT](../design/spec.md#space-elt)
- Agent status: CLEAR
- Discovered in: [Record 0224](records/0224-space-elt-space-rows-implementation-audit.md), D-10
- Dependencies: The [key registry rules](current/data-contracts/keys.md#key-registry). Observed: the
  recipe `coverage` takes `space.coverage_observation.geometry` as text, and a canonical key input has
  at most 65,536 bytes. A shape above about 60,000 bytes, near 2,500 points, is reported as
  `row_incomplete`. The recipe of `space_weather_alert` takes its message by SHA-256 and has no such
  limit. A changed recipe needs a new kind and a reviewed pin, and a rebuild under another registry is
  refused, so the local database needs `make db-reset` after the owner agrees.
- User-visible outcome: A coverage observation of any stated outline has a row.
- Scope boundary: The key of `coverage_observation` only. No simplified shapes and no new source.
- Data and artifact paths: `src/kn/keys/kinds/space.py`, `src/kn/keys/registry.py`,
  `src/kn/contracts/resources/keys/kn-vectors.json`, `tests/engine/test_space_rows.py`.
- Execution path: Add the failing load of a large shape. Then give the table a kind that takes the
  shape by SHA-256, remove the old kind, and update its vectors and the pinned digest.
- Acceptance gates: A shape of 200,000 bytes has one row with a deterministic key, and a repeated load
  and a rebuild give the same row. Another shape gives another key. `make ci` passes.
- Documentation target: `current/space-domain.md` listed in the [areas index](current.md#areas).

#### supply-row-writer

The `supply` tables have typed rows and fixtures, but no production writer fills them, and no task did.

- Serves: `part-supply-model` -- [Part and supply model](../design/spec.md#part-and-supply-model)
- Agent status: CLEAR
- Discovered in: [Record 0176](records/0176-evidence-model-documented-limits-sweep.md), L-101, L-105
  and L-107
- Requires: `object-classifications`
- Dependencies: The typed rows and `kn.supply.store.write`. Observed: the engine and the InvenTree
  import store claims only. A supply row names no predecessor, so a curated correction with the time
  of the row that it corrects stays a `conflict`. No rule says which kind of value a condition name
  takes, so two parameters can use one name for a token and for a quantity. A mapping has no value
  kind for a KN object (`_LOGICAL` in `src/kn/engine/mapping/rules.py`), so an ordinary source cannot
  state the maker of a part or the supplier of an offer as an object
  ([record 0186](records/0186-object-identity-identity-effects-implementation-audit.md), D-1).
- User-visible outcome: Parts, offers, prices, stock and declarations of a mapped source are in the `supply`
  tables with their evidence, and a correction replaces the row that it names.
- Scope boundary: One writer from mapped claims and curated files to the existing rows, the link of a
  correction to its row, and the value kind of a condition name. Decide first whether each table is a
  projection of claims or a store of its own, and write the rule into the specification. No vendor
  code and no new classes.
- Data and artifact paths: `docs/design/spec.md`, `src/kn/supply/`, `src/kn/engine/`,
  `contracts/core/`, `tests/supply/`, `tests/integration/test_supply.py`.
- Execution path: Start from a synthetic source whose matrix channel states every row class. Add the
  failing load, correction and rebuild, then the writer in the transaction of the batch.
- Acceptance gates: The synthetic source fills every row class that its channel maps. A mapped offer
  names its supplier and a mapped part its maker by a stable key of that object, also when both are
  new in the same batch, and an unknown one is reported. A repeated load adds nothing. A correction
  gives one current row and keeps the history. A merge moves the rows of an object. A condition name
  with two value kinds is refused. A rebuild gives identical rows. `make ci` and `make ci-local`
  pass.
- Documentation target: [Part and supply model](current/part-supply-model.md).

#### manufacturer-name-resolution

Vendor channels spell one manufacturer differently, and each spelling must reach the known
organization instead of minting a second one, or every part it sells becomes a second part.

- Serves: `object-identity` -- [Object identity](../design/spec.md#object-identity)
- Agent status: CLEAR
- Dependencies: The
  [manufacturer matching limitation](current/part-supply-model.md#known-limitations) (SMA-08), the
  organization match profile, and the manufacturer names that matrix channels map to
  `part.manufacturer` and `organization.alias`.
- User-visible outcome: A manufacturer name that equals a known organization's legal name up to
  its legal form (`STMicroelectronics N.V.` and `STMICROELECTRONICS NV`, `Murata Manufacturing Co.,
  Ltd.` and `Murata Manufacturing`), or equals one of its accumulated aliases or brands, reaches that
  organization as a review candidate. Today such a name mints a new organization, and the parts it
  names become new manufacturer parts.
- Scope boundary: A versioned `legal-name-v2` normalizer with the legal forms of the studied
  manufacturers' jurisdictions, also as a prefix such as the Ukrainian abbreviation for a limited
  liability company ([record 0176](records/0176-evidence-model-documented-limits-sweep.md), L-84),
  alias and brand values as organization blocking keys, and a profile version bump. Names still
  never link automatically, and recorded matches keep verifying under their own profile version. No
  learned matcher. Match weights stay at the declared profile values; the first calibration run left
  every class review-only
  ([record 0117](records/0117-object-identity-identity-match-calibration.md)).
- Data and artifact paths: `src/kn/identity/matching/`,
  `contracts/core/identity/match-profiles/organization.json`, `tests/identity/`, `tests/supply/`.
- Execution path: Write failing fixtures from the manufacturer spellings in the matrix channels,
  then the normalizer and the alias blocking.
- Acceptance gates: A Ukrainian company with and without its leading form, both STMicroelectronics
  spellings and a reviewed alias reach one organization as a review candidate, and another
  organization's name still mints. A match recorded under the earlier profile still verifies.
  `make ci` passes.
- Documentation target: [Object identity](current/object-identity.md).

#### engine-identity-decisions

One record that needs an identity review blocks its whole batch, and nobody can decide it.

- Serves: `ingestion-engine` -- [Ingestion engine](../design/spec.md#ingestion-engine)
- Agent status: CLEAR
- Discovered in: [Record 0173](records/0173-data-interchange-package-identity-decisions.md), D-3
- Dependencies: The [engine limits](current/ingestion-engine.md#known-limitations). Observed in
  [record 0175](records/0175-adhoc-scope-control-and-exchange-scope.md): `load_records` refuses the
  batch with `integrity_lost` before it journals an identity. The refusal carries its matches as
  `ReviewNeeded.reviews`, but no run of the engine offers them. The supplied profiles are
  uncalibrated, so each scored match of an HTTP, curated or prefetched source ends like this.
  A record in review registers no key, so a later record with the same key can mint a duplicate in the
  meantime ([record 0176](records/0176-evidence-model-documented-limits-sweep.md), L-92).
- User-visible outcome: A blocked batch shows its matches in `kn review list`, and it loads after the
  decisions.
- Scope boundary: Mapped sources of the engine. The InvenTree import has its own rules. The match
  profiles do not change. No match is accepted without a person.
- Data and artifact paths: `src/kn/engine/`, `src/kn/review/identity.py`, `tests/engine/`.
- Execution path: Add a failing blocked batch, decision and repeated run. Then offer the reviews with
  `kn.engine.identity_reviews.offer`, and decide whether a rejection gives the record an object of its
  own.
- Acceptance gates: An accepted match gives one KN ID and a rejected one a new one. A second blocked
  run asks nothing new. Two records that share a key never give two objects while one waits for
  review, in either order. A repeated run adds nothing, and a rebuild before and after the decision
  succeeds with the same journal. `make ci` passes.
- Documentation target: [Ingestion engine](current/ingestion-engine.md).

#### inventree-rejected-matches

An InvenTree object stays out of every import after a person rejects its match.

- Serves: `inventree-exchange` -- [InvenTree exchange](../design/spec.md#inventree-exchange)
- Agent status: CLEAR
- Requires: `engine-identity-decisions`
- Discovered in: [Record 0173](records/0173-data-interchange-package-identity-decisions.md), D-2
- Dependencies: Observed with the scripted instance: a company matches a local organization
  by name, and the match is rejected. Two more imports end `partial` with `identity_review` 1,
  `reference_unresolved` 4 and `subject_unresolved` 5. The queue shows the item as rejected, so
  nothing asks again.
- User-visible outcome: A rejected match gives the InvenTree object a KN ID of its own, and what belongs
  to it imports.
- Scope boundary: Scored matches of the read import. Conflicts of a known object, bindings and the match
  profiles do not change.
- Data and artifact paths: `src/kn/interchange/inventree/imports/identify.py`,
  `src/kn/review/identity.py`, `tests/integration/test_inventree_matching.py`.
- Execution path: Add the failing import after a rejection. Then reuse the rule that
  `engine-identity-decisions` settles for a rejected match.
- Acceptance gates: The company gets a new KN ID and the next import is complete. A repeated import adds
  nothing, and a rebuild gives the same objects, claims and journal.
  `make ci` passes.
- Documentation target: [InvenTree exchange](current/inventree-exchange.md).

#### late-relation-targets

A relation stays unstated after its target arrives, until the source states a new version.

- Serves: `ingestion-engine` -- [Ingestion engine](../design/spec.md#ingestion-engine)
- Agent status: CLEAR
- Discovered in: [Record 0222](records/0222-evidence-model-documented-limits-implementation-audit.md),
  D-5
- Dependencies: The [engine limits](current/ingestion-engine.md#known-limitations). Observed with
  the mapped fixture and `version_field`: a satellite names an operator that the page does not have.
  The run ends `partial` with `relation_unresolved`. The next page has the operator and the same
  version of the satellite. That run and every later one end `partial`, and no claim of the relation
  exists until the satellite has a new version. A source without `version_field` states the relation
  with the next changed page, but an unchanged page is `not_modified`, also after a review gave the
  target back. In a table of observations the version states the relation as `cannot_verify` with the
  key that the source gave, so the row stays out until a later version
  ([record 0224](records/0224-space-elt-space-rows-implementation-audit.md), D-18).
- User-visible outcome: A relation loads in the first run after its target has one current object.
- Scope boundary: Relations of mapped sources to records of the same source. A relation that loaded
  keeps its object. No `relation_assertions` rows.
- Data and artifact paths: `src/kn/engine/relations.py`, `src/kn/engine/loader.py`,
  `src/kn/engine/snapshot_skip.py`,
  `src/kn/identity/tracking/`, `tests/engine/test_relation_targets.py`.
- Execution path: Extend the two tests of the file with the late claim. Then let a version state a
  field that it left unresolved, as the [same content again](current/ingestion-engine.md#the-same-content-again)
  states withdrawn fields, and let an unresolved relation keep its page from being skipped.
- Acceptance gates: The relation loads after the target arrives in a later page, after a restoration
  and after a split gives the record of the target to one successor, each with and without
  `version_field` and with an unchanged page. An observation gets its row at the same time. A repeated
  run adds nothing, and a rebuild gives the same
  claims and journal. `make ci` passes.
- Documentation target: [Ingestion engine](current/ingestion-engine.md).

#### archive-reinterpretation

Archived data cannot be loaded with a better mapping or parser. Each improvement needs a new fetch,
and a source that numbers its records refuses even that.

- Serves: `ingestion-engine` -- [Ingestion engine](../design/spec.md#ingestion-engine)
- Agent status: CLEAR
- Discovered in: [Record 0226](records/0226-adhoc-microelectronics-mvp-priority.md), D-1, D-2
- Dependencies: The [engine limits](current/ingestion-engine.md#known-limitations). Observed with the
  mapped fixture, when the mapping gains a field that the archived page already holds:
  - `kn source replay` with the new profile ends `failed` with `integrity_lost`, because
    `_validate_response` in `src/kn/engine/archived.py` wants the configuration and code digests of the
    capture.
  - `kn db rebuild` succeeds and keeps the old mapping, because it reads the retained profile. Nothing
    reports that the new field is absent.
  - With `version_field`, a new fetch of the same page ends with `E_INPUT` and no reason. So does a
    rebuild with a parser that reads another value. `repeat` in `src/kn/identity/tracking/changes.py`
    refuses other content under a known source version.
- User-visible outcome: An operator applies a reviewed mapping or parser revision to the retained
  captures of a source. The facts are those of a first load under that revision, and no request is sent.
- Scope boundary: HTTP, file and curated captures of mapped sources, and captures of a sampling run once
  the source is enabled and its approval covers them. Decide first how a record version names the
  interpretation that read it, which interpretation a rebuild uses, and what happens to the claims,
  confirmations and review decisions of the earlier one. Write that rule into the specification.
  Captures never change.
- Data and artifact paths: `docs/design/spec.md`, `src/kn/engine/`, `src/kn/identity/tracking/`,
  `src/kn/cli.py`, `tests/engine/`.
- Execution path: Add the observed cases as failing tests, then the rule, then the command.
- Acceptance gates: With and without `version_field`, an added field, a removed field, a corrected unit
  and a changed parser each give the facts of a first load under the new revision, with zero requests.
  The earlier claims stay readable as history. A review decision about an unchanged value stays in
  force, and one about a changed value is reported. A repeated command adds nothing, and an interrupted
  one completes. A rebuild gives the same rows and KN IDs. An unreviewed revision is refused, a
  withdrawn capture is not read, and each refusal names its reason. `make ci` and `make ci-local` pass.
- Documentation target: [Ingestion engine](current/ingestion-engine.md).

#### observation-source-choice

A fact and a package can take the price of one offer from two different sources.

- Serves: `data-interchange` -- [Data interchange](../design/spec.md#data-interchange)
- Agent status: CLEAR
- Discovered in: [Record 0222](records/0222-evidence-model-documented-limits-implementation-audit.md),
  D-7, D-10
- Dependencies: Fact selection chooses for each audience among the claims that it may read, and
  ranks a claim by its newest observation, which counts the confirmations
  (`src/kn/evidence/observations.py`). The export and the write plan choose by the fetch time of the
  claim alone, before they apply the rights (`src/kn/interchange/export/claim_read.py`,
  `declarations.py`). Observed: A states 5, then B 9, then A repeats 5. The fact holds 5 and the
  package 9. A vendor states a public price, and the owner a newer private one. A public package has
  no price, and the public fact has the one of the vendor. The loss report names both cases.
- User-visible outcome: A fact, a package and a plan of one audience take a price from the same source.
- Scope boundary: The choice between sources for one condition set of an observation. An import of
  InvenTree without a change records no confirmation today, so decide first how a price that the owner
  still shows there counts beside a daily vendor price. No other export rule changes.
- Data and artifact paths: `src/kn/interchange/export/`, `src/kn/review/repeats.py`,
  `src/kn/interchange/inventree/`, `tests/interchange/`, `tests/integration/`.
- Execution path: Add both cases as one database test that compares the fact with the package. Then
  give the choice the audience, and read the confirmations of the claims once for each snapshot.
- Acceptance gates: The fact and the package agree in every order of the two sources and their
  repeats, for an audience with and without the rights to the newer one. No excluded value reaches a
  package. A price that the owner set in InvenTree never changes its winner only because time
  passes. A rebuild gives the same package. `make ci` passes.
- Documentation target: [Data interchange](current/data-interchange.md#package-export).

#### batch-reference-check-cost

Loading a large batch gets slower with every record, and a long session can check references by
scanning whole tables outside the identity schema.

- Serves: `object-identity` -- [Object identity](../design/spec.md#object-identity)
- Agent status: CLEAR
- Discovered in: [Record 0136](records/0136-object-identity-identity-reference-check-scale.md), D-1
  and D-2
- Dependencies: The integration database and
  [record 0136](records/0136-object-identity-identity-reference-check-scale.md), findings D-1 and D-2.
  Observed:
  - `load_records` in `src/kn/engine/loader.py` tracks every record of a batch in one transaction.
    PostgreSQL keeps the fired foreign key events of that transaction, and the reference check of
    each write walks all of them. The median check took 1.5 ms near submit 500 and 2.7 ms near submit
    2,000 of one transaction, and 21 ms after an uncommitted load of 50,000 objects.
  - Foreign keys outside the `identity` schema are checked at commit with plans cached for the
    session. A plan made while the referenced table filled one page scans the table after it has
    grown: a two-table reproduction read 40,012 rows for one check.

  Impact: the time of a batch grows faster than its size, and evidence, review and supply writes can
  read a whole table for one reference.
- User-visible outcome: The cost of each record in a batch stays flat as the batch grows, and no
  reference check scans a table that grows with the registry.
- Scope boundary: Reference checks of batch loads, and of writes to the other KN schemas. A batch
  stays atomic, and every reference is still checked before its transaction commits. Key types stay
  as they are.
- Data and artifact paths: `src/kn/engine/`, `src/kn/identity/`, `src/kn/evidence/`, `src/kn/db/`,
  `tests/integration/`, and the task record.
- Execution path: Add a failing regression that measures the event queue
  (`pg_backend_memory_contexts`, `AfterTriggerEvents`) between the writes of one batch, and one that
  counts the scans of an evidence, a review and a supply commit after their tables grew under cached
  plans. Then fix each cause.
- Acceptance gates: Between the writes of one batch the event queue does not grow with the records
  already written. The commit of an evidence, a review and a supply write starts no sequential scan
  of a grown referenced table. Both regressions fail without the fix. A dangling reference refuses
  the whole batch, and two rebuilds give identical rows. `make ci` and `make ci-local` pass.
- Documentation target: [Object identity](current/object-identity.md) and
  [Ingestion engine](current/ingestion-engine.md).

#### model-baseline-coverage

The baseline checkpoint can only verify when every registered model already has fixtures and checks.

- Serves: `data-contracts` -- [Data contracts](../design/spec.md#data-contracts)
- Agent status: CLEAR
- Execution stage: MODEL
- Dependencies: The [registered-subset check](current/data-contracts/model-baseline.md) and the
  registered core contracts. Models that later groups register add their fixtures in those groups.
- User-visible outcome: `make model-baseline` covers the exchange file journal and reports a key, trait,
  field ID or permission that two owners define differently.
- Scope boundary: The missing core fixtures and the checks that compare owners. Exclude the domain
  models of unfinished groups, the shared-database backfill and the checkpoint itself.
- Data and artifact paths: `tests/integration/test_model_baseline.py`, its fixtures, and
  `$DATA_DIR/model-baseline/<run-id>/`.
- Execution path: Add the exchange journal to the fixture replay, compare common traits, field IDs,
  references and permissions over the whole registry, and run `make model-baseline`.
- Acceptance gates: The check fails for a registered owner without a fixture, for a planted trait or
  field ID conflict, for a reference with another key form, and for a missing permission. The exchange
  journal round trip is identical in two rebuilds. `make ci` and `make ci-local` pass.
- Documentation target: [Registered model baseline](current/data-contracts/model-baseline.md).

#### data-integrity-implementation-audit

Every source loads through these schemas, keys and identity rules, and a change after the first real
collection would touch all collected data.

- Serves: `ingestion-engine` -- [Ingestion engine](../design/spec.md#ingestion-engine)
- Agent status: CLEAR
- Requires: `object-classifications`, `parameter-version-and-missing-value`,
  `space-coverage-shape-key`, `supply-row-writer`, `manufacturer-name-resolution`,
  `engine-identity-decisions`, `inventree-rejected-matches`, `late-relation-targets`,
  `archive-reinterpretation`, `observation-source-choice`, `batch-reference-check-cost`,
  `model-baseline-coverage`
- Dependencies: The accepted task records of the group and the
  [implementation audit](../guide/planning-workflow.md#implementation-audits) checks.
- User-visible outcome: Collection starts on verified shared schemas and identity rules. The audit
  record gives every check a result and every finding a disposition. The current-state pages list known
  limitations, and each scheduled finding is a plan task.
- Scope boundary: Focus: one path from a mapped claim to its typed row; identity decisions that wait
  for a person; relations whose target arrives late; manufacturer name candidates that never link by
  themselves; classifications with evidence; archived data under a second mapping; agreement of facts
  and packages; batch cost; keys, traits and field IDs that two owners define. Fixes only; new behavior
  becomes plan tasks.
- Data and artifact paths: `src/kn/engine/`, `src/kn/identity/`, `src/kn/supply/`, `src/kn/evidence/`,
  `src/kn/contracts/resources/`, `tests/`, `docs/impl/plan.md`, and the task record.
- Execution path: Rerun the group's acceptance commands, then work through the audit checks. Load one
  synthetic source with two manufacturers' spellings of one name, a rejected match, a late relation
  target and a correction. Read its archive again under a changed mapping, and rebuild twice.
- Acceptance gates: The connected history gives the same rows, KN IDs and journal after each rebuild,
  and no step needs a second fetch. Every finding has a severity, evidence, and a disposition, no
  `blocker` is accepted, and every fix starts from a failing regression test. `make ci` passes with the
  scheduled tasks in the plan.
- Documentation target: [Ingestion engine](current/ingestion-engine.md) and
  [Object identity](current/object-identity.md).

### One data lake on several computers -- `data-lake`

#### data-lake-status

After a change of the computer or a `git pull` nobody sees whether the environment, the database and
the archived data still fit the checkout. Each part fails later, in its own command and with its own
message.

- Serves: `raw-archive` -- [Raw archive](../design/spec.md#raw-archive)
- Agent status: CLEAR
- Discovered in: [Record 0228](records/0228-adhoc-data-lake-on-several-computers.md), D-3
- Dependencies: The [data lake](../design/spec.md#one-data-lake-on-several-computers) rules.
  Available today: `make env-check` compares `.venv` with `uv.lock`, `make doctor` checks the tools,
  and `kn db verify` reports a contract digest drift. Nothing compares the database with the
  journals or the code that built it, and nothing knows another copy.
- User-visible outcome: `make data-status` names each part that is missing, outdated or ahead, and
  the one command that repairs it: environment, database service, schema, loaded captures and
  journals, mappings and parsers since the last build, the local lake, and the configured copy. The
  output of `make plan-status` and `make plan-task` has one line about it only when something needs
  an action.
- Scope boundary: Read-only, no request to a source, and no start of a service. A database that is
  stopped is no finding of its own. A computer without any captured data is a normal state.
- Data and artifact paths: `src/kn/archive/`, `src/kn/quality/`, `src/kn/cli.py`, `Makefile`,
  `tests/archive/`.
- Execution path: A rebuild and each load record what the database was built from. Compare that with
  the checkout, the archive and the journals.
- Acceptance gates: Each planted state gets its own line and command: an old environment, no
  database, an old contract, a changed mapping, a database behind the journals, a database that
  holds more than the lake, an archive without its journals, and a copy that is older, newer,
  parted, damaged or not connected. A current computer prints nothing in `make plan-status`. A
  source without a capture in any reachable copy is listed with its `kn source run` command and
  request budget. `make ci` passes.
- Documentation target: [Raw archive](current/raw-archive.md) and the
  [development guide](../guide/development.md).

#### data-lake-sync

There is no command that brings collected data to another computer. A copy by hand can lose data without
a message, or fail on the disk.

- Serves: `raw-archive` -- [Raw archive](../design/spec.md#raw-archive)
- Agent status: CLEAR
- Discovered in: [Record 0228](records/0228-adhoc-data-lake-on-several-computers.md), D-1, D-3, D-4
- Requires: `data-lake-status`, `data-integrity-implementation-audit`
- Dependencies: The [data lake](../design/spec.md#one-data-lake-on-several-computers) rules and the
  [restore order](current/raw-archive.md#back-up-and-restore). Observed with the mapped fixture: a
  full copy of the archive and the journals rebuilds with the same KN IDs. The archive alone
  rebuilds with new ones, without a report. A rebuild from an older copy drops the newer facts of
  the database, also without a report. The directory of a source has a colon in its name, which
  exFAT, FAT32 and NTFS do not allow.
- User-visible outcome: `make data-sync` brings the local lake and the copy named in `.env` to the
  same content, then rebuilds the database when it is outdated. On an empty computer it restores
  everything from the copy. Without a connected copy it brings only the database up to date. It ends
  with a short report.
- Scope boundary: Copies where one side is only older than the other, and a first copy to an empty
  disk or computer. Parted histories are refused here with both positions. No encryption of its own:
  the guide asks for an encrypted disk, because the lake holds private data. The data of a
  disposable InvenTree stack stays on its computer.
- Data and artifact paths: `src/kn/archive/`, `src/kn/cli.py`, `Makefile`, `.env.example`,
  `tests/archive/`, `tests/engine/`.
- Execution path: Give the lake an ID and format versions, and the copy a layout with portable
  names. Copy only what is missing, verify each digest, and publish as the archive does. Then call
  the existing rebuild.
- Acceptance gates: Two synthetic computers and a disk take turns through three loads, a review
  decision and a withdrawal. After each sync both have the same rows, KN IDs and decisions with zero
  requests. The withdrawn bytes leave the disk, and an older disk does not bring them back. A stop
  at each step, a full disk and a removed disk leave both sides readable, and a repeat completes the
  work. Another lake ID, another format version, a damaged capture and one name with two contents
  are refused before any change. A database that holds more than the lake is not rebuilt. File names
  on the disk pass a check against the characters that exFAT, FAT32 and NTFS refuse. No secret is
  copied. No plan of one computer can write to the InvenTree stack of another. A released
  environment is never rebuilt. `make ci` and `make ci-local` pass.
- Documentation target: [Raw archive](current/raw-archive.md), a section on several computers in the
  [development guide](../guide/development.md), and the rule on earlier formats in
  [AGENTS.md](../../AGENTS.md) in a change of its own.

#### data-lake-parted-histories

A forgotten sync is enough to give two computers different histories. Their data can then not be
joined, and a copy of the folders hides the loss.

- Serves: `raw-archive` -- [Raw archive](../design/spec.md#raw-archive)
- Agent status: CLEAR
- Discovered in: [Record 0228](records/0228-adhoc-data-lake-on-several-computers.md), D-2, D-5
- Requires: `data-lake-sync`
- Dependencies: The [data lake](../design/spec.md#one-data-lake-on-several-computers) rules.
  Observed: two computers that load one source give its objects different KN IDs. With the captures
  of both in one archive, `kn raw verify` and `kn db rebuild` report `verified`, but the captures of
  the second computer are not loaded, because the identity log does not name them. Two logs in one
  file stop the rebuild with `E_INPUT`. `kn source replay` loads a newer foreign capture with the
  leading KN IDs, adds nothing for the same content, and skips an older one. Earlier attempts to
  join whole instances by packages failed case by case
  ([record 0179](records/0179-data-interchange-instance-exchange-removal.md)), so this task joins
  captures and decisions only.
- User-visible outcome: `make data-sync` also joins histories that parted. The report names what
  came from each side, the KN IDs that now lead to another one, and each item that both sides
  decided.
- Scope boundary: Two histories of one lake at a time. Facts and identity logs are not joined. Exchange
  ledgers that both grew for one counterpart stop the sync. No exchange of packages.
- Data and artifact paths: `src/kn/archive/`, `src/kn/engine/`, `src/kn/identity/`, `src/kn/review/`,
  `tests/engine/`, `tests/integration/`.
- Execution path: Start with the observed cases as failing tests. Keep the log of the copy, replay the
  captures of this computer at their own time, then apply its decisions.
- Acceptance gates: For a newer, an older and an equal state of one source, a corrected value, a new
  object on each side and an object on both, the result is the same in both directions and equals
  the facts of one computer that fetched all pages. Each KN ID of both sides resolves. A merge, a
  split and a rejected match on one side stay in force. For an item that both decided, the latest
  decision is in force and both stay in the history. The report shows both with their times, so that
  a wrong clock is visible. A removal on either side wins. A second sync changes nothing. An archive
  that holds captures which no log names is reported by `kn raw verify` and by a rebuild. `make ci`
  and `make ci-local` pass.
- Documentation target: [Raw archive](current/raw-archive.md) and
  [Object identity](current/object-identity.md).

#### data-lake-implementation-audit

A sync writes to the only copies of data that nobody can collect again, so a silent loss would reach
every computer.

- Serves: `raw-archive` -- [Raw archive](../design/spec.md#raw-archive)
- Agent status: CLEAR
- Requires: `data-lake-status`, `data-lake-sync`, `data-lake-parted-histories`
- Dependencies: The accepted task records of the group and the
  [implementation audit](../guide/planning-workflow.md#implementation-audits) checks.
- User-visible outcome: Collected data moves between computers by a verified command. The audit
  record gives every check a result and every finding a disposition. The current-state pages list
  known limitations, and each scheduled finding is a plan task.
- Scope boundary: Focus: loss without a message; removed content that returns; clocks that differ;
  stops at each step; files that other programs put on the disk; private data and secrets on the
  copy; needless lines in `make plan-status`. Fixes only; new behavior becomes plan tasks.
- Data and artifact paths: `src/kn/archive/`, `src/kn/engine/`, `tests/archive/`, `tests/engine/`,
  `docs/impl/plan.md`, and the task record.
- Execution path: Rerun the group's acceptance commands, then work through the audit checks. Play a
  random order of loads, decisions, withdrawals and syncs on three synthetic computers and one disk,
  and compare the result with one computer that did everything.
- Acceptance gates: Every random history ends with equal rows, KN IDs and decisions on all
  computers, or with a refusal that changed nothing. Every finding has a severity, evidence, and a
  disposition, no `blocker` is accepted, and every fix starts from a failing regression test.
  `make ci` passes with the scheduled tasks in the plan.
- Documentation target: [Raw archive](current/raw-archive.md).

### Open source acquisition and raw data reuse -- `source-acquisition`

#### keyed-request-templates

Per-part lookups and search APIs need one reviewed request per key, sometimes as a `POST`, and the
engine runs only one fixed `GET` endpoint.

- Serves: `ingestion-engine` -- [Ingestion engine](../design/spec.md#ingestion-engine)
- Agent status: CLEAR
- Dependencies: The framework decision and the shipped run statuses and checkpoints.
- User-visible outcome: A configuration runs a reviewed request template once per key of a
  reviewed key list, such as an authorized MPN list. A template may be a `GET` or a `POST` with a
  fixed body template, such as a GraphQL query or a search body. The run summary lists outcomes
  and error codes per key.
- Scope boundary: Keys come only from a reviewed list in Git or an approved sampling decision;
  there is no key discovery. Body templates substitute escaped values only. The budget, rate
  window, robots, and allowlist apply to every key.
- Data and artifact paths: `src/kn/engine/`, `src/kn/sources/config/`, `tests/engine/`.
- Execution path: TDD growth rule on a synthetic source with three keys against a local server.
- Acceptance gates: One failing key leaves the others loaded, and the run ends `partial` with
  that key and its code. All keys failing ends `failed` or `blocked` with exit status 1. An
  interrupted run resumes without refetching committed keys, and a rerun creates no duplicates.
  Replay reproduces the outcome for every key. A changed body template changes the configuration
  digest. A run under a sampling authorization takes several approved keys, charges each to the one
  budget and refuses a key outside the decision. Today `http_profile` in `src/kn/engine/profile.py`
  admits one `http_json` endpoint ([record
  0231](records/0231-microelectronics-elt-microelectronics-source-terms-review.md), D-3). `make ci` passes.
- Documentation target: [Ingestion engine](current/ingestion-engine.md).

#### html-page-acquisition

Permitted vendor pages need HTML acquisition with locators, template drift detection, and
per-page error propagation.

- Serves: `ingestion-engine` -- [Ingestion engine](../design/spec.md#ingestion-engine)
- Agent status: CLEAR
- Requires: `keyed-request-templates`
- Dependencies: The framework decision. `parsel` is the added dependency, pinned in `uv.lock`.
- User-visible outcome: `html_permitted` fetches listed or templated pages. Optional bounded
  discovery follows reviewed URL patterns within a depth and page cap. Parsers extract native
  records with `parsel` selectors. Each claim keeps the page URL and selector as its locator. A
  page template fingerprint is the native schema fingerprint.
- Scope boundary: Static HTML only; no JavaScript execution and no browser. No Scrapy or Crawlee
  engine. Discovery never leaves the allowlist or the URL patterns.
- Data and artifact paths: `src/kn/engine/`, `src/kn/sources/config/`, `tests/engine/`,
  `tests/fixtures/engine/html/`.
- Execution path: TDD growth rule on synthetic pages served by a local server.
- Acceptance gates: A changed template stops the batch as `schema_drift`. A missing required
  value quarantines the record as `payload_invalid`. A link outside the patterns is not followed,
  and the page cap ends discovery as `budget_exhausted`. A failed page ends the run `partial` with
  the page listed. Replay from WARC reproduces the claims and locators. Hostile markup and
  oversized pages are refused within the body limits. A run under a sampling authorization archives its
  approved pages within the budget and loads nothing (record 0231, D-3). `make ci` passes.
- Documentation target: [Ingestion engine](current/ingestion-engine.md).

#### permitted-file-capture

Datasheets, application notes and bulk datasets have no download path, so they never reach the raw
archive.

- Serves: `ingestion-engine` -- [Ingestion engine](../design/spec.md#ingestion-engine)
- Agent status: CLEAR
- Requires: `html-page-acquisition`
- Dependencies: The blob captures of the [raw archive](current/raw-archive.md#commit-and-replay) and
  the [HTTP controls](current/ingestion-engine.md#http-acquisition). Today the HTTP runner reads one
  `http_json` endpoint into WARC records of at most 16 MiB, and `bulk_file` reads only local
  packages.
- User-visible outcome: A configuration names permitted files: documents that a fetched page links, a
  reviewed list of documents, or a published dataset. KN streams each one into the archive with its
  address, time, media type, size and SHA-256. The package and curated methods read the archived file.
- Scope boundary: General engine only. Hosts, media types, file count and sizes come from the approval.
  When the approval does not permit retention, KN keeps the address and hash and no bytes. No text
  extraction, no OCR and no execution of a downloaded file.
- Data and artifact paths: `src/kn/engine/`, `src/kn/sources/config/`,
  `docs/guide/templates/source-crawler-config.yaml`, `tests/engine/`.
- Execution path: TDD growth rule on a synthetic source with a page, two linked documents and a dataset
  above 16 MiB on a local server.
- Acceptance gates: The dataset streams within a fixed memory bound. An unchanged file is not
  downloaded again when the server supports conditional requests, and a new revision is a second
  capture beside the first. A wrong media type, an oversized or truncated file and a redirect off
  the allowlist are refused with their codes and leave no partial batch. An interrupted run resumes
  without fetching finished files. A source without retention permission leaves no bytes. Replay and
  rebuild send no request. A run under a sampling authorization archives its approved files within
  the budget and loads nothing (record 0231, D-3). Such a run follows a redirect, also of
  `robots.txt`, to a host that the sampling decision names, reads the `robots.txt` of that host
  first and charges each hop to the budget. A hop to any other host ends as `permission_denied`.
  Today `http_profile` in `src/kn/engine/profile.py` disables every redirect of a sample, and
  `test_sample_blocks_redirect_even_to_an_allowlisted_host` pins that. MLPerf Tiny, Raspberry Pi and
  CELLAR need it
  ([record 0233](records/0233-microelectronics-elt-open-source-approval-implementation-audit.md),
  A-11). `make ci` passes.
- Documentation target: [Ingestion engine](current/ingestion-engine.md).

#### owner-document-citations

A curated row needs an HTTP(S) address, so facts from a document that the owner supplies as a file
cannot be loaded with evidence.

- Serves: `ingestion-engine` -- [Ingestion engine](../design/spec.md#ingestion-engine)
- Agent status: CLEAR
- Requires: `permitted-file-capture`
- Dependencies: none.
- User-visible outcome: Curated rows can cite a registered owner document, or a file that a source run
  archived, by digest, page and section, and the claim leads back to the archived file.
- Scope boundary: The curated method of the shared engine, for any domain. HTTP(S) citations keep their
  behavior. No text extraction from the document and no space-specific code.
- Data and artifact paths: `src/kn/engine/curated/`, `src/kn/sources/config/`,
  `domains/fixture/curation/`, `tests/engine/`, `.env.example`, `$KN_RAW_ARCHIVE_DIR/`.
- Execution path: Add failing tests with a small fixture document, then the document registration in
  the source configuration, the location variable, the archived resource and the `urn:kn:document`
  origin.
- Acceptance gates: A row resolves to its document, page and section. A missing file, a changed
  digest, an unregistered document and a row without a page are refused with their codes before any
  row loads. A rebuild works from the archive after the original file is gone. Rights default to
  `owner_private`. Existing curated fixtures give identical results.
- Documentation target: [Ingestion engine](current/ingestion-engine.md).

#### raw-capture-workbench

Nobody can see what the raw archive holds, take files out of it, or try another extraction on it. The
commands only verify, index and purge.

- Serves: `raw-archive` -- [Raw archive](../design/spec.md#raw-archive)
- Agent status: CLEAR
- Requires: `data-integrity-implementation-audit`, `permitted-file-capture`
- Dependencies: The archive reader, the [fetch
  ledger](current/raw-archive.md#rebuild-and-query-the-fetch-ledger) and the rule that
  `archive-reinterpretation` settles.
- User-visible outcome: `kn raw list` finds captures by domain, source, time and media type.
  `kn raw export` copies chosen captures with their metadata to a working directory. `kn source trial`
  runs a draft mapping or parser over archived captures and reports the new, changed, missing and
  refused values against the loaded ones.
- Scope boundary: Read-only for the archive, the journals and the database, and no request. An export
  keeps the rights of its source in its manifest and never goes to Git, a dashboard or a package. No
  catalogue service, no notebook service and no object store.
- Data and artifact paths: `src/kn/archive/`, `src/kn/engine/`, `src/kn/cli.py`, `tests/archive/`,
  `tests/engine/`, `$DATA_DIR/raw-export/<run-id>/`, `$DATA_DIR/source-trial/<run-id>/`.
- Execution path: Add failing command tests on the fixture archive, then the three commands on the
  existing archive reader and mapping code.
- Acceptance gates: A listing is the same with and without the ledger. A withdrawn capture is neither
  exported nor tried. Exported bytes match their recorded SHA-256. A trial leaves the archive, the
  journals and the database unchanged, and the differences that it reports are those that
  `archive-reinterpretation` then loads. A capture that the draft cannot read is named with its error.
  `make ci` passes.
- Documentation target: [Raw archive](current/raw-archive.md) and
  [Ingestion engine](current/ingestion-engine.md).

#### supply-crawler-review-kit

Tuning a crawler with the owner needs a sample report the owner can check, and a safe way to bring
in pages that the owner saved in a browser.

- Serves: `part-supply-model` -- [Part and supply model](../design/spec.md#part-and-supply-model)
- Agent status: CLEAR
- Requires: `html-page-acquisition`
- Dependencies: The fixed coverage matrix and supply contracts, the shipped
  [ingestion engine](current/ingestion-engine.md) and its prefetched packages.
- User-visible outcome: Each supply source run produces a review report. For every native field of
  the source's matrix channel, it gives the fill rate and the mapped field, or the raw-only or
  excluded reason. It lists natives absent from the matrix as schema drift, along with unit and
  condition parse failures, quarantined records, error codes, and request budget use. Pages saved
  by the owner enter as a prefetched package with a manifest of URL, save time, and saver, and
  parse like network captures.
- Scope boundary: General engine and source tooling only; the core never branches on a source ID.
  No browser automation. The package refuses hosts outside the source's allowlist.
- Data and artifact paths: `src/kn/sources/`, `src/kn/supply/`, `tests/sources/`, `tests/supply/`,
  `$DATA_DIR/source-review/<run-id>/`.
- Execution path: Under the [TDD growth rule](../design/spec.md#ingestion-engine), start from a
  synthetic source with a matrix channel. Extend the prefetched package profile to saved HTML
  pages.
- Acceptance gates: The report flags a planted unknown native, an empty mapped field, and a unit
  failure. A package is refused for a page outside the allowlist, a file missing from the manifest,
  or a changed hash. A rebuild gives the same report. `make ci` passes.
- Documentation target: [Part and supply model](current/part-supply-model.md).

#### source-acquisition-implementation-audit

Every later crawler relies on these request, page and file rules, and an unbounded request or a lost
capture would repeat in each of them.

- Serves: `ingestion-engine` -- [Ingestion engine](../design/spec.md#ingestion-engine)
- Agent status: CLEAR
- Requires: `data-integrity-implementation-audit`, `data-lake-implementation-audit`,
  `keyed-request-templates`,
  `html-page-acquisition`, `permitted-file-capture`, `owner-document-citations`,
  `raw-capture-workbench`, `supply-crawler-review-kit`
- Dependencies: The accepted task records of the group and the
  [implementation audit](../guide/planning-workflow.md#implementation-audits) checks.
- User-visible outcome: Crawlers extend verified acquisition controls. The audit record gives every
  check a result and every finding a disposition. The current-state pages list known limitations,
  and each scheduled finding is a plan task.
- Scope boundary: Focus: page and file requests counted against the budget; allowlists on every request
  path; per-key outcomes, resume and replay without requests; files that the approval does not let KN
  keep; template drift; owner-saved page and document provenance; listing, export and trial that change
  nothing; the review report over a synthetic matrix channel. Fixes only; new behavior becomes plan
  tasks.
- Data and artifact paths: `src/kn/engine/`, `src/kn/archive/`, `src/kn/sources/`, `src/kn/supply/`,
  `tests/engine/`, `tests/archive/`, `tests/sources/`, `docs/impl/plan.md`, and the task record.
- Execution path: Rerun the group's acceptance commands, then work through the audit checks. Run one
  synthetic source that combines keyed `POST` requests, HTML pages, linked documents and a large
  dataset. Plant a redirect off the allowlist, an interrupted key list, a truncated file and a page
  outside the saved manifest. Then improve its mapping from a trial to the facts, and move its data
  to a second computer with `make data-sync`.
- Acceptance gates: Every planted request outside the rules is refused, and no partial file is
  published. A replay makes no request and gives the same outcomes. The improved mapping reaches the
  facts without a request. Every finding has a severity, evidence, and a disposition, no `blocker`
  is accepted, and every fix starts from a failing regression test. `make ci` passes with the
  scheduled tasks in the plan.
- Documentation target: [Ingestion engine](current/ingestion-engine.md).

### Microelectronics sources and observations -- `microelectronics-elt`

#### microelectronics-domain-contracts

Product identity and condition-bound observations need typed contracts.

- Serves: `microelectronics-elt` -- [Microelectronics ELT](../design/spec.md#microelectronics-elt)
- Agent status: CLEAR
- Execution stage: MODEL
- Requires: `data-integrity-implementation-audit`
- Dependencies: [Microelectronics design](../design/domains/microelectronics.md), the
  [pending seed policies](current/ontology-taxonomy/seeds.md#unmapped-rows-and-ownership), and the
  59 domain-owned rows in the
  [attribute dictionary decisions](current/part-supply-model.md#attribute-dictionary-decisions).
- User-visible outcome: The `microelectronics` schema holds families, models, MPNs, dies, IP
  blocks, kits, facilities, projects, publications, maturity statements, benchmark runs, and
  observations with condition sets and comparison groups.
- Scope boundary: Contracts and policies that extend the shared part and supply classes rather
  than redefining them. Origin facts are stored but never gate anything until the owner policy
  exists.
  Reuse the shared [measurement, attribute and condition
  definitions](current/part-supply-model.md#attribute-dictionary-and-comparison) and
  the common verification trait. Compile/rebuild fixtures validate these shapes before engines,
  raw replay, model matching or source permissions are available.
- Data and artifact paths: `domains/microelectronics/contracts/`, `src/kn/domains/microelectronics/`,
  `tests/domains/microelectronics/`.
- Execution path: Write the contracts from the design page and the reviewed attribute dictionary,
  then compile and rebuild. Resolve all 31 pending observation-schema, comparison-profile and
  rubric proposal rows to typed policies or explicit exclusions.
- Acceptance gates: MPN identity requires the legal manufacturer and the exact MPN. The maturity of
  a technology and the availability of a product are separate fields, and neither sets the other.
  Typical and guaranteed values cannot share a field. Unit conversions are logged.
- Documentation target: `current/microelectronics-domain.md` listed in the [areas index](current.md#areas).

#### microelectronics-source-mlperf-tiny

The benchmark layer starts from published MLPerf Tiny results.

- Serves: `microelectronics-elt` -- [Microelectronics ELT](../design/spec.md#microelectronics-elt)
- Agent status: CLEAR
- Requires: `microelectronics-domain-contracts`, `source-acquisition-implementation-audit`
- Dependencies: The sample authorized in
  [record 0234](records/0234-microelectronics-elt-authorize-microelectronics-sources.md) with its
  expiry, and its [dossier](../../domains/microelectronics/sources/dossiers/mlperf-tiny.md). The
  route is the archive endpoint of the GitHub API
  ([record 0233](records/0233-microelectronics-elt-open-source-approval-implementation-audit.md),
  A-2, A-3).
- User-visible outcome: Benchmark runs load with version, division, workload, boundary, and
  energy where reported, linked to systems and MPNs only through evidenced identity.
- Scope boundary: Published results only. No derived rankings across versions.
- Data and artifact paths: `domains/microelectronics/sources/mlperf_tiny.yaml`,
  `tests/fixtures/microelectronics/mlperf_tiny/`.
- Execution path: Follow onboarding steps 3-4.
- Acceptance gates: Results from different versions or divisions never share a comparison group.
  Each result keeps its
  division, scenario, verification, result ID, source and date of retrieval. Energy comes only from the
  measured system power. The archive states its commit, and a result less than two weeks after its
  official publication is not exported.
  All earlier suites pass.
- Documentation target: `current/microelectronics-domain.md` listed in the
  [areas index](current.md#areas).

#### microelectronics-source-cordis

Funded research projects provide the prospective technology signal.

- Serves: `microelectronics-elt` -- [Microelectronics ELT](../design/spec.md#microelectronics-elt)
- Agent status: CLEAR
- Requires: `microelectronics-domain-contracts`, `source-acquisition-implementation-audit`
- Dependencies: The sample authorized in
  [record 0234](records/0234-microelectronics-elt-authorize-microelectronics-sources.md) with its
  expiry, and its [dossier](../../domains/microelectronics/sources/dossiers/cordis.md). `robots.txt`
  bars the folder `/data/`, where the bulk files probably are, and the publisher names SPARQL for
  automated access
  ([record 0231](records/0231-microelectronics-elt-microelectronics-source-terms-review.md), D-1).
- User-visible outcome: Relevant projects, participants, funding, and dates load, with technology
  tags as candidates for review.
- Scope boundary: SPARQL queries of the approved topics, or an official bulk file whose address
  `robots.txt` does not bar. No names or contact details of persons. A project is never treated as a
  product.
- Data and artifact paths: `domains/microelectronics/sources/cordis.yaml`,
  `tests/fixtures/microelectronics/cordis/`.
- Execution path: Follow the onboarding steps 3-4 with one reviewed query per topic. Apply the approved
  topic filters from the decision sheet locally.
- Acceptance gates: No request goes to a path that `robots.txt` bars, and no person is stored.
  The sample reads the licence of each record before its objective is kept for
  export, and an objective without an open licence stays `owner_private`
  ([record 0233](records/0233-microelectronics-elt-open-source-approval-implementation-audit.md), A-4).
  Maturity stays separate from commercial availability. Tags are reviewable candidates. Exercise the
  shared mapping path with a reviewed concept and an unknown concept. Link the known target, keep
  the unknown code available for review, and retain the source locator. Rebuild reproduces the same
  candidate. All earlier suites pass.
- Documentation target: `current/microelectronics-domain.md` listed in the
  [areas index](current.md#areas).

#### microelectronics-source-publications

Funded projects show intent. Publications show measured prototypes, often years before a product.

- Serves: `microelectronics-elt` -- [Microelectronics ELT](../design/spec.md#microelectronics-elt)
- Agent status: CLEAR
- Requires: `microelectronics-domain-contracts`, `source-acquisition-implementation-audit`
- Dependencies: The Crossref (`D15`) sample authorized in
  [record 0234](records/0234-microelectronics-elt-authorize-microelectronics-sources.md) with its
  expiry, and its [dossier](../../domains/microelectronics/sources/dossiers/crossref.md). The query
  API of arXiv (`D14`) is barred by `robots.txt`. Crossref states institutes only inside the author
  field ([record 0231](records/0231-microelectronics-elt-microelectronics-source-terms-review.md),
  D-2).
- User-visible outcome: Publications of the approved topics load with their identifiers, title, dates,
  organizations and technology tags as candidates for review. The organizations are publisher and funders.
  The owner decided against the author field, so institutes stay out ([record
  0234](records/0234-microelectronics-elt-authorize-microelectronics-sources.md)).
- Scope boundary: Metadata within the approved topics and budget. No full text, no author names and no
  measured value taken from an abstract. A publication is never treated as a product.
- Data and artifact paths: `domains/microelectronics/sources/`, `src/kn/domains/microelectronics/`,
  `tests/fixtures/microelectronics/publications/`.
- Execution path: Follow onboarding steps 3-4, with pagination and topic queries through general engine
  features. Keep the approved phrases and concept references from the decision sheet in the source configuration.
- Acceptance gates: A preprint and its published version are two records with a stated link and
  count once. Maturity stays separate from commercial availability. A tag without a reviewed concept
  stays available for review. In fixtures a specific phrase yields a candidate, an ambiguous
  abbreviation alone yields none and neither confirms a tag. A rerun creates no duplicates, and a
  rebuild gives the same rows. All earlier suites pass.
- Documentation target: `current/microelectronics-domain.md` listed in the
  [areas index](current.md#areas).

#### supply-crawler-bosch-sensortec

Bosch Sensortec product pages and datasheet revisions need their own crawler.

- Serves: `microelectronics-elt` -- [Microelectronics ELT](../design/spec.md#microelectronics-elt)
- Agent status: CLEAR
- Requires: `source-acquisition-implementation-audit`
- Dependencies: The Bosch Sensortec
  [dossier](../../domains/microelectronics/sources/dossiers/bosch-sensortec.md) and sampling
  decision. The legal note forbids commercial copying and dissemination, so facts enter as cited
  observations. Ten datasheets need a login and stay out.
- User-visible outcome: Authorized sensors load with package dimensions, technical parameters as
  native name and raw value, and document number, revision, and release date.
- Scope boundary: Product pages and the datasheet metadata of the authorized parts. Datasheet
  bytes are archived only where the dossier permits. The distributor table on the product page
  stays raw-only.
- Data and artifact paths: `domains/microelectronics/sources/bosch_sensortec_product_pages.yaml`,
  `src/kn/domains/microelectronics/bosch_sensortec.py`,
  `tests/fixtures/microelectronics/bosch_sensortec/`.
- Execution path: Onboarding steps 3-4 with `html_permitted` pages, `parsel` selectors, and
  conditional requests on the datasheet links.
- Acceptance gates: Fixtures cover a new datasheet revision that supersedes the old one, a
  parameter without a unit, and a moved page. All earlier suites pass.
- Documentation target: [Part and supply model](current/part-supply-model.md).

#### supply-crawler-sensirion

Sensirion catalogue pages need their own crawler.

- Serves: `microelectronics-elt` -- [Microelectronics ELT](../design/spec.md#microelectronics-elt)
- Agent status: CLEAR
- Requires: `source-acquisition-implementation-audit`
- Dependencies: The Sensirion
  [dossier](../../domains/microelectronics/sources/dossiers/sensirion.md) and sampling decision.
  Neither the legal notice nor the terms of sale has a clause on website content.
- User-visible outcome: Authorized sensors load with their specification table as native name and
  raw value, and their documents as link-and-hash references.
- Scope boundary: Catalogue pages of the authorized parts within the budget.
- Data and artifact paths: `domains/microelectronics/sources/sensirion_product_pages.yaml`,
  `src/kn/domains/microelectronics/sensirion.py`, `tests/fixtures/microelectronics/sensirion/`.
- Execution path: Onboarding steps 3-4 with `html_permitted` pages and `parsel` selectors.
- Acceptance gates: Fixtures cover a part with a sparse specification table, a value range, and a
  moved page. All earlier suites pass.
- Documentation target: [Part and supply model](current/part-supply-model.md).

#### supply-crawler-nxp

NXP part identity, lifecycle and package quality data need a crawler for the static pages.

- Serves: `microelectronics-elt` -- [Microelectronics ELT](../design/spec.md#microelectronics-elt)
- Agent status: CLEAR
- Research: yes
- Requires: `source-acquisition-implementation-audit`
- Dependencies: The NXP [dossier](../../domains/microelectronics/sources/dossiers/nxp.md) and
  sampling decision. NXP permits reproduction only unmodified for personal non-commercial use, and
  its server refused a plain HTTP client once and answered later on the same day. The owner approved
  curated observations only
  ([record 0234](records/0234-microelectronics-elt-authorize-microelectronics-sources.md)), so this
  task closes without a request.
- User-visible outcome: The Package/Quality rows of the authorized families (part and package, 12NC,
  status, RoHS, REACH, MSL, reflow) load as cited observations, with links to their documents.
- Scope boundary: Permitted static pages without a login. Documents stay link-and-hash references unless
  the decision permits local retention. Script-rendered ordering and parametric tables and
  account-gated documents belong to `supply-crawler-nxp-captures`. No browser automation.
- Data and artifact paths: `domains/microelectronics/sources/nxp_product_pages.yaml`,
  `src/kn/domains/microelectronics/nxp.py`, `tests/fixtures/microelectronics/nxp/`.
- Execution path: Onboarding steps 3-4 with `html_permitted` pages and `parsel` selectors. Fixtures
  cover each page template variant found in the sample.
- Acceptance gates: Fixtures cover a part with two 12NC codes and a changed table layout detected as
  schema drift. All earlier suites pass. If the terms leave only curated observations, the source
  closes in the [closed-research register](future-research.md) and its parts enter through
  `microelectronics-curated-datasheets`.
- Documentation target: [Part and supply model](current/part-supply-model.md).

#### microelectronics-source-open-vendors

Three manufacturers cover only some of the product classes that the comparison profiles name.

- Serves: `microelectronics-elt` -- [Microelectronics ELT](../design/spec.md#microelectronics-elt)
- Agent status: CLEAR
- Requires: `supply-crawler-nxp`, `supply-crawler-bosch-sensortec`, `supply-crawler-sensirion`
- Dependencies: The sampling decisions for further manufacturers whose pages and documents are open.
  The [decision sheet](../../domains/microelectronics/sources/dossiers/decision-sheet.md) approves
  Raspberry Pi and Cologne Chip, and holds Boreas.
- User-visible outcome: Up to four more manufacturers load products, parameters and document
  references. A coverage table shows each product class with its manufacturers, products and filled
  required fields, and names the classes without an open source.
- Scope boundary: Approved manufacturers that fill the emptiest product classes, static public pages
  and permitted files only. A manufacturer that needs more than configuration, selectors and
  fixtures gets a task of its own.
- Data and artifact paths: `domains/microelectronics/sources/`, `src/kn/domains/microelectronics/`,
  `tests/fixtures/microelectronics/`.
- Execution path: Onboarding steps 3-4 for each manufacturer, in the order of the coverage gaps.
- Acceptance gates: Each manufacturer has fixtures for a normal part, a sparse part and a changed
  page template. The engine does not change for a single manufacturer. The coverage table reproduces
  from the database. A rerun creates no duplicates. All earlier suites pass.
- Documentation target: `current/microelectronics-domain.md` listed in the
  [areas index](current.md#areas).

#### microelectronics-curated-datasheets

Comparisons need exact values with their conditions, and those stand in datasheet tables that no
crawler reads.

- Serves: `microelectronics-elt` -- [Microelectronics ELT](../design/spec.md#microelectronics-elt)
- Agent status: CLEAR
- Requires: `microelectronics-domain-contracts`, `source-acquisition-implementation-audit`
- Dependencies: Datasheets that the decisions permit, as archived files or as documents of the
  owner. An agent can act as curator. Its rows stay unreviewed until a person verifies them.
  The terms of NXP can bar an AI system from its documents, so the
  [dossier](../../domains/microelectronics/sources/dossiers/nxp.md) names a person as curator there,
  and the owner approved that ([record
  0234](records/0234-microelectronics-elt-authorize-microelectronics-sources.md)).
- User-visible outcome: Curated observations for selected MPNs load with datasheet revision, page,
  table, conditions, and qualifier. Each comparison profile with open datasheets has at least two
  products that it can compare, or the reason why not.
- Scope boundary: Curated files only; no vendor site scraping and no automatic extraction from a PDF.
- Data and artifact paths: `domains/microelectronics/curation/`,
  `tests/fixtures/microelectronics/datasheets/`.
- Execution path: Use the curated-file schema for observations, with fixture tests for comparison
  profile gates. Read every row a second time against its page, without the first value in view.
- Acceptance gates: An agent reads an NXP document only if the decision of the owner says so.
  Records with unknown required fields are excluded from matched groups but stay visible. Each row
  resolves to its document, page and table. The record gives the differences of the second reading
  and their correction. All earlier suites pass.
- Documentation target: `current/microelectronics-domain.md` listed in the
  [areas index](current.md#areas).

#### review-microelectronics-samples

The open sources are trusted, and collected in full, only after the owner checks their sample output.

- Serves: `microelectronics-elt` -- [Microelectronics ELT](../design/spec.md#microelectronics-elt)
- Lane: HUMAN
- Agent status: HUMAN-GATED
- Requires: `microelectronics-source-mlperf-tiny`, `microelectronics-source-cordis`,
  `microelectronics-source-publications`, `microelectronics-source-open-vendors`,
  `microelectronics-curated-datasheets`
- Dependencies: The investigation and review reports, passing fixtures and crawler configurations. An
  agent prepares one sheet for each source: sample records beside the original page, missing and
  refused fields, the budget and raw retention of the full scope, and the enablement checklist.
- User-visible outcome: One session gives a sign-off or a correction list for each source. Each
  signed-off source is approved for runs that an operator starts, with an approval reference in its
  configuration. Catalogue states `approved` and `enabled`.
- Scope boundary: The open sources of this group. No cron schedule and no account.
- Data and artifact paths: `domains/microelectronics/sources/`, the fixtures of each source, and the
  task record.
- Execution path: The owner marks wrong, missing or unwanted fields. The agent corrects each one
  test-first and applies it to the archived sample without a new request, until the owner signs off.
- Acceptance gates: The sign-off names the reviewed run of each source, and replay from the archive
  reproduces its output. Every correction has a regression fixture, and none stays open.
  `kn source validate` passes for each enabled source. A rejected source stays disabled, and its gap
  is recorded.
- Documentation target: `current/microelectronics-domain.md` listed in the
  [areas index](current.md#areas).

#### microelectronics-open-collection

A sample shows that a parser works. Useful comparisons need the whole approved scope.

- Serves: `microelectronics-elt` -- [Microelectronics ELT](../design/spec.md#microelectronics-elt)
- Agent status: RUN NEEDED
- Requires: `review-microelectronics-samples`
- Human prerequisites: `review-microelectronics-samples`
- Dependencies: A host with network access, a raw archive root with enough space, and the approved
  budgets. The owner decides scored identity matches, which the agent lists with a recommendation.
- User-visible outcome: The approved scope of every open source is archived and loaded. A coverage
  report shows the records, filled fields and unknown values by source, product class, technology
  tag and comparison profile.
- Scope boundary: Runs that an operator starts, within the approved budgets. No schedule and no new
  source.
- Data and artifact paths: `$KN_RAW_ARCHIVE_DIR/captures/microelectronics/`, `$DATA_DIR/runs/`, and
  the task record.
- Execution path: Run each source, then work through its quarantine and review items. Correct a parser
  test-first and apply it to the archived captures. Copy the lake to the external disk with `make data-sync`
  after each source.
- Acceptance gates: Every source ends `success`, or `partial` with named reasons. Requests and bytes
  stay within budget. A second run adds no duplicate. Every quarantined record has a cause and a
  disposition. No page is fetched twice because of a parser correction. `kn raw verify` passes.
- Documentation target: `current/microelectronics-domain.md` listed in the
  [areas index](current.md#areas).

#### microelectronics-elt-integration-gate

The domain must prove on collected data that its archive alone is enough, before dashboards depend
on it.

- Serves: `microelectronics-elt` -- [Microelectronics ELT](../design/spec.md#microelectronics-elt)
- Agent status: CLEAR
- Requires: `microelectronics-open-collection`
- Human prerequisites: `review-microelectronics-samples`
- Dependencies: The collected captures and journals.
- User-visible outcome: One command rebuilds the domain from the archive without a network and checks
  identity, units, conditions and provenance. A restored copy of the durable inputs gives the same data.
- Scope boundary: Verification, and fixes in the existing parsers and engine. No new source.
- Data and artifact paths: `tests/domains/microelectronics/`, `$DATA_DIR/runs/<run-id>/`.
- Execution path: Block the network, rebuild twice, and restore the copy with `make data-sync` under
  another path. Change one mapping and apply it to the archive.
- Acceptance gates: All rebuilds give identical rows and KN IDs with zero requests. The changed mapping
  reaches the facts without a request. Every [microelectronics
  ELT](../design/spec.md#microelectronics-elt) evaluation holds on the collected data. `kn lineage`
  leads from a sampled fact of each source to its capture or cited page.
- Documentation target: `current/microelectronics-domain.md` listed in the
  [areas index](current.md#areas).

#### microelectronics-elt-implementation-audit

Product identity and condition-bound observations are the hardest part of the domain to change once
comparisons depend on them.

- Serves: `microelectronics-elt` -- [Microelectronics ELT](../design/spec.md#microelectronics-elt)
- Agent status: CLEAR
- Requires: `microelectronics-domain-contracts`, `microelectronics-source-mlperf-tiny`,
  `microelectronics-source-cordis`, `microelectronics-source-publications`,
  `microelectronics-source-open-vendors`, `microelectronics-curated-datasheets`,
  `microelectronics-open-collection`, `microelectronics-elt-integration-gate`
- Human prerequisites: `review-microelectronics-samples`
- Dependencies: The accepted task records of the group and the [implementation
  audit](../guide/planning-workflow.md#implementation-audits) checks.
- User-visible outcome: Comparisons rest on verified product identity and observation conditions.
  The audit record gives every check a result and every finding a disposition. The current-state
  page lists known limitations, and each scheduled finding is a plan task.
- Scope boundary: Focus: family, model, MPN, and die identity through the shared supply model;
  observation conditions such as temperature, voltage, and benchmark boundary; datasheet revisions
  and supersession; MLPerf version and division comparability; CORDIS project changes; projects
  and publications kept apart from products; units; raw retention within each approval; coverage gaps
  reported as gaps; new product classes without contract changes.
  Fixes only; new behavior becomes plan tasks.
- Data and artifact paths: `domains/microelectronics/`, `src/kn/domains/microelectronics/`,
  `tests/fixtures/microelectronics/`, `docs/impl/plan.md`, and the task record.
- Execution path: Rerun the group's acceptance commands, then work through the audit checks. Load
  two datasheet revisions with a changed value, observations under different conditions, and results
  from two benchmark versions.
- Acceptance gates: A newer datasheet revision replaces the older one from the same source.
  Observations under different conditions or benchmark versions are never compared as equal. Every
  manufacturer crawler maps its matrix channel without unclassified natives, and no source stores
  data beyond its terms. Every finding has a severity, evidence, and a disposition, no `blocker` is
  accepted, and every fix starts from a failing regression test. `make ci` passes with the scheduled
  tasks in the plan.
- Documentation target: `current/microelectronics-domain.md` listed in the [areas
  index](current.md#areas).

### Shared dashboard service -- `dashboard-platform`

#### superset-service

Dashboards need a pinned, bilingual, read-only BI service.

- Serves: `space-dashboards` -- [Space dashboards](../design/spec.md#space-dashboards)
- Agent status: CLEAR
- Dependencies: A pinned Superset release that bundles a `uk` catalog.
- User-visible outcome: Superset runs with `en` and `uk` enabled, its own `superset` metadata
  database, a read-only `analytics` connection, and SQL Lab restrictions.
- Scope boundary: The service, roles, the overlay catalog for missing critical strings, and
  configuration. The proxy comes later, so Superset binds only to the internal network until then.
- Data and artifact paths: `deploy/superset/`, `deploy/compose.yaml`, `deploy/versions.yaml`.
- Execution path: Pin by digest, check the language switch, and test that the read-only role cannot
  reach other schemas.
- Acceptance gates: Both locales render. SQL Lab cannot read `raw`, `evidence`, or domain schemas
  directly. Timeouts and row limits apply through database roles.
- Documentation target: A new `current/dashboard-platform.md` page listed in the
  [areas index](current.md#areas).

#### analytics-project

Every dashboard needs reviewed, tested tables to read, and no project builds them.

- Serves: `space-dashboards` -- [Space dashboards](../design/spec.md#space-dashboards)
- Agent status: CLEAR
- Dependencies: dbt Core and dbt-postgres in an isolated, pinned tool environment. The
  [source status projection](current/source-management.md#source-health-and-freshness).
- User-visible outcome: One dbt project builds the `analytics` schema for every domain. Its first tables
  show the freshness, run quality and coverage of each source, and the evidence of each fact.
- Scope boundary: The project, sources generated from the contracts, localized label joins, freshness,
  the shared `data_freshness`, `run_quality` and `fact_evidence_lookup` tables, and the operations mart.
  Domain marts belong to their domain groups.
- Data and artifact paths: `analytics/dbt/`, `generated/dbt/`, `tests/analytics/`.
- Execution path: Build against the rebuilt fixture archive, with dbt tests for keys, missing values
  and freshness.
- Acceptance gates: Each threshold that `monitoring.alert_thresholds` of a crawler profile can declare
  flags its stream; today only `consecutive_failures` does ([record
  0176](records/0176-evidence-model-documented-limits-sweep.md), L-130). `dbt build` passes on fixtures.
  No table turns unknown into zero. Operations rows agree with source status for a fixture stream before
  and after an archive replay. The shared [book-rights
  fixture](current/book-sources.md#export-exclusion) passes `check_export` for every table that reads
  evidence.
- Documentation target: `current/dashboard-platform.md` listed in the [areas index](current.md#areas).

#### dashboards-as-code

Dashboards must deploy reproducibly from one definition in both locales.

- Serves: `space-dashboards` -- [Space dashboards](../design/spec.md#space-dashboards)
- Agent status: CLEAR
- Requires: `superset-service`
- Dependencies: The pinned Superset import and export API.
- User-visible outcome: `kn dashboards build` and `kn dashboards deploy` generate `en` and `uk`
  twin bundles with stable UUIDs from a semantic definition and detect drift.
- Scope boundary: The generator, deployment, and drift check, plus a fixture dashboard. Domain
  content belongs to the domain groups.
- Data and artifact paths: `src/kn/dashboards/`, `analytics/dashboards/`, `tests/dashboards/`.
- Execution path: Golden bundle tests, and a deploy test against the local service.
- Acceptance gates: Bundles are identical twice. The twins share datasets and filters. Drift is
  reported. Interface catalogs stay separate from data text; fixtures cover requested-language,
  English, and original fallback with the selected language and provenance visible.
- Documentation target: `current/dashboard-platform.md` listed in the
  [areas index](current.md#areas).

#### analyst-fact-explanation

- Serves: `space-dashboards` -- [Space dashboards](../design/spec.md#space-dashboards)
- Agent status: CLEAR
- Requires: `analytics-project`, `dashboards-as-code`
- Dependencies: The read-only [lineage view](current/object-identity.md#lineage-lookup), which
  counts withheld rows for operators; this view must leave no restricted value, locator or count.
  A fact version's outcome, deciding criterion and runner-up describe the version when it opened
  ([explanation of a fact version](current/evidence-model.md#boundaries), EMA-06).
  Competing values come from the claims current at the as-of time, read through the version's
  selection outcomes without claims superseded by then.
- User-visible outcome: An analyst can open "Why this fact?" on a selected value and see why
  it won, the evidence, permitted alternatives, and any applicable review decision.
- Scope boundary: Shared read-only analytics projection and bilingual dashboard detail view.
- Data and artifact paths: `analytics/dbt/`, `analytics/dashboards/`, `tests/dashboards/`.
- Execution path: Pass the canonical fact key and snapshot from the dashboard to the detail view.
  Reuse the audience-specific selection result and policy reason from the evidence model.
- Acceptance gates: From a fixture dashboard in each locale, verify the displayed winner, unit,
  rule, source locator, competing value, and review reason at two as-of dates. An unresolved
  conflict shows its reason. Restricted evidence leaves no value, locator, or count in the view.
  Human verification shows its optional time, reviewer, scope/version and decision, or an explicit
  unreviewed/stale state, independently of source verification labels and data observation dates.
- Documentation target: `current/dashboard-platform.md` listed in the [areas index](current.md#areas).

#### dashboard-platform-implementation-audit

Every domain builds its dashboards on this service, so mart tests, bilingual builds and fact explanation
must be right before the first domain uses them.

- Serves: `space-dashboards` -- [Space dashboards](../design/spec.md#space-dashboards)
- Agent status: CLEAR
- Requires: `superset-service`, `analytics-project`, `dashboards-as-code`,
  `analyst-fact-explanation`
- Dependencies: The accepted task records of the group and the [implementation
  audit](../guide/planning-workflow.md#implementation-audits) checks.
- User-visible outcome: Domains reuse a verified dashboard pattern. The audit record gives every
  check a result and every finding a disposition. The current-state page lists known limitations,
  and each scheduled finding is a plan task.
- Scope boundary: Focus: tables that read only reviewed models; read-only database roles; deterministic
  builds in `en` and `uk`; fact explanation down to raw evidence; filters, empty states and
  denominators; repeated deployment and Superset upgrades; ports on loopback only. Fixes only; new
  behavior becomes plan tasks.
- Data and artifact paths: `deploy/superset/`, `analytics/`, `src/kn/dashboards/`,
  `tests/analytics/`, `tests/dashboards/`, `docs/impl/plan.md`, and the task record.
- Execution path: Rerun the group's acceptance commands, then work through the audit checks. Build and
  deploy the fixture dashboard twice, explain each of its values, and open it with an empty filter result
  and a stale source.
- Acceptance gates: Every value of the fixture dashboard explains down to its raw record. A repeated
  deploy changes nothing. Empty and stale states show a message, not an error or a silent zero. Every
  finding has a severity, evidence, and a disposition, no `blocker` is accepted, and every fix starts
  from a failing regression test. `make ci` passes with the scheduled tasks in the plan.
- Documentation target: `current/dashboard-platform.md` listed in the [areas index](current.md#areas).

### Microelectronics comparison dashboards -- `microelectronics-dashboards`

#### microelectronics-comparison-marts

Comparisons need marts that only ever group matched condition sets.

- Serves: `microelectronics-dashboards`
  -- [Microelectronics dashboards](../design/spec.md#microelectronics-dashboards)
- Agent status: CLEAR
- Requires: `microelectronics-elt-implementation-audit`, `dashboard-platform-implementation-audit`
- Human prerequisites: `review-microelectronics-samples`
- Dependencies: none.
- User-visible outcome: The `analytics` schema holds one comparison mart per profile, a technology
  landscape mart over products, projects, publications and benchmark results, a data coverage mart,
  a technology scouting mart with rubric inputs and missing-evidence flags, and a watch mart over
  the same four classes. The watch groups first sightings and source revisions by
  [topic and review period](../design/domains/topic-watches.md#what-to-read-each-period) and shows
  coverage per source.
- Scope boundary: dbt models and tests. Rank from the technical comparison profile.
- Data and artifact paths: `analytics/dbt/models/microelectronics/`, `tests/analytics/`.
- Execution path: dbt tests for comparison-group isolation, unit normalization, and unknown
  handling.
- Acceptance gates: Fixtures prove that incomparable records never share a comparison group. Missing
  conditions are listed. Landscape counts name their denominator, and a project or publication is
  never counted as a product. A fixture spanning two periods counts a revision once across
  overlapping topics, keeps the original source date and adds nothing on replay. No score is
  computed with incomplete rubric inputs. The shared
  [book-rights fixture](current/book-sources.md#export-exclusion) passes `check_export` for every
  mart that reads evidence.
- Documentation target: A new `current/microelectronics-dashboards.md` page listed in the
  [areas index](current.md#areas).

#### microelectronics-comparison-dashboards

Analysts need matched-condition comparisons and the scouting view in both languages.

- Serves: `microelectronics-dashboards`
  -- [Microelectronics dashboards](../design/spec.md#microelectronics-dashboards)
- Agent status: CLEAR
- Requires: `microelectronics-comparison-marts`
- Human prerequisites: `review-microelectronics-samples`
- Dependencies: none.
- User-visible outcome: Comparison dashboards per profile, a technology landscape with filters by
  class, technology, application, maturity and manufacturer, a technology scouting view that shows
  the rubric as editable policy, a watch filtered by topic and period with links to evidence and the
  last confirmed fetch per source, and a coverage view that shows what is unknown, all in `en` and
  `uk`.
- Scope boundary: Dashboard bundles over the existing marts. No new collection. Market policy and media
  signals belong to `microelectronics-context-panels`.
- Data and artifact paths: `analytics/dashboards/microelectronics/`, `tests/dashboards/`,
  `$DATA_DIR/e2e/<run-id>/`.
- Execution path: Define the bundles, deploy, and run screenshot checks in both locales.
- Acceptance gates: An analyst can open "Why this fact?" from a canonical comparison value. A filter
  that matches nothing shows an empty state with its reason. Assert identical product IDs, row
  counts, scores, and ranks in both locales. No chart ranks across comparison groups. Advertised and
  measured values are labeled. A chart or table with MLPerf results shows the details and the
  footnote that the [dossier](../../domains/microelectronics/sources/dossiers/mlperf-tiny.md) lists
  ([record 0233](records/0233-microelectronics-elt-open-source-approval-implementation-audit.md),
  A-3). Both locales render the same watch entries and distinguish no matches from missing, stale or
  partial coverage.
- Documentation target: `current/microelectronics-dashboards.md` listed in the
  [areas index](current.md#areas).

#### microelectronics-dashboards-implementation-audit

Comparison dashboards must group only matched conditions, so a grouping error would produce
plausible but wrong rankings.

- Serves: `microelectronics-dashboards` -- [Microelectronics
  dashboards](../design/spec.md#microelectronics-dashboards)
- Agent status: CLEAR
- Requires: `microelectronics-comparison-marts`, `microelectronics-comparison-dashboards`
- Human prerequisites: `review-microelectronics-samples`
- Dependencies: The accepted task records of the group and the [implementation
  audit](../guide/planning-workflow.md#implementation-audits) checks.
- User-visible outcome: Comparisons are shown to group only matched conditions. The audit record
  gives every check a result and every finding a disposition. The current-state page lists known
  limitations, and each scheduled finding is a plan task.
- Scope boundary: Focus: matched-condition grouping in every mart; unit conversion; missing
  observations shown as missing; scouting signals kept apart from product facts; bilingual labels;
  reuse of the dashboard pattern. Fixes only; new behavior becomes plan tasks.
- Data and artifact paths: `analytics/dbt/models/microelectronics/`,
  `analytics/dashboards/microelectronics/`, `tests/analytics/`, `tests/dashboards/`,
  `docs/impl/plan.md`, and the task record.
- Execution path: Rerun the group's acceptance commands, then work through the audit checks. Plant
  observations that differ in one condition, a missing value, and a unit that needs conversion.
- Acceptance gates: Mismatched conditions never share a comparison group. Missing values show as
  missing. Every finding has a severity, evidence, and a disposition, no `blocker` is accepted, and
  every fix starts from a failing regression test. `make ci` passes with the scheduled tasks in the
  plan.
- Documentation target: `current/microelectronics-dashboards.md` listed in the [areas
  index](current.md#areas).

### Reusable investigations for every domain -- `investigation-core`

#### investigation-contracts

Analysts need to preserve a decision and its criteria as evidence changes.

- Serves: `topic-investigations` -- [Topic investigations](../design/spec.md#topic-investigations)
- Agent status: CLEAR
- Execution stage: MODEL
- Dependencies: none.
- User-visible outcome: Versioned questions, know-how claims, manifests, reviews and answers
  replay across profile revisions.
- Scope boundary: Domain-agnostic contracts in a new `investigation` platform schema, a platform
  know-how observation contract in the `evidence` schema, and synthetic inputs only. Profiles
  are reviewed input files and need no registry path rule.
- Data and artifact paths: `src/kn/contracts/resources/`, `domains/fixture/investigations/`,
  `tests/investigations/`.
- Execution path: Compile the [investigation records](../design/topic-investigations.md), add the
  schema to the platform policy and role bootstrap, validate profiles through the CLI and
  round-trip fixtures.
- Acceptance gates: Reject cycles, unknown fields and invalid units, and a know-how claim without
  applicability or evidence class. Two revisions retain old keys and answers. A third topic
  over the fixture domain needs only a profile and fixtures.
- Documentation target: `current/topic-investigations.md` listed in the
  [areas index](current.md#areas).

#### investigation-evidence-review

A pile of mentions hides gaps and repeated reports of one event.

- Serves: `topic-investigations` -- [Topic investigations](../design/spec.md#topic-investigations)
- Agent status: CLEAR
- Requires: `investigation-contracts`
- Dependencies: none.
- User-visible outcome: Analysts can gather evidence, challenge it and queue missing observations.
- Scope boundary: Approved archive inputs and curated know-how files only. No live collection.
  Review and origin-group decisions use the domain decision journals. Curated know-how rows set
  assertion type `reported`, their evidence class, condition set, action term from `kn vocabulary`
  and cited capture, or `not_archived` when the site's terms forbid capture.
- Data and artifact paths: `src/kn/investigations/`, `src/kn/cli.py`, `tests/investigations/`.
- Execution path: Implement search logs, origin grouping, review history, the gap queue, the
  contrary-search rule and the source onboarding handoff. Exercise CLI review and replay.
- Acceptance gates: Copies count once. Denied, failed and empty searches differ. Unresolved
  identities and unreviewed model output cannot support a decision. A `supported` verdict
  requires a logged contrary search. Revocation hides historical derivatives. A `not_archived`
  row is never verified, never canonical and never meets a measured threshold, and withdrawing a
  cited capture re-evaluates eligibility.
- Documentation target: `current/topic-investigations.md` listed in the
  [areas index](current.md#areas).

#### investigation-brief-build

Reviewed evidence is no answer until it is compared under matched conditions and the missing part is
named.

- Serves: `topic-investigations` -- [Topic investigations](../design/spec.md#topic-investigations)
- Agent status: CLEAR
- Requires: `investigation-evidence-review`
- Dependencies: The shipped [comparison
  profiles](current/part-supply-model.md#attribute-dictionary-and-comparison) and unit registry.
- User-visible outcome: `kn investigate` builds a dated brief from a reviewed profile. It gives a verdict
  for each question, the matched comparisons, the strongest counterevidence, the gaps and the next test.
  It explains each operand and shows what changed between two briefs.
- Scope boundary: One typed evaluation for every domain, over fixture profiles: verdict combination,
  thresholds with uncertainty, matched comparison, formulas that a profile declares over cited
  operands, and inherited rights. Refresh on expiry and replay across identity changes belong to
  `investigation-brief-replay`.
- Data and artifact paths: `src/kn/investigations/`, `src/kn/cli.py`, `tests/investigations/`,
  `$DATA_DIR/investigations/<run-id>/`.
- Execution path: Add failing cases for each row of the [combination
  tables](../design/topic-investigations.md#frame-the-decision), then the evaluation, the brief and the
  comparison of two runs.
- Acceptance gates: AND and OR questions follow the tables. A missing or expired operand gives
  `unresolved`. Observations under different conditions are not compared, and the brief shows the reason.
  A formula with incompatible units is refused. Each operand leads to its claim, and a derived value
  inherits the strictest rights of its operands. Two builds of one manifest and a rebuild give identical
  answers. `make ci` passes.
- Documentation target: `current/topic-investigations.md` listed in the
  [areas index](current.md#areas).

#### investigation-core-implementation-audit

Each domain asks its questions through this evaluation, so a wrong verdict would look like a finding
about the world.

- Serves: `topic-investigations` -- [Topic investigations](../design/spec.md#topic-investigations)
- Agent status: CLEAR
- Requires: `investigation-contracts`, `investigation-evidence-review`, `investigation-brief-build`
- Dependencies: The accepted task records of the group and the [implementation
  audit](../guide/planning-workflow.md#implementation-audits) checks.
- User-visible outcome: Domains add questions to a verified evaluation. The audit record gives every
  check a result and every finding a disposition. The current-state page lists known limitations, and
  each scheduled finding is a plan task.
- Scope boundary: Focus: contracts, review, origin grouping, verdicts, comparisons, rights and
  rebuild. Fixes only; new behavior becomes plan tasks.
- Data and artifact paths: `src/kn/investigations/`, `tests/investigations/`, `docs/impl/plan.md`, and
  the task record.
- Execution path: Rerun every group gate, then work through the audit checks. Withdraw one cited
  capture, add a contrary observation, and rebuild both briefs.
- Acceptance gates: Each planted change alters only the answers that depend on it. Every finding has
  a severity, evidence, and a disposition, no `blocker` is accepted, and every fix starts from a
  failing regression test. `make ci` passes with the scheduled tasks in the plan.
- Documentation target: `current/topic-investigations.md` listed in the
  [areas index](current.md#areas).

### Microelectronics MVP on real questions -- `microelectronics-mvp`

#### technology-question-profiles

An analyst wants to know which existing technologies could meet a need. Without a common form, each such
question is a research project of its own.

- Serves: `topic-investigations` -- [Topic investigations](../design/spec.md#topic-investigations)
- Agent status: CLEAR
- Requires: `microelectronics-elt-implementation-audit`, `investigation-core-implementation-audit`
- Human prerequisites: `review-microelectronics-samples`
- Dependencies: Questions of the owner. Until the owner names some, the agent proposes questions from
  the reviewed watch topics and marks them as proposals. A question is input data.
- User-visible outcome: A reviewed [technology question](../design/domains/microelectronics.md#technology-questions)
  states a need, the functions it requires, quantities with units and conditions, tags, the lowest
  accepted maturity and the candidate rule. The brief lists the candidates among products, projects,
  publications and benchmark results, how each one meets each requirement, its maturity and evidence,
  what is unknown, and which source could fill the gap.
- Scope boundary: One profile template and its selectors for the whole domain. No product,
  technology or topic is named in code, schema or dashboards. KN lists evidence and gaps; it
  predicts nothing and recommends no purchase.
- Data and artifact paths: `domains/microelectronics/investigations/`, `src/kn/investigations/`,
  `tests/investigations/`.
- Execution path: Add synthetic fixture profiles for three unlike needs, then the selectors. Write the
  real profiles from the owner's questions as data.
- Acceptance gates: Three profiles for unlike needs build with the same code, and a fourth needs
  only a file. A candidate without a value for a requirement is `unresolved`; it neither passes nor
  fails. A project or publication never appears as an available product. Advertised, simulated and
  measured values stay labeled and apart. An empty result names the sources searched. Every value
  leads to its claim and capture. `make ci` passes.
- Documentation target: `current/topic-investigations.md` listed in the
  [areas index](current.md#areas).

#### microelectronics-mvp-run

Each part can pass its checks while the whole still answers no question worth asking.

- Serves: `microelectronics-dashboards`
  -- [Microelectronics dashboards](../design/spec.md#microelectronics-dashboards)
- Agent status: RUN NEEDED
- Requires: `technology-question-profiles`, `microelectronics-dashboards-implementation-audit`
- Human prerequisites: `review-microelectronics-samples`
- Dependencies: The collected archive of the domain and the local services.
- User-visible outcome: One run goes from the archive to dashboards and briefs on real data. Its
  report says what KN shows that no single source shows, where the data is too thin, and which
  source would help most. An operator guide repeats the run.
- Scope boundary: Existing data and behavior. Small defects are fixed in the run, and larger ones become
  plan tasks. No new source and no new dashboard.
- Data and artifact paths: `$DATA_DIR/mvp/<run-id>/`, `docs/guide/microelectronics-mvp.md`, and the
  task record.
- Execution path: Rebuild without a network, deploy both locales, build the brief of each reviewed
  question, and measure each answer. Follow the guide from a fresh checkout.
- Acceptance gates: For each question the report gives the candidates, the comparisons with matched
  conditions, the share of requirements with evidence, the unresolved ones and the number of sources
  that the answer joins. It names a result that needs at least two sources, or records that there is
  none, which is a valid negative result. A random sample of at least 50 shown values is checked against
  the archived originals, and every mismatch is a finding. The guide needs no step that it does not
  state.
- Documentation target: `current/microelectronics-dashboards.md` listed in the
  [areas index](current.md#areas).

#### microelectronics-mvp-implementation-audit

The owner decides from this milestone whether KN is worth accounts, hosting and more domains.

- Serves: `microelectronics-dashboards`
  -- [Microelectronics dashboards](../design/spec.md#microelectronics-dashboards)
- Agent status: RUN NEEDED
- Requires: `technology-question-profiles`, `microelectronics-mvp-run`
- Human prerequisites: `review-microelectronics-samples`
- Dependencies: The accepted task records of the group and the [implementation
  audit](../guide/planning-workflow.md#implementation-audits) checks.
- User-visible outcome: The owner reviews a milestone with known limits. The audit record gives every
  check a result and every finding a disposition, and each scheduled finding is a plan task.
- Scope boundary: Focus: each condition of the [MVP goal](../design/spec.md#microelectronics-mvp);
  agreement of dashboards, briefs and lineage; labels of unknown, advertised and measured values;
  claims of the report against its data; questions that leaked into code. Fixes only; new behavior
  becomes plan tasks.
- Data and artifact paths: `src/kn/investigations/`, `analytics/`, `tests/`, `docs/impl/plan.md`, and
  the task record.
- Execution path: Repeat the run from the guide, then work through the audit checks. Add one question
  that the earlier work did not see.
- Acceptance gates: Every condition of the MVP goal has evidence or a recorded gap. The new question
  builds without a code change. Every finding has a severity, evidence, and a disposition, no `blocker`
  is accepted, and every fix starts from a failing regression test. `make ci` passes with the scheduled
  tasks in the plan.
- Documentation target: `current/microelectronics-dashboards.md` listed in the
  [areas index](current.md#areas).

#### review-microelectronics-mvp

Whether the MVP is useful is the owner's judgment.

- Serves: `microelectronics-dashboards`
  -- [Microelectronics dashboards](../design/spec.md#microelectronics-dashboards)
- Lane: HUMAN
- Agent status: HUMAN-GATED
- Requires: `microelectronics-mvp-implementation-audit`
- Dependencies: The deployed dashboards, the briefs and the MVP report. An agent prepares a short review
  guide.
- User-visible outcome: Owner acceptance, or a list of changes attached to the owning tasks. The
  decision also says whether the access stage can start and whether the order of the later domains
  stays.
- Scope boundary: Product judgment on data, dashboards and answers. No credential is given here.
- Data and artifact paths: The task record.
- Execution path: The owner opens the dashboards, asks at least one question of their own, and
  checks the cited sources of its answer. The agent schedules every finding.
- Acceptance gates: An acceptance or a change list is recorded, with the decision on the next stage.
- Documentation target: `current/microelectronics-dashboards.md` listed in the
  [areas index](current.md#areas).

### Space collection and replay -- `space-elt`

#### space-source-terms-review

Space sources need documented terms and limits before any sample is fetched.

- Serves: `space-elt` -- [Space ELT](../design/spec.md#space-elt)
- Agent status: CLEAR
- Research: yes
- Dependencies: Public documentation for CelesTrak, Launch Library 2, Natural Earth, the four
  candidate operators, the declared NB-NTN and carrier direct-to-cell providers, the NB-NTN
  module vendors and the NOAA Space Weather Prediction Center terms of use.
- User-visible outcome: A terms dossier per pilot source (licence, rate limits, permitted access,
  redistribution, current API edition) and catalogue state `investigating`.
- Scope boundary: Documentation only; no data endpoints are called.
- Data and artifact paths: `domains/space/sources/dossiers/`, and the task record.
- Execution path: Follow the dossier template for each source and flag operator sites whose terms
  forbid automated access, so those go to the curated method.
- Acceptance gates: Every pilot source has a dossier or a recorded blocker. A source with
  prohibitive terms is valid as a negative result.
- Documentation target: `current/space-domain.md` listed in the [areas index](current.md#areas).

#### authorize-space-source-sampling

Fetching any space data sample needs the owner's authorization.

- Serves: `space-elt` -- [Space ELT](../design/spec.md#space-elt)
- Lane: HUMAN
- Agent status: HUMAN-GATED
- Requires: `space-source-terms-review`
- Dependencies: The terms dossiers. An agent proposes a request budget per source.
- User-visible outcome: A recorded authorization per pilot source, with budget, scope, and
  conditions, and catalogue state `sampling_authorized`.
- Scope boundary: Bounded sampling only, not scheduled collection.
- Data and artifact paths: `domains/space/sources/dossiers/`, and the task record.
- Execution path: The owner reviews each dossier and approves, narrows, or rejects it.
- Acceptance gates: Each pilot source has a decision and budget, or a rejection with its reason.
- Documentation target: `current/space-domain.md` listed in the [areas index](current.md#areas).

#### space-source-celestrak-gp

Catalog identity and constellation snapshots start from CelesTrak GP data.

- Serves: `space-elt` -- [Space ELT](../design/spec.md#space-elt)
- Agent status: CLEAR
- Requires: `authorize-space-source-sampling`
- Human prerequisites: `authorize-space-source-sampling`
- Dependencies: Sampling authorization with a request budget. The CelesTrak usage policy.
- User-visible outcome: Selected constellation groups load as orbital element sets, spacecraft
  identities (NORAD and COSPAR as separate identifiers), and membership candidates with snapshot
  counts.
- Scope boundary: OMM JSON for the authorized groups only, chosen to cover the systems on the
  space dossier watch list where CelesTrak publishes a group. No stored ephemeris, no coverage,
  and no operational status from orbit data; element sets feed only the visibility geometry
  method. Engine improvements found here go into the core.
- Data and artifact paths: `domains/space/sources/celestrak_gp.yaml`,
  `src/kn/domains/space/celestrak.py`, `tests/fixtures/space/celestrak_gp/`,
  `$KN_RAW_ARCHIVE_DIR/captures/space/`.
- Execution path: Follow the onboarding workflow steps 3-4: bounded sample capture, investigation
  report, config, parser, sanitized fixtures, and failing tests first.
- Acceptance gates: Fixtures and the authorized sample load. A rerun creates no duplicates. A
  6-digit catalog number round-trips. The rebuild reproduces the result. All earlier suites pass.
- Documentation target: `current/space-domain.md` listed in the [areas index](current.md#areas).

#### space-source-launch-library

Launch events, vehicles, providers, and pads come from Launch Library 2.

- Serves: `space-elt` -- [Space ELT](../design/spec.md#space-elt)
- Agent status: CLEAR
- Requires: `authorize-space-source-sampling`
- Human prerequisites: `authorize-space-source-sampling`
- Dependencies: Sampling authorization covering Launch Library 2. Its current rate limits and API
  version.
- User-visible outcome: Agencies, launcher configurations, launch events (scheduled and actual
  separate), pads, and manifest associations load with qualified IDs.
- Scope boundary: Upcoming and historical launches within the budget. Manufacturer and provider
  stay separate relations. The pad geometry precision is recorded.
- Data and artifact paths: `domains/space/sources/launch_library.yaml`,
  `src/kn/domains/space/launch_library.py`, `tests/fixtures/space/launch_library/`.
- Execution path: Follow the onboarding steps 3-4, with pagination and incremental cursors through
  the general engine.
- Acceptance gates: Planned and actual launches stay distinct. Payload links never invent
  spacecraft. Identities reconcile with CelesTrak only through qualified IDs. All earlier suites
  pass.
- Documentation target: `current/space-domain.md` listed in the [areas index](current.md#areas).

#### space-source-natural-earth

Maps need versioned, licence-reviewed reference boundaries.

- Serves: `space-elt` -- [Space ELT](../design/spec.md#space-elt)
- Agent status: CLEAR
- Requires: `authorize-space-source-sampling`
- Human prerequisites: `authorize-space-source-sampling`
- Dependencies: Sampling authorization and the Natural Earth terms. The neutral-boundary policy
  wording.
- User-visible outcome: Country polygons load with edition, validity, simplified BI copies, and
  the boundary-policy note.
- Scope boundary: A manual file source using the reviewed archive format for the release package.
  No disputed-border judgments.
- Data and artifact paths: `domains/space/sources/natural_earth.yaml`,
  `tests/fixtures/space/natural_earth/`.
- Execution path: Use a bulk-file method through the engine, PostGIS validity checks, and
  antimeridian fixtures.
- Acceptance gates: Every geometry is valid or repaired with an audit record. The originals are
  kept. All earlier suites pass.
- Documentation target: `current/space-domain.md` listed in the [areas index](current.md#areas).

#### space-source-space-weather

Analysts want issued space weather conditions next to the satellite systems they track.

- Serves: `space-elt` -- [Space ELT](../design/spec.md#space-elt)
- Agent status: CLEAR
- Requires: `authorize-space-source-sampling`
- Human prerequisites: `authorize-space-source-sampling`
- Dependencies: Sampling authorization with a request budget for the NOAA Space Weather Prediction
  Center products.
- User-visible outcome: NOAA G, S and R scales observed and forecast, the planetary K-index, F10.7
  and alerts load as `space_weather_observation` and `space_weather_alert` rows.
- Scope boundary: The pinned public product list only. Forecasts are recorded as issued; KN never
  forecasts and never infers a system outage from an index.
- Data and artifact paths: `domains/space/sources/noaa_swpc.yaml`, `src/kn/domains/space/`,
  `tests/fixtures/space/noaa_swpc/`, `$KN_RAW_ARCHIVE_DIR/captures/space/`.
- Execution path: Follow the onboarding workflow steps 3-4: bounded sample capture, investigation
  report, config, parser, sanitized fixtures, and failing tests first.
- Acceptance gates: Forecasts keep issue time and valid interval and never overwrite observations.
  A later forecast for the same interval is a new claim. A changed product format reports
  `schema_drift`. A rerun creates no duplicates. All earlier suites pass.
- Documentation target: `current/space-domain.md` listed in the [areas index](current.md#areas).

#### space-visibility-geometry

Analysts want to know how many satellites of a system are above a usable elevation over a market.

- Serves: `space-elt` -- [Space ELT](../design/spec.md#space-elt)
- Agent status: CLEAR
- Requires: `space-source-celestrak-gp`, `space-source-natural-earth`
- Human prerequisites: `authorize-space-source-sampling`
- Dependencies: Archived CelesTrak element sets and the pinned Natural Earth edition. The `sgp4`
  package added under the dependency rules with an updated `uv.lock`.
- User-visible outcome: `visibility_statistic` rows per system, reviewed market, date and mask,
  labeled "geometry, not service", with inputs and method version as lineage.
- Scope boundary: The [visibility geometry](../design/domains/space.md#visibility-geometry)
  method only. Positions are transient and never stored. No coverage, no availability and no
  service ranking.
- Data and artifact paths: `domains/space/dossiers/visibility-markets.yaml`,
  `src/kn/domains/space/visibility.py`, `tests/domains/space/`.
- Execution path: Add the market list, propagate with SGP4 over a grid inside each market, and
  test against an analytic circular-orbit fixture before archived element sets.
- Acceptance gates: The analytic fixture matches within its declared tolerance. Element sets older
  than three days give `stale_elements`. No statistic reaches `coverage_observation` or
  `availability_status`. Two runs with pinned inputs give identical rows.
- Documentation target: `current/space-domain.md` listed in the [areas index](current.md#areas).

#### space-source-operator-disclosures

Service, tariff, and coverage facts need cited operator evidence.

- Serves: `space-elt` -- [Space ELT](../design/spec.md#space-elt)
- Agent status: CLEAR
- Requires: `authorize-space-source-sampling`
- Human prerequisites: `authorize-space-source-sampling`
- Dependencies: Sampling authorization covering cited-page capture. A curator for at least two
  providers.
- User-visible outcome: Curated observations for at least two of the four candidate providers load
  as services, plans, tariff observations, metrics, and country-level coverage. Each carries a
  coverage kind, an availability status, and missing-price reasons.
- Scope boundary: Curated files and permitted page captures only. No address-based checks, no
  private endpoints, and no orbit-derived coverage.
- Data and artifact paths: `domains/space/curation/`, `domains/space/sources/operator_disclosures.yaml`,
  `tests/fixtures/space/operator_disclosures/`.
- Execution path: Write the curated-file schema for SATCOM observations from the design page, and
  fixture-first tests for comparability rules.
- Acceptance gates: Tariff fixtures keep recurring and one-time amounts, currency, tax, class, and
  date separate. A missing price records its reason. Coverage never comes from orbits. All earlier
  suites pass.
- Documentation target: `current/space-domain.md` listed in the [areas index](current.md#areas).

#### space-source-d2d-comparators

Frontier satellite IoT claims need a standards-based comparator with real terms and prices.

- Serves: `space-elt` -- [Space ELT](../design/spec.md#space-elt)
- Agent status: CLEAR
- Requires: `space-source-operator-disclosures`
- Human prerequisites: `authorize-space-source-sampling`
- Dependencies: Sampling authorization covering the declared NB-NTN and carrier direct-to-cell
  providers and the NB-NTN module vendors. A curator.
- User-visible outcome: Cited service terms of declared NB-NTN and carrier direct-to-cell
  providers and published NB-NTN module prices load as dated comparator observations.
- Scope boundary: Curated files and permitted page captures only, with the operator-disclosure
  schema. A declared, dated candidate set with a selection rule and coverage note; no claim of
  complete market coverage.
- Data and artifact paths: `domains/space/curation/`,
  `domains/space/sources/d2d_comparators.yaml`, `tests/fixtures/space/d2d_comparators/`.
- Execution path: Extend the curated SATCOM schema to direct-to-device services and module
  offers, with fixture-first tests.
- Acceptance gates: Module price, energy per message where stated, certification and service terms
  keep currency, market and date. A missing value records its reason. All earlier suites pass.
- Documentation target: `current/space-domain.md` listed in the [areas index](current.md#areas).

#### space-elt-integration-gate

The space domain must prove its acceptance criteria on archived samples before dashboards.

- Serves: `space-elt` -- [Space ELT](../design/spec.md#space-elt)
- Agent status: CLEAR
- Requires: `space-source-launch-library`, `space-source-space-weather`,
  `space-visibility-geometry`, `space-source-d2d-comparators`
- Human prerequisites: `authorize-space-source-sampling`
- Dependencies: Archived authorized samples from every pilot source.
- User-visible outcome: One command rebuilds the space domain from the archive and runs the
  identity, time, provenance, and conflation checks.
- Scope boundary: Verification and fixes in the existing parsers and engine. No new sources.
- Data and artifact paths: `tests/domains/space/`, `$DATA_DIR/runs/<run-id>/`.
- Execution path: Rebuild, query the acceptance assertions, and record source-specific limitations.
- Acceptance gates: Every [space ELT](../design/spec.md#space-elt) evaluation holds on archived
  samples. Provenance lookup works for a sampled fact from each source. The rebuild is identical
  twice.
- Documentation target: `current/space-domain.md` listed in the [areas index](current.md#areas).

#### space-elt-implementation-audit

The space domain is the first real pilot, so the patterns its sources set are copied by every later
domain.

- Serves: `space-elt` -- [Space ELT](../design/spec.md#space-elt)
- Agent status: CLEAR
- Requires: `space-source-terms-review`, `space-source-celestrak-gp`, `space-source-launch-library`,
  `space-source-natural-earth`, `space-source-operator-disclosures`, `space-source-d2d-comparators`,
  `space-source-space-weather`, `space-visibility-geometry`, `space-elt-integration-gate`
- Human prerequisites: `authorize-space-source-sampling`
- Dependencies: The accepted task records of the group and the [implementation
  audit](../guide/planning-workflow.md#implementation-audits) checks.
- User-visible outcome: Later domains copy verified source patterns. The audit record gives every
  check a result and every finding a disposition. The current-state page lists known limitations,
  and each scheduled finding is a plan task.
- Scope boundary: Focus: source terms recorded and enforced per source; element set epochs, time
  scales, and stale element sets; NORAD ID reuse and catalog identity; scheduled and actual launch
  events and their revisions; boundary editions and disputed territories; operator claims with dates
  and conditions; source-specific code that belongs in configuration; the optional Space-Track and
  regulatory sources without contract changes. Fixes only; new behavior becomes plan tasks.
- Data and artifact paths: `domains/space/`, `src/kn/domains/space/`, `tests/domains/space/`,
  `tests/fixtures/space/`, `docs/impl/plan.md`, and the task record.
- Execution path: Rerun the group's acceptance commands, then work through the audit checks. Replay
  a revised launch event, a stale element set, and a boundary edition change, and run each source
  suite alone and together.
- Acceptance gates: Revisions update events through the update policy without duplicates. Stale or
  superseded inputs are marked, not shown as current. Each source suite passes alone and together.
  Every finding has a severity, evidence, and a disposition, no `blocker` is accepted, and every fix
  starts from a failing regression test. `make ci` passes with the scheduled tasks in the plan.
- Documentation target: `current/space-domain.md` listed in the [areas index](current.md#areas).

#### approve-space-source-enablement

Scheduled collection of space sources needs maintainer approval after review.

- Serves: `space-elt` -- [Space ELT](../design/spec.md#space-elt)
- Lane: HUMAN
- Agent status: HUMAN-GATED
- Requires: `space-elt-implementation-audit`
- Dependencies: The investigation reports, passing fixtures, and the crawler configurations. An
  agent prepares the approval checklist.
- User-visible outcome: Approval references recorded in each crawler configuration, and catalogue
  state `approved`.
- Scope boundary: Licence, rate, permission, and redistribution sign-off per source.
- Data and artifact paths: `domains/space/sources/`, and the task record.
- Execution path: The maintainer reviews each checklist. The agent records the approvals, and
  `kn source validate` confirms them.
- Acceptance gates: Every enabled source validates with an approval reference. A rejected source
  stays disabled.
- Documentation target: `current/space-domain.md` listed in the [areas index](current.md#areas).

### Object dossiers -- `object-dossiers`

#### dossier-profiles

Analysts want to track the same facts for every object of interest without a new design each time.

- Serves: `object-dossiers` -- [Object dossiers](../design/spec.md#object-dossiers)
- Agent status: CLEAR
- Execution stage: MODEL
- Dependencies: The audited [space domain model](current/space-domain.md).
- User-visible outcome: Reviewed watch lists and dossier profiles declare which objects to track
  and which fields, matrices, milestones and change windows each entity class shows.
- Scope boundary: Watch-list and profile formats, validation against registered contracts, a
  fixture class, and the space system profile with its watch list and space weather context
  series. The profile compiler emits
  one SQL projection of typed rows keyed by object, field, dimension and observation keys,
  with validity intervals. Profiles reference registered fields only and never derive values.
- Data and artifact paths: `domains/fixture/dossiers/`, `domains/space/dossiers/`,
  `src/kn/dossiers/`, `tests/dossiers/`.
- Execution path: Follow the [dossier profile](../design/object-dossiers.md#dossier-profiles)
  format and validate both profiles through the CLI.
- Acceptance gates: Unknown field IDs and relations are rejected, and so is a sum over a
  non-additive field. A matrix places each value in one cell. A second entity class needs only a
  profile and fixtures. The space watch list names about 25 systems by qualified identifier. An
  identifier matching no object or several objects is reported, never guessed.
- Documentation target: `current/object-dossiers.md` listed in the
  [areas index](current.md#areas).

#### dossier-cli

An analyst needs one object's dossier and its recent changes without waiting for dashboards.

- Serves: `object-dossiers` -- [Object dossiers](../design/spec.md#object-dossiers)
- Agent status: CLEAR
- Requires: `dossier-profiles`
- Dependencies: none.
- User-visible outcome: `kn dossier show` and `kn dossier changes` render one object's dossier as
  of a date, with citations, unknown labels and the declared change window.
- Scope boundary: Queries the compiled dossier projection and renders it in the terminal and as
  Markdown with the export rights filter. Value explanations reuse `kn lineage`. No Superset.
- Data and artifact paths: `src/kn/dossiers/`, `src/kn/cli.py`, `tests/dossiers/`,
  `$DATA_DIR/dossiers/<run-id>/`.
- Execution path: Render the fixture class and the space system profile from fixtures and replay
  them at two as-of dates.
- Acceptance gates: Every shown value cites its claim. A missing value shows its reason and a
  restricted value shows as restricted. Deployment status categories are never summed. Output is
  identical across two rebuilds, and a change log lists only changes inside its window.
- Documentation target: `current/object-dossiers.md` listed in the
  [areas index](current.md#areas).

#### space-system-crosswalk

A dossier for about 25 satellite systems needs each watched system resolved to one KN ID.

- Serves: `object-dossiers` -- [Object dossiers](../design/spec.md#object-dossiers)
- Agent status: CLEAR
- Requires: `dossier-profiles`
- Dependencies: The imported SATCOM package and reviewed identity decisions by the owner.
- User-visible outcome: Every system on the space watch list resolves to one constellation KN ID
  with qualified identifiers, or is reported unresolved with a reason.
- Scope boundary: Constellation identities and accepted membership through reviewed identity
  decisions in the domain journal. Watch lists never mint or merge identities.
- Data and artifact paths: `domains/space/dossiers/`, `src/kn/domains/space/`,
  `tests/domains/space/`.
- Execution path: Propose matches for each watched system, record reviewed decisions, and report
  resolution coverage.
- Acceptance gates: Resolution coverage is reported per system. An unresolved or ambiguous system
  stays unresolved and visible. A rebuild keeps every KN ID. A check fails when a watched system
  with a published CelesTrak group is missing from the CelesTrak source configuration.
- Documentation target: `current/object-dossiers.md` listed in the
  [areas index](current.md#areas).

#### object-dossiers-implementation-audit

Every later entity class copies the dossier pattern, so its profiles and rendering must be right.

- Serves: `object-dossiers` -- [Object dossiers](../design/spec.md#object-dossiers)
- Agent status: CLEAR
- Requires: `dossier-profiles`, `dossier-cli`, `space-system-crosswalk`
- Dependencies: The accepted task records of the group and the [implementation
  audit](../guide/planning-workflow.md#implementation-audits) checks.
- User-visible outcome: An audited dossier pattern with known limitations and follow-up tasks.
- Scope boundary: Profiles, watch lists, validation, rendering and rights filtering. Fixes only;
  new behavior becomes plan tasks.
- Data and artifact paths: `tests/dossiers/`, `docs/impl/plan.md`, and the task record.
- Execution path: Rerun the group's acceptance commands, then work through the audit checks.
- Acceptance gates: Every group gate reproduces. Every finding has a severity, evidence, and a
  disposition, no `blocker` is accepted, and every fix starts from a failing regression test.
  `make ci` passes with the scheduled tasks in the plan.
- Documentation target: `current/object-dossiers.md` listed in the
  [areas index](current.md#areas).

### Authored domain vocabularies and catalogues -- `domain-seeds`

#### domain-seed-import

The `roboai` and `distedge` proposals exist only as authored JSON, so neither domain has reviewed
vocabulary or catalogue rows, and the import code names the original three domains in several
places.

- Serves: `ontology-taxonomy` -- [Ontology and taxonomy](../design/spec.md#ontology-and-taxonomy)
- Agent status: CLEAR
- Execution stage: MODEL
- Dependencies: The authored proposal sets under `domains/roboai/seeds/proposals/` and
  `domains/distedge/seeds/proposals/`, the [AI and robotics design](../design/domains/roboai.md),
  the [distributed edge design](../design/domains/distedge.md), and the
  [authoring record](records/0082-adhoc-roboai-distedge-domains.md).
- User-visible outcome: Rebuild loads reviewed `roboai` and `distedge` vocabulary, verification,
  and source catalogue seeds, and the reconciliation classifies every proposal set. One domain
  registry replaces the separate domain lists in the proposal reader, seed decisions, source seed
  loader, and the `system.source_catalogue` domain values.
- Scope boundary: The
  [authored manifest reader](current/ontology-taxonomy/seeds.md#review-boundary-and-provenance) is
  available. Import decisions for every authored sheet, reviewed seeds, publication verification or
  recorded unverified reasons for the named official schemes, and catalogue rows that stay
  `candidate`. Facet, standard-reference, maturity-ladder and content-boundary rows may stay
  `needs_mapping` with a reason for their domain contract task. No source is investigated or
  enabled.
- Data and artifact paths: `src/kn/semantic/`, `src/kn/sources/`, `domains/roboai/seeds/`,
  `domains/distedge/seeds/`, `contracts/core/`, `tests/semantic/`, `tests/sources/`,
  `$DATA_DIR/seed-import/<run-id>/`.
- Execution path: Add failing reader, reconciliation and catalogue tests for both domains, then
  generalize the domain registry, write the import decisions, move the `pending` links of
  `src/kn/semantic/resources/space_crosswalk.json` to its `mappings`, stage with `make seed-import`,
  review and promote the reviewed files, and rerun `make seed-check` and a rebuild.
- Acceptance gates: Every authored row has a status and reason. No link of the space crosswalk
  stays pending. Identifiers are stable across two
  runs and never collide with the converted domains. The catalogue holds the 70 new candidates with
  native IDs. The reviewed seeds of the other domains are byte-identical. `make ci` passes.
- Documentation target: [Ontology and taxonomy](current/ontology-taxonomy.md) and
  [Source management](current/source-management.md).

#### domain-seeds-implementation-audit

Both new domains build on these seeds, so a misread authored manifest or a colliding identifier
would spread into their contracts and catalogues.

- Serves: `ontology-taxonomy` -- [Ontology and taxonomy](../design/spec.md#ontology-and-taxonomy)
- Agent status: CLEAR
- Requires: `domain-seed-import`
- Dependencies: The accepted task record of the group and the [implementation
  audit](../guide/planning-workflow.md#implementation-audits) checks.
- User-visible outcome: The new domains extend verified seeds and catalogue rows. The audit record
  gives every check a result and every finding a disposition. The current-state pages list known
  limitations, and each scheduled finding is a plan task.
- Scope boundary: Focus: authored-manifest provenance, the single domain registry, identifier
  qualification and collisions, official-scheme verification states, catalogue lifecycle,
  reconciliation completeness, and unchanged output for the original domains. Fixes only; new
  behavior becomes plan tasks.
- Data and artifact paths: `src/kn/semantic/`, `src/kn/sources/`, `domains/roboai/seeds/`,
  `domains/distedge/seeds/`, `tests/`, `docs/impl/plan.md`, and the task record.
- Execution path: Rerun the group's acceptance commands, then work through the audit checks. Plant
  an authored manifest that claims a workbook, a code that collides across domains, and a removed
  authored row.
- Acceptance gates: The planted cases are refused or reported. Every finding has a severity,
  evidence, and a disposition, no `blocker` is accepted, and every fix starts from a failing
  regression test. `make ci` passes with the scheduled tasks in the plan.
- Documentation target: [Ontology and taxonomy](current/ontology-taxonomy.md).

### Space portfolio and programs -- `space-programs`

#### space-portfolio-vocabulary

The space vocabulary has no portfolio categories, and no relation type has a program as an endpoint.

- Serves: `space-programs` -- [Space programs and product portfolio](../design/spec.md#space-programs-and-product-portfolio)
- Agent status: CLEAR
- Execution stage: MODEL
- Requires: `domain-seeds-implementation-audit`
- Dependencies: The [portfolio and program design](../design/domains/space.md#product-portfolio-and-programs).
- User-visible outcome: The [schemes](../design/domains/space-portfolio.md#vocabulary), two entity
  classes and the [relation types](../design/domains/space-portfolio.md#relations) of the portfolio
  design are reviewed space vocabulary with English labels.
- Scope boundary: One authored proposal set with its import decisions and reviewed seeds. It only
  adds terms: existing space schemes, classes, relations and IDs stay unchanged. Portfolio
  categories are an independent axis and need no mapping to another scheme.
- Data and artifact paths: `domains/space/seeds/proposals/portfolio_programs_v1/`,
  `domains/space/seeds/`, `src/kn/semantic/`, `tests/semantic/`, `$DATA_DIR/seed-import/<run-id>/`.
- Execution path: Author the sheets from the HSN document with page locators, add failing reconciliation
  tests, then stage with `make seed-import`, review and promote.
- Acceptance gates: All six domains and every category that the design lists are present, and each
  row has a status and reason. The seed diff shows additions only. A second portfolio scheme loads
  from fixture data without a code change. Each domain is the top concept of its categories, and a
  category added later changes no existing ID. Every new relation has allowed endpoints, an inverse
  label and minimum evidence. `make seed-check` passes.
- Documentation target: [Ontology and taxonomy](current/ontology-taxonomy.md).

#### space-product-attributes

The shared dictionary has no attributes for radios, antennas, gateways, sensors or other space products,
and the unit registry lacks units that their datasheets use.

- Serves: `space-programs` -- [Space programs and product portfolio](../design/spec.md#space-programs-and-product-portfolio)
- Agent status: CLEAR
- Requires: `source-acquisition-implementation-audit`, `space-portfolio-vocabulary`
- Dependencies: The shared dictionary, `Dictionary.extend` and the supply row writer.
- User-visible outcome: Specifications of space products load as typed, unit-checked readings with evidence.
- Scope boundary: The space
  [attributes and units](../design/domains/space-portfolio.md#product-specifications), the expected
  attributes of each product kind, and the checker of the field map. A parameter that the shared
  dictionary has is reused. The field map of a source comes with that source.
- Data and artifact paths: `domains/space/contracts/attributes.yaml`, `src/kn/engine/mapping/units.py`,
  `src/kn/domains/space/`, `tests/domains/space/`, `tests/engine/`.
- Execution path: Add failing tests for each unit and for one synthetic product of each kind, then the
  dictionary rows, the units and the field map checker.
- Acceptance gates: Every attribute of the design has a definition with value type, unit and
  conditions, or a recorded reuse of a shared one. A redefined shared parameter is refused. Each new
  unit converts exactly, and `arcsec` is not compared with `deg`. A field map refuses a field
  without a target, with two targets, or with a parameter where the object has a column. A synthetic
  space source loads its readings through the shared writer, and a rebuild gives identical rows. All
  earlier suites pass.
- Documentation target: A new `current/space-programs.md` page listed in the
  [areas index](current.md#areas).

#### space-portfolio-contracts

A gateway, modem, payload adapter or other product without its own space table has no canonical record,
so a portfolio cannot name what fills a category.

- Serves: `space-programs` -- [Space programs and product portfolio](../design/spec.md#space-programs-and-product-portfolio)
- Agent status: CLEAR
- Execution stage: MODEL
- Requires: `space-portfolio-vocabulary`
- Dependencies: none.
- User-visible outcome: Products, portfolio entries, interface specifications and interoperability
  results are canonical space records.
- Scope boundary: The tables `product`, `interface_specification`, `portfolio_entry` and
  `interoperability_result` of the [design](../design/domains/space-portfolio.md#products), with
  their match profiles, policies, key kinds and fixtures, and `trl` on `maturity_assessment`, whose
  stage becomes optional. Specifications stay in the shared table.
- Data and artifact paths: `src/kn/domains/space/`, `src/kn/contracts/resources/space/`,
  `src/kn/keys/kinds/space.py`, `domains/space/contracts/`, `tests/domains/space/`,
  `tests/integration/test_space_model.py`.
- Execution path: Pin the new key kinds, extend the table specs, regenerate the contract and
  profiles, then test on PostgreSQL.
- Acceptance gates: One item of each existing object class and one `product` fill two categories in two
  portfolios. An entry can name a domain. An entry without an item, a concept of another scheme and an
  unknown state are refused. The same manufacturer and model from two sources match, and a series does
  not match a model. Two editions of one interface are two objects. A conformance row needs no
  counterpart, and an interoperability row does. A TRL outside 1-9 and a row without stage and TRL are
  refused. Earlier field IDs are unchanged, and so are the key vectors of every kind except
  maturity. `make model-baseline` covers the new tables.
- Documentation target: A new `current/space-programs.md` page listed in the
  [areas index](current.md#areas).

#### space-technology-records

The vocabulary has design versions, vehicle units, tests, milestones and production rates, but no
table stores them. A fact about one block of a vehicle can only be stored for the whole family.

- Serves: `space-programs` -- [Space programs and product portfolio](../design/spec.md#space-programs-and-product-portfolio)
- Agent status: CLEAR
- Execution stage: MODEL
- Discovered in: [Record 0193](records/0193-adhoc-current-space-technology-vocabulary.md), T-2 and T-3
- Requires: `space-portfolio-contracts`
- Dependencies: The [current technology design](../design/domains/space-technology.md). Observed:
  `recovery_mode` and `reuse_capability` in `space.odcs.json` are free text.
- User-visible outcome: A vehicle, engine or product shows its versions, units, tests, milestones
  and production statements, each with date and evidence, and a program shows the unproved
  technologies that it depends on.
- Scope boundary: Tables for the five classes and their relations. The recovery method and reuse approach
  become concepts of `space.launch_vehicle_design`. No source is added, and no value is taken from an
  owner-provided reference work.
- Data and artifact paths: `domains/space/contracts/space.odcs.json`, `src/kn/domains/space/`,
  `src/kn/keys/kinds/space.py`, `tests/domains/space/`, `tests/integration/`.
- Execution path: Write failing row, key and read tests with a synthetic reusable vehicle of two versions,
  then extend the contract and the reads.
- Acceptance gates: A recovery never shows as a reflight. A target rate never shows as an achieved
  rate. A value of one version never shows for another. A partial objective keeps the flight result
  apart. A transfer inside one vehicle does not prove a transfer between two. An unknown recovery
  method is refused with its value. Two rebuilds are identical. `make ci` passes.
- Documentation target: A new `current/space-programs.md` page listed in the
  [areas index](current.md#areas).

#### space-program-contracts

A program record holds only a name, a lifecycle and a native ID, so its end result, parts, parties and
progress have no place.

- Serves: `space-programs` -- [Space programs and product portfolio](../design/spec.md#space-programs-and-product-portfolio)
- Agent status: CLEAR
- Execution stage: MODEL
- Requires: `space-portfolio-contracts`
- Dependencies: none.
- User-visible outcome: Programs carry an end result, budget, participants, components, outcomes and
  dependencies.
- Scope boundary: The new `program` columns and the tables `program_participant`,
  `program_component`, `program_outcome` and `program_dependency` of the
  [design](../design/domains/space-portfolio.md#programs), with key kinds and fixtures. Records
  only: no workflow, approval or budget control.
- Data and artifact paths: `src/kn/domains/space/`, `src/kn/contracts/resources/space/`,
  `src/kn/keys/kinds/space.py`, `domains/space/contracts/`, `tests/domains/space/`,
  `tests/integration/test_space_model.py`.
- Execution path: Pin the new key kinds, extend the table specs, regenerate the contract and
  profiles, then test on PostgreSQL.
- Acceptance gates: Target and achieved outcomes with one key are separate rows, and an achieved row
  that is `derived` or has no evidence is refused. A metric without comparison or value, and a unit
  of another quantity type, are refused. An outcome without a measure needs a missing reason. A
  changed label keeps the component key. One component holds two candidate items. A dependency on an
  unknown component is refused, and a component key without a program target too. Existing program
  rows stay valid. A new role or status needs no contract change. `make model-baseline` covers the
  new tables.
- Documentation target: A new `current/space-programs.md` page listed in the
  [areas index](current.md#areas).

#### space-request-contracts

Technology requests and funding have no record, so nothing links a user need to the program that
answers it.

- Serves: `space-programs` -- [Space programs and product portfolio](../design/spec.md#space-programs-and-product-portfolio)
- Agent status: CLEAR
- Execution stage: MODEL
- Requires: `space-program-contracts`
- Dependencies: The new relation types of `space-portfolio-vocabulary` and the shared relation
  assertions.
- User-visible outcome: Technology requests and funding opportunities are canonical space records,
  linked to programs, interfaces, required categories and awards.
- Scope boundary: The tables `technology_request`, `technology_request_category` and
  `funding_opportunity` of the [design](../design/domains/space-portfolio.md#requests-and-funding),
  with match profiles and fixtures, and fixtures of the
  [relations](../design/domains/space-portfolio.md#relations). `contract_award` does not change. No
  source of calls.
- Data and artifact paths: `src/kn/domains/space/`, `src/kn/contracts/resources/space/`,
  `src/kn/keys/kinds/space.py`, `domains/space/contracts/`, `tests/domains/space/`,
  `tests/integration/test_space_model.py`.
- Execution path: Pin the new key kinds, extend the table specs, regenerate the contract and
  profiles, then test on PostgreSQL.
- Acceptance gates: A request holds every column group of the design, and each absent value has a
  reason. A target TRL below the start TRL is refused. A closing day without a time keeps its
  precision, and `closes_at` before `opens_at` is refused. The same call from two sources matches by
  publisher, call and topic. An answered request resolves to its program, and an award to its
  program, through relations with evidence. A relation with a class that is not allowed is refused.
  `make model-baseline` covers the new tables.
- Documentation target: A new `current/space-programs.md` page listed in the
  [areas index](current.md#areas).

#### space-portfolio-reads

The dossier, the marts and the coverage report need the same answer to what is current, open and
unassigned.

- Serves: `space-programs` -- [Space programs and product portfolio](../design/spec.md#space-programs-and-product-portfolio)
- Agent status: CLEAR
- Requires: `space-product-attributes`,
  `space-request-contracts`
- Dependencies: none.
- User-visible outcome: `kn space portfolio coverage` shows domains, categories, items, open needs
  and unassigned products at any date.
- Scope boundary: The
  [current-row rule, derived results and read module](../design/domains/space-portfolio.md#current-rows-and-reads),
  the [assignment file and entry review](../design/domains/space-portfolio.md#portfolio-entries),
  and the command with text and JSON output. No ranking of products. The real assignments come with
  the sources.
- Data and artifact paths: `src/kn/domains/space/portfolio/`, `src/kn/cli.py`,
  `domains/space/curation/portfolio/`, `tests/domains/space/`,
  `tests/integration/test_space_model.py`.
- Execution path: Build a synthetic portfolio with two sources, then add the failing cases below,
  the read module, the assignment step and the command.
- Acceptance gates: A later observation replaces an earlier one only from its as-of time. Two
  sources that differ show both, by rank. A withdrawn claim removes its row. A proposed entry never
  shows as confirmed. A rejected entry stays rejected after a new rule version and a rebuild. A
  category without an entry is open and names the sources that cover it. A product without a kind is
  unassigned. An item that left a complete snapshot shows its last confirmed date, and a partial run
  changes nothing. A dependency cycle is reported and does not stop the read. Two rebuilds are
  identical.
- Documentation target: A new `current/space-programs.md` page listed in the
  [areas index](current.md#areas).

#### space-hsn-document

The owner's HSN summary describes a product portfolio, five programs and three coordination routes that
KN cannot show yet.

- Serves: `space-programs` -- [Space programs and product portfolio](../design/spec.md#space-programs-and-product-portfolio)
- Agent status: CLEAR
- Requires: `source-acquisition-implementation-audit`, `space-request-contracts`
- Dependencies: The owner-supplied `HSN_Open_Ecosystem_Summary_EN.pdf`, found through its location
  variable. Tests use a synthetic document.
- User-visible outcome: The whole HSN document is available as space programs, components, outcomes,
  participants, technology requests and funding opportunities with page and section evidence.
- Scope boundary: One curated source with its parser and rows, through the shared engine and
  reviewed identity decisions. The printed text is kept. Values that the document does not state,
  such as budgets and delays, keep a missing reason. The source declares the export policy
  `permitted` with the [owner's decision](records/0177-adhoc-space-portfolio-programs.md) as its
  reference.
- Data and artifact paths: `domains/space/curation/programs/`, `domains/space/sources/`,
  `src/kn/domains/space/`, `tests/fixtures/space/programs/`, `tests/domains/space/`.
- Execution path: Write the row schema and failing tests, curate the rows, run the source, and
  compare the loaded content with the design tables.
- Acceptance gates: All five programs load with every named component and end result, and all three
  routes load. Kepler, MDA Space and Telesat show as potential partners. The rows pass the export
  check for dashboards and exports, and the fifth program shows as "Light-class launch" beside its
  printed name. No target shows as achieved. A fixture program from another publisher loads through
  the same source with data only. A rerun adds nothing, and two rebuilds are identical.
- Documentation target: A new `current/space-programs.md` page listed in the
  [areas index](current.md#areas).

#### program-dossier-profile

Analysts need one view of a program: its end result, what is filled, what is open and who takes part.

- Serves: `object-dossiers` -- [Object dossiers](../design/spec.md#object-dossiers)
- Agent status: CLEAR
- Requires: `object-dossiers-implementation-audit`, `space-portfolio-reads`,
  `space-hsn-document`
- Dependencies: none.
- User-visible outcome: `kn dossier show` renders each watched program with components, open needs,
  participants, outcomes, dependencies, requests and funding.
- Scope boundary: A watch list, a dossier profile and fixtures over registered fields. No class-specific
  rendering code. The dashboard page comes from the generic template in `dossier-dashboard`.
- Data and artifact paths: `domains/space/dossiers/`, `tests/dossiers/`.
- Execution path: Add the profile and watch list, then render all five programs at two as-of dates.
- Acceptance gates: Every value cites its page. An open component and an undemonstrated outcome are visible
  with their reason. Restricted values show as restricted. The profile needs no code change.
- Documentation target: `current/object-dossiers.md` listed in the
  [areas index](current.md#areas).

#### space-programs-implementation-audit

Dashboards and later sources build on these records, so plans and facts must stay apart in them.

- Serves: `space-programs` -- [Space programs and product portfolio](../design/spec.md#space-programs-and-product-portfolio)
- Agent status: CLEAR
- Requires: `space-portfolio-vocabulary`, `space-product-attributes`, `space-portfolio-contracts`,
  `space-technology-records`, `space-program-contracts`, `space-request-contracts`,
  `space-portfolio-reads`, `space-hsn-document`, `program-dossier-profile`
- Dependencies: The accepted task records of the group and the [implementation
  audit](../guide/planning-workflow.md#implementation-audits) checks.
- User-visible outcome: Audited portfolio and program records with known limitations and follow-up tasks.
- Scope boundary: Focus: complete coverage of the HSN document; additions only in the existing space
  model; target and achieved outcomes; participant status; each structure of the
  [data structures page](../design/domains/space-portfolio.md) against the contract; current rows and
  derived needs; document evidence and rights; a second
  portfolio and program. Fixes only; new behavior becomes plan tasks.
- Data and artifact paths: `src/kn/domains/space/`, `domains/space/`, `tests/`, `docs/impl/plan.md`,
  and the task record.
- Execution path: Rerun the group's acceptance commands, then work through the audit checks. Compare
  the document line by line with the loaded rows.
- Acceptance gates: Every statement of the document maps to a row or has a recorded reason. Every
  [evaluation](../design/spec.md#space-programs-and-product-portfolio) that needs no dashboard holds.
  Every finding has a severity, evidence, and a disposition, no `blocker` is accepted, and every
  fix starts from a failing regression test. `make ci` passes with the scheduled tasks in the plan.
- Documentation target: A new `current/space-programs.md` page listed in the
  [areas index](current.md#areas).

### Space product data sources -- `space-product-sources`

#### space-product-source-terms-review

The portfolio needs descriptions of specific products, and the sources that hold them have no reviewed
terms.

- Serves: `space-programs` -- [Space programs and product portfolio](../design/spec.md#space-programs-and-product-portfolio)
- Agent status: CLEAR
- Research: yes
- Dependencies: Public terms of the [product data sources](../design/domains/space.md#product-data-sources).
- User-visible outcome: A terms dossier per source with licence, limits, permitted access and a proposed
  request budget, catalogue rows for the new sources, and catalogue state `investigating`.
- Scope boundary: Documentation and catalogue rows only; no data endpoints are called. The catalogued
  SatCatalog row names SatBase as its successor.
- Data and artifact paths: `domains/space/sources/dossiers/`, `domains/space/seeds/`, and the task record.
- Execution path: Follow the dossier template. Record for every portfolio category which source describes
  specific products, and search again for the categories without one.
- Acceptance gates: Every source has a dossier or a recorded blocker, and names at least one
  specific product with its fields. A page that only describes programs, funding or members is
  rejected as a product source. Prohibitive terms are a valid negative result.
- Documentation target: A new `current/space-programs.md` page listed in the
  [areas index](current.md#areas).

#### authorize-space-product-sources

Collecting product samples needs the owner's authorization.

- Serves: `space-programs` -- [Space programs and product portfolio](../design/spec.md#space-programs-and-product-portfolio)
- Lane: HUMAN
- Agent status: HUMAN-GATED
- Requires: `space-product-source-terms-review`
- Dependencies: The terms dossiers and proposed request budgets.
- User-visible outcome: A recorded authorization per product source with budget and conditions.
- Scope boundary: Bounded sampling only, not scheduled collection.
- Data and artifact paths: `domains/space/sources/dossiers/`, and the task record.
- Execution path: The owner reviews each dossier and approves, narrows or rejects it.
- Acceptance gates: Each source has a decision and budget, or a rejection with its reason.
- Documentation target: A new `current/space-programs.md` page listed in the
  [areas index](current.md#areas).

#### space-source-nasa-smallsat-products

Platforms, avionics, radios, separation systems, transfer vehicles and ground systems have one yearly
public survey with product tables.

- Serves: `space-programs` -- [Space programs and product portfolio](../design/spec.md#space-programs-and-product-portfolio)
- Agent status: CLEAR
- Requires: `space-programs-implementation-audit`, `authorize-space-product-sources`
- Human prerequisites: `authorize-space-product-sources`
- Dependencies: Sampling authorization for the NASA state-of-the-art chapters.
- User-visible outcome: Products from the chapter tables load with manufacturer and typed
  specifications through a complete field map.
- Scope boundary: The product tables of the 2026 chapters. Text, figures and NASA's own assessments
  stay out.
- Data and artifact paths: `domains/space/sources/`, `src/kn/domains/space/`,
  `tests/fixtures/space/nasa_smallsat_products/`.
- Execution path: Follow the onboarding workflow steps 3-4 with failing fixtures first.
- Acceptance gates: Each table maps by its own headers, and a changed header reports `schema_drift`.
  A blank cell has a missing reason. A new edition adds readings and keeps the earlier ones. Values
  rank below a manufacturer datasheet. The field map of the source is complete. A rerun creates no
  duplicates. All earlier suites pass.
- Documentation target: A new `current/space-programs.md` page listed in the
  [areas index](current.md#areas).

#### space-source-satbase-components

Satellite components need specifications and datasheets beyond the yearly survey.

- Serves: `space-programs` -- [Space programs and product portfolio](../design/spec.md#space-programs-and-product-portfolio)
- Agent status: CLEAR
- Requires: `space-programs-implementation-audit`, `authorize-space-product-sources`
- Human prerequisites: `authorize-space-product-sources`
- Dependencies: Sampling authorization for SatBase.
- User-visible outcome: Components of the portfolio categories load with manufacturer,
  specifications and datasheet reference.
- Scope boundary: The categories that the portfolio uses, within the request budget. The announced
  API is preferred once it is available.
- Data and artifact paths: `domains/space/sources/`, `src/kn/domains/space/`,
  `tests/fixtures/space/satbase/`.
- Execution path: Follow the onboarding workflow steps 3-4 with failing fixtures first.
- Acceptance gates: Units convert exactly or the row is quarantined. A datasheet is a link and hash
  unless its rights permit a copy. The field map of the source is complete. A rerun creates no
  duplicates. All earlier suites pass.
- Documentation target: A new `current/space-programs.md` page listed in the
  [areas index](current.md#areas).

#### space-source-ceos-instruments

Sensor payloads need the measured bands, resolution and accuracy of real instruments.

- Serves: `space-programs` -- [Space programs and product portfolio](../design/spec.md#space-programs-and-product-portfolio)
- Agent status: CLEAR
- Requires: `space-programs-implementation-audit`, `authorize-space-product-sources`
- Human prerequisites: `authorize-space-product-sources`
- Dependencies: Sampling authorization for the CEOS instrument table.
- User-visible outcome: Earth observation instruments load as payload products with specifications,
  agency and missions.
- Scope boundary: The public instrument table. No observation data.
- Data and artifact paths: `domains/space/sources/`, `src/kn/domains/space/`,
  `tests/fixtures/space/ceos_instruments/`.
- Execution path: Follow the onboarding workflow steps 3-4 with failing fixtures first.
- Acceptance gates: Attribution for CC BY 4.0 travels with every export. Planned and flying
  instruments stay distinct. The field map of the source is complete. A rerun creates no duplicates.
  All earlier suites pass.
- Documentation target: A new `current/space-programs.md` page listed in the
  [areas index](current.md#areas).

#### space-source-receivers-and-modules

PNT receivers and satellite IoT modules are listed by public bodies and operators, not by the space
component sources.

- Serves: `space-programs` -- [Space programs and product portfolio](../design/spec.md#space-programs-and-product-portfolio)
- Agent status: CLEAR
- Requires: `space-programs-implementation-audit`, `authorize-space-product-sources`
- Human prerequisites: `authorize-space-product-sources`
- Dependencies: Sampling authorization for the Galileo receiver lists and the Telekom IoT hardware catalogue.
- User-visible outcome: GNSS receivers and satellite IoT modules load with manufacturer, model, services,
  certifications and stated specifications.
- Scope boundary: Both public lists through one parser per page. Certifications are stated by the
  list and are not confirmed by KN.
- Data and artifact paths: `domains/space/sources/`, `src/kn/domains/space/`,
  `tests/fixtures/space/receivers_modules/`.
- Execution path: Follow the onboarding workflow steps 3-4 with failing fixtures first.
- Acceptance gates: A series and a model stay distinct. A certification keeps its scheme and source.
  A product without numeric values keeps missing reasons. The field map of the source is complete. A
  rerun creates no duplicates. All earlier suites pass.
- Documentation target: A new `current/space-programs.md` page listed in the
  [areas index](current.md#areas).

#### space-source-software-products

Processing, API and operations software fills several portfolio categories and has no catalogue in KN.

- Serves: `space-programs` -- [Space programs and product portfolio](../design/spec.md#space-programs-and-product-portfolio)
- Agent status: CLEAR
- Requires: `space-programs-implementation-audit`, `authorize-space-product-sources`
- Human prerequisites: `authorize-space-product-sources`
- Dependencies: Sampling authorization for the OGC certified products and ESA operations software.
- User-visible outcome: Software products load with provider, version, supported standards and certification
  dates.
- Scope boundary: The two public lists. No download of software.
- Data and artifact paths: `domains/space/sources/`, `src/kn/domains/space/`,
  `tests/fixtures/space/software_products/`.
- Execution path: Follow the onboarding workflow steps 3-4 with failing fixtures first.
- Acceptance gates: An OGC certification loads as an interoperability result with its standard and
  edition. An uncertified product never shows as certified. The field map of the source is complete.
  A rerun creates no duplicates. All earlier suites pass.
- Documentation target: A new `current/space-programs.md` page listed in the
  [areas index](current.md#areas).

#### space-source-product-datasheets

Terminals, hubs, modems, optical links, orbital gateways and orchestration have no open product list.

- Serves: `space-programs` -- [Space programs and product portfolio](../design/spec.md#space-programs-and-product-portfolio)
- Agent status: CLEAR
- Requires: `space-programs-implementation-audit`, `authorize-space-product-sources`
- Human prerequisites: `authorize-space-product-sources`
- Dependencies: Sampling authorization for cited manufacturer pages. A curator.
- User-visible outcome: Named products of the uncovered categories load from their manufacturer's datasheet.
- Scope boundary: Curated rows and permitted captures only. A declared, dated candidate set per category,
  with no claim of complete market coverage.
- Data and artifact paths: `domains/space/sources/`, `src/kn/domains/space/`,
  `tests/fixtures/space/product_datasheets/`.
- Execution path: Start with the leads of the design page, one product per category, then extend by open
  need.
- Acceptance gates: Every row cites the page of its product. A press release sets no specification.
  An announced product never shows as available. The field map of the source is complete. A rerun
  creates no duplicates. All earlier suites pass.
- Documentation target: A new `current/space-programs.md` page listed in the
  [areas index](current.md#areas).

#### space-portfolio-product-coverage

Products from several sources help only when each is one object in the right portfolio category.

- Serves: `space-programs` -- [Space programs and product portfolio](../design/spec.md#space-programs-and-product-portfolio)
- Agent status: CLEAR
- Requires: `space-elt-implementation-audit`, `space-source-nasa-smallsat-products`,
  `space-source-satbase-components`, `space-source-ceos-instruments`,
  `space-source-receivers-and-modules`, `space-source-software-products`,
  `space-source-product-datasheets`
- Human prerequisites: `authorize-space-source-sampling`, `authorize-space-product-sources`
- Dependencies: Launcher configurations and pads from Launch Library.
- User-visible outcome: Every portfolio category lists its products with specifications and sources,
  or shows as an open need with the sources that were searched.
- Scope boundary: Portfolio entries, reviewed identity decisions, the list of unassigned products
  and a coverage report, repeatable after every source refresh. The
  [product list stays open](../design/domains/space.md#open-product-list). No ranking of products
  and no selection for a program.
- Data and artifact paths: `domains/space/curation/programs/`, `src/kn/domains/space/`,
  `tests/domains/space/`, `$DATA_DIR/runs/<run-id>/`.
- Execution path: Write the assignment file for the real sources, review the proposed entries, resolve
  products named by more than one source, and run `kn space portfolio coverage`.
- Acceptance gates: One product from two sources is one object with both citations. Light-class
  launch vehicles follow from a cited capacity of up to 500 kg to low Earth orbit, and a launcher
  without one is not assigned. All six domains appear in the report. A fixture edition with a new
  product adds its proposed entry, a product without a fitting category appears under its domain,
  and one with an unclear domain appears as unassigned, all without a code, contract or vocabulary
  change. A product that leaves a source keeps its entry. No check fixes the number of products. Two
  rebuilds are identical.
- Documentation target: A new `current/space-programs.md` page listed in the
  [areas index](current.md#areas).

#### space-product-sources-implementation-audit

Wrong specifications or duplicate products would mislead every program that uses the portfolio.

- Serves: `space-programs` -- [Space programs and product portfolio](../design/spec.md#space-programs-and-product-portfolio)
- Agent status: CLEAR
- Requires: `space-product-source-terms-review`, `space-portfolio-product-coverage`
- Human prerequisites: `authorize-space-source-sampling`, `authorize-space-product-sources`
- Dependencies: The accepted task records of the group and the [implementation
  audit](../guide/planning-workflow.md#implementation-audits) checks.
- User-visible outcome: Audited product sources with known limitations and follow-up tasks.
- Scope boundary: Focus: terms and budgets per source, units and conditions, series against models, source
  rank, duplicates, attribution, and coverage per category. Fixes only; new behavior becomes plan tasks.
- Data and artifact paths: `domains/space/sources/`, `src/kn/domains/space/`, `tests/`,
  `docs/impl/plan.md`, and the task record.
- Execution path: Rerun the group's acceptance commands, then work through the audit checks. Compare
  a sample of products from each source with its page.
- Acceptance gates: Every sampled value matches its source. Each source suite passes alone and
  together. Every finding has a severity, evidence, and a disposition, no `blocker` is accepted, and
  every fix starts from a failing regression test. `make ci` passes with the scheduled tasks in the
  plan.
- Documentation target: A new `current/space-programs.md` page listed in the
  [areas index](current.md#areas).

#### approve-space-product-source-enablement

Scheduled collection of product sources needs maintainer approval after review.

- Serves: `space-programs` -- [Space programs and product portfolio](../design/spec.md#space-programs-and-product-portfolio)
- Lane: HUMAN
- Agent status: HUMAN-GATED
- Requires: `space-product-sources-implementation-audit`
- Dependencies: The investigation reports, passing fixtures and crawler configurations. An agent
  prepares the checklist.
- User-visible outcome: Approval references in each crawler configuration, and catalogue state `approved`.
- Scope boundary: Licence, rate, permission and redistribution sign-off per source.
- Data and artifact paths: `domains/space/sources/`, and the task record.
- Execution path: The maintainer reviews each checklist, and `kn source validate` confirms the approvals.
- Acceptance gates: Every enabled source validates with an approval reference. A rejected source stays
  disabled.
- Documentation target: A new `current/space-programs.md` page listed in the
  [areas index](current.md#areas).

### Topic investigations and briefs -- `topic-investigations`

#### forecast-ledger

A discovery claim needs dated, scored predictions that cannot be revised after the outcome.

- Serves: `constraint-discovery` -- [Constraint discovery](../design/spec.md#constraint-discovery)
- Agent status: CLEAR
- Dependencies: none.
- User-visible outcome: Reviewed forecasts freeze on merge to the default branch and receive Brier
  and log scores, reported by forecast class with a calibration table and the frozen reference
  forecast scored alongside.
- Scope boundary: Record format, freeze lint and score report. Forecast content is owner work.
- Data and artifact paths: `discovery/forecasts/`, `src/kn/discovery/`, `tests/discovery/`.
- Execution path: Follow the [forecast ledger](../design/constraint-discovery.md#forecast-ledger).
  Lint frozen fields against default-branch history and score resolved forecasts.
- Acceptance gates: Editing a frozen field fails CI. A forecast without qualifying evidence after
  its grace period resolves to its frozen negative outcome and is scored. Open and ambiguous
  forecasts are listed with the unscored share. Scores reproduce. CI fetches the default-branch
  history and fails closed without it. A forecast merged after its resolution date, a deleted or
  replaced forecast, and a probability outside 0.01-0.99 are rejected.
- Documentation target: `current/constraint-discovery.md` listed in the
  [areas index](current.md#areas).

#### starlink-subset-mapping

A Starlink investigation needs package rows with resolved identity before it can cite them.

- Serves: `topic-investigations` -- [Topic investigations](../design/spec.md#topic-investigations)
- Agent status: CLEAR
- Requires: `investigation-core-implementation-audit`
- Dependencies: The imported SATCOM package.
- User-visible outcome: The Starlink terminal, service and tariff subset of the package becomes
  reviewable canonical claims that investigations and dossiers can cite.
- Scope boundary: Mapping through the shared ingestion path with identity decisions in the domain
  journal. Rows keep the package's `owner_private` rights. No new private intake.
- Data and artifact paths: `domains/space/sources/`, `src/kn/domains/space/`,
  `tests/domains/space/`.
- Execution path: Map the subset with reviewed identity decisions and prove the rights
  exclusions.
- Acceptance gates: Source rows stay preserved and are never reinterpreted. Unresolved identities
  never reach a brief. `owner_private` rows never appear in marts, interchange packages, the
  Obsidian export or any dashboard bundle.
- Documentation target: `current/topic-investigations.md` listed in the
  [areas index](current.md#areas).

#### terminal-dossier-profile

The owner tracks terminal specifications and know-how per model, not per constellation.

- Serves: `object-dossiers` -- [Object dossiers](../design/spec.md#object-dossiers)
- Agent status: CLEAR
- Requires: `object-dossiers-implementation-audit`, `starlink-subset-mapping`
- Dependencies: none.
- User-visible outcome: A terminal-model watch list and dossier profile show each model's
  specifications, compatible services and applicable know-how.
- Scope boundary: A profile, watch list and fixtures over registered fields and know-how claims.
  No class-specific rendering code.
- Data and artifact paths: `domains/space/dossiers/`, `tests/dossiers/`.
- Execution path: Add the terminal-model profile and watch list, then render them through
  `kn dossier show` at two as-of dates.
- Acceptance gates: The profile validates and renders with no code change. Applicable know-how
  shows its verification state and evidence class. Restricted values show as restricted.
- Documentation target: `current/object-dossiers.md` listed in the
  [areas index](current.md#areas).

#### investigation-starlink-decisions

Buyers need to separate terminal upgrades, session performance and billing effects.

- Serves: `topic-investigations` -- [Topic investigations](../design/spec.md#topic-investigations)
- Agent status: CLEAR
- Requires: `investigation-core-implementation-audit`, `starlink-subset-mapping`
- Dependencies: none.
- User-visible outcome: A dated brief explains terminal and configuration know-how with its
  applicability and evidence strength, and a tariff calendar for a declared usage scenario.
- Scope boundary: Fixtures and cited sources. No probing, no test collection and no subscriber
  actions. Usage scenarios are declared in the reviewed profile. Briefs select at an explicit
  decision-date valid time.
- Data and artifact paths: `domains/space/investigations/`, `src/kn/investigations/`,
  `tests/investigations/`.
- Execution path: Implement know-how tracking, matched comparisons for measured results that
  sources publish, line-item calculations and reviewed checklists. Run the [decision
  cases](../design/domains/space.md#decision-cases).
- Acceptance gates: All Starlink cases pass, including a known future tariff that leaves the
  current tariff selected before its effective date. Each charge period uses its own valid
  time at a fixed decision-date knowledge time. A reported effect never becomes a
  measured value. A published paired comparison compares latency only on pairs where both arms
  succeeded and reports reachability per arm. Expired terms keep their exclusions. Explain every
  operand.
- Documentation target: `current/topic-investigations.md` listed in the
  [areas index](current.md#areas).

#### investigation-satellite-io

An isolated link demonstration can look like an affordable end-to-end service.

- Serves: `topic-investigations` -- [Topic investigations](../design/spec.md#topic-investigations)
- Agent status: CLEAR
- Requires: `investigation-core-implementation-audit`
- Dependencies: none.
- User-visible outcome: Analysts trace a proposed breakthrough from physical mechanism to useful
  data at the destination, against a declared standards-based comparator.
- Scope boundary: Optical, sensor and AI-assisted component fixtures. No inferred deployment. The
  comparator stays a lead until a source supplies its values.
- Data and artifact paths: `domains/space/investigations/`, `src/kn/investigations/`,
  `tests/investigations/`.
- Execution path: Build path-segment, configuration-bound maturity and cost comparisons. Exercise
  the [decision cases](../design/domains/space.md#decision-cases) with missing hops and failed
  trials.
- Acceptance gates: All frontier cases pass. Simulated and measured effects, current and
  historical-peak maturity, and one-way and acknowledged delivery stay separate. A comparator
  without sourced values leaves its threshold unresolved. Zero deliveries never yield a price.
- Documentation target: `current/topic-investigations.md` listed in the
  [areas index](current.md#areas).

#### investigation-brief-replay

Analysts need to know which conclusions changed and why.

- Serves: `topic-investigations` -- [Topic investigations](../design/spec.md#topic-investigations)
- Agent status: CLEAR
- Requires: `investigation-starlink-decisions`, `investigation-satellite-io`
- Dependencies: none.
- User-visible outcome: Dated briefs, explanations and diffs identify the next test and material
  changes.
- Scope boundary: The shared brief build with both space profiles, and a repeatable refresh command for
  manual or scheduled invocation. Investigation run manifests are durable inputs.
- Data and artifact paths: `src/kn/investigations/`, `tests/investigations/`,
  `$DATA_DIR/investigations/<run-id>/`.
- Execution path: Build and diff both profiles through the CLI. Replay late corrections, new
  matches, conflicting evidence, expiry and interrupted refresh.
- Acceptance gates: Each verdict reproduces at both time cutoffs. AND and OR questions follow the
  combination tables. Retries create no duplicate review, and a change from A to B to A to B
  gives three transitions. Only dependent answers reopen. Dropping and rebuilding the database
  gives identical answers. Replay across an identity merge and split keeps earlier answers at the
  manifest's identity-log position. Answers keep their selected claim keys and rule per operand
  for explanation. A refresh with no new records detects effective dates, expiries and forecast
  deadlines. A value derived from a restricted operand inherits its restriction.
- Documentation target: `current/topic-investigations.md` listed in the
  [areas index](current.md#areas).

#### topic-investigations-implementation-audit

Analysts must be able to reproduce both positive and inconclusive answers.

- Serves: `topic-investigations` -- [Topic investigations](../design/spec.md#topic-investigations)
- Agent status: CLEAR
- Requires: `forecast-ledger`, `terminal-dossier-profile`, `investigation-brief-replay`
- Dependencies: The accepted task records of the group and the [implementation
  audit](../guide/planning-workflow.md#implementation-audits) checks.
- User-visible outcome: An audited investigation workflow with known limitations and follow-up
  tasks.
- Scope boundary: Investigation contracts, review, intake, replay, rights and the forecast ledger.
  Fixes only; new behavior becomes plan tasks.
- Data and artifact paths: `tests/investigations/`, `tests/discovery/`, `docs/impl/plan.md`, and
  the task record.
- Execution path: Rerun every group gate and perform all [implementation
  audit](../guide/planning-workflow.md#implementation-audits) checks. Rebuild both briefs from
  durable inputs.
- Acceptance gates: Every group gate reproduces. Every finding has a severity, evidence, and a
  disposition, no `blocker` is accepted, and every fix starts from a failing regression test.
  `make ci` passes with the scheduled tasks in the plan.
- Documentation target: `current/topic-investigations.md` listed in the
  [areas index](current.md#areas).

### Constraint gaps and forecasts -- `constraint-discovery`

#### constraint-gap-model

Analysts need to notice when independent changes make a rejected opportunity viable.

- Serves: `constraint-discovery` -- [Constraint discovery](../design/spec.md#constraint-discovery)
- Agent status: CLEAR
- Requires: `topic-investigations-implementation-audit`
- Dependencies: none.
- User-visible outcome: Reviewed mechanism cards and opportunity files compute gaps, statuses and
  counterfactual answers that explain every operand.
- Scope boundary: Reviewed mechanisms, opportunities and computed gaps across domains. No
  automatic promotion and no sensitivity analysis.
- Data and artifact paths: `discovery/mechanisms/`, `discovery/opportunities/`,
  `src/kn/discovery/`, `tests/discovery/`.
- Execution path: Implement the [constraint-gap
  model](../design/constraint-discovery.md#constraint-gap-model), the five seed cards and both
  worked examples.
- Acceptance gates: Seed cards load and validate. Both worked examples give their stated statuses.
  Each trigger type recomputes only dependents. Queries return identical results across two
  rebuilds. A label-only analogy is rejected, and a preplanned route stays unresolved for
  autonomy. Future data cannot alter earlier results.
- Documentation target: `current/constraint-discovery.md` listed in the
  [areas index](current.md#areas).

#### discovery-backtest-corpus-terms

A historical backtest needs sources whose terms permit the corpus.

- Serves: `constraint-discovery` -- [Constraint discovery](../design/spec.md#constraint-discovery)
- Agent status: CLEAR
- Research: yes
- Requires: `constraint-gap-model`
- Dependencies: Public terms of the candidate historical sources.
- User-visible outcome: A dossier per candidate historical source and an outcome-blind sampling
  frame for the backtest.
- Scope boundary: Documentation only; no data endpoints are called.
- Data and artifact paths: `discovery/backtest/dossiers/`, and the task record.
- Execution path: Follow the [source onboarding](../guide/source-onboarding.md) dossier template
  for each candidate source.
- Acceptance gates: Every candidate has a dossier or a recorded blocker. Prohibitive terms are a
  valid negative result.
- Documentation target: `current/constraint-discovery.md` listed in the
  [areas index](current.md#areas).

#### authorize-discovery-backtest-corpus

The backtest corpus needs the owner's authorization before any sample is fetched.

- Serves: `constraint-discovery` -- [Constraint discovery](../design/spec.md#constraint-discovery)
- Lane: HUMAN
- Agent status: HUMAN-GATED
- Requires: `discovery-backtest-corpus-terms`
- Dependencies: The corpus dossiers. An agent proposes a request budget per source.
- User-visible outcome: A recorded approval or decline per source, with budget and scope.
- Scope boundary: Bounded historical sampling only.
- Data and artifact paths: `discovery/backtest/dossiers/`, and the task record.
- Execution path: The owner reviews each dossier and records the decision.
- Acceptance gates: Every dossier has a recorded decision. A decline is a valid outcome and closes
  the backtest negative.
- Documentation target: `current/constraint-discovery.md` listed in the
  [areas index](current.md#areas).

#### discovery-backtest

Discovery advantage must be measured against a simpler watch on held-out history.

- Serves: `constraint-discovery` -- [Constraint discovery](../design/spec.md#constraint-discovery)
- Agent status: RUN NEEDED
- Research: yes
- Requires: `constraint-gap-model`, `authorize-discovery-backtest-corpus`
- Human prerequisites: `authorize-discovery-backtest-corpus`
- Dependencies: Authorized historical samples and an independent judge or a pre-registered
  rule-based check.
- User-visible outcome: A reported yield, lead time and false-lead count against a keyword watch
  at equal total reviewer minutes, or a recorded negative.
- Scope boundary: Publication-time replay kept apart from knowledge-time results. No advantage
  claim without independent judgment.
- Data and artifact paths: `tests/discovery/`, `$DATA_DIR/discovery/<run-id>/`, and the task
  record.
- Execution path: Follow the [backtest protocol](../design/constraint-discovery.md#backtest). Run
  the feasibility gate first.
- Acceptance gates: Fewer than half of the sampled cases evaluable before their cutoff, a declined
  authorization or a missing independent judge closes the task negative in the closed-research
  register. Otherwise report top-K yield, false leads, lead time and unresolved cases, counting
  setup minutes for both arms. Document versions, both ranking methods, K and horizons are frozen
  before any outcome is read.
- Documentation target: `current/constraint-discovery.md` listed in the
  [areas index](current.md#areas).

#### constraint-discovery-implementation-audit

Discovery claims must trace to frozen forecasts, explained gaps or a recorded backtest.

- Serves: `constraint-discovery` -- [Constraint discovery](../design/spec.md#constraint-discovery)
- Agent status: CLEAR
- Requires: `constraint-gap-model`, `discovery-backtest-corpus-terms`, `discovery-backtest`
- Human prerequisites: `authorize-discovery-backtest-corpus`
- Dependencies: The accepted task records of the group and the [implementation
  audit](../guide/planning-workflow.md#implementation-audits) checks.
- User-visible outcome: An audited discovery workflow with known limitations and follow-up tasks.
- Scope boundary: Mechanism cards, opportunities, gap computation, forecast scoring and the
  backtest record. Fixes only; new behavior becomes plan tasks.
- Data and artifact paths: `tests/discovery/`, `docs/impl/plan.md`, and the task record.
- Execution path: Rerun every group gate and perform all [implementation
  audit](../guide/planning-workflow.md#implementation-audits) checks.
- Acceptance gates: Every [constraint discovery](../design/spec.md#constraint-discovery)
  evaluation has evidence or a recorded negative. Every finding has a severity, evidence, and a
  disposition, no `blocker` is accepted, and every fix starts from a failing regression test.
  `make ci` passes with the scheduled tasks in the plan.
- Documentation target: `current/constraint-discovery.md` listed in the
  [areas index](current.md#areas).

### Evidence vault export -- `obsidian-export`

#### obsidian-export-core

Users need a safe, read-only Obsidian subset of the knowledge base.

- Serves: `obsidian-export` -- [Obsidian export](../design/spec.md#obsidian-export)
- Agent status: CLEAR
- Dependencies: none.
- User-visible outcome: `kn export obsidian --profile <id>` writes a verified vault
  ZIP and manifest from one snapshot.
- Scope boundary: Profiles, the snapshot read, deterministic notes and links, rights filtering,
  limits, safe paths, the manifest, and the atomic ZIP. No scheduling and no writeback.
- Data and artifact paths: `src/kn/export/obsidian/`, `domains/fixture/exports/`,
  `$DATA_DIR/exports/`, `tests/export/`.
- Execution path: Fixture-domain tests for link closure, explicit references, escaping, traversal
  names, oversized selections, and restricted rights.
- Acceptance gates: Manifest hashes verify. Every internal link resolves or is an explicit
  reference. A repeated export is identical. Restricted content and secrets are absent. An oversized
  selection is refused. The shared [book-rights fixture](current/book-sources.md#export-exclusion)
  passes `check_export` for the vault.
- Documentation target: A new `current/obsidian-export.md` page listed in the
  [areas index](current.md#areas).

#### obsidian-space-profile

The SATCOM knowledge needs a reviewed export profile on real data.

- Serves: `obsidian-export` -- [Obsidian export](../design/spec.md#obsidian-export)
- Agent status: CLEAR
- Requires: `space-elt-implementation-audit`, `obsidian-export-core`
- Human prerequisites: `authorize-space-source-sampling`
- Dependencies: Rights flags recorded by the space sources.
- User-visible outcome: A `satcom_public` profile exports constellations, services, launchers,
  organizations, concepts, sources, and evidence, with separate `en` and `uk` vaults.
- Scope boundary: Profile definition and verification on space data. No new export features.
- Data and artifact paths: `domains/space/exports/`, `tests/export/`.
- Execution path: Export from a rebuilt fixture archive and open the vault structure in tests.
- Acceptance gates: Both vaults verify. Excluded-rights counts match the source flags. The size
  stays within limits.
- Documentation target: `current/obsidian-export.md` listed in the
  [areas index](current.md#areas).

#### obsidian-export-implementation-audit

Exported vaults leave KN's control, so a rights, link, or determinism defect cannot be withdrawn
once a vault is shared.

- Serves: `obsidian-export` -- [Obsidian export](../design/spec.md#obsidian-export)
- Agent status: CLEAR
- Requires: `obsidian-export-core`, `obsidian-space-profile`
- Human prerequisites: `authorize-space-source-sampling`
- Dependencies: The accepted task records of the group and the [implementation
  audit](../guide/planning-workflow.md#implementation-audits) checks.
- User-visible outcome: Shared vaults come from a verified, deterministic export. The audit record
  gives every check a result and every finding a disposition. The current-state page lists known
  limitations, and each scheduled finding is a plan task.
- Scope boundary: Focus: rights and licence filtering across notes, attachments, and front matter;
  deterministic names and content; stable links when objects merge, split, or retire; file-name
  safety across operating systems, including reserved names, length, case collisions, and Cyrillic;
  text language and fallback metadata; vault verification; export after the knowledge base
  changes; further domain profiles. Fixes only; new behavior becomes plan tasks.
- Data and artifact paths: `src/kn/export/obsidian/`, `domains/<domain>/exports/`, `tests/export/`,
  `docs/impl/plan.md`, and the task record.
- Execution path: Rerun the group's acceptance commands, then work through the audit checks. Export
  twice and compare bytes, export after a merge and a retire, and plant a restricted value, names
  that differ only in case, and a reserved file name.
- Acceptance gates: Two exports give identical bytes. No restricted value appears in the vault,
  and the shared [book-rights fixture](current/book-sources.md#export-exclusion) passes again.
  Links to merged or retired objects resolve to successors. File names are valid on Linux, macOS,
  and Windows. Every finding has a severity, evidence, and a disposition, no `blocker` is accepted,
  and every fix starts from a failing regression test. `make ci` passes with the scheduled tasks in
  the plan.
- Documentation target: `current/obsidian-export.md` listed in the [areas index](current.md#areas).

### Scheduled space ingestion -- `orchestration`

#### kestra-service

Scheduled ingestion needs a pinned orchestrator without host-level privileges.

- Serves: `orchestration` -- [Orchestration](../design/spec.md#orchestration)
- Agent status: CLEAR
- Dependencies: A pinned Kestra OSS release whose Process task runner is confirmed.
- User-visible outcome: Kestra runs with its own `kestra` database. A dedicated non-root image
  holds the pinned `kn` package and runs `kn source run`.
- Scope boundary: The service, the runner image, and internal networking. The UI uses English.
  Proxy authentication comes in `reverse-proxy-auth`. No Docker socket.
- Data and artifact paths: `deploy/compose.yaml`, `deploy/kestra/`, `deploy/versions.yaml`.
- Execution path: Pin by digest, check that a smoke flow runs `kn info` through the Process runner,
  and record the confirmed release behavior.
- Acceptance gates: The smoke flow succeeds. No container mounts the Docker socket. Runner
  processes are non-root.
- Documentation target: A new `current/orchestration.md` page listed in the
  [areas index](current.md#areas).

#### kestra-flow-generation

Schedules must follow reviewed crawler configurations, not hand-edited flows.

- Serves: `orchestration` -- [Orchestration](../design/spec.md#orchestration)
- Agent status: CLEAR
- Requires: `kestra-service`
- Dependencies: Scoped Kestra API credentials in the environment.
- User-visible outcome: `kn flows generate` and `kn flows deploy` produce one flow per enabled
  source with a UTC cron schedule (namespace `kn.<domain>`, concurrency 1, transient-only
  retries) and detect drift.
- Scope boundary: Generation, deployment, the drift check, and debounced dbt refresh hooks for
  approved cron profiles.
- Data and artifact paths: `src/kn/orchestration/`, `generated/kestra/`, `tests/orchestration/`.
- Execution path: Golden-file tests for generated YAML, plus a deployment test against the local
  service.
- Acceptance gates: Generation is byte-identical twice. Disabled and operator-initiated sources
  yield no flows. Drift is reported.
- Documentation target: `current/orchestration.md` listed in the [areas index](current.md#areas).

#### scheduled-space-ingestion

Approved space sources must run unattended within their budgets.

- Serves: `orchestration` -- [Orchestration](../design/spec.md#orchestration)
- Agent status: RUN NEEDED
- Requires: `kestra-flow-generation`, `approve-space-source-enablement`,
  `space-elt-implementation-audit`
- Human prerequisites: `authorize-space-source-sampling`, `approve-space-source-enablement`
- Dependencies: Enablement approval and a declared run window (default 72 hours) on a host with
  network access.
- User-visible outcome: Approved space sources run on schedule with recorded statuses, budgets, and
  freshness.
- Scope boundary: The declared window only. Kill-and-retry and restart checks are included.
- Data and artifact paths: `$KN_RAW_ARCHIVE_DIR/captures/space/`, `$DATA_DIR/runs/`, and the
  task record.
- Execution path: Deploy the flows, run the window, kill one worker mid-run, and restart the stack
  once.
- Acceptance gates: Every scheduled slot has a run with a declared status. Request counts stay
  within budgets. The killed run retries without duplicates. Checkpoints survive the restart.
- Documentation target: `current/orchestration.md` listed in the [areas index](current.md#areas).

#### orchestration-implementation-audit

Generated flows run unattended, so scheduling, secrets, and failure handling must hold before real
sources run on them.

- Serves: `orchestration` -- [Orchestration](../design/spec.md#orchestration)
- Agent status: RUN NEEDED
- Requires: `kestra-service`, `kestra-flow-generation`, `scheduled-space-ingestion`
- Human prerequisites: `authorize-space-source-sampling`, `approve-space-source-enablement`
- Dependencies: The accepted task records of the group and the [implementation
  audit](../guide/planning-workflow.md#implementation-audits) checks. Review the scheduled run
  and its recorded source budgets.
- User-visible outcome: Unattended runs start from verified, generated flows. The audit record gives
  every check a result and every finding a disposition. The current-state page lists known
  limitations, and each scheduled finding is a plan task.
- Scope boundary: Focus: flows generated only from reviewed configurations, with no hand edit
  surviving a deploy; deterministic generation; overlapping runs and concurrency limits; retries
  within source budgets; missed schedules after downtime; time zones and daylight-saving changes;
  secrets kept out of flow definitions and logs; removal of flows for disabled sources; Kestra
  upgrades against pinned versions. Fixes only; new behavior becomes plan tasks.
- Data and artifact paths: `deploy/kestra/`, `src/kn/orchestration/`, `generated/kestra/`,
  `tests/orchestration/`, `docs/impl/plan.md`, and the task record.
- Execution path: Rerun the group's acceptance commands, then work through the audit checks.
  Generate twice and compare, disable a source and redeploy, simulate downtime across a schedule,
  and search flows and logs for a planted secret.
- Acceptance gates: Generation is byte-identical. A disabled source has no deployed flow.
  Overlapping runs of one source are prevented. No secret appears in a flow or log. Every finding
  has a severity, evidence, and a disposition, no `blocker` is accepted, and every fix starts from a
  failing regression test. `make ci` passes with the scheduled tasks in the plan.
- Documentation target: `current/orchestration.md` listed in the [areas index](current.md#areas).

### Space analytics and dashboards -- `space-dashboards`

#### space-analytics-marts

Dashboards may read only reviewed, tested marts.

- Serves: `space-dashboards` -- [Space dashboards](../design/spec.md#space-dashboards)
- Agent status: CLEAR
- Requires: `space-elt-implementation-audit`, `space-programs-implementation-audit`,
  `dashboard-platform-implementation-audit`
- Human prerequisites: `authorize-space-source-sampling`
- Dependencies: none.
- User-visible outcome: The `analytics` schema holds every space mart in the
  [design](../design/domains/space.md#analytical-marts), with localized label joins and freshness
  models.
- Scope boundary: Space models and tests in the shared dbt project. No dashboards.
- Data and artifact paths: `analytics/dbt/`, `generated/dbt/`, `tests/analytics/`.
- Execution path: Build against the rebuilt fixture archive, with dbt tests for keys,
  comparability filters, and unknown handling.
- Acceptance gates: `dbt build` passes on fixtures and archived samples. No mart turns unknown into
  zero. Incomparable tariffs are filtered. The shared [book-rights
  fixture](current/book-sources.md#export-exclusion) passes `check_export` for every mart that reads
  evidence.
- Documentation target: A new `current/space-dashboards.md` page listed in the
  [areas index](current.md#areas).

#### space-dashboard-bundles

Operators need the SATCOM dashboards and map in both languages.

- Serves: `space-dashboards` -- [Space dashboards](../design/spec.md#space-dashboards)
- Agent status: CLEAR
- Requires: `space-analytics-marts`
- Human prerequisites: `authorize-space-source-sampling`
- Dependencies: A map basemap decision with lawful terms, or the no-basemap fallback.
- User-visible outcome: The six space dashboards deploy in `en` and `uk`, with freshness indicators,
  the space weather panel, the portfolio and program views, evidence drill-down, and the coverage
  map.
- Scope boundary: Space content and the operations dashboard. The GDELT section comes in
  `gdelt-watch-dashboard`.
- Data and artifact paths: `analytics/dashboards/space/`, `tests/dashboards/`,
  `$DATA_DIR/e2e/<run-id>/`.
- Execution path: Define the dashboards, deploy, and run screenshot checks for Cyrillic, filters,
  missing values, and map layers.
- Acceptance gates: Every [space dashboards](../design/spec.md#space-dashboards) evaluation holds.
  The map renders licensed boundaries without a paid key.
- Documentation target: `current/space-dashboards.md` listed in the
  [areas index](current.md#areas).

#### space-dashboards-implementation-audit

Dashboards are what analysts trust, so each space mart, map and status must show what its source says.

- Serves: `space-dashboards` -- [Space dashboards](../design/spec.md#space-dashboards)
- Agent status: CLEAR
- Requires: `space-analytics-marts`, `space-dashboard-bundles`
- Human prerequisites: `authorize-space-source-sampling`
- Dependencies: The accepted task records of the group and the [implementation
  audit](../guide/planning-workflow.md#implementation-audits) checks.
- User-visible outcome: The space dashboards rest on verified marts and maps. The audit record gives
  every check a result and every finding a disposition. The current-state page lists known
  limitations, and each scheduled finding is a plan task.
- Scope boundary: Focus: marts that read only reviewed models, with tests on grain, keys, and
  freshness; fact explanation down to raw evidence for every shown value; filters, empty states, and
  denominators; map geometry and projection; deploy idempotency; use of the shared platform without a
  copy of it. Fixes only; new behavior becomes plan tasks.
- Data and artifact paths: `analytics/`, `src/kn/dashboards/`,
  `tests/analytics/`, `tests/dashboards/`, `docs/impl/plan.md`, and the task record.
- Execution path: Rerun the group's acceptance commands, then work through the audit checks. Build
  and deploy twice, explain a sample of values from each dashboard, and open each dashboard with an
  empty filter result and a stale source.
- Acceptance gates: Every sampled value explains down to its raw record. A repeated deploy changes
  nothing. The shared [book-rights fixture](current/book-sources.md#export-exclusion) passes again
  for every mart. Empty and stale states show a message, not an error or a silent zero. Every
  finding has a severity, evidence, and a disposition, no `blocker` is accepted, and every fix
  starts from a failing regression test. `make ci` passes with the scheduled tasks in the plan.
- Documentation target: `current/space-dashboards.md` listed in the [areas index](current.md#areas).

#### review-space-dashboards

Whether the SATCOM dashboards answer the operator's questions is the owner's judgment.

- Serves: `space-dashboards` -- [Space dashboards](../design/spec.md#space-dashboards)
- Lane: HUMAN
- Agent status: HUMAN-GATED
- Requires: `space-dashboards-implementation-audit`, `orchestration-implementation-audit`
- Dependencies: The deployed bundles on scheduled live data. An agent prepares a review guide with
  screenshots in both locales.
- User-visible outcome: Owner acceptance, or a list of changes attached to the owning tasks.
- Scope boundary: Product judgment on content, layout, and semantics.
- Data and artifact paths: The task record.
- Execution path: The owner walks the review guide, and the agent schedules any findings.
- Acceptance gates: An acceptance or a change list is recorded.
- Documentation target: `current/space-dashboards.md` listed in the
  [areas index](current.md#areas).

### Dossier and investigation views -- `analyst-views`

#### dossier-dashboard

Analysts want every watched object on one dossier page in both languages.

- Serves: `object-dossiers` -- [Object dossiers](../design/spec.md#object-dossiers)
- Agent status: CLEAR
- Requires: `object-dossiers-implementation-audit`, `space-dashboards-implementation-audit`,
  `topic-investigations-implementation-audit`
- Human prerequisites: `authorize-space-source-sampling`
- Dependencies: none.
- User-visible outcome: One bilingual Superset template keyed by entity class and object ID renders
  every watched object, starting with the space systems, programs and terminal models.
- Scope boundary: dbt materializes the compiled dossier projection. One template uses native
  filters and URL-parameter drill-through, with no Jinja dependency. A new class needs a
  profile, not dashboard code. No ephemeris-derived views, no visibility geometry and no
  owner-private values.
- Data and artifact paths: `analytics/dbt/`, `analytics/dashboards/dossiers/`, `tests/dashboards/`.
- Execution path: Build the dossier marts, deploy the template in both locales twice and open
  every watched space system and terminal model.
- Acceptance gates: The CLI and the dashboard show the same values and labels for the same as-of
  date. No per-object or per-class copy of the template exists. Deployment status categories are
  never summed, and restricted fields show their label.
- Documentation target: `current/object-dossiers.md` listed in the
  [areas index](current.md#areas).

#### investigation-drill-down

Catalog users need to follow a change through comparisons to permitted evidence.

- Serves: `topic-investigations` -- [Topic investigations](../design/spec.md#topic-investigations)
- Agent status: CLEAR
- Requires: `topic-investigations-implementation-audit`, `dossier-dashboard`
- Human prerequisites: `authorize-space-source-sampling`
- Dependencies: none.
- User-visible outcome: Both locales expose the same questions from catalog rows, object dossiers
  and a standalone gap list.
- Scope boundary: Read-only analytics and generated Superset views. Discovery records stay
  CLI-only. Owner-private values show as restricted.
- Data and artifact paths: `analytics/`, `tests/dashboards/`, `$DATA_DIR/e2e/<run-id>/`.
- Execution path: Build marts and deploy both bundles twice. Navigate both profiles and return to
  the overview.
- Acceptance gates: IDs and filters survive both routes in both locales. Multiple citations
  preserve counts. Stale, empty and denied views pass the shared book-rights exclusion fixture.
- Documentation target: `current/topic-investigations.md` listed in the
  [areas index](current.md#areas).

#### analyst-views-implementation-audit

Dossier and investigation views must show the same answers and restrictions as the CLI.

- Serves: `topic-investigations` -- [Topic investigations](../design/spec.md#topic-investigations)
- Agent status: CLEAR
- Requires: `dossier-dashboard`, `investigation-drill-down`
- Human prerequisites: `authorize-space-source-sampling`
- Dependencies: The accepted task records of the group and the [implementation
  audit](../guide/planning-workflow.md#implementation-audits) checks.
- User-visible outcome: Audited bilingual dossiers and drill-down with known limitations and
  follow-up tasks.
- Scope boundary: Views, bundles, rights exclusions and both locales. Fixes only; new behavior
  becomes plan tasks.
- Data and artifact paths: `analytics/`, `tests/dashboards/`, `docs/impl/plan.md`, and the task
  record.
- Execution path: Rerun the group's acceptance commands, then work through the audit checks.
- Acceptance gates: Every [object dossiers](../design/spec.md#object-dossiers) and [topic
  investigations](../design/spec.md#topic-investigations) evaluation passes. Every finding has a
  severity, evidence, and a disposition, no `blocker` is accepted, and every fix starts from a
  failing regression test. `make ci` passes with the scheduled tasks in the plan.
- Documentation target: `current/topic-investigations.md` listed in the
  [areas index](current.md#areas).

### GDELT collection and correlation -- `gdelt-elt`

#### gdelt-domain-contracts

GDELT signals need their own schema that never writes canonical domain facts.

- Serves: `gdelt-elt` -- [GDELT ELT](../design/spec.md#gdelt-elt)
- Agent status: CLEAR
- Execution stage: MODEL
- Dependencies: [GDELT design](../design/domains/gdelt.md).
- User-visible outcome: The `gdelt` schema holds watches, query runs, article metadata, native
  dictionaries, story clusters, signals, and candidate links.
- Scope boundary: Contracts and policies. The native Event and Mention tables are reserved until
  the optional stream import. No loader writes to space or microelectronics tables.
  Use the early evidence, verification and run-state interfaces. Offline compile/rebuild and role
  fixtures validate the schema; full archive/decision replay is a later integration gate.
- Data and artifact paths: `domains/gdelt/contracts/`, `src/kn/domains/gdelt/`,
  `tests/domains/gdelt/`.
- Execution path: Write the contracts from the design page, then compile and rebuild. Reconcile
  the pending field-mapping and ingestion-order proposals; defer native-only rows with reasons.
- Acceptance gates: The contracts compile. A role test proves the GDELT loader cannot write other
  domain schemas.
- Documentation target: `current/gdelt-domain.md` listed in the [areas index](current.md#areas).

#### gdelt-source-terms-review

GDELT access paths need verified limits and dictionary editions before collection.

- Serves: `gdelt-elt` -- [GDELT ELT](../design/spec.md#gdelt-elt)
- Agent status: CLEAR
- Research: yes
- Dependencies: Public GDELT documentation, codebooks, and lookup indexes.
- User-visible outcome: A dossier covering current DOC 2.0 API limits, terms, codebook editions,
  and dictionary locations, plus catalogue state `investigating`.
- Scope boundary: Documentation only; no data queries.
- Data and artifact paths: `domains/gdelt/sources/dossiers/`, and the task record.
- Execution path: Follow the dossier template, and confirm or correct the proposal's limits.
- Acceptance gates: Each access path has a dossier or a blocker. A finding that DOC limits defeat
  the watch design is a valid negative result.
- Documentation target: A new `current/gdelt-domain.md` page listed in the
  [areas index](current.md#areas).

#### authorize-gdelt-collection

GDELT dictionary and DOC watch collection needs the owner's authorization.

- Serves: `gdelt-elt` -- [GDELT ELT](../design/spec.md#gdelt-elt)
- Lane: HUMAN
- Agent status: HUMAN-GATED
- Requires: `gdelt-source-terms-review`
- Dependencies: The GDELT dossier and the proposed watch topics and budgets prepared by an agent.
- User-visible outcome: A recorded authorization for dictionaries and DOC watches, with budgets and
  approved topics.
- Scope boundary: Dictionaries and DOC watches only. Native streams and BigQuery need a separate
  decision.
- Data and artifact paths: `domains/gdelt/sources/dossiers/`, and the task record.
- Execution path: The owner reviews the dossier and topics, then approves, narrows, or rejects.
- Acceptance gates: A decision with budgets is recorded.
- Documentation target: `current/gdelt-domain.md` listed in the [areas index](current.md#areas).

#### gdelt-source-dictionaries

Native codes must resolve against full official dictionaries, not workbook subsets.

- Serves: `gdelt-elt` -- [GDELT ELT](../design/spec.md#gdelt-elt)
- Agent status: CLEAR
- Requires: `gdelt-domain-contracts`, `authorize-gdelt-collection`
- Human prerequisites: `authorize-gdelt-collection`
- Dependencies: Collection authorization covering the lookup files and the
  [pending actor/geography and GCAM rows](current/ontology-taxonomy/seeds.md#unmapped-rows-and-ownership).
- User-visible outcome: CAMEO event codes, actor types, countries, known groups, GKG themes, and
  the GCAM codebook load as native schemes with edition and checksum.
- Scope boundary: Dictionary files only. Leading zeros are preserved. Sensitive actor attributes
  are restricted.
- Data and artifact paths: `domains/gdelt/sources/dictionaries.yaml`,
  `tests/fixtures/gdelt/dictionaries/`.
- Execution path: Follow onboarding steps 3-4, using bulk-file methods through the engine.
- Acceptance gates: Every proposal code is found in the official dictionary or flagged. Checksums
  are recorded. All earlier suites pass.
- Documentation target: `current/gdelt-domain.md` listed in the [areas index](current.md#areas).

#### gdelt-source-doc-watches

Technology watches need bounded, honest media discovery.

- Serves: `gdelt-elt` -- [GDELT ELT](../design/spec.md#gdelt-elt)
- Agent status: CLEAR
- Requires: `gdelt-source-dictionaries`
- Human prerequisites: `authorize-gdelt-collection`
- Dependencies: Approved watch manifests for space and microelectronics topics.
- User-visible outcome: DOC 2.0 watch runs store article metadata with window splitting,
  truncation flags, and deduplication. Coverage statistics name the filters and gaps.
- Scope boundary: Metadata and permitted excerpts only. No full text, no native IDs for DOC
  results, and no exhaustiveness claims.
- Data and artifact paths: `domains/gdelt/sources/doc_watches.yaml`, `domains/gdelt/seeds/watches.json`,
  `tests/fixtures/gdelt/doc/`.
- Execution path: Follow the onboarding steps 3-4, with window and cap logic as general cursor
  features.
- Acceptance gates: A capped window splits. A non-JSON `200` fails. Syndicated items cluster.
  Signals stay unverified. All earlier suites pass.
- Documentation target: `current/gdelt-domain.md` listed in the [areas index](current.md#areas).

#### gdelt-cross-domain-candidates

Media signals should point reviewers at domain entities without changing them.

- Serves: `gdelt-elt` -- [GDELT ELT](../design/spec.md#gdelt-elt)
- Agent status: CLEAR
- Requires: `gdelt-source-doc-watches`, `space-elt-implementation-audit`
- Human prerequisites: `authorize-space-source-sampling`, `authorize-gdelt-collection`
- Dependencies: none.
- User-visible outcome: Candidate links from GDELT documents to space entities appear in the review
  queue with evidence.
- Scope boundary: Candidate generation and review only. No automatic promotion.
- Data and artifact paths: `src/kn/domains/gdelt/linking.py`, `tests/domains/gdelt/`.
- Execution path: Fixture documents that mention known and ambiguous entities.
- Acceptance gates: Ambiguous mentions stay unresolved. An accepted link creates a reviewed relation
  candidate, never a canonical fact change.
- Documentation target: `current/gdelt-domain.md` listed in the [areas index](current.md#areas).

#### gdelt-elt-implementation-audit

Media signals must never become canonical facts, and GDELT limits change outside KN, so boundary and
window defects would corrupt the domain silently.

- Serves: `gdelt-elt` -- [GDELT ELT](../design/spec.md#gdelt-elt)
- Agent status: CLEAR
- Requires: `gdelt-domain-contracts`, `gdelt-source-terms-review`, `gdelt-source-dictionaries`,
  `gdelt-source-doc-watches`, `gdelt-cross-domain-candidates`
- Human prerequisites: `authorize-space-source-sampling`, `authorize-gdelt-collection`
- Dependencies: The accepted task records of the group and the [implementation
  audit](../guide/planning-workflow.md#implementation-audits) checks.
- User-visible outcome: Watch signals rest on verified, bounded collection. The audit record gives
  every check a result and every finding a disposition. The current-state page lists known
  limitations, and each scheduled finding is a plan task.
- Scope boundary: Focus: the rule that GDELT never writes canonical domain facts; DOC 2.0 window
  splitting, result caps, and truncated windows; duplicate and syndicated articles; dictionary
  editions and unknown codes; article time zones; candidate links that stay in review; honest
  denominators; the optional native streams. Fixes only; new behavior becomes plan tasks.
- Data and artifact paths: `domains/gdelt/`, `src/kn/domains/gdelt/`, `tests/domains/gdelt/`,
  `docs/impl/plan.md`, and the task record.
- Execution path: Rerun the group's acceptance commands, then work through the audit checks. Plant a
  window that hits the result cap, an unknown code, and a syndicated duplicate, and search the
  domain schemas for any GDELT write.
- Acceptance gates: A capped window is split or reported, never treated as complete. Unknown codes
  are reported. No GDELT path writes a canonical domain fact. Every finding has a severity,
  evidence, and a disposition, no `blocker` is accepted, and every fix starts from a failing
  regression test. `make ci` passes with the scheduled tasks in the plan.
- Documentation target: `current/gdelt-domain.md` listed in the [areas index](current.md#areas).

### GDELT watch dashboard -- `gdelt-dashboards`

#### gdelt-watch-dashboard

Operators need the technology watch view with honest denominators.

- Serves: `gdelt-dashboards` -- [GDELT dashboards](../design/spec.md#gdelt-dashboards)
- Agent status: CLEAR
- Requires: `gdelt-elt-implementation-audit`, `space-dashboards-implementation-audit`
- Human prerequisites: `authorize-space-source-sampling`, `authorize-gdelt-collection`
- Dependencies: none.
- User-visible outcome: The `technology_signal_daily` mart and the watch section of the acquisition
  dashboard deploy in `en` and `uk`.
- Scope boundary: The mart and dashboard content. No new collection.
- Data and artifact paths: `analytics/dbt/models/gdelt/`, `analytics/dashboards/gdelt/`,
  `tests/dashboards/`.
- Execution path: dbt tests for story-cluster counting, then dashboard bundles and screenshots.
- Acceptance gates: Counts match fixtures, with syndicated items counted once.
  Canonical fact fields linked from the watch open "Why this fact?".
  The sample and denominator labels show in both locales.
- Documentation target: A new `current/gdelt-dashboards.md` page listed in the
  [areas index](current.md#areas).

#### gdelt-dashboards-implementation-audit

The watch dashboard reports signal volume, so a denominator or window error would mislead without
any visible failure.

- Serves: `gdelt-dashboards` -- [GDELT dashboards](../design/spec.md#gdelt-dashboards)
- Agent status: CLEAR
- Requires: `gdelt-watch-dashboard`
- Human prerequisites: `authorize-space-source-sampling`, `authorize-gdelt-collection`
- Dependencies: The accepted task records of the group and the [implementation
  audit](../guide/planning-workflow.md#implementation-audits) checks.
- User-visible outcome: Watch figures are shown to match their marts. The audit record gives every
  check a result and every finding a disposition. The current-state page lists known limitations,
  and each scheduled finding is a plan task.
- Scope boundary: Focus: denominators and normalization; partial and current days; gaps from capped
  or failed windows; time zones; bilingual labels; consistency with the space dashboard pattern.
  Fixes only; new behavior becomes plan tasks.
- Data and artifact paths: `analytics/dbt/models/gdelt/`, `analytics/dashboards/gdelt/`,
  `tests/dashboards/`, `docs/impl/plan.md`, and the task record.
- Execution path: Rerun the group's acceptance commands, then work through the audit checks. Load a
  day with a failed window and a partial current day, and compare dashboard totals with the mart.
- Acceptance gates: Failed windows show as gaps, not zero. Dashboard totals match the mart. Every
  finding has a severity, evidence, and a disposition, no `blocker` is accepted, and every fix
  starts from a failing regression test. `make ci` passes with the scheduled tasks in the plan.
- Documentation target: `current/gdelt-dashboards.md` listed in the [areas index](current.md#areas).

### Market policy and media context of products -- `microelectronics-context`

#### target-market-policy-observations

Trade and export-control measures decide whether a product can be used in a market, and they change by
date and jurisdiction.

- Serves: `microelectronics-elt` -- [Microelectronics ELT](../design/spec.md#microelectronics-elt)
- Agent status: CLEAR
- Requires: `microelectronics-elt-implementation-audit`
- Human prerequisites: `review-microelectronics-samples`
- Dependencies: The [dossier](../../domains/microelectronics/sources/dossiers/trade-policy.md) of
  the official publications and the samples authorized in
  [record 0234](records/0234-microelectronics-elt-authorize-microelectronics-sources.md) with their
  expiry. The United Kingdom is on hold. Ukraine has no permitted route, because `robots.txt` bars
  the agent. It stays visible as missing coverage. The licence page and `robots.txt` of
  legislation.gov.uk did not open, and the API pages of federalregister.gov answer with a captcha
  ([record 0233](records/0233-microelectronics-elt-open-source-approval-implementation-audit.md),
  A-6, A-7).
- User-visible outcome: Cited trade and export-control measures can be queried by target market
  and effective date, with source coverage and missing classifications visible.
- Scope boundary: Informational policy evidence, including country and bloc scope.
- Data and artifact paths: `domains/microelectronics/`, `tests/fixtures/microelectronics/`.
- Execution path: Use the shared source workflow for each authority. Archive approved publications,
  map revisions and stated conditions, and link evidence to the applicable market scope.
- Acceptance gates: Before the first UK request its licence page and `robots.txt` are read and the
  dossier states both, or the United Kingdom stays missing coverage and its data `owner_private`. US
  notices come from the bulk files of GPO, and no request goes to the API of federalregister.gov
  before its documentation is read. Offline fixtures cover a cross-border rule, a bloc rule, a superseded
  measure, and missing coverage. Replay reproduces the as-of results and source locators.
- Documentation target: `current/microelectronics-domain.md` listed in the [areas
  index](current.md#areas).

#### microelectronics-context-panels

A technical comparison leaves out the market rules and the media signals about its products.

- Serves: `microelectronics-dashboards`
  -- [Microelectronics dashboards](../design/spec.md#microelectronics-dashboards)
- Agent status: CLEAR
- Requires: `target-market-policy-observations`, `microelectronics-dashboards-implementation-audit`,
  `gdelt-dashboards-implementation-audit`
- Human prerequisites: `review-microelectronics-samples`,
  `authorize-space-source-sampling`, `authorize-gdelt-collection`
- Dependencies: none.
- User-visible outcome: The comparison dashboards show the cited policy detail of a chosen target market,
  and the watch view adds GDELT signals, in `en` and `uk`.
- Scope boundary: Two panels over existing data. No new collection, and no effect on rank or score.
- Data and artifact paths: `analytics/dbt/models/microelectronics/`,
  `analytics/dashboards/microelectronics/`, `tests/dashboards/`, `$DATA_DIR/e2e/<run-id>/`.
- Execution path: Add the two marts, extend the bundles, deploy, and run screenshot checks in both
  locales.
- Acceptance gates: Switch target markets with zero, one, and multiple policy matches. Only the
  cited market detail changes. Assert identical product IDs, row counts, scores, and ranks. A media
  signal is labeled as a signal and never as a fact about a product. Both locales render.
- Documentation target: `current/microelectronics-dashboards.md` listed in the
  [areas index](current.md#areas).

#### microelectronics-context-implementation-audit

Policy detail and media signals stand beside technical facts, so a mixed label would mislead a buyer.

- Serves: `microelectronics-dashboards`
  -- [Microelectronics dashboards](../design/spec.md#microelectronics-dashboards)
- Agent status: CLEAR
- Requires: `target-market-policy-observations`, `microelectronics-context-panels`
- Human prerequisites: `review-microelectronics-samples`,
  `authorize-space-source-sampling`, `authorize-gdelt-collection`
- Dependencies: The accepted task records of the group and the [implementation
  audit](../guide/planning-workflow.md#implementation-audits) checks.
- User-visible outcome: Market and media context rests on verified sources and labels. The audit record
  gives every check a result and every finding a disposition, and each scheduled finding is a plan task.
- Scope boundary: Focus: jurisdiction and validity of each measure; superseded measures; missing
  coverage shown as unknown; signals apart from facts; technical ranks that no panel changes. Fixes
  only; new behavior becomes plan tasks.
- Data and artifact paths: `domains/microelectronics/`, `analytics/`, `tests/`, `docs/impl/plan.md`,
  and the task record.
- Execution path: Rerun the group's acceptance commands, then work through the audit checks. Plant a
  superseded measure, a product without a classification and a repeated news story.
- Acceptance gates: Each planted case shows its promised label. Ranks are identical for every market.
  Every finding has a severity, evidence, and a disposition, no `blocker` is accepted, and every fix
  starts from a failing regression test. `make ci` passes with the scheduled tasks in the plan.
- Documentation target: `current/microelectronics-dashboards.md` listed in the
  [areas index](current.md#areas).

### Vocabulary publication namespace -- `vocabulary-namespace`

#### vocabulary-namespace-implementation-audit

Verify the owner's decision and its effect on the published interface.

- Serves: `ontology-taxonomy` -- [Ontology and taxonomy](../design/spec.md#ontology-and-taxonomy)
- Agent status: CLEAR
- Dependencies: The [namespace decision and its retained evidence](records/0041-ontology-taxonomy-decide-vocabulary-uri-namespace.md).
- User-visible outcome: Exports reflect the approved namespace and preserve internal keys.
- Scope boundary: The approved public URI base, exports and stable internal term IDs.
- Data and artifact paths: The owner task record, its artifacts and the numbered audit record.
- Execution path: Re-export multilingual SKOS fixtures and compare term identities across parses.
- Acceptance gates: Check the group's evidence and downstream compatibility under the
  [audit procedure](../guide/planning-workflow.md#implementation-audits). Fix or gate blockers,
  assign every finding and run `make ci`.
- Documentation target: [Ontology and taxonomy](current/ontology-taxonomy.md).

### AI and robotics sources and observations -- `roboai-elt`

#### roboai-domain-contracts

AI model releases, robots and condition-bound results need typed contracts before any source
loads.

- Serves: `roboai-elt` -- [AI and robotics ELT](../design/spec.md#ai-and-robotics-elt)
- Agent status: CLEAR
- Execution stage: MODEL
- Requires: `domain-seeds-implementation-audit`
- Dependencies: [AI and robotics design](../design/domains/roboai.md) and the reviewed `roboai`
  seeds.
- User-visible outcome: The `roboai` schema holds model families and releases with typed lineage,
  datasets, benchmarks, condition-bound benchmark and policy results, robot systems, conformity
  claims, regulatory classifications, aggregate deployment statistics, and incident reports. Robot
  families, models, and components use the shared supply classes.
- Scope boundary: Contracts, policies, match profiles and fixtures that extend the shared part,
  measurement and condition definitions rather than redefining them. Metadata only: no weights,
  training data, or dataset episodes. No source parsers.
- Data and artifact paths: `domains/roboai/contracts/`, `src/kn/domains/roboai/`,
  `tests/domains/roboai/`.
- Execution path: Write the contracts from the design page and the reviewed attribute dictionary,
  comparison profiles and maturity ladder, then compile and rebuild. Resolve the pending profile,
  facet and standard-reference rows to typed policies or explicit exclusions.
- Acceptance gates: A model release requires the developer, exact name, and version, and a
  quantized or fine-tuned derivative is a separate release with lineage. A result without its
  benchmark version, harness version, or settings cannot join a comparison group. A success rate
  requires its trial count. Robot identity requires the legal manufacturer and the exact model. An
  announcement cannot set commercial availability.
- Documentation target: A new `current/roboai-domain.md` page listed in the
  [areas index](current.md#areas).

#### roboai-source-terms-review

AI and robotics sources need documented terms and limits before sampling.

- Serves: `roboai-elt` -- [AI and robotics ELT](../design/spec.md#ai-and-robotics-elt)
- Agent status: CLEAR
- Research: yes
- Requires: `domain-seeds-implementation-audit`
- Dependencies: Public documentation for the Epoch AI datasets, the Hugging Face Hub API and terms,
  the watchlist manufacturers' datasheet terms, and EUR-Lex reuse terms.
- User-visible outcome: A dossier per first-wave source and catalogue state `investigating`.
- Scope boundary: Documentation only; no data endpoints are called.
- Data and artifact paths: `domains/roboai/sources/dossiers/`, and the task record.
- Execution path: Follow the dossier template, and confirm or correct the proposal's licence and
  limit notes.
- Acceptance gates: Each first-wave source has a dossier or a blocker. Prohibitive terms move a
  source to curated observations or rejection, which is a valid negative result.
- Documentation target: `current/roboai-domain.md` listed in the [areas index](current.md#areas).

#### authorize-roboai-sources

AI and robotics sampling needs the owner's authorization.

- Serves: `roboai-elt` -- [AI and robotics ELT](../design/spec.md#ai-and-robotics-elt)
- Lane: HUMAN
- Agent status: HUMAN-GATED
- Requires: `roboai-source-terms-review`
- Dependencies: The dossiers and proposed budgets prepared by an agent.
- User-visible outcome: Recorded authorizations for the Epoch AI data, Hugging Face Hub metadata,
  and datasheet capture, with budgets and catalogue state `sampling_authorized`.
- Scope boundary: First-wave sources and bounded sampling only.
- Data and artifact paths: `domains/roboai/sources/dossiers/`, and the task record.
- Execution path: The owner reviews each dossier and approves, narrows, or rejects it.
- Acceptance gates: Each first-wave source has a decision and budget, or a rejection with its
  reason.
- Documentation target: `current/roboai-domain.md` listed in the [areas index](current.md#areas).

#### roboai-source-notable-models

The model release registry starts from a published, licensed dataset.

- Serves: `roboai-elt` -- [AI and robotics ELT](../design/spec.md#ai-and-robotics-elt)
- Agent status: CLEAR
- Requires: `roboai-domain-contracts`, `authorize-roboai-sources`
- Human prerequisites: `authorize-roboai-sources`
- Dependencies: Sampling authorization covering the Epoch AI notable-models download.
- User-visible outcome: Model releases load with developer, release date and precision, access
  type, parameter counts, and training compute with its estimate qualifier and confidence.
  Developers resolve through evidenced identity.
- Scope boundary: The published bulk file only. Estimates stay estimates, and KN derives no
  compute value.
- Data and artifact paths: `domains/roboai/sources/epoch_notable_models.yaml`,
  `tests/fixtures/roboai/epoch_notable_models/`.
- Execution path: Follow onboarding steps 3-4, using the bulk-file method.
- Acceptance gates: Two releases of one family stay separate. A disclosed and an estimated compute
  value for one release are both kept with their qualifiers. A rerun creates no duplicates. All
  earlier suites pass.
- Documentation target: `current/roboai-domain.md` listed in the [areas index](current.md#areas).

#### roboai-source-model-hub

Open model and dataset metadata come from the Hugging Face Hub.

- Serves: `roboai-elt` -- [AI and robotics ELT](../design/spec.md#ai-and-robotics-elt)
- Agent status: CLEAR
- Requires: `roboai-source-notable-models`
- Human prerequisites: `authorize-roboai-sources`
- Dependencies: Sampling authorization with the approved organizations and request budget.
- User-visible outcome: Repositories of approved organizations load with licence, declared
  base-model lineage, and model-card metadata, linked to model releases only through evidenced
  identity.
- Scope boundary: Metadata through the documented API; no weights, files, or dataset rows. An
  upload by another account is never a release by the named developer.
- Data and artifact paths: `domains/roboai/sources/hf_hub.yaml`, `tests/fixtures/roboai/hf_hub/`.
- Execution path: Follow onboarding steps 3-4, with pagination and conditional requests through
  general engine features.
- Acceptance gates: A re-upload, a quantized derivative, and a fine-tune are separate releases with
  typed lineage. A missing licence is a missing reason, never open. All earlier suites pass.
- Documentation target: `current/roboai-domain.md` listed in the [areas index](current.md#areas).

#### roboai-curated-robot-datasheets

Robot baselines need exact datasheet observations for the watchlist families.

- Serves: `roboai-elt` -- [AI and robotics ELT](../design/spec.md#ai-and-robotics-elt)
- Agent status: CLEAR
- Requires: `roboai-domain-contracts`, `authorize-roboai-sources`
- Human prerequisites: `authorize-roboai-sources`
- Dependencies: A curator and permitted datasheet access for the selected families.
- User-visible outcome: Curated observations for selected robot models load with datasheet
  revision, page, table, test conditions, qualifier, and maturity level.
- Scope boundary: Curated files only; no vendor site scraping.
- Data and artifact paths: `domains/roboai/curation/`, `tests/fixtures/roboai/datasheets/`.
- Execution path: Use the curated-file schema for observations, with fixture tests for the
  comparison profile gates.
- Acceptance gates: A repeatability value without its ISO 9283 conditions is excluded from matched
  groups but stays visible. A demonstration without a stated autonomy mode cannot rise above the
  recorded-demonstration level. All earlier suites pass.
- Documentation target: `current/roboai-domain.md` listed in the [areas index](current.md#areas).

#### roboai-elt-implementation-audit

Release identity and condition-bound results are the hardest parts of the domain to change once
comparisons depend on them.

- Serves: `roboai-elt` -- [AI and robotics ELT](../design/spec.md#ai-and-robotics-elt)
- Agent status: CLEAR
- Requires: `roboai-domain-contracts`, `roboai-source-terms-review`, `roboai-source-notable-models`,
  `roboai-source-model-hub`, `roboai-curated-robot-datasheets`
- Human prerequisites: `authorize-roboai-sources`
- Dependencies: The accepted task records of the group and the [implementation
  audit](../guide/planning-workflow.md#implementation-audits) checks.
- User-visible outcome: Comparisons rest on verified release and robot identity and on matched
  settings. The audit record gives every check a result and every finding a disposition. The
  current-state page lists known limitations, and each scheduled finding is a plan task.
- Scope boundary: Focus: release identity and derivative lineage; benchmark, harness and setting
  comparability; trial counts; robot identity through the shared supply model; maturity levels;
  regulatory citations with application dates; metadata-only storage; licences. Fixes only; new
  behavior becomes plan tasks.
- Data and artifact paths: `domains/roboai/`, `src/kn/domains/roboai/`, `tests/fixtures/roboai/`,
  `docs/impl/plan.md`, and the task record.
- Execution path: Rerun the group's acceptance commands, then work through the audit checks. Plant
  a re-uploaded model, a result with a changed harness version, a success rate without trials, and
  a demonstration claimed as available.
- Acceptance gates: The planted cases never share a comparison group or set availability. Every
  finding has a severity, evidence, and a disposition, no `blocker` is accepted, and every fix
  starts from a failing regression test. `make ci` passes with the scheduled tasks in the plan.
- Documentation target: `current/roboai-domain.md` listed in the [areas index](current.md#areas).

### AI and robotics dashboards -- `roboai-dashboards`

#### roboai-analytics-marts

Model and robot comparisons need marts that group only matched settings.

- Serves: `roboai-dashboards` -- [AI and robotics dashboards](../design/spec.md#ai-and-robotics-dashboards)
- Agent status: CLEAR
- Requires: `roboai-elt-implementation-audit`, `space-dashboards-implementation-audit`
- Human prerequisites: `authorize-space-source-sampling`, `authorize-roboai-sources`
- Dependencies: none.
- User-visible outcome: The `analytics` schema holds a model release landscape mart, one comparison
  mart per profile, a robot platform mart with maturity levels, and a regulation and standards mart.
- Scope boundary: dbt models and tests. Rank only within a comparison group.
- Data and artifact paths: `analytics/dbt/models/roboai/`, `tests/analytics/`.
- Execution path: dbt tests for comparison-group isolation, maturity filtering, and unknown
  handling.
- Acceptance gates: Results with different settings never share a group. Availability counts only
  commercial maturity levels. The shared [book-rights
  fixture](current/book-sources.md#export-exclusion) passes `check_export` for every mart that reads
  evidence.
- Documentation target: A new `current/roboai-dashboards.md` page listed in the
  [areas index](current.md#areas).

#### roboai-comparison-dashboards

Analysts need the model, benchmark, robot, and regulation views in both languages.

- Serves: `roboai-dashboards` -- [AI and robotics dashboards](../design/spec.md#ai-and-robotics-dashboards)
- Agent status: CLEAR
- Requires: `roboai-analytics-marts`
- Human prerequisites: `authorize-space-source-sampling`, `authorize-roboai-sources`
- Dependencies: none.
- User-visible outcome: Model landscape, benchmark comparison, robot platform, and regulation
  dashboards in `en` and `uk`.
- Scope boundary: Dashboard bundles over the existing marts. No new collection.
- Data and artifact paths: `analytics/dashboards/roboai/`, `tests/dashboards/`,
  `$DATA_DIR/e2e/<run-id>/`.
- Execution path: Define the bundles, deploy, and run screenshot checks in both locales.
- Acceptance gates: An analyst can open "Why this fact?" from a canonical comparison value. No
  chart ranks across comparison groups or shows one overall model score. The maturity filter
  changes rows. Both locales render.
- Documentation target: `current/roboai-dashboards.md` listed in the
  [areas index](current.md#areas).

#### roboai-dashboards-implementation-audit

Benchmark dashboards invite rankings, so a grouping error would produce plausible but wrong
leaders.

- Serves: `roboai-dashboards` -- [AI and robotics dashboards](../design/spec.md#ai-and-robotics-dashboards)
- Agent status: CLEAR
- Requires: `roboai-analytics-marts`, `roboai-comparison-dashboards`
- Human prerequisites: `authorize-space-source-sampling`, `authorize-roboai-sources`
- Dependencies: The accepted task records of the group and the [implementation
  audit](../guide/planning-workflow.md#implementation-audits) checks.
- User-visible outcome: Comparisons are shown to group only matched settings. The audit record
  gives every check a result and every finding a disposition. The current-state page lists known
  limitations, and each scheduled finding is a plan task.
- Scope boundary: Focus: matched-setting grouping in every mart; maturity filters; derivative
  releases; missing values shown as missing; bilingual labels; reuse of the dashboard pattern.
  Fixes only; new behavior becomes plan tasks.
- Data and artifact paths: `analytics/dbt/models/roboai/`, `analytics/dashboards/roboai/`,
  `tests/analytics/`, `tests/dashboards/`, `docs/impl/plan.md`, and the task record.
- Execution path: Rerun the group's acceptance commands, then work through the audit checks. Plant
  results that differ only in harness version, a derivative release, and a pilot shown as
  available.
- Acceptance gates: Mismatched settings never share a ranking, and missing values show as missing.
  Every finding has a severity, evidence, and a disposition, no `blocker` is accepted, and every
  fix starts from a failing regression test. `make ci` passes with the scheduled tasks in the plan.
- Documentation target: `current/roboai-dashboards.md` listed in the
  [areas index](current.md#areas).

### Distributed edge sources and observations -- `distedge-elt`

#### distedge-domain-contracts

RF products, edge platforms, allocations, and the content boundary need typed contracts before any
source loads.

- Serves: `distedge-elt` -- [Distributed edge ELT](../design/spec.md#distributed-edge-elt)
- Agent status: CLEAR
- Execution stage: MODEL
- Requires: `domain-seeds-implementation-audit`
- Dependencies: [Distributed edge design](../design/domains/distedge.md) and the reviewed
  `distedge` seeds.
- User-visible outcome: The `distedge` schema holds software projects and releases, interface
  standards and conformity claims, equipment authorizations, spectrum allocations, benchmark
  results, datasets, and aggregate occupancy statistics. Hardware uses the shared supply classes,
  and parts that microelectronics owns are linked. Refused content classes are declared as domain
  data and checked by a general intake rule.
- Scope boundary: Contracts, policies, match profiles, the general refused-content intake rule, and
  fixtures. No source parsers and no per-source special case in the engine.
- Data and artifact paths: `domains/distedge/contracts/`, `src/kn/domains/distedge/`,
  `src/kn/engine/`, `tests/domains/distedge/`.
- Execution path: Write the contracts from the design page, the reviewed attribute dictionary,
  comparison profiles and content boundaries, then compile and rebuild. Add failing intake fixtures
  for every refused class before the engine rule.
- Acceptance gates: A fixture of each refused class (`CB01`-`CB07`) is refused before staging with a
  stable reason, and an allowed aggregate occupancy fixture loads. An allocation requires its
  jurisdiction, numeric range, service, status, and effective interval. Band labels derive from
  numeric ranges. An instantaneous bandwidth without its sample rate cannot join a comparison
  group. A product cannot hold an export-control entry that no source states.
- Documentation target: A new `current/distedge-domain.md` page listed in the
  [areas index](current.md#areas).

#### distedge-source-terms-review

Distributed edge sources need documented terms and limits before sampling.

- Serves: `distedge-elt` -- [Distributed edge ELT](../design/spec.md#distributed-edge-elt)
- Agent status: CLEAR
- Research: yes
- Requires: `domain-seeds-implementation-audit`
- Dependencies: Public documentation for MLPerf Inference results, the CNCF landscape repository,
  CEPT frequency information, and the watchlist vendors' datasheet terms.
- User-visible outcome: A dossier per first-wave source and catalogue state `investigating`. Each
  dossier states how the source stays clear of the refused content classes.
- Scope boundary: Documentation only; no data endpoints are called.
- Data and artifact paths: `domains/distedge/sources/dossiers/`, and the task record.
- Execution path: Follow the dossier template, and confirm or correct the proposal's licence and
  limit notes.
- Acceptance gates: Each first-wave source has a dossier or a blocker. A source whose content
  cannot be separated from the refused classes is rejected, which is a valid negative result.
- Documentation target: `current/distedge-domain.md` listed in the [areas index](current.md#areas).

#### authorize-distedge-sources

Distributed edge sampling needs the owner's authorization.

- Serves: `distedge-elt` -- [Distributed edge ELT](../design/spec.md#distributed-edge-elt)
- Lane: HUMAN
- Agent status: HUMAN-GATED
- Requires: `distedge-source-terms-review`
- Dependencies: The dossiers and proposed budgets prepared by an agent.
- User-visible outcome: Recorded authorizations for MLPerf Inference results, the CNCF landscape,
  CEPT frequency information, and datasheet capture, with budgets and catalogue state
  `sampling_authorized`.
- Scope boundary: First-wave sources and bounded sampling only. Export-control sources follow the
  microelectronics policy authorization.
- Data and artifact paths: `domains/distedge/sources/dossiers/`, and the task record.
- Execution path: The owner reviews each dossier and approves, narrows, or rejects it.
- Acceptance gates: Each first-wave source has a decision and budget, or a rejection with its
  reason.
- Documentation target: `current/distedge-domain.md` listed in the [areas index](current.md#areas).

#### distedge-source-cncf-landscape

Edge platform identity starts from structured landscape data.

- Serves: `distedge-elt` -- [Distributed edge ELT](../design/spec.md#distributed-edge-elt)
- Agent status: CLEAR
- Requires: `distedge-domain-contracts`, `authorize-distedge-sources`
- Human prerequisites: `authorize-distedge-sources`
- Dependencies: Sampling authorization covering the landscape repository.
- User-visible outcome: Edge and data-platform projects load with maintaining organization,
  licence, repository, and dated maturity claims.
- Scope boundary: The landscape data file for approved categories. Membership is not adoption.
- Data and artifact paths: `domains/distedge/sources/cncf_landscape.yaml`,
  `tests/fixtures/distedge/cncf_landscape/`.
- Execution path: Follow onboarding steps 3-4.
- Acceptance gates: A project in two categories is one project. A changed maturity level is a new
  dated claim, and the old one stays as history. A rerun creates no duplicates. All earlier suites
  pass.
- Documentation target: `current/distedge-domain.md` listed in the [areas index](current.md#areas).

#### distedge-source-spectrum-allocations

Market views need official allocation tables with their history.

- Serves: `distedge-elt` -- [Distributed edge ELT](../design/spec.md#distributed-edge-elt)
- Agent status: CLEAR
- Requires: `distedge-domain-contracts`, `authorize-distedge-sources`
- Human prerequisites: `authorize-distedge-sources`
- Dependencies: Sampling authorization covering CEPT frequency information.
- User-visible outcome: Allocations load by jurisdiction, numeric range, service, primary or
  secondary status, footnotes, and effective dates, with ITU and IEEE band tags derived by rule.
- Scope boundary: Official allocation tables only. No assignments, licensees, or station records.
- Data and artifact paths: `domains/distedge/sources/cept_allocations.yaml`,
  `tests/fixtures/distedge/cept_allocations/`.
- Execution path: Follow onboarding steps 3-4.
- Acceptance gates: Overlapping allocations in two jurisdictions stay separate. A superseded table
  keeps history, and as-of queries return the allocation in force. A range on a band edge tags by
  the declared rule. All earlier suites pass.
- Documentation target: `current/distedge-domain.md` listed in the [areas index](current.md#areas).

#### distedge-source-mlperf-inference

Edge system performance starts from published MLPerf Inference results.

- Serves: `distedge-elt` -- [Distributed edge ELT](../design/spec.md#distributed-edge-elt)
- Agent status: CLEAR
- Requires: `distedge-domain-contracts`, `authorize-distedge-sources`,
  `microelectronics-elt-implementation-audit`
- Human prerequisites: `review-microelectronics-samples`,
  `authorize-distedge-sources`
- Dependencies: Sampling authorization covering the edge-category results.
- User-visible outcome: Edge results load with round, division, scenario, model, accuracy target,
  system, and measured power where reported. Systems link to parts only through evidenced identity.
- Scope boundary: Published results only, through the same MLPerf parser and comparison rules as
  MLPerf Tiny. One collection serves the distedge candidate `E01` and the microelectronics
  candidate `D17` (MLPerf Edge), and each result loads once. No derived ranking across rounds.
- Data and artifact paths: `domains/distedge/sources/mlperf_inference.yaml`,
  `tests/fixtures/distedge/mlperf_inference/`.
- Execution path: Follow onboarding steps 3-4, extending the general MLPerf parser instead of adding
  a second one.
- Acceptance gates: Results from different rounds, divisions, scenarios, or power boundaries never
  share a comparison group. Both catalogue rows point to the one source definition, and a rerun
  creates no duplicate results. The MLPerf Tiny suite still passes. All earlier suites pass.
- Documentation target: `current/distedge-domain.md` listed in the [areas index](current.md#areas).

#### distedge-curated-rf-datasheets

RF and edge product baselines need exact datasheet observations for the watchlist families.

- Serves: `distedge-elt` -- [Distributed edge ELT](../design/spec.md#distributed-edge-elt)
- Agent status: CLEAR
- Requires: `distedge-domain-contracts`, `authorize-distedge-sources`
- Human prerequisites: `authorize-distedge-sources`
- Dependencies: A curator and permitted datasheet access for the selected families.
- User-visible outcome: Curated observations for selected SDR, receiver, monitoring, timing, and
  edge products load with datasheet revision, page, table, conditions, and qualifier.
- Scope boundary: Curated files only; no vendor site scraping. Product metadata only.
- Data and artifact paths: `domains/distedge/curation/`, `tests/fixtures/distedge/datasheets/`.
- Execution path: Use the curated-file schema for observations, with fixture tests for the
  comparison profile gates.
- Acceptance gates: A noise figure without its frequency and gain is excluded from matched groups
  but stays visible. A bearing accuracy without its test environment stays labeled vendor-stated
  and unranked. All earlier suites pass.
- Documentation target: `current/distedge-domain.md` listed in the [areas index](current.md#areas).

#### distedge-policy-references

Export-control entries cited for RF and edge products need the shared policy evidence.

- Serves: `distedge-elt` -- [Distributed edge ELT](../design/spec.md#distributed-edge-elt)
- Agent status: CLEAR
- Requires: `distedge-curated-rf-datasheets`, `microelectronics-context-implementation-audit`
- Human prerequisites: `review-microelectronics-samples`,
  `authorize-space-source-sampling`, `authorize-gdelt-collection`, `authorize-distedge-sources`
- Dependencies: The target-market policy observations from the microelectronics group and an
  approval covering the control-list sources named in the dossier.
- User-visible outcome: Control-list entries relevant to SDR, monitoring, and edge products are
  queryable by jurisdiction and effective date through the shared policy observations. Products
  link to them only through cited classifications.
- Scope boundary: Informational policy evidence through the shared mechanism. No new policy model
  and no determination.
- Data and artifact paths: `domains/distedge/`, `tests/fixtures/distedge/`.
- Execution path: Extend the shared policy sources with the cited entries and link products through
  curated classification statements.
- Acceptance gates: A product without a cited classification shows unknown. A superseded list
  version keeps history. Switching markets changes only the policy detail. All earlier suites pass.
- Documentation target: `current/distedge-domain.md` listed in the [areas index](current.md#areas).

#### distedge-elt-implementation-audit

The content boundary and condition-bound RF observations decide whether the domain stays technology
awareness and whether its comparisons hold.

- Serves: `distedge-elt` -- [Distributed edge ELT](../design/spec.md#distributed-edge-elt)
- Agent status: CLEAR
- Requires: `distedge-domain-contracts`, `distedge-source-terms-review`,
  `distedge-source-cncf-landscape`, `distedge-source-spectrum-allocations`,
  `distedge-curated-rf-datasheets`, `distedge-source-mlperf-inference`,
  `distedge-policy-references`
- Human prerequisites: `review-microelectronics-samples`,
  `authorize-space-source-sampling`, `authorize-gdelt-collection`, `authorize-distedge-sources`
- Dependencies: The accepted task records of the group and the [implementation
  audit](../guide/planning-workflow.md#implementation-audits) checks.
- User-visible outcome: The domain rests on enforced content boundaries and matched conditions. The
  audit record gives every check a result and every finding a disposition. The current-state page
  lists known limitations, and each scheduled finding is a plan task.
- Scope boundary: Focus: refused content classes at every intake path, including curated files and
  replay; RF observation conditions; band derivation at edges; allocation history and
  jurisdictions; MLPerf round and division comparability; export-control citations; shared supply
  identity. Fixes only; new behavior becomes plan tasks.
- Data and artifact paths: `domains/distedge/`, `src/kn/domains/distedge/`,
  `tests/fixtures/distedge/`, `docs/impl/plan.md`, and the task record.
- Execution path: Rerun the group's acceptance commands, then work through the audit checks. Plant
  an I/Q recording in a curated file, an emitter identifier with coordinates in a dataset record, a
  range on a band edge, and two allocation table editions.
- Acceptance gates: Every planted refused class is rejected before staging at every intake path,
  and allocation history answers as-of queries. Every finding has a severity, evidence, and a
  disposition, no `blocker` is accepted, and every fix starts from a failing regression test.
  `make ci` passes with the scheduled tasks in the plan.
- Documentation target: `current/distedge-domain.md` listed in the [areas index](current.md#areas).

### Distributed edge dashboards -- `distedge-dashboards`

#### distedge-analytics-marts

RF and edge comparisons need marts that group only matched conditions.

- Serves: `distedge-dashboards` -- [Distributed edge dashboards](../design/spec.md#distributed-edge-dashboards)
- Agent status: CLEAR
- Requires: `distedge-elt-implementation-audit`, `space-dashboards-implementation-audit`
- Human prerequisites: `review-microelectronics-samples`,
  `authorize-space-source-sampling`, `authorize-gdelt-collection`, `authorize-distedge-sources`
- Dependencies: none.
- User-visible outcome: The `analytics` schema holds one comparison mart per RF and edge profile,
  an edge platform mart, an allocation mart by jurisdiction and date, and a watch mart.
- Scope boundary: dbt models and tests. Rank only within a comparison group. No emitter, sensor, or
  device location appears in any mart.
- Data and artifact paths: `analytics/dbt/models/distedge/`, `tests/analytics/`.
- Execution path: dbt tests for comparison-group isolation, band filtering by numeric range, and
  unknown handling.
- Acceptance gates: Incomparable records never share a comparison group. Band filters select by
  numeric range. The shared [book-rights fixture](current/book-sources.md#export-exclusion) passes
  `check_export` for every mart that reads evidence.
- Documentation target: A new `current/distedge-dashboards.md` page listed in the
  [areas index](current.md#areas).

#### distedge-comparison-dashboards

Analysts need RF, edge platform, allocation, and watch views in both languages.

- Serves: `distedge-dashboards` -- [Distributed edge dashboards](../design/spec.md#distributed-edge-dashboards)
- Agent status: CLEAR
- Requires: `distedge-analytics-marts`, `microelectronics-context-implementation-audit`
- Human prerequisites: `review-microelectronics-samples`,
  `authorize-space-source-sampling`, `authorize-gdelt-collection`, `authorize-distedge-sources`
- Dependencies: none.
- User-visible outcome: RF comparison, edge platform, allocation, and watch dashboards in `en` and
  `uk`, with the shared market panel for allocation and export-control detail.
- Scope boundary: Dashboard bundles over the existing marts and the shared market panel. No new
  collection, no map of emitters, sensors, or devices, and no live spectrum display.
- Data and artifact paths: `analytics/dashboards/distedge/`, `tests/dashboards/`,
  `$DATA_DIR/e2e/<run-id>/`.
- Execution path: Define the bundles, deploy, and run screenshot checks in both locales.
- Acceptance gates: An analyst can open "Why this fact?" from a canonical comparison value.
  Switching jurisdiction changes only the cited allocation and policy detail, with identical product
  IDs, row counts, and ranks. No chart ranks across comparison groups. Both locales render.
- Documentation target: `current/distedge-dashboards.md` listed in the
  [areas index](current.md#areas).

#### distedge-dashboards-implementation-audit

Market panels sit beside technical rankings, so a leak of policy or allocation into a rank would
mislead without any visible failure.

- Serves: `distedge-dashboards` -- [Distributed edge dashboards](../design/spec.md#distributed-edge-dashboards)
- Agent status: CLEAR
- Requires: `distedge-analytics-marts`, `distedge-comparison-dashboards`
- Human prerequisites: `review-microelectronics-samples`,
  `authorize-space-source-sampling`, `authorize-gdelt-collection`, `authorize-distedge-sources`
- Dependencies: The accepted task records of the group and the [implementation
  audit](../guide/planning-workflow.md#implementation-audits) checks.
- User-visible outcome: Rankings are shown to depend only on matched technical conditions. The
  audit record gives every check a result and every finding a disposition. The current-state page
  lists known limitations, and each scheduled finding is a plan task.
- Scope boundary: Focus: matched-condition grouping; band filters at edges; jurisdiction switches;
  missing values shown as missing; absence of any location or live spectrum surface; bilingual
  labels. Fixes only; new behavior becomes plan tasks.
- Data and artifact paths: `analytics/dbt/models/distedge/`, `analytics/dashboards/distedge/`,
  `tests/analytics/`, `tests/dashboards/`, `docs/impl/plan.md`, and the task record.
- Execution path: Rerun the group's acceptance commands, then work through the audit checks. Plant
  observations that differ in one condition, a range on a band edge, and a market with no cited
  entry.
- Acceptance gates: Mismatched conditions never share a ranking, and a market switch never changes
  a rank. Every finding has a severity, evidence, and a disposition, no `blocker` is accepted, and
  every fix starts from a failing regression test. `make ci` passes with the scheduled tasks in the
  plan.
- Documentation target: `current/distedge-dashboards.md` listed in the
  [areas index](current.md#areas).

### Supplier inquiries and response evidence -- `supplier-inquiries`

#### inquiry-contact-lists

Operators need a justified list of business channels for a specific request.

- Serves: `supplier-inquiries` -- [Supplier inquiries](../design/spec.md#supplier-inquiries)
- Agent status: CLEAR
- Dependencies: Approved-source fixtures with synthetic organizations, channels and relations.
- User-visible outcome: An operator can review matches for a product, company or topic and
  export selected contacts or just email addresses for an RFI, RFP or RFQ.
- Scope boundary: Versioned briefs, identity and topic resolution, cited channel observations,
  eligibility, ranking, deduplication, selection, suppression and private export. No live
  discovery, personal contacts, mailbox access or message delivery.
- Data and artifact paths: `contracts/core/`, `src/kn/inquiries/`, `tests/inquiries/` and
  `$DATA_DIR/inquiries/<run-id>/`.
- Execution path: Register contracts and use the existing source, identity, semantic and
  evidence layers. Exercise the CLI from brief through review and export with a fixed clock.
- Acceptance gates: Assert exact ordered results, reasons and citations across target and
  request types. Cover ambiguous aliases, regional filters, duplicate paths, shared inboxes,
  forms, stale evidence and empty lists. Changed selections invalidate approval. Recheck
  restrictions at export and verify zero prohibited addresses and zero outbound calls.
  `make ci` and the database integration tests pass.
- Documentation target: New `current/supplier-inquiries.md` in the [areas index](current.md#areas).

#### inquiry-response-evidence

Operators need to trace a supplier's answer to the exact question and terms it covers.

- Serves: `supplier-inquiries` -- [Supplier inquiries](../design/spec.md#supplier-inquiries)
- Agent status: CLEAR
- Requires: `inquiry-contact-lists`
- Dependencies: Synthetic replies and permissions only.
- User-visible outcome: Operators can record recipient outcomes, import sanitized answers,
  inspect revisions and review disputed or incomplete evidence.
- Scope boundary: Private prefetched packages, per-recipient events, suppression, conditional supply
  observations, rights, retention and replay. Exclude correspondence, awards and ordering.
- Data and artifact paths: `contracts/core/`, `src/kn/inquiries/`, `tests/inquiries/`,
  `tests/integration/` and `$DATA_DIR/inquiries/<run-id>/`.
- Execution path: Validate the reviewed package profile and rights before staging. Exercise
  CLI intake through identity resolution, claim selection and supply projections. Rebuild
  twice from permitted inputs and decisions.
- Acceptance gates: Match answers to the correct request revision and respondent. Test
  duplicate, corrected, conflicting and unmatched replies, missing quantities, expired prices,
  declines and silence. Verify opt-outs across inquiries, refusal before storage, redacted
  diagnostics and identical replay without restoring purged data. `make ci` and `make ci-local`
  pass.
- Documentation target: `current/supplier-inquiries.md` in the [areas index](current.md#areas).

#### supplier-inquiries-implementation-audit

Verify the full path from a brief to a rights-filtered answer before integrated backfill.

- Serves: `supplier-inquiries` -- [Supplier inquiries](../design/spec.md#supplier-inquiries)
- Agent status: CLEAR
- Requires: `inquiry-response-evidence`
- Dependencies: Both task records and the [audit checks](../guide/planning-workflow.md#implementation-audits).
- User-visible outcome: Reproducible contact lists and response lineage with documented limits.
- Scope boundary: CLI, access controls, contracts, evidence, supply and recovery. No live contact.
- Data and artifact paths: `src/kn/`, `tests/`, `$DATA_DIR/inquiries/<run-id>/` and the task record.
- Execution path: Repeat both fixture suites through the CLI. Withdraw rights between review
  and export, then restore with a suppressed address and a restricted quote.
- Acceptance gates: All six audit checks have evidence. No blocked channel or private value
  reaches an unauthorized reader. Every finding has a disposition, no blocker remains and
  fixes start with failing regressions. `make ci` and the database integration tests pass.
- Documentation target: `current/supplier-inquiries.md` in the [areas index](current.md#areas).

### Acquisition with accounts -- `account-acquisition`

#### source-auth-profiles

Distributor APIs need API keys and OAuth 2.0 client credentials, but the engine sends only a
Bearer token.

- Serves: `ingestion-engine` -- [Ingestion engine](../design/spec.md#ingestion-engine)
- Agent status: CLEAR
- Dependencies: The [acquisition design](current/ingestion-engine.md#acquisition-design) and
  the shipped [HTTP acquisition](current/ingestion-engine.md#http-acquisition) controls.
- User-visible outcome: A crawler configuration declares an auth profile: `bearer`, `api_key` in
  a named header or query parameter, or `oauth2_client_credentials` with an allowlisted token
  endpoint. Credentials are named by environment alias. `auth_env` stays valid as `bearer`.
- Scope boundary: Engine and configuration schema only; no source-specific code. Website login
  and cookie sessions belong to `source-login-profiles`. No refresh-token or user-consent grants.
  No new dependency: the token request uses the engine's own vetted transport.
- Data and artifact paths: `src/kn/engine/http/`, `src/kn/sources/config/crawler.schema.json`,
  `docs/guide/templates/source-crawler-config.yaml`, `tests/engine/`.
- Execution path: Under the [TDD growth rule](../design/spec.md#ingestion-engine), extend a
  synthetic source with each profile against a local test server.
- Acceptance gates: Fixtures cover a key in a header and a key in the query, a token grant, an
  expired token refreshed once on `401`, and a second `401` failing as `auth_failed`. A token
  endpoint off the allowlist is refused, and the token request counts against the budget. The
  WARC, logs, and errors hold no key, secret, or token, and a token response is never archived.
  A replay makes no auth request. `make ci` passes.
- Documentation target: [Ingestion engine](current/ingestion-engine.md#http-acquisition).

#### source-login-profiles

Account-gated vendor content needs automated login with the owner's account, and the engine
disables cookies.

- Serves: `ingestion-engine` -- [Ingestion engine](../design/spec.md#ingestion-engine)
- Agent status: CLEAR
- Requires: `source-auth-profiles`
- Dependencies: The [acquisition design](current/ingestion-engine.md#acquisition-design) and
  the [source safety rules](../design/spec.md#source-safety-and-data-rights) on login.
- User-visible outcome: A crawler configuration declares a `form_login` profile, or a
  `session_import` profile for logins that need JavaScript, MFA, or single sign-on. Configuration
  validation refuses either profile unless the rights block names the dossier's finding on
  automated access and the approval names the account.
- Scope boundary: The engine, the configuration schema, and the crawler template. No captcha,
  MFA, or consent solving; no browser automation; no shared or purchased accounts. Cookies are
  sent only to the profile's allowlisted hosts.
- Data and artifact paths: `src/kn/engine/http/`, `src/kn/sources/config/`,
  `docs/guide/templates/source-crawler-config.yaml`, `tests/engine/`.
- Execution path: Under the [TDD growth rule](../design/spec.md#ingestion-engine), build a local
  test server with a login form, a CSRF token, an expiring session, and a challenge page.
- Acceptance gates: A login with a CSRF token succeeds and its data pages load. A wrong password
  ends `auth_failed` with no retry. A mid-run expiry logs in once more and continues, and a
  second expiry ends `auth_failed`. A captcha or MFA page ends `auth_failed` with a reason that
  asks for a session import. An expired imported session ends `auth_failed`. Login requests
  count against the budget. No credential, cookie, or login body appears in the WARC, logs, or
  errors. Replay makes no login request. A login profile without the rights finding and the
  account approval fails validation. `make ci` passes.
- Documentation target: [Ingestion engine](current/ingestion-engine.md#http-acquisition).

#### account-acquisition-implementation-audit

A leaked credential or an unbounded login would repeat in every source that uses an account.

- Serves: `ingestion-engine` -- [Ingestion engine](../design/spec.md#ingestion-engine)
- Agent status: CLEAR
- Requires: `source-acquisition-implementation-audit`, `source-auth-profiles`,
  `source-login-profiles`
- Dependencies: The accepted task records of the group and the
  [implementation audit](../guide/planning-workflow.md#implementation-audits) checks. No real
  account is needed.
- User-visible outcome: Crawlers with an account extend verified controls. The audit record gives every
  check a result and every finding a disposition. The current-state pages list known limitations,
  and each scheduled finding is a plan task.
- Scope boundary: Focus: credentials, cookies and login bodies kept out of archives, logs and
  errors; token, login and page requests counted against the budget; allowlists on every request
  path; replay without requests. Fixes only; new behavior becomes plan tasks.
- Data and artifact paths: `src/kn/engine/`, `src/kn/sources/`, `tests/engine/`, `tests/sources/`,
  `docs/impl/plan.md`, and the task record.
- Execution path: Rerun the group's acceptance commands, then work through the audit checks. Run one
  synthetic source that combines a login, keyed `POST` requests and HTML pages. Plant a secret in a
  redirect and in an error body, and a token endpoint off the allowlist.
- Acceptance gates: No planted secret reaches an archive, a log or an error. Every planted request
  outside the rules is refused. A replay makes no request and gives the same outcomes. Every finding
  has a severity, evidence, and a disposition, no `blocker` is accepted, and every fix starts from a
  failing regression test. `make ci` passes with the scheduled tasks in the plan.
- Documentation target: [Ingestion engine](current/ingestion-engine.md).

### Distributor and restricted vendor crawlers -- `supply-crawlers`

Sources that need an account, a saved page or a decision about restricted content wait here until
the owner accepts the [MVP](../design/spec.md#microelectronics-mvp). Each one gets its own crawler,
tuned against real samples with the owner. The channels and fields come from the
[coverage matrix](current/part-supply-model.md#studied-channels). Crawlers follow the
[onboarding workflow](../guide/source-onboarding.md) and the
[source safety rules](../design/spec.md#source-safety-and-data-rights). The owner supplies what an
agent cannot: accounts, terms accepted at sign-up, pages the agent's network cannot reach, and
judgment on sample output. All crawlers share the
[acquisition path](current/ingestion-engine.md#acquisition-design), with standalone `parsel`
selectors for HTML.

#### provide-supply-source-access

Distributor APIs need the owner's accounts, and some vendor pages do not answer the agent's
network, although they open in the owner's browser.

- Serves: `part-supply-model` -- [Part and supply model](../design/spec.md#part-and-supply-model)
- Lane: HUMAN
- Agent status: HUMAN-GATED
- Requires: `review-microelectronics-mvp`
- Dependencies: An agent prepares the account list, the environment alias names, and the list of
  pages to save. The list holds terms pages and one sample product page per vendor that the
  [coverage study](current/part-supply-model.md#known-limitations) could not read: ST
  (`www.st.com` timed out), Mouser API terms (timed out), Infineon terms and a PSOC 6 part page
  (script-rendered or HTTP 404), the NXP ordering and parametric tables (script-rendered), and the
  Melexis terms and one sensor page (bot check, [record
  0231](records/0231-microelectronics-elt-microelectronics-source-terms-review.md), D-7).
- User-visible outcome: Developer accounts for the DigiKey Product Information v4, Mouser Search,
  and Nexar APIs, and website accounts for vendors with account-gated content (for example NXP
  documents marked "Account Required"), as the owner chooses. Credentials sit under environment
  aliases in each machine's `.env`. Owner-saved copies of the listed pages, with URL and save time, under
  `$DATA_DIR/microelectronics/owner-captures/`.
- Scope boundary: Accounts and saved pages only. No credentials in Git, logs, or fixtures. A page
  behind a paywall or captcha is not saved. A source without an account keeps its blocker.
- Data and artifact paths: `.env` (not tracked), `$DATA_DIR/microelectronics/owner-captures/`, and
  the task record.
- Execution path: The owner signs up where they choose and saves the listed pages from the browser.
  The agent records which aliases and pages exist, without their values.
- Acceptance gates: Each distributor has an account alias or a recorded decision not to open one.
  Each listed page is saved or recorded as unavailable.
- Documentation target: [Part and supply model](current/part-supply-model.md).

#### supply-source-terms-dossiers

Crawlers for supply sources need terms read in full before any sample is fetched.

- Serves: `part-supply-model` -- [Part and supply model](../design/spec.md#part-and-supply-model)
- Agent status: CLEAR
- Research: yes
- Requires: `provide-supply-source-access`
- Human prerequisites: `review-microelectronics-samples`,
  `review-microelectronics-mvp`, `provide-supply-source-access`
- Dependencies: The [coverage licence findings](current/part-supply-model.md#licence-findings), the
  owner-saved pages and account terms, and the accepted
  [dossier](current/microelectronics-domain.md#source-dossiers) for the same vendor.
- User-visible outcome: A terms dossier for each of DigiKey, Mouser, Nexar, STMicroelectronics,
  Infineon, Melexis, and the account-gated NXP content. Each records the permitted route (API, permitted
  HTML, automated login, owner-assisted capture, curated only, or none), whether the account
  terms permit automated access, rate limits, caching and retention, redistribution, export
  policy, and a proposed request budget. Catalogue state `investigating`.
- Scope boundary: Documentation only; no data endpoints are called. Owner-saved pages are read as
  data.
- Data and artifact paths: `domains/microelectronics/sources/dossiers/`,
  `contracts/core/supply/coverage.yaml` licence blocks, and the task record.
- Execution path: Follow the dossier template. Extend an existing vendor dossier with its product
  page and API terms rather than writing a second one. Update each channel's licence block in the
  matrix.
- Acceptance gates: Each source has a dossier or a recorded blocker, and no matrix licence stays
  `not_read` without one. The quotations of the ST and Mouser terms in the
  [vendor search dossier](../../domains/microelectronics/sources/dossiers/vendor-search.md) are
  confirmed or corrected, with the vendor rules of the search page. For each vendor API the dossier
  says if results may be shown live next to those of other vendors without storage. Terms that
  forbid storage route the source to curated observations or rejection, which is a valid negative
  result.
- Documentation target: [Part and supply model](current/part-supply-model.md#licence-findings).

#### authorize-supply-crawler-sampling

Bounded sampling of each supply source needs the owner's decision.

- Serves: `part-supply-model` -- [Part and supply model](../design/spec.md#part-and-supply-model)
- Lane: HUMAN
- Agent status: HUMAN-GATED
- Requires: `supply-source-terms-dossiers`
- Dependencies: The dossiers. An agent proposes for each source a route, an MPN list from the
  watchlist families, a request budget, and a retention period.
- User-visible outcome: A recorded decision per source: route, MPN scope, budget, and retention,
  or a rejection with its reason. Catalogue state `sampling_authorized` where approved.
- Scope boundary: Bounded sampling only, not scheduled collection.
- Data and artifact paths: `domains/microelectronics/sources/dossiers/`, and the task record.
- Execution path: The owner reviews each dossier and approves, narrows, or rejects it.
- Acceptance gates: Each of the six routes has a decision.
- Documentation target: [Part and supply model](current/part-supply-model.md).

#### supply-crawler-digikey

Watchlist parts need DigiKey identity, packaging variants, and offers within the API agreement.

- Serves: `part-supply-model` -- [Part and supply model](../design/spec.md#part-and-supply-model)
- Agent status: CLEAR
- Requires: `account-acquisition-implementation-audit`, `authorize-supply-crawler-sampling`
- Human prerequisites: `review-microelectronics-samples`,
  `review-microelectronics-mvp`, `provide-supply-source-access`, `authorize-supply-crawler-sampling`
- Dependencies: The DigiKey dossier and sampling decision, and the OAuth credentials under their
  alias. The matrix classifies 86 documented Product Information v4 fields.
- User-visible outcome: Authorized MPNs load as manufacturer parts, orderable variants, and offers
  with the source's identifiers, documents as link-and-hash references, and a review report.
- Scope boundary: The authorized MPN list only. Section 5.1(e) forbids building a database from
  DigiKey data, so only what the dossier and approval permit is stored. No price or stock history
  without DigiKey's written permission. No site scraping.
- Data and artifact paths: `domains/microelectronics/sources/digikey_product_information.yaml`,
  `src/kn/domains/microelectronics/digikey.py`, `tests/fixtures/microelectronics/digikey/`.
- Execution path: Onboarding steps 3-4: bounded sample, investigation report, configuration,
  parser, sanitized fixtures, and failing tests first. Use the `oauth2_client_credentials` auth
  profile and a keyed request template over the MPN list. Rate limits, `429` with `Retry-After`,
  and the schema fingerprint go through the general engine.
- Acceptance gates: Fixtures cover an MPN with two packaging variants counted as one part, a price
  break table, an unknown MPN, an expired token, `429`, and schema drift. A rerun creates no
  duplicates. Replay reproduces the sample. All earlier suites pass. A rejected route closes in the
  [closed-research register](future-research.md).
- Documentation target: [Part and supply model](current/part-supply-model.md).

#### tune-supply-crawler-digikey

The DigiKey crawler is trusted only after the owner checks its sample output.

- Serves: `part-supply-model` -- [Part and supply model](../design/spec.md#part-and-supply-model)
- Lane: HUMAN
- Agent status: BLOCKED BY HUMAN
- Requires: `supply-crawler-digikey`
- Dependencies: The investigation and review reports. An agent walks the owner through them and
  applies each correction.
- User-visible outcome: The owner compares sample parts with DigiKey's own pages and marks wrong,
  missing, or unwanted fields. Every correction has a regression fixture. A replay shows no open
  correction.
- Scope boundary: Mapping, units, conditions, packaging variants, price breaks, exclusions, error
  handling, budget, and a proposed schedule. Not enablement.
- Data and artifact paths: The source's configuration and fixtures, and the task record.
- Execution path: Review, correct test-first, replay the archived sample, and repeat until the
  owner signs off.
- Acceptance gates: The owner's sign-off names the reviewed run. Replay from the archive
  reproduces the reviewed output.
- Documentation target: [Part and supply model](current/part-supply-model.md).

#### supply-crawler-mouser

Mouser offers and compliance fields need their own crawler.

- Serves: `part-supply-model` -- [Part and supply model](../design/spec.md#part-and-supply-model)
- Agent status: CLEAR
- Requires: `account-acquisition-implementation-audit`, `authorize-supply-crawler-sampling`
- Human prerequisites: `review-microelectronics-samples`,
  `review-microelectronics-mvp`, `provide-supply-source-access`, `authorize-supply-crawler-sampling`
- Dependencies: The meaning of the undocumented fields `RTM`, `IPCCode`, `AttributeCost` and
  `ActualMfrName` in the sample. The Mouser dossier, sampling decision, and API key alias. The
  matrix classifies 53 Search API V2 fields; `RTM`, `IPCCode`, `AttributeCost`, and `ActualMfrName`
  are undocumented.
- User-visible outcome: Authorized MPNs load with Mouser offers, price breaks, lead time, and
  compliance fields, and a review report that shows what the undocumented fields hold.
- Scope boundary: The Search API within its terms and budget. No site scraping.
- Data and artifact paths: `domains/microelectronics/sources/mouser_search.yaml`,
  `src/kn/domains/microelectronics/mouser.py`, `tests/fixtures/microelectronics/mouser/`.
- Execution path: Onboarding steps 3-4 as for DigiKey, with the `api_key` query profile and a
  keyed `POST` search template.
- Acceptance gates: Fixtures cover a multi-break price list, missing stock, an unknown MPN, a
  rejected key, `429`, and schema drift. An undocumented field stays raw-only until the sample
  shows its meaning. A rerun creates no duplicates, and all earlier suites pass.
- Documentation target: [Part and supply model](current/part-supply-model.md).

#### tune-supply-crawler-mouser

The Mouser crawler is trusted only after the owner checks its sample output.

- Serves: `part-supply-model` -- [Part and supply model](../design/spec.md#part-and-supply-model)
- Lane: HUMAN
- Agent status: BLOCKED BY HUMAN
- Requires: `supply-crawler-mouser`
- Dependencies: The investigation and review reports. An agent walks the owner through them and
  applies each correction.
- User-visible outcome: The owner compares sample parts with Mouser's own pages, including the
  undocumented fields. Every correction has a regression fixture. A replay shows no open
  correction.
- Scope boundary: Mapping, units, compliance values, price breaks, exclusions, error handling,
  budget, and a proposed schedule. Not enablement.
- Data and artifact paths: The source's configuration and fixtures, and the task record.
- Execution path: Review, correct test-first, replay the archived sample, and repeat until the
  owner signs off.
- Acceptance gates: The owner's sign-off names the reviewed run. Replay from the archive
  reproduces the reviewed output.
- Documentation target: [Part and supply model](current/part-supply-model.md).

#### supply-crawler-nexar

Multi-distributor offers come from Nexar only within its 24-hour storage limit.

- Serves: `part-supply-model` -- [Part and supply model](../design/spec.md#part-and-supply-model)
- Agent status: CLEAR
- Requires: `account-acquisition-implementation-audit`, `authorize-supply-crawler-sampling`
- Human prerequisites: `review-microelectronics-samples`,
  `review-microelectronics-mvp`, `provide-supply-source-access`, `authorize-supply-crawler-sampling`
- Dependencies: The introspected type list, which also classifies the document, image, CAD and
  description types. The Nexar dossier, sampling decision, and account alias. Nexar's terms limit
  storage to 24 hours (1.2(vi)) and forbid price or inventory trends (1.6).
- User-visible outcome: Authorized MPNs load as current offers per seller with an expiry. The
  GraphQL schema read by introspection classifies the remaining document, image, CAD, and
  description types in the matrix.
- Scope boundary: Current offers only; no history. Raw retention follows the 24-hour limit through
  `kn.licensePolicy`. Datasheets and images stay links to Octopart.
- Data and artifact paths: `domains/microelectronics/sources/nexar_supply.yaml`,
  `src/kn/domains/microelectronics/nexar.py`, `tests/fixtures/microelectronics/nexar/`.
- Execution path: Onboarding steps 3-4 with the `oauth2_client_credentials` profile, a keyed
  GraphQL `POST` template, the plan's part limit, and schema fingerprinting from introspection.
- Acceptance gates: Fixtures cover an expired offer, a seller with no stock, the plan's part limit,
  and schema drift. Data older than the limit is purged and never forms a time series. All earlier
  suites pass.
- Documentation target: [Part and supply model](current/part-supply-model.md).

#### tune-supply-crawler-nexar

The Nexar crawler is trusted only after the owner checks its sample output.

- Serves: `part-supply-model` -- [Part and supply model](../design/spec.md#part-and-supply-model)
- Lane: HUMAN
- Agent status: BLOCKED BY HUMAN
- Requires: `supply-crawler-nexar`
- Dependencies: The investigation and review reports. An agent walks the owner through them and
  applies each correction.
- User-visible outcome: The owner compares sample offers with Octopart and checks the seller,
  expiry, and retention behavior. Every correction has a regression fixture. A replay shows no
  open correction.
- Scope boundary: Mapping, seller identity, expiry, retention, exclusions, error handling, budget,
  and a proposed schedule. Not enablement.
- Data and artifact paths: The source's configuration and fixtures, and the task record.
- Execution path: Review, correct test-first, replay the archived sample, and repeat until the
  owner signs off.
- Acceptance gates: The owner's sign-off names the reviewed run. Replay from the archive
  reproduces the reviewed output within the retention limit.
- Documentation target: [Part and supply model](current/part-supply-model.md).

#### supply-crawler-nxp-captures

NXP renders its ordering and parametric tables by script and puts some documents behind an account, so
the static pages leave gaps.

- Serves: `microelectronics-elt` -- [Microelectronics ELT](../design/spec.md#microelectronics-elt)
- Agent status: CLEAR
- Research: yes
- Requires: `microelectronics-elt-implementation-audit`, `account-acquisition-implementation-audit`,
  `authorize-supply-crawler-sampling`
- Human prerequisites: `review-microelectronics-samples`,
  `review-microelectronics-mvp`, `provide-supply-source-access`, `authorize-supply-crawler-sampling`
- Dependencies: The NXP dossier with its account terms, the sampling decision, and the pages that the
  owner saved.
- User-visible outcome: The ordering and parametric tables of the authorized NXP families load from owner
  captures, and account-gated documents load where the decision permits it.
- Scope boundary: Owner captures, and a login profile where the dossier and the approval permit one.
  Documents stay link-and-hash references unless the decision permits retention. No browser automation.
- Data and artifact paths: `domains/microelectronics/sources/nxp_product_pages.yaml`,
  `src/kn/domains/microelectronics/nxp.py`, `tests/fixtures/microelectronics/nxp/`.
- Execution path: Onboarding steps 3-4 on the owner-capture package, with the parser of the static pages
  extended by the table templates.
- Acceptance gates: Fixtures cover an ordering table, a parametric table, and an owner capture outside
  the allowlist. A captured table and the static page of one part join to one part. All earlier suites
  pass. A route that the terms forbid closes in the [closed-research register](future-research.md).
- Documentation target: [Part and supply model](current/part-supply-model.md).

#### tune-supply-crawler-nxp-captures

The NXP table parsers are trusted only after the owner checks their sample output.

- Serves: `microelectronics-elt` -- [Microelectronics ELT](../design/spec.md#microelectronics-elt)
- Lane: HUMAN
- Agent status: BLOCKED BY HUMAN
- Requires: `supply-crawler-nxp-captures`
- Dependencies: The investigation and review reports. An agent walks the owner through them and
  applies each correction.
- User-visible outcome: The owner compares sample parts with NXP's pages in the browser,
  including the script-rendered ordering tables, and supplies any missing captures. Every
  correction has a regression fixture. A replay shows no open correction.
- Scope boundary: Page variants, mapping, units, exclusions, capture coverage, error handling,
  budget, and a proposed schedule. Not enablement.
- Data and artifact paths: The source's configuration and fixtures, and the task record.
- Execution path: Review, correct test-first, replay the archived sample, and repeat until the
  owner signs off.
- Acceptance gates: The owner's sign-off names the reviewed run. Replay from the archive
  reproduces the reviewed output.
- Documentation target: [Part and supply model](current/part-supply-model.md).

#### supply-crawler-st

STMicroelectronics pages do not answer the agent's network, so its crawler relies on owner
captures until a network route works.

- Serves: `microelectronics-elt` -- [Microelectronics ELT](../design/spec.md#microelectronics-elt)
- Agent status: CLEAR
- Research: yes
- Requires: `source-acquisition-implementation-audit`, `authorize-supply-crawler-sampling`
- Human prerequisites: `review-microelectronics-samples`,
  `review-microelectronics-mvp`, `provide-supply-source-access`, `authorize-supply-crawler-sampling`
- Dependencies: The ST dossier and sampling decision, read from the owner-saved terms page. The
  owner's saved STM32U5 product pages.
- User-visible outcome: The authorized STM32U5 parts load with order codes, packages, marketing
  status, quality and compliance fields, and documents, from owner captures or a permitted network
  route. The ST channel in the matrix moves from `blocked` to classified fields.
- Scope boundary: Owner captures and any route the dossier permits. The crawler records whether a
  network route answers, but it never retries around a block. No browser automation.
- Data and artifact paths: `domains/microelectronics/sources/st_product_pages.yaml`,
  `src/kn/domains/microelectronics/st.py`, `tests/fixtures/microelectronics/st/`.
- Execution path: Onboarding steps 3-4 on the owner-capture package, with the same `parsel`
  parser that a permitted network route would use. Classify the ST natives in the matrix.
- Acceptance gates: Fixtures cover two page templates, a part with several order codes, and a
  capture with a missing manifest entry. A network timeout maps to `transient_network` within the
  retry budget. All earlier suites pass. If no route is permitted, the source closes in the
  [closed-research register](future-research.md) and its parts enter through
  `microelectronics-curated-datasheets`.
- Documentation target: [Part and supply model](current/part-supply-model.md).

#### tune-supply-crawler-st

The ST crawler is trusted only after the owner checks its sample output.

- Serves: `microelectronics-elt` -- [Microelectronics ELT](../design/spec.md#microelectronics-elt)
- Lane: HUMAN
- Agent status: BLOCKED BY HUMAN
- Requires: `supply-crawler-st`
- Dependencies: The investigation and review reports. An agent walks the owner through them and
  applies each correction.
- User-visible outcome: The owner compares sample parts with ST's pages in the browser, saves any
  page variant the sample missed, and marks wrong, missing, or unwanted fields. Every correction
  has a regression fixture. A replay shows no open correction.
- Scope boundary: Page variants, capture coverage, mapping, units, exclusions, error handling, and
  the capture refresh routine. Not enablement.
- Data and artifact paths: The source's configuration and fixtures, the owner-capture package, and
  the task record.
- Execution path: Review, correct test-first, replay the archived captures, and repeat until the
  owner signs off.
- Acceptance gates: The owner's sign-off names the reviewed run. Replay from the archive
  reproduces the reviewed output.
- Documentation target: [Part and supply model](current/part-supply-model.md).

#### supply-crawler-infineon

Infineon part pages render their body by script, so its crawler starts from owner captures.

- Serves: `microelectronics-elt` -- [Microelectronics ELT](../design/spec.md#microelectronics-elt)
- Agent status: CLEAR
- Research: yes
- Requires: `source-acquisition-implementation-audit`, `authorize-supply-crawler-sampling`
- Human prerequisites: `review-microelectronics-samples`,
  `review-microelectronics-mvp`, `provide-supply-source-access`, `authorize-supply-crawler-sampling`
- Dependencies: The Infineon dossier and sampling decision, read from the owner-saved terms page.
  The owner's saved PSOC 6 part pages.
- User-visible outcome: The authorized PSOC 6 and XENSIV parts load with OPN, package, status,
  parameters, compliance fields, and documents. The Infineon channel in the matrix moves from
  `blocked` to classified fields.
- Scope boundary: Owner captures and any data export or API that the dossier finds and permits.
  No browser automation.
- Data and artifact paths: `domains/microelectronics/sources/infineon_product_pages.yaml`,
  `src/kn/domains/microelectronics/infineon.py`, `tests/fixtures/microelectronics/infineon/`.
- Execution path: Onboarding steps 3-4 on the owner-capture package or the permitted export, with
  `parsel` selectors for saved pages. Classify the Infineon natives in the matrix.
- Acceptance gates: Fixtures cover a part page, a family page, a moved URL that answers HTTP 404,
  and schema drift. All earlier suites pass. If no route is permitted, the source closes in the
  [closed-research register](future-research.md) and its parts enter through
  `microelectronics-curated-datasheets`.
- Documentation target: [Part and supply model](current/part-supply-model.md).

#### tune-supply-crawler-infineon

The Infineon crawler is trusted only after the owner checks its sample output.

- Serves: `microelectronics-elt` -- [Microelectronics ELT](../design/spec.md#microelectronics-elt)
- Lane: HUMAN
- Agent status: BLOCKED BY HUMAN
- Requires: `supply-crawler-infineon`
- Dependencies: The investigation and review reports. An agent walks the owner through them and
  applies each correction.
- User-visible outcome: The owner compares sample parts with Infineon's pages in the browser,
  saves any page variant the sample missed, and marks wrong, missing, or unwanted fields. Every
  correction has a regression fixture. A replay shows no open correction.
- Scope boundary: Page variants, capture coverage, mapping, units, exclusions, error handling, and
  the capture refresh routine. Not enablement.
- Data and artifact paths: The source's configuration and fixtures, the owner-capture package, and
  the task record.
- Execution path: Review, correct test-first, replay the archived captures, and repeat until the
  owner signs off.
- Acceptance gates: The owner's sign-off names the reviewed run. Replay from the archive
  reproduces the reviewed output.
- Documentation target: [Part and supply model](current/part-supply-model.md).

#### supply-crawlers-implementation-audit

Crawler behavior is hard to change once collected supply data and its licence limits depend on it.

- Serves: `part-supply-model` -- [Part and supply model](../design/spec.md#part-and-supply-model)
- Agent status: CLEAR
- Requires: `tune-supply-crawler-digikey`, `tune-supply-crawler-mouser`,
  `tune-supply-crawler-nexar`, `tune-supply-crawler-nxp-captures`, `tune-supply-crawler-st`,
  `tune-supply-crawler-infineon`
- Human prerequisites: `review-microelectronics-samples`,
  `review-microelectronics-mvp`, `provide-supply-source-access`,
  `authorize-supply-crawler-sampling`, `tune-supply-crawler-digikey`, `tune-supply-crawler-mouser`,
  `tune-supply-crawler-nexar`, `tune-supply-crawler-nxp-captures`, `tune-supply-crawler-st`,
  `tune-supply-crawler-infineon`
- Dependencies: The accepted task records of the group, the owner sign-offs, and the
  [implementation audit](../guide/planning-workflow.md#implementation-audits) checks.
- User-visible outcome: Every supply crawler is robust and within its terms. The audit record gives
  every check a result and every finding a disposition, and each scheduled finding is a plan task.
- Scope boundary: Focus: one MPN from two manufacturers, packaging variants, price breaks, offer
  expiry and retention limits, schema drift, page template changes, owner-capture provenance and
  allowlists, error codes and retry classes, request budgets, and replay. Fixes only; new behavior
  becomes plan tasks.
- Data and artifact paths: `domains/microelectronics/sources/`, `src/kn/domains/microelectronics/`,
  `tests/fixtures/microelectronics/`, `docs/impl/plan.md`, and the task record.
- Execution path: Rerun the group's acceptance commands and every source suite, then work through
  the audit checks.
- Acceptance gates: No source stores data beyond its terms. Every crawler maps its matrix channel
  without unclassified natives. Every finding has a severity, evidence, and a disposition, no
  `blocker` is accepted, and every fix starts from a failing regression test. `make ci` passes
  with the scheduled tasks in the plan.
- Documentation target: [Part and supply model](current/part-supply-model.md).

#### approve-supply-crawler-enablement

Scheduled collection from the supply crawlers needs maintainer approval after review.

- Serves: `part-supply-model` -- [Part and supply model](../design/spec.md#part-and-supply-model)
- Lane: HUMAN
- Agent status: HUMAN-GATED
- Requires: `supply-crawlers-implementation-audit`
- Dependencies: The investigation reports, owner sign-offs, passing fixtures, and the crawler
  configurations. An agent prepares the approval checklist.
- User-visible outcome: Approval references recorded in each crawler configuration, and catalogue
  state `approved`.
- Scope boundary: Licence, rate, permission, retention, and redistribution sign-off per source.
  Owner-capture sources get a refresh routine instead of a cron schedule.
- Data and artifact paths: `domains/microelectronics/sources/`, and the task record.
- Execution path: The maintainer reviews each checklist. The agent records the approvals, and
  `kn source validate` confirms them.
- Acceptance gates: Every enabled source validates with an approval reference. A rejected source
  stays disabled.
- Documentation target: [Part and supply model](current/part-supply-model.md).

### Integrated model and backfill -- `model-baseline`

#### internal-surrogate-evaluation

Whether internal serial surrogates or range partitions pay for themselves on KN's real tables is
unmeasured. The first measurements used temporary tables without WAL, concurrency, or full conflict
checks.

- Serves: `data-contracts` -- [Data contracts](../design/spec.md#data-contracts)
- Agent status: RUN NEEDED
- Host: STRONG
- Execution stage: MODEL
- Research: yes
- Dependencies: [Record 0124](records/0124-adhoc-compact-key-study.md): surrogates saved about 6
  percent of combined bytes on synthetic keys, and day-bucketed keys inserted 5.6 times faster than
  random ones under memory pressure. A local scale load with a recorded resource limit.
- User-visible outcome: A per-table decision, from measured fan-out and volume, on internal
  `bigint` surrogates, on range partitions for layout T tables, and on moving repeated digests to a
  dictionary table or onto the run row.
- Scope boundary: A surrogate stays inside one contract, and never appears in exports, journals,
  packages, dbt sources or rebuild comparisons; cross-contract references keep KN IDs. Partitions
  follow the identifier design's rules. Covers the set-based writes a surrogate needs and the
  round-trip share of `write_row`. Production changes only follow for tables that pass the gate.
- Data and artifact paths: `tests/performance/`, `$DATA_DIR/perf-keys/<run-id>/` and the task
  record.
- Execution path: Load representative fixtures scaled to at least 10 million claims and their
  dependent rows into logged tables, with conflict checks on and two concurrent writers. Record
  references per parent, WAL bytes, CPU, and warm and cold cache timings. Over at least five
  alternating paired runs, compare per table family:
  - the plain layout;
  - surrogates;
  - monthly range partitions for layout T tables.

  Report as the [comparison protocol](../design/core-efficiency.md) describes.
- Acceptance gates: A table family qualifies only if a change cuts its heap and index bytes, or its
  load CPU, by at least 25 percent. Load CPU and WAL may regress by at most 5 percent, and
  natural-key reads must stay within 5 percent at p95. A qualifying family gets an implementation
  task before `development-model-baseline`, added to its `Requires`. Otherwise close negative in the
  [closed-research register](future-research.md) with the measured ratios and the volume that would
  reopen it.
- Documentation target: [Data contracts](current/data-contracts.md) and the task record.

#### development-model-baseline

Release evaluation needs one integrated rebuild and backfill across the complete registry.

- Serves: `data-contracts` -- [Data contracts](../design/spec.md#data-contracts)
- Agent status: CLEAR
- Execution stage: MODEL
- Requires: `data-integrity-implementation-audit`, `internal-surrogate-evaluation`,
  `space-elt-implementation-audit`, `space-programs-implementation-audit`,
  `gdelt-elt-implementation-audit`, `microelectronics-elt-implementation-audit`,
  `microelectronics-context-implementation-audit`, `roboai-elt-implementation-audit`,
  `distedge-elt-implementation-audit`, `supplier-inquiries-implementation-audit`
- Human prerequisites: `review-microelectronics-samples`,
  `authorize-space-source-sampling`, `authorize-gdelt-collection`, `authorize-roboai-sources`,
  `authorize-distedge-sources`
- Dependencies: The [contract workflow](../guide/schema-first-development.md), registered
  core/domain contracts, reviewed seeds and deterministic fixture data. No live source is needed.
  [Record 0030](records/0030-data-contracts-development-model-baseline.md) prepares the
  [registered-subset check](current/data-contracts/model-baseline.md); `model-baseline-coverage`
  completes its fixtures and cross-owner checks, so this task only verifies.
- User-visible outcome: One compiled development baseline contains the identity, evidence, human
  verification, supply/measurement, inquiry, source/run, exchange and five domain models together.
  Runtime tasks can use these definitions without introducing another interpretation of a key,
  timestamp, unit, missing reason or review scope.
- Scope boundary: Cross-contract compatibility, common traits and field IDs, constraints, seed
  references, permissions, rebuild/backfill and fixture round trips. This is a development
  checkpoint, not the release freeze or a promise that no future additive fields will be needed.
- Data and artifact paths: `contracts/`, `src/kn/contracts/resources/`, `generated/contracts/`,
  `src/kn/db/`, `tests/integration/`, `$DATA_DIR/model-baseline/<run-id>/`.
- Execution path: Compile the complete registry, load representative fixtures for every model,
  rebuild twice, and compare identifiers, values, review metadata and all contract markers.
  The registered-subset run alone does not satisfy this checkpoint. A defect in one owner's model is
  fixed in that owner's contract with its own regression.
- Acceptance gates: Every registered contract compiles and rebuilds as one set. IDs and references,
  typed measurements, multilingual text, verification targets, cursors and exchange keys agree
  across owners. The real SATCOM fixture remains lossless. Two rebuilds preserve deterministic
  model data and human decision provenance; no live fetch or runtime engine is required. Review
  the generated diff as one baseline. Record recovery inputs, the development database backfill
  and post-rebuild verification in the checkpoint record. `make ci` and `make ci-local` pass.
  Existing snapshot-shaped SATCOM tables and new canonical tables have explicit ownership and
  non-colliding names/field IDs; original source fields are not silently reinterpreted.
- Documentation target: [Data contracts](current/data-contracts.md).

#### model-baseline-implementation-audit

Later engines and counterpart adapters will depend on the shared model boundaries and keys.

- Serves: `data-contracts` -- [Data contracts](../design/spec.md#data-contracts)
- Agent status: CLEAR
- Requires: `development-model-baseline`
- Human prerequisites: `review-microelectronics-samples`,
  `authorize-space-source-sampling`, `authorize-gdelt-collection`, `authorize-roboai-sources`,
  `authorize-distedge-sources`
- Dependencies: The model task records and [implementation audit](../guide/planning-workflow.md#implementation-audits)
  checks. No live pipeline or owner access is needed.
- User-visible outcome: The integrated model has a documented result for every audit check and
  a disposition for every finding before release migration work.
- Scope boundary: Keys and versions, cross-model references, shared verification and measurement
  traits, source/run and exchange state, source preservation, extension points, any adopted
  surrogates or partitions, and rebuild replay. Fix in-scope defects; new capabilities follow the
  planning workflow.
- Data and artifact paths: `contracts/`, `src/kn/`, `tests/integration/`, and the task record.
- Execution path: Rerun model acceptance fixtures, plant mismatched references/traits, a changed
  review target, a missing unit/condition, a surrogate in an export and a replay interruption, then
  complete the six checks.
- Acceptance gates: Every finding has severity, evidence and disposition. No blocker is accepted;
  fixes start with a failing regression. Extensions cannot silently redefine stable field IDs. The
  record gives the decision on surrogates and partitions for each table family, with the first and
  last bounds checked where partitions are adopted. `make ci` and the applicable integration checks
  pass.
- Documentation target: [Data contracts](current/data-contracts.md).

### Bilingual dashboard and map acceptance -- `localization`

#### bilingual-acceptance-suite

Release needs end-to-end proof that dashboards, investigation drill-down and maps work in
both languages.

- Serves: `localization` -- [Localization](../design/spec.md#localization)
- Agent status: CLEAR
- Requires: `space-dashboards-implementation-audit`, `analyst-views-implementation-audit`,
  `gdelt-dashboards-implementation-audit`, `microelectronics-dashboards-implementation-audit`,
  `microelectronics-context-implementation-audit`, `roboai-dashboards-implementation-audit`,
  `distedge-dashboards-implementation-audit`
- Human prerequisites: `review-microelectronics-samples`,
  `authorize-space-source-sampling`, `authorize-gdelt-collection`, `authorize-roboai-sources`,
  `authorize-distedge-sources`
- Dependencies: Browser automation when product browser surfaces exist. The available CLI and
  multilingual data checks are documented in
  [current acceptance coverage](current/localization.md#bilingual-acceptance); the open
  [task record](records/0013-localization-bilingual-acceptance-suite.md) preserves partial evidence.
- User-visible outcome: One command verifies dashboard controls, filters, and maps in both languages
  and saves screenshots.
- Scope boundary: Dashboard and map interface text, formatting, and fact display. Source text in
  any language retains its language and provenance through ingestion and later translation.
- Data and artifact paths: `tests/e2e/`, `$DATA_DIR/e2e/<run-id>/` for screenshots, and `locales/`.
- Execution path: Extend `make test-bilingual` with browser paths against multilingual fixtures.
  Check key coverage, Cyrillic rendering, dates, numbers, units, and missing-value labels. Run
  `make bilingual-acceptance` to require all release paths. Retain screenshots and fallback metadata
  for both languages.
- Acceptance gates: Both languages pass on every dashboard and map with no untranslated critical
  strings. Missing data translations use the documented fallback and retain original metadata.
- Documentation target: `current/localization.md` listed in the [areas index](current.md#areas).

#### localization-implementation-audit

Message keys, plural rules, and locale fallback need verification across dashboards and maps.

- Serves: `localization` -- [Localization](../design/spec.md#localization)
- Agent status: CLEAR
- Requires: `bilingual-acceptance-suite`
- Human prerequisites: `review-microelectronics-samples`,
  `authorize-space-source-sampling`, `authorize-gdelt-collection`, `authorize-roboai-sources`,
  `authorize-distedge-sources`
- Dependencies: The accepted task records of the group and the [implementation
  audit](../guide/planning-workflow.md#implementation-audits) checks.
- User-visible outcome: Every dashboard and map works in `en` and `uk`. The audit record gives
  every check a result and every finding a disposition. The current-state page lists known
  limitations, and each scheduled finding is a plan task.
- Scope boundary: Dashboard and map key parity, Ukrainian plurals, number/date/unit formatting,
  missing-interface-key rejection, text expansion, Cyrillic rendering, and source-text fallback.
  Verify that the CLI uses English and that its JSON contract is stable.
- Data and artifact paths: `src/kn/i18n/`, `locales/`, `tests/e2e/`, `docs/impl/plan.md`, and the
  task record.
- Execution path: Rerun the group's acceptance commands, then work through the audit checks. Remove
  one `uk` key, add a pseudo-locale with long strings, and render the plural cases 0, 1, 2, 5, 11,
  12, 21, and 22.
- Acceptance gates: A missing key fails the catalog check in either direction. The pseudo-locale
  shows no truncated or hard-coded string on the tested surfaces. Plural forms follow the CLDR rules
  for `uk`. Every finding has a severity, evidence, and a disposition, no `blocker` is accepted, and
  every fix starts from a failing regression test. `make ci` passes with the scheduled tasks in the
  plan.
- Documentation target: `current/localization.md` listed in the [areas index](current.md#areas).

#### review-ukrainian-terminology

Core Ukrainian terminology needs review by a Ukrainian technical speaker.

- Serves: `localization` -- [Localization](../design/spec.md#localization)
- Lane: HUMAN
- Agent status: HUMAN-GATED
- Requires: `localization-implementation-audit`
- Dependencies: A Ukrainian technical speaker named by the owner. An agent prepares a glossary
  export of every `uk` UI string and every vocabulary label that still falls back to English, with
  context and the [translation review fields](current/ontology-taxonomy/text.md#label-and-review-rules).
- User-visible outcome: Reviewed Ukrainian terminology for dashboards, maps, and vocabulary labels.
- Scope boundary: Review and corrections of catalogs and labels.
- Data and artifact paths: `locales/uk/`, `domains/<domain>/seeds/`, and the task record.
- Execution path: The agent exports the glossary. The reviewer annotates it. The agent applies the
  corrections and reruns the bilingual checks.
- Acceptance gates: The reviewer signs off in the task record, and the bilingual checks pass after
  the corrections.
- Documentation target: `current/localization.md` listed in the [areas index](current.md#areas).

### Security, recovery and performance -- `operations-hardening`

#### core-efficiency-comparison

How much verified work can the core complete within a fixed CPU and memory budget?

- Serves: `operations-hardening` -- [Operations hardening](../design/spec.md#operations-hardening)
- Agent status: RUN NEEDED
- Research: yes
- Dependencies: Local isolated measurements with a recorded resource limit. A Rust
  toolchain only if profiling shows a contiguous stage set that one worker could own
  reaching the adoption gate.
- User-visible outcome: A reproducible decision on optimizing Python or trialing a native stage.
- Scope boundary: Archived synthetic replay and isolated prototypes only. No production migration.
- Data and artifact paths: `tests/performance/`, `$DATA_DIR/perf/<run-id>/` and the task record.
- Execution path: Follow the [comparison protocol](../design/core-efficiency.md). Profile first,
  optimize the baseline and compare a bounded Rust stage where the measured share warrants it.
- Acceptance gates: Report parity, paired costs and bottlenecks on both workload shapes. A measured
  upper bound below the threshold or insufficient end-to-end gain supports retaining Python.
  Missing measurements cannot qualify a replacement. A latency limit uses at least 1,000
  samples per workload and implementation and the bootstrap rule in the protocol.
- Documentation target: [Runtime platform](current/runtime-platform.md) and the task record.

#### provide-target-server-and-backup

Measured operations need the real host and an off-host backup destination.

- Serves: `operations-hardening` -- [Operations hardening](../design/spec.md#operations-hardening)
- Lane: HUMAN
- Agent status: BLOCKED BY HUMAN
- Requires: `review-microelectronics-mvp`
- Dependencies: The owner provides access to the target server (at least 32 GB RAM, 4 TB disk,
  NVIDIA 16 GB VRAM), confirmed CPU, disk, and driver details, and an encrypted off-host backup
  destination. An agent prepares the host checklist.
- User-visible outcome: A recorded host profile and backup destination.
- Scope boundary: Access and facts only. Credentials stay out of Git.
- Data and artifact paths: `deploy/hosts/` (non-secret profile), and the task record.
- Execution path: The owner supplies access, and the agent records the non-secret profile.
- Acceptance gates: The host profile and backup destination are recorded, and the agent can reach
  the host with the provided access.
- Documentation target: `current/operations.md` listed in the [areas index](current.md#areas).

#### reverse-proxy-auth

Superset and Kestra must not be reachable without TLS and authentication.

- Serves: `operations-hardening` -- [Operations hardening](../design/spec.md#operations-hardening)
- Agent status: CLEAR
- Requires: `space-dashboards-implementation-audit`, `orchestration-implementation-audit`
- Human prerequisites: `authorize-space-source-sampling`, `approve-space-source-enablement`
- Dependencies: The owner's choice of authentication backend; the default is proxy basic or OIDC
  authentication on a private network.
- User-visible outcome: Caddy fronts Superset and Kestra with TLS and authentication. Superset
  roles map to database roles.
- Scope boundary: The proxy, its certificates, and role mapping. No public exposure.
- Data and artifact paths: `deploy/proxy/`, `deploy/compose.yaml`, `tests/integration/`.
- Execution path: Pin by digest, and test unauthenticated, analyst, and admin access.
- Acceptance gates: Unauthenticated requests are refused. An analyst cannot reach Kestra. No
  service port bypasses the proxy.
- Documentation target: A new `current/operations.md` page listed in the
  [areas index](current.md#areas).

#### security-test-suite

Security properties need one consolidated, repeatable proof.

- Serves: `operations-hardening` -- [Operations hardening](../design/spec.md#operations-hardening)
- Agent status: CLEAR
- Requires: `reverse-proxy-auth`, `obsidian-export-implementation-audit`,
  `supplier-inquiries-implementation-audit`
- Human prerequisites: `authorize-space-source-sampling`, `approve-space-source-enablement`
- Dependencies: none.
- User-visible outcome: `make security` runs the checks for schema isolation, loader DDL denial,
  restricted-fact denial, unauthorized users, secrets in logs and ZIPs, SSRF, archive traversal,
  decompression bombs, counterpart writes without approval, and personal data in counterpart
  reads.
- Scope boundary: Consolidation and gap filling across existing tests.
- Data and artifact paths: `tests/security/`, `Makefile`.
- Execution path: Map each property in the specification to a test. Withdraw permission for one
  of two supporting claims and rebuild the mart and ZIP from the remaining permitted evidence.
  Repeat with both supports restricted and verify that the value disappears from both outputs.
  Measure with a packet capture whether a container without an egress network sends packets out of the
  host ([record 0176](records/0176-evidence-model-documented-limits-sweep.md), L-119).
  Check that private inquiry lists and replies cannot leak through logs, analytics, vaults,
  interchange packages or counterpart writes.
- Acceptance gates: Every property has a passing test, and a planted violation fails each test.
- Documentation target: `current/operations.md` listed in the [areas index](current.md#areas).

#### backup-restore-drill

Recovery objectives must be measured, not assumed.

- Serves: `operations-hardening` -- [Operations hardening](../design/spec.md#operations-hardening)
- Agent status: RUN NEEDED
- Requires: `provide-target-server-and-backup`, `security-test-suite`
- Human prerequisites: `review-microelectronics-samples`,
  `review-microelectronics-mvp`, `authorize-space-source-sampling`,
  `approve-space-source-enablement`, `provide-target-server-and-backup`
- Dependencies: The target server, the off-host backup destination, and the archive
  [backup and restore order](current/raw-archive.md#back-up-and-restore).
- User-visible outcome: Nightly backups of databases, globals, committed archive batches,
  withdrawal and purge records, decision logs, the identity event log, the exchange ledger and
  investigation run manifests. A written runbook covers recovery with and without the optional
  fetch-index backup.
- Scope boundary: Backup jobs, retention, the restore drill into an isolated instance, and
  achieved RPO and RTO.
- Data and artifact paths: `deploy/backup/`, `docs/guide/operations-runbook.md`,
  `$DATA_DIR/backups/`, and the task record.
- Execution path: Use a copy of the data lake for the durable inputs, as `make data-sync` writes it.
  Restore into an isolated stack with an explicit archive root. Apply current withdrawal records and
  reapply reported purges before opening reader access. Rebuild the fetch index in its configured
  root and verify hashes, constraints and dashboard queries. Time the drill including index
  recovery.
- Acceptance gates: The restore passes its checks with the index backup withheld. The achieved
  RPO and RTO are recorded against the proposed 24 h and 8 h objectives. Restored inputs
  reproduce the topic investigation answers.
- Documentation target: `current/operations.md` listed in the [areas index](current.md#areas).

#### server-data-lake

A new server starts without data, and collecting everything again would spend the request budgets
and lose what sources no longer show.

- Serves: `operations-hardening` -- [Operations hardening](../design/spec.md#operations-hardening)
- Agent status: RUN NEEDED
- Requires: `data-lake-implementation-audit`, `backup-restore-drill`
- Human prerequisites: `review-microelectronics-samples`,
  `review-microelectronics-mvp`, `authorize-space-source-sampling`,
  `approve-space-source-enablement`, `provide-target-server-and-backup`
- Dependencies: The [data lake](../design/spec.md#one-data-lake-on-several-computers) rules for a
  server, and the target server.
- User-visible outcome: The server gets its first data from a copy of the development lake. Later it
  takes new captures and decisions into the running database, and a computer can get a copy of what
  its user may read. The dashboards then show the new data.
- Scope boundary: The sync of `data-lake` with the server as the leading side. No rebuild of a
  released database, no continuous replication, and no sync of dashboards or accounts, because their
  definitions come from Git.
- Data and artifact paths: `src/kn/archive/`, `deploy/`, `docs/guide/operations-runbook.md`, `tests/engine/`.
- Execution path: Mark a synthetic environment as released, and sync into it while readers use it.
  Then fill the server.
- Acceptance gates: The sync into a released environment gives the rows of a rebuild, without one.
  Readers see the old or the new state and never a mix. A capture without the rights for the target
  stays out and is counted. The leading side never loses an entry to an older copy. Each dashboard
  shows the time of its newest data after the sync.
- Documentation target: `current/operations.md` listed in the [areas index](current.md#areas).

#### lifecycle-replay-scale

Replay slows down with the square of a merge chain, and of the links that one source record has had,
and the scale test of replay has neither history.

- Serves: `object-identity` -- [Object identity](../design/spec.md#object-identity)
- Agent status: CLEAR
- Discovered in: [Record 0145](records/0145-object-identity-replay-scale-variance.md), D-1
- Dependencies: None. The counters and the scale test that found this left the suite with
  [record 0213](records/0213-adhoc-test-suite-reduction.md) and stay in Git at revision
  `3e5d7da` (`tests/identity/work_counter.py`). Observed on `replay`:
  - A chain in which each object merges into the next takes 0.17 s for 400 objects and 2.74 s for
    1,600. `State.redirect` rewrites the redirect of every earlier object at each merge.
  - Unlinking and relinking one record takes 0.010 s for 400 rounds and 0.124 s for 1,600.
    `State.links` reads every closed link of the record to find the active one.
  - Merging every object into one survivor stays linear.

  Impact: each command that reads the journal afresh pays this. Every step needs a review decision,
  so today's histories are short.
- User-visible outcome: Replay time follows the length of the history whatever its merges and
  relinks.
- Scope boundary: Replay and projection of merge chains and of repeated links of one record.
  Redirects still resolve in one step, and as-of lookups, rows and event content do not change.
- Data and artifact paths: `src/kn/identity/state.py`, `src/kn/identity/transitions.py`,
  and the task record.
- Execution path: Measure both histories before and after with a script outside the suite. Keep the
  active link of a record in an index. Then avoid the rewrite of all earlier redirects at each
  merge, or record the longest chain that KN supports with its cost as a known limitation.
- Acceptance gates: The record shows that four times the relinks take less than eight times the
  replay time, and more without the fix. The merge chain does too, or its limitation names a measured
  bound. Identity rows of
  every existing fixture are identical before and after. `make ci` and `make ci-local` pass.
- Documentation target: [Object identity](current/object-identity.md).

#### performance-gate

The target host must handle the declared load within the memory budget.

- Serves: `operations-hardening` -- [Operations hardening](../design/spec.md#operations-hardening)
- Agent status: RUN NEEDED
- Requires: `backup-restore-drill`, `gdelt-dashboards-implementation-audit`,
  `analyst-views-implementation-audit`, `core-efficiency-comparison`
- Human prerequisites: `review-microelectronics-samples`,
  `review-microelectronics-mvp`, `authorize-space-source-sampling`,
  `approve-space-source-enablement`, `authorize-gdelt-collection`,
  `provide-target-server-and-backup`
- Dependencies: Access to the target server.
- User-visible outcome: A measured report covering synthetic load, dashboard (including the
  dossier page) and map p95, ingestion
  memory, target-host validation of the core efficiency decision, disk growth and the
  scale triggers for the raw archive index.
- Scope boundary: Synthetic data only (50k catalog rows, 100k articles, 1M observations), with 2
  readers and 1 ingest. Exercise both many small sources across domains and one bulk-heavy source.
- Data and artifact paths: `tests/performance/`, `$DATA_DIR/perf/<run-id>/`, and the task record.
- Execution path: Declare lookup and reindex budgets before measuring, with full reindex inside the
  restore time budget. Generate the load, measure query plans and timings, and adjust the Compose
  limits. For each archive shape, record domain, source and capture counts, stored bytes, archive
  and index file counts, scoped lookup p95, file planning time, and full and scoped reindex duration
  and peak memory. Profile the warmed PostgreSQL identity submit benchmark on the target host to
  diagnose the [previous timing overruns](current/object-identity.md#rebuild-and-verification)
  (ISC-04). At the declared load also measure the commands that read a whole table or journal
  ([record 0176](records/0176-evidence-model-documented-limits-sweep.md), L-34, L-43, L-51, L-82,
  L-88): `kn review list`, `kn review decide` with typed space rows, which it projects again in
  full, a load that touches a policy field, the first journal read of a command, and `kn lineage`.
  Declare a budget for each one first. Include a fact whose two sources repeat different values in
  turn: each turn is a fact version, and a load replays all of them
  ([record 0189](records/0189-object-identity-declared-order-results.md), D-8).
- Acceptance gates: Dashboard and map p95 are at most 5 s. There is no out-of-memory failure. Any
  deviation is recorded with measurements, and a command over its budget gets a bugfix task. Record
  whether either archive shape meets the
  [reopening condition](future-research.md#raw-archive-format-selection----avro-and-iceberg-for-the-raw-archive).
  Verify a median submit ratio of at most 2.0 between 50,000 and 5,000 objects.
- Documentation target: `current/operations.md` listed in the [areas index](current.md#areas).

#### operations-hardening-implementation-audit

Authentication, isolation, and recovery protect every service, so a gap found after deployment
exposes the whole host.

- Serves: `operations-hardening` -- [Operations hardening](../design/spec.md#operations-hardening)
- Agent status: RUN NEEDED
- Requires: `reverse-proxy-auth`, `security-test-suite`, `backup-restore-drill`, `server-data-lake`,
  `lifecycle-replay-scale`, `performance-gate`
- Human prerequisites: `review-microelectronics-samples`,
  `review-microelectronics-mvp`, `authorize-space-source-sampling`,
  `approve-space-source-enablement`, `authorize-gdelt-collection`,
  `provide-target-server-and-backup`
- Dependencies: The accepted task records of the group and the [implementation
  audit](../guide/planning-workflow.md#implementation-audits) checks. Inspect the measured
  restore and performance reports.
- User-visible outcome: The host runs on verified security controls. The audit record gives every
  check a result and every finding a disposition. The current-state page lists known limitations,
  and each scheduled finding is a plan task.
- Scope boundary: Focus: TLS and authentication on every endpoint published beyond loopback,
  and authentication on loopback endpoints such as the database port; session and cookie
  settings; schema isolation and least-privilege roles; loader DDL denial; secrets in the
  environment, logs, and backups; dependency and image vulnerability scans; outbound network limits;
  a test for each threat the specification names. Fixes only; new behavior becomes plan tasks.
- Data and artifact paths: `deploy/proxy/`, `deploy/compose.yaml`, `tests/security/`,
  `tests/integration/`, `Makefile`, `docs/impl/plan.md`, and the task record.
- Execution path: Rerun the group's acceptance commands, then work through the audit checks. Run
  `make security`, scan every published port without credentials, try each role against a schema it
  must not reach, and search logs and generated files for a planted secret.
- Acceptance gates: No endpoint published beyond loopback answers without TLS and
  authentication, and no loopback endpoint answers without authentication. Each role is
  refused outside its grants. No planted secret appears in any output. Every finding has a severity,
  evidence, and a disposition, no `blocker` is accepted, and every fix starts from a failing
  regression test. `make ci` passes with the scheduled tasks in the plan.
- Documentation target: `current/operations.md` listed in the [areas index](current.md#areas).

### Release migration -- `release-readiness`

#### approve-release

Leaving the development phase is the owner's decision.

- Serves: `release-readiness` -- [Release readiness](../design/spec.md#release-readiness)
- Lane: HUMAN
- Agent status: HUMAN-GATED
- Requires: `review-ukrainian-terminology`, `review-space-dashboards`,
  `model-baseline-implementation-audit`, `localization-implementation-audit`,
  `operations-hardening-implementation-audit`, `vocabulary-namespace-implementation-audit`,
  `constraint-discovery-implementation-audit`, `space-product-sources-implementation-audit`
- Dependencies: The evidence of every capability evaluation, compiled by an agent into a release
  checklist. Through their own prerequisites, these gates cover the bilingual suite, all five
  domains' dashboards, scheduled ingestion, security and the restore drill. InvenTree exchange
  with `vl-itree` and identity calibration closed in the
  [counterpart acceptance audit](records/0120-inventree-exchange-counterpart-acceptance-implementation-audit.md):
  the owner catalogue was empty and every match profile stayed review-only
  ([boundaries](current/inventree-exchange.md#boundaries)). If a newer stable InvenTree
  release exists at approval, the upgrade check runs on it first, so the joint release ships on
  the newest stable release.
- User-visible outcome: Approval of the release scope, or a narrowed scope with deferred
  capabilities named.
- Scope boundary: Release decision only.
- Data and artifact paths: The task record.
- Execution path: The owner reviews the checklist and decides.
- Acceptance gates: A recorded decision with its scope. Every task of the group `source-access` at the
  end of this plan has left the plan with its decisions. Each follow-up task that the owner wants
  before the release is accepted.
- Documentation target: `current/release.md` listed in the [areas index](current.md#areas).

#### release-migration-mode

After release approval, schema change must preserve data instead of rebuilding.

- Serves: `release-readiness` -- [Release readiness](../design/spec.md#release-readiness)
- Agent status: CLEAR
- Research: yes
- Requires: `approve-release`
- Human prerequisites: `review-microelectronics-samples`,
  `review-microelectronics-mvp`, `authorize-space-source-sampling`,
  `approve-space-source-enablement`, `authorize-space-product-sources`,
  `authorize-discovery-backtest-corpus`, `review-space-dashboards`, `authorize-gdelt-collection`,
  `authorize-roboai-sources`, `authorize-distedge-sources`, `review-ukrainian-terminology`,
  `provide-target-server-and-backup`, `approve-release`
- Dependencies: The release approval and its scope.
  [Record 0142](records/0142-data-contracts-rebuild-autovacuum-deadlock.md), discovered work D-2:
  every Alembic run changes the grants of existing tables before its revisions, so a revision that
  then alters a table can deadlock with an `ANALYZE` of it.
  [Record 0194](records/0194-data-contracts-stored-value-guards.md), discovered work D-4:
  `verify_structure` and `verify_compiled_catalog` compare check constraints by name, and the
  installed marker holds only the contract digest. After the partial-date check of `evidence.claims`
  was replaced by its old expression under the same name, both still passed. A compiler change that
  leaves the contract alone therefore never reaches an installed database.
- User-visible outcome: Contracts at `1.0.0` and versioned migrations generated from contract
  diffs. Destructive-change refusal, dataset versions, and the released-environment guard on
  rebuild are active. The interchange contract is frozen at `1.0.0`.
- Scope boundary: Release verification of the SQLAlchemy/Alembic governance against the full
  generated model, then baseline and guard. No feature work.
- Data and artifact paths: `contracts/`, `migrations/`, `src/kn/db/`, `tests/integration/`.
- Execution path: Verify Alembic on full-model fixture diffs, baseline, and add release migration tests.
- Acceptance gates: An empty-database migration and an additive `1.0.0` -> `1.1.0` change preserve
  records, identifiers, and provenance. A breaking change without a plan is refused. Rebuild is
  refused when released. A migration that alters a table finishes when an `ANALYZE` of that table
  starts after the grants. A database with another expression under the name of a compiled check is
  refused by `kn db verify`, and a compiler change without a contract change needs a migration.
- Documentation target: A new `current/release.md` page listed in the
  [areas index](current.md#areas).

#### release-readiness-implementation-audit

Release migration mode ends rebuild-based development, so it must preserve every durable input and
decision before the first versioned migration ships.

- Serves: `release-readiness` -- [Release readiness](../design/spec.md#release-readiness)
- Agent status: CLEAR
- Requires: `release-migration-mode`
- Human prerequisites: `review-microelectronics-samples`,
  `review-microelectronics-mvp`, `authorize-space-source-sampling`,
  `approve-space-source-enablement`, `authorize-space-product-sources`,
  `authorize-discovery-backtest-corpus`, `review-space-dashboards`, `authorize-gdelt-collection`,
  `authorize-roboai-sources`, `authorize-distedge-sources`, `review-ukrainian-terminology`,
  `provide-target-server-and-backup`, `approve-release`
- Dependencies: The accepted task records of the group and the [implementation
  audit](../guide/planning-workflow.md#implementation-audits) checks.
- User-visible outcome: The first release migrates without losing durable state. The audit record
  gives every check a result and every finding a disposition. The current-state page lists known
  limitations, and each scheduled finding is a plan task.
- Scope boundary: Focus: migration generation from contract diffs; forward and rollback paths;
  preservation of identity, claims, decisions, and bindings; the move from the last development
  rebuild; the interchange contract freeze; joint release pins; drift between migrations and
  contracts. Fixes only; new behavior becomes plan tasks.
- Data and artifact paths: `contracts/`, `migrations/`, `src/kn/db/`, `tests/integration/`,
  `docs/impl/plan.md`, and the task record.
- Execution path: Rerun the group's acceptance commands, then work through the audit checks. Apply
  every migration to a copy of the development database, roll back one step, and compare the data
  before and after.
- Acceptance gates: Migrations keep every identity, claim, decision, and binding row. A rollback
  restores the previous schema without data loss. Every finding has a severity, evidence, and a
  disposition, no `blocker` is accepted, and every fix starts from a failing regression test. `make
  ci` passes with the scheduled tasks in the plan.
- Documentation target: `current/release.md` listed in the [areas index](current.md#areas).

### Vocabulary drift monitoring -- `vocabulary-drift`

#### official-publication-drift-check (optional)

The publication reviews pin checksums of mutable URLs, but nothing notices when a publisher
replaces the bytes behind a reviewed edition.

- Serves: `ontology-taxonomy` -- [Ontology and taxonomy](../design/spec.md#ontology-and-taxonomy)
- Agent status: RUN NEEDED
- Dependencies: Network access to the publishers listed in the
  [publication reviews](current/ontology-taxonomy/verification.md#primary-publications). The ESA
  GPT and OECD downloads may need the owner's browser, as in record 0022 and record 0023.
- User-visible outcome: `kn vocabulary drift-check` re-fetches each pinned publication within a
  request budget and reports `unchanged`, `drifted`, or `unreachable` per scheme, with the new
  checksum. A drifted publication keeps its reviewed state, marked as drifted, until a new
  comparison.
- Scope boundary: Fetch, checksum, and report only, through the source-safety rules: allowlisted
  hosts, size limits, no credentials. No automatic re-verification and no seed change.
- Data and artifact paths: `src/kn/semantic/`, `$DATA_DIR/taxonomy-verification/drift-<run-id>/`,
  `tests/semantic/`.
- Execution path: Unit tests use a local stub server for unchanged, drifted, redirected, oversized
  and unreachable publications; the declared run checks the real publishers once.
- Acceptance gates: Every stub case gives its status without network access. The declared run
  reports a status for every pinned publication and is retained under `DATA_DIR`. `make ci` passes.
- Documentation target: `current/ontology-taxonomy.md` listed in the
  [areas index](current.md#areas).

#### vocabulary-drift-implementation-audit (optional)

Verify the vocabulary drift monitoring handoff against its specification and the next consumer.

- Serves: `ontology-taxonomy` -- [Ontology and taxonomy](../design/spec.md#ontology-and-taxonomy)
- Agent status: RUN NEEDED
- Requires: `official-publication-drift-check`
- Dependencies: Group acceptance records and the
  [audit procedure](../guide/planning-workflow.md#implementation-audits).
- User-visible outcome: The group has reproducible acceptance evidence and owned follow-up work.
- Scope boundary: Verify this group's outputs, failure paths and downstream compatibility.
- Data and artifact paths: Group fixtures, the numbered audit record and the forward plan.
- Execution path: Compare an unchanged publication with a changed edition. Check that drift
  preserves reviewed terms and opens an actionable review.
- Acceptance gates: Reproduce the member gates, run the six audit checks and record each finding
  with evidence, severity and disposition. Fix blockers before handoff and run `make ci`.
- Documentation target: [Current-state areas](current.md#areas).

### Incremental InvenTree updates -- `inventree-feed`

#### inventree-change-feed (optional)

Listing every resource is wasteful once the instance can report its own changes.

- Serves: `inventree-exchange` -- [InvenTree exchange](../design/spec.md#inventree-exchange)
- Agent status: CLEAR
- Dependencies: Access to `/api/audit/` for the exchange user on the target release. The
  [read import](current/inventree-exchange.md#read-import) it extends is accepted.
- User-visible outcome: Incremental imports read the InvenTree audit log as a change feed and fetch
  only the changed objects. A periodic full listing catches missed events.
- Scope boundary: A cursor over audit events per resource and a profile capability flag. No
  webhooks or plugins.
- Data and artifact paths: `src/kn/interchange/inventree/`, `tests/interchange/inventree/`.
- Execution path: Use fixture audit pages from the target release, then compare live with a full
  listing.
- Acceptance gates: On the test service, a change-feed import followed by a full listing finds no
  difference. An audit gap triggers a full listing.
- Documentation target: `current/inventree-exchange.md` listed in the
  [areas index](current.md#areas).

#### inventree-feed-implementation-audit (optional)

Verify the incremental inventree updates handoff against its specification and the next consumer.

- Serves: `inventree-exchange` -- [InvenTree exchange](../design/spec.md#inventree-exchange)
- Agent status: CLEAR
- Requires: `inventree-change-feed`
- Dependencies: Group acceptance records and the
  [audit procedure](../guide/planning-workflow.md#implementation-audits).
- User-visible outcome: The group has reproducible acceptance evidence and owned follow-up work.
- Scope boundary: Verify this group's outputs, failure paths and downstream compatibility.
- Data and artifact paths: Group fixtures, the numbered audit record and the forward plan.
- Execution path: Replay a gap and a duplicate audit page. Compare the result with a full listing
  and verify the recorded cursor.
- Acceptance gates: Reproduce the member gates, run the six audit checks and record each finding
  with evidence, severity and disposition. Fix blockers before handoff and run `make ci`.
- Documentation target: [Current-state areas](current.md#areas).

### Additional space sources -- `space-extensions`

#### space-source-space-track (optional)

Space-Track would corroborate catalog identity and status.

- Serves: `space-elt` -- [Space ELT](../design/spec.md#space-elt)
- Agent status: CLEAR
- Requires: `space-elt-implementation-audit`
- Human prerequisites: `authorize-space-source-sampling`
- Dependencies: The Space-Track account from `provide-space-source-accounts` and approval of its
  terms. Credentials stay in the environment only.
- User-visible outcome: Catalog status corroboration claims linked by NORAD ID, kept separate from
  GP data.
- Scope boundary: Authenticated API use within the documented limits. No redistribution beyond
  the terms.
- Data and artifact paths: `domains/space/sources/space_track.yaml`,
  `tests/fixtures/space/space_track/`.
- Execution path: Follow the onboarding workflow with credentials redacted from every record.
- Acceptance gates: Corroboration claims link without merging sources. Redaction tests pass. All
  earlier suites pass.
- Documentation target: `current/space-domain.md` listed in the [areas index](current.md#areas).

#### space-source-regulatory-registers (optional)

UNOOSA registration and ITU filing evidence would add registration and intent facts.

- Serves: `space-elt` -- [Space ELT](../design/spec.md#space-elt)
- Agent status: CLEAR
- Requires: `space-elt-implementation-audit`
- Human prerequisites: `authorize-space-source-sampling`
- Dependencies: A terms review and sampling authorization for UNOOSA and ITU Space Explorer.
- User-visible outcome: Registration and filing records load as `regulatory_record` claims, never
  as deployment or ownership.
- Scope boundary: Permitted exports or pages only. Filing, licence, and deployment stay distinct.
- Data and artifact paths: `domains/space/sources/`, `tests/fixtures/space/`.
- Execution path: Follow the onboarding workflow, with document extraction last in parser order.
- Acceptance gates: No filing creates a constellation count or availability. All earlier suites
  pass.
- Documentation target: `current/space-domain.md` listed in the [areas index](current.md#areas).

#### space-reference-source-terms-review (optional)

The catalogue has 43 unreviewed candidates for space objects, debris, standards, environment, parts,
current vehicles, programs and rules, and nobody knows yet which of them KN may use.

- Serves: `space-elt` -- [Space ELT](../design/spec.md#space-elt)
- Agent status: CLEAR
- Research: yes
- Discovered in: [Record 0192](records/0192-adhoc-space-mission-engineering-vocabulary.md), D-1 and D-4,
  and [record 0193](records/0193-adhoc-current-space-technology-vocabulary.md), T-1
- Requires: `space-elt-implementation-audit`
- Human prerequisites: `authorize-space-source-sampling`
- Dependencies: Public terms of the [engineering](../design/domains/space-engineering.md#sources)
  and [current technology](../design/domains/space-technology.md#sources-of-current-facts)
  candidates. Some did not answer, refused an automated request or need a login.
- User-visible outcome: A terms dossier per source with licence, limits, format, permitted access
  and a proposed request budget, in the order GCAT, manufacturer pages, NASA program and audit
  pages, ISAM State of Play, FAA and FCC, then the others. The catalogue state becomes
  `investigating` or `rejected`.
- Scope boundary: Documentation pages only; no data endpoint is called. A source without a consumer in
  KN is rejected with that reason instead of kept.
- Data and artifact paths: `domains/space/sources/dossiers/`,
  `src/kn/sources/resources/space-lifecycle.yaml`, and the task record.
- Execution path: Follow the dossier template. Try the unreachable pages again and record the result.
- Acceptance gates: Every one of the 43 sources has a dossier or a recorded rejection. A dossier
  names the KN class that the source fills and confirms or corrects its `knowledge_role`.
  Prohibitive terms are a valid negative result.
- Documentation target: `current/space-domain.md` listed in the [areas index](current.md#areas).

#### space-source-launch-library-units (optional)

Launch Library 2 lists single boosters with their flights and landings, but the first import loads only
launches, vehicle configurations, agencies and pads.

- Serves: `space-elt` -- [Space ELT](../design/spec.md#space-elt)
- Agent status: CLEAR
- Discovered in: [Record 0193](records/0193-adhoc-current-space-technology-vocabulary.md), T-4
- Requires: `space-elt-implementation-audit`, `space-programs-implementation-audit`
- Human prerequisites: `authorize-space-source-sampling`
- Dependencies: The authorized request budget for Launch Library 2. Its `launchers` and `landings` lists
  exist, and its landing types have no tower or net catch.
- User-visible outcome: Each booster shows its flights, landing attempts and results, and the count of
  reflights of a vehicle follows from its units.
- Scope boundary: The two lists and their links to launches. The budget stays shared with the existing
  source. A landing type without a match goes to review with its original value.
- Data and artifact paths: `domains/space/sources/launch_library.yaml`,
  `src/kn/domains/space/launch_library.py`, `tests/fixtures/space/launch_library/`.
- Execution path: Follow the onboarding workflow with a bounded sample and sanitized fixtures.
- Acceptance gates: A planned assignment never counts as a flight. A placeholder unit creates no
  object. An attempted landing keeps its result. A rerun creates no duplicates, and all earlier
  suites pass.
- Documentation target: `current/space-domain.md` listed in the [areas index](current.md#areas).

#### space-mission-records (optional)

The vocabulary has classes for cataloged objects, reference orbits and on-orbit events, but no table
stores them, and 30 reference organizations wait for an identity decision.

- Serves: `space-elt` -- [Space ELT](../design/spec.md#space-elt)
- Agent status: CLEAR
- Discovered in: [Record 0192](records/0192-adhoc-space-mission-engineering-vocabulary.md), D-2 and D-3
- Requires: `space-reference-source-terms-review`
- Human prerequisites: `authorize-space-source-sampling`
- Dependencies: The [mission engineering vocabulary](../design/domains/space-engineering.md) and one
  reviewed source that fills each new table.
- User-visible outcome: A mission shows its spacecraft, reference orbit, launch, stations and events
  with evidence, and each reference organization is one KN object with its roles.
- Scope boundary: Tables for `SpaceObject`, `MissionOrbit` and `OnOrbitEvent`, and their relations.
  A class that no reviewed source fills gets no table. No position, prediction or conjunction
  screening.
- Data and artifact paths: `domains/space/contracts/space.odcs.json`, `src/kn/domains/space/`,
  `tests/domains/space/`, `tests/integration/`.
- Execution path: Add failing contract and fixture tests, extend the contract, then load the organizations
  through identity decisions.
- Acceptance gates: A rocket body never becomes a spacecraft. A planned orbit never becomes an element
  set. A breakup keeps the edition of the catalog that attributes it. Every reference organization is
  matched, created or rejected with a reason. Two rebuilds are identical. `make ci` passes.
- Documentation target: `current/space-domain.md` listed in the [areas index](current.md#areas).

#### space-extensions-implementation-audit (optional)

Verify the additional space sources handoff against its specification and the next consumer.

- Serves: `space-elt` -- [Space ELT](../design/spec.md#space-elt)
- Agent status: CLEAR
- Requires: `space-source-space-track`, `space-source-regulatory-registers`,
  `space-reference-source-terms-review`, `space-source-launch-library-units`, `space-mission-records`
- Human prerequisites: `authorize-space-source-sampling`
- Dependencies: Group acceptance records and the
  [audit procedure](../guide/planning-workflow.md#implementation-audits).
- User-visible outcome: The group has reproducible acceptance evidence and owned follow-up work.
- Scope boundary: Verify this group's outputs, failure paths and downstream compatibility.
- Data and artifact paths: Group fixtures, the numbered audit record and the forward plan.
- Execution path: Recheck each source authorization, quota and redistribution rule. Replay each
  permitted fixture and check refusal paths for denied access.
- Acceptance gates: Reproduce the member gates, run the six audit checks and record each finding
  with evidence, severity and disposition. Fix blockers before handoff and run `make ci`.
- Documentation target: `current/space-domain.md` listed in the [areas index](current.md#areas).

### GDELT native stream sampling -- `gdelt-native`

#### gdelt-selective-native-streams (optional)

Selected GKG, Events, and Mentions rows would add native context to watches.

- Serves: `gdelt-elt` -- [GDELT ELT](../design/spec.md#gdelt-elt)
- Agent status: CLEAR
- Requires: `gdelt-elt-implementation-audit`
- Human prerequisites: `authorize-space-source-sampling`, `authorize-gdelt-collection`
- Dependencies: Collection authorization for the 15-minute files. BigQuery only with the
  account and budget from `provide-gdelt-bigquery-access`.
- User-visible outcome: Rows that match the watch criteria load with native grain and joins.
  Unselected files are discarded after filtering.
- Scope boundary: Bounded windows only; no archive mirror.
- Data and artifact paths: `domains/gdelt/sources/native_streams.yaml`,
  `tests/fixtures/gdelt/native/`.
- Execution path: A streaming filter over the manifest files, recording checksums and selected
  counts.
- Acceptance gates: Joins follow the documented keys. Coverage statistics name the missing
  intervals. The byte budget holds.
- Documentation target: `current/gdelt-domain.md` listed in the [areas index](current.md#areas).

#### gdelt-native-implementation-audit (optional)

Verify the gdelt native stream sampling handoff against its specification and the next consumer.

- Serves: `gdelt-elt` -- [GDELT ELT](../design/spec.md#gdelt-elt)
- Agent status: CLEAR
- Requires: `gdelt-selective-native-streams`
- Human prerequisites: `authorize-space-source-sampling`, `authorize-gdelt-collection`
- Dependencies: Group acceptance records and the
  [audit procedure](../guide/planning-workflow.md#implementation-audits).
- User-visible outcome: The group has reproducible acceptance evidence and owned follow-up work.
- Scope boundary: Verify this group's outputs, failure paths and downstream compatibility.
- Data and artifact paths: Group fixtures, the numbered audit record and the forward plan.
- Execution path: Replay a bounded interval with missing joins. Verify coverage counts, edition
  keys and the authorized byte budget.
- Acceptance gates: Reproduce the member gates, run the six audit checks and record each finding
  with evidence, severity and disposition. Fix blockers before handoff and run `make ci`.
- Documentation target: `current/gdelt-domain.md` listed in the [areas index](current.md#areas).

### Local extraction evaluation -- `ai-extraction`

#### local-llm-candidate-extraction (optional)

Local inference could propose candidate claims and translations from permitted text.

- Serves: `ai-extraction` -- [AI extraction](../design/spec.md#ai-extraction)
- Agent status: RUN NEEDED
- Requires: `space-elt-implementation-audit`
- Human prerequisites: `authorize-space-source-sampling`
- Dependencies: The NVIDIA driver and Container Toolkit on the target host, and a model whose
  licence permits this use.
- User-visible outcome: An optional `gpu` profile serves a benchmarked model. Candidate claims
  enter the review queue with source spans.
- Scope boundary: Candidates and derived translations only. No tools, network, SQL, secrets, or
  writes for the inference service.
- Data and artifact paths: `deploy/inference/`, `src/kn/ai/`, `tests/ai/`,
  `$DATA_DIR/ai-eval/<run-id>/`.
- Execution path: Label the fixtures, benchmark candidate models within 16 GB VRAM, and evaluate
  precision, recall, and hallucinated evidence.
- Acceptance gates: Zero unsupported published claims on labeled fixtures. Ingestion passes with
  the service down. A model that misses the gate stays disabled, which is a valid negative result.
- Documentation target: A new `current/ai-extraction.md` page listed in the
  [areas index](current.md#areas).

#### ai-extraction-implementation-audit (optional)

Model-proposed candidates must stay candidates, so leakage into canonical facts or unrecorded
prompts would be costly to unwind.

- Serves: `ai-extraction` -- [AI extraction](../design/spec.md#ai-extraction)
- Agent status: RUN NEEDED
- Requires: `local-llm-candidate-extraction`
- Human prerequisites: `authorize-space-source-sampling`
- Dependencies: The accepted task records of the group and the [implementation
  audit](../guide/planning-workflow.md#implementation-audits) checks. The rerun needs the `gpu`
  profile host that the extraction task uses.
- User-visible outcome: Model candidates are shown to stay in review. The audit record gives every
  check a result and every finding a disposition. The current-state page lists known limitations,
  and each scheduled finding is a plan task.
- Scope boundary: Focus: candidate claims that stay in review until accepted; the model and prompt
  version recorded with every candidate; licence limits on input text; reproducibility with fixed
  seeds; evaluation drift between model versions; `gpu` profile resource limits; translations kept
  as candidates. Fixes only; new behavior becomes plan tasks.
- Data and artifact paths: `deploy/inference/`, `src/kn/ai/`, `tests/ai/`, `docs/impl/plan.md`, and
  the task record.
- Execution path: Rerun the group's acceptance commands, then work through the audit checks. Rerun
  extraction with the recorded model, prompt, and seed, and search canonical tables for a candidate
  that skipped review.
- Acceptance gates: No candidate reaches a canonical value without a review decision. A rerun with
  the same model, prompt, and seed reproduces the candidates. Every finding has a severity,
  evidence, and a disposition, no `blocker` is accepted, and every fix starts from a failing
  regression test. `make ci` passes with the scheduled tasks in the plan.
- Documentation target: `current/ai-extraction.md` listed in the [areas index](current.md#areas).

### Model-assisted triage -- `model-triage`

#### model-assisted-triage (optional)

Reviewer minutes limit how many leads an analyst can check.

- Serves: `constraint-discovery` -- [Constraint discovery](../design/spec.md#constraint-discovery)
- Agent status: RUN NEEDED
- Requires: `ai-extraction-implementation-audit`, `constraint-discovery-implementation-audit`
- Human prerequisites: `authorize-space-source-sampling`, `authorize-discovery-backtest-corpus`
- Dependencies: The `gpu` profile host that local extraction uses.
- User-visible outcome: The local model proposes claims, role mappings and counterexamples as
  candidates with input IDs and model revision.
- Scope boundary: Candidates only, never evidence. Replay runs without inference.
- Data and artifact paths: `src/kn/ai/`, `src/kn/discovery/`, `tests/ai/`,
  `$DATA_DIR/ai/<run-id>/`.
- Execution path: Compare reviewer minutes per confirmed lead with unassisted review on a
  randomized split of inputs with separate or counterbalanced reviewers.
- Acceptance gates: No proposal reaches a canonical value or an opportunity status without
  review. Replay reproduces without inference. Report the minutes comparison, or a negative
  result.
- Documentation target: `current/ai-extraction.md` listed in the [areas index](current.md#areas).

#### model-triage-implementation-audit (optional)

Model proposals must stay candidates that a reviewer accepts or rejects.

- Serves: `constraint-discovery` -- [Constraint discovery](../design/spec.md#constraint-discovery)
- Agent status: RUN NEEDED
- Requires: `model-assisted-triage`
- Human prerequisites: `authorize-space-source-sampling`, `authorize-discovery-backtest-corpus`
- Dependencies: The accepted task records of the group and the [implementation
  audit](../guide/planning-workflow.md#implementation-audits) checks.
- User-visible outcome: Audited model triage with known limitations and follow-up tasks.
- Scope boundary: Proposal storage, review gating, replay and the minutes comparison. Fixes only;
  new behavior becomes plan tasks.
- Data and artifact paths: `src/kn/ai/`, `tests/ai/`, `docs/impl/plan.md`, and the task record.
- Execution path: Rerun the group's acceptance commands, then work through the audit checks.
- Acceptance gates: No proposal skipped review. Every finding has a severity, evidence, and a
  disposition, no `blocker` is accepted, and every fix starts from a failing regression test.
  `make ci` passes with the scheduled tasks in the plan.
- Documentation target: `current/ai-extraction.md` listed in the [areas index](current.md#areas).

### Book knowledge extensions -- `book-extensions`

#### book-obsidian-references (optional)

KN's evidence notes can name a book page, but the operator's book vault already holds the page's
recovered text, so a reader has no route from a KN note to the passage it cites.

- Serves: `book-sources` -- [Book sources](../design/spec.md#book-sources)
- Agent status: CLEAR
- Requires: `obsidian-export-implementation-audit`
- Human prerequisites: `authorize-space-source-sampling`
- Dependencies: The `vault_file` and `vault_anchor` of each citation row in the package.
- User-visible outcome: A KN evidence note that cites a book names the PDF page and the book vault
  note and anchor as an explicit reference.
- Scope boundary: Explicit references only, never a wikilink into another vault; nothing for a
  book whose export audience excludes the reader.
- Data and artifact paths: `src/kn/books/`, the Obsidian export modules, `tests/books/`.
- Execution path: Export the fixture book's evidence notes under each rights case.
- Acceptance gates: Every cited span resolves to its vault reference; the vault link check treats
  them as explicit references; restricted books add none. `make ci` passes.
- Documentation target: [Book sources](current/book-sources.md).

#### book-concept-identity-matching (optional)

Book concepts and typed terms that equal a KN concept or object are classified `needs_mapping`,
but nothing proposes the match, so the reviewer starts every one from a label.

- Serves: `book-sources` -- [Book sources](../design/spec.md#book-sources)
- Agent status: CLEAR
- Dependencies: The identity match engine, the reviewed vocabulary, and the
  [book reconciliation results](current/book-sources.md#open-review-work).
- User-visible outcome: Each `needs_mapping` concept and typed term carries scored match
  candidates with their method, reviewable through `kn review`.
- Scope boundary: Candidates only; a label alone never merges, and a decision stays a KN review.
- Data and artifact paths: `src/kn/books/`, `src/kn/identity/matching/`, `tests/books/`.
- Execution path: Plant equal, near, and conflicting labels in a fixture KN vocabulary.
- Acceptance gates: Equal labels yield a top candidate, conflicting ones a review item, and no
  candidate is accepted without a decision. `make ci` passes.
- Documentation target: [Book sources](current/book-sources.md).

#### book-claim-extraction (optional)

A book's statements stay as text spans; KN cannot yet propose claims from them for review.

- Serves: `book-sources` -- [Book sources](../design/spec.md#book-sources)
- Agent status: RUN NEEDED
- Requires: `ai-extraction-implementation-audit`
- Human prerequisites: `authorize-space-source-sampling`
- Dependencies: The local extraction service and its gate; a book whose rights permit
  extraction.
- User-visible outcome: Candidate claims from permitted book text cite their page and span,
  carry the evidence class `extracted_candidate`, and wait for review.
- Scope boundary: Permitted text only, never a span over a marker, never a published claim
  without review, and never a book-ocr review decision as a human verification.
- Data and artifact paths: `src/kn/books/`, the extraction modules, `tests/books/`.
- Execution path: Labeled fixture spans from the pinned fixture package, then a declared local run
  on a recovered book sample.
- Acceptance gates: Zero unsupported claims on the labeled fixtures; every candidate resolves to
  a page and span outside markers; precision and recall recorded. A model that cannot meet the
  gate is not enabled. `make ci` passes.
- Documentation target: [Book sources](current/book-sources.md).

#### book-extensions-implementation-audit (optional)

The extensions reach the Obsidian export, identity matching, and model extraction, where a book's
rights or its uncertainty could leak into shared output.

- Serves: `book-sources` -- [Book sources](../design/spec.md#book-sources)
- Agent status: CLEAR
- Requires: `book-obsidian-references`, `book-concept-identity-matching`,
  `book-claim-extraction`
- Human prerequisites: `authorize-space-source-sampling`
- Dependencies: The accepted records of the group.
- User-visible outcome: Every extension clause names its test and every finding its disposition.
- Scope boundary: Rights per audience, marker spans, and review boundaries. Fixes only.
- Data and artifact paths: `src/kn/books/`, `tests/books/`, and the task record.
- Execution path: Rerun the group's acceptance commands with restricted and permitted books.
- Acceptance gates: No restricted book content in any export, no accepted match or claim
  without a decision, and `make ci` passes.
- Documentation target: [Book sources](current/book-sources.md).

### Exchange between KN instances -- `instance-exchange`

#### instance-exchange-design (optional)

After the first release two KN instances could exchange packages, but no rule says how identities,
issuers and corrections travel between them.

- Serves: `data-interchange` -- [Data interchange](../design/spec.md#data-interchange)
- Agent status: CLEAR
- Dependencies: A second released instance. The owner wants instances to exchange data after the first
  release, and kept the contract unchanged for that, with the package kind `delta` and the watermark
  ([record 0179](records/0179-data-interchange-instance-exchange-removal.md)). KN has no import now.
  Earlier attempts met these cases one at a time, and each fix showed the next one:
  - An instance refuses its own export after a reviewed merge or split
    ([record 0170](records/0170-data-interchange-own-package-known-objects.md), D-4 and D-5).
  - A rebuild adds claims that the import left out for an object that was retired then and restored
    later, and a repeated import is refused without a review item (record 0170, D-6, and
    [record 0173](records/0173-data-interchange-package-identity-decisions.md), D-4).
  - An import under a wrong instance ID keeps its rights and KN IDs
    ([record 0171](records/0171-data-interchange-import-producer-in-rebuild.md), D-3).
  - A package does not say who issued an identifier, so a relayed object can become two, and one
    private value of two issuers can join three
    ([record 0172](records/0172-data-interchange-shared-identifier-issuers.md), D-3, and
    [record 0174](records/0174-data-interchange-reexport-merge-proof.md), D-4 and D-5).
  - A match with an object that only the package has cannot be decided (record 0173, D-1).
  - A delta leaves out what arrives after the last export with an earlier time (record 0174, D-6).
  - Code that only an import used (record 0179, D-3): the claim reference of another producer in
    `src/kn/interchange/claim_reference.py` stays for this design. The resolution of objects that
    another instance names is removed. Revision `4391c6c` has it in `src/kn/engine/references.py`
    and `src/kn/engine/identities.py`
    ([record 0186](records/0186-object-identity-identity-effects-implementation-audit.md), D-1).
- User-visible outcome: The specification promises an exchange whose every case is settled, or states
  that instances do not exchange packages.
- Scope boundary: The design and its reference model. The import and its commands become plan tasks
  after the owner approves the specification.
- Data and artifact paths: `docs/design/spec.md`, `tests/interchange/`.
- Execution path: List every state of an object in the sending and the reading instance, every order
  of full packages and deltas, and who may change what. Write a small model that generates histories
  of three instances, and check that all of them reach the same objects and facts.
- Acceptance gates: Each case above has a promised result, and the model holds it over the generated
  histories. Each part of the code that waits for the design has a use in it, or is removed with its
  tests. The owner approves the specification, or records that the exchange is not needed.
  `make ci` passes.
- Documentation target: [Data interchange](../design/spec.md#data-interchange).

#### instance-exchange-implementation-audit (optional)

A gap in the exchange design would return as one defect after another in its code.

- Serves: `data-interchange` -- [Data interchange](../design/spec.md#data-interchange)
- Agent status: CLEAR
- Requires: `instance-exchange-design`
- Dependencies: The accepted record of the design and the owner's decision.
- User-visible outcome: The design covers every known case before any code depends on it.
- Scope boundary: The specification section and the model. Fixes only.
- Data and artifact paths: `docs/design/spec.md`, `tests/interchange/`, and the task record.
- Execution path: Add a history that the model does not generate, and remove one rule from the model.
- Acceptance gates: The removed rule fails the model. Every finding has a severity, evidence and a
  disposition. `make ci` passes.
- Documentation target: [Data interchange](../design/spec.md#data-interchange).

### Decision on further source access -- `source-access`

KN is built and accepted without these sources. When the implementation is complete and before the
release, the owner decides for each source here if an account, a key, a paid licence or written
consent is worth it. `approve-release` needs these decisions. "No" and "after the release" are valid.

Rules for every task of this group:

- An agent first updates the list from the catalogue and the dossiers. For each source it states what
  KN misses without it, the cost, the terms for automated access and storage, and a recommendation.
- The owner opens each account. Keys and passwords stay in `.env` under an environment alias, and the
  record names only the alias. A service that several domains use needs one account.
- Access is no permission to collect. For each "yes" the agent adds plan tasks for the terms dossier,
  the sampling decision and the crawler. The owner says if they come before or after the release.
- For each "no" the source keeps its state, and the page of the domain names the missing coverage.

#### provide-microelectronics-source-accounts

Some open registries of microelectronics give full access only to a personal account or key.

- Serves: `microelectronics-elt` -- [Microelectronics ELT](../design/spec.md#microelectronics-elt)
- Lane: HUMAN
- Agent status: HUMAN-GATED
- Requires: `microelectronics-dashboards-implementation-audit`, `model-baseline-implementation-audit`
- Dependencies: The decision of the owner on each source: OpenAlex (`D12`, key and limits) and EPO
  Open Patent Services (`D13`, registration and quota). The accounts for DigiKey, Mouser, Nexar and
  vendor websites belong to `provide-supply-source-access`.
- User-visible outcome: Each source has a decision: access given, not needed, or after the release.
- Scope boundary: Free accounts and keys for the listed sources. No crawler, no collection, and no
  credential in Git, logs or fixtures.
- Data and artifact paths: `.env` (not tracked), `domains/microelectronics/`, and the task record.
- Execution path: The agent prepares the list. The owner decides in one session and opens the chosen
  access. The agent records the decisions and the aliases, and adds the follow-up tasks.
- Acceptance gates: Each listed source has a recorded decision with its reason. Each access given has
  an alias or a stored contract reference, and a follow-up task in the plan. No secret is in Git.
- Documentation target: `current/microelectronics-domain.md` listed in the
  [areas index](current.md#areas).

#### provide-microelectronics-commercial-access

Market data, a product classification and several manufacturers are closed without a contract or
written consent.

- Serves: `microelectronics-elt` -- [Microelectronics ELT](../design/spec.md#microelectronics-elt)
- Lane: HUMAN
- Agent status: HUMAN-GATED
- Requires: `microelectronics-dashboards-implementation-audit`, `model-baseline-implementation-audit`
- Dependencies: The decision of the owner on each source: SEMI (`C04`) and WSTS (`C05`) market data,
  the ECLASS data model (`C12`), JEDEC JEP30 (`C13`), and a larger plan of Nexar (`C03`) when its
  free one is too small. Written consent of NXP, ams OSRAM, NanoXplore, Teledyne, LYNRED, X-FAB and
  Melexis for copies or automated access, as their
  [dossiers](../../domains/microelectronics/sources/dossiers/decision-sheet.md) describe.
- User-visible outcome: Each source has a decision: access given, not needed, or after the release.
- Scope boundary: Paid access and written consent for the listed sources. No crawler, no collection,
  and no credential in Git, logs or fixtures.
- Data and artifact paths: `.env` (not tracked), `domains/microelectronics/`, and the task record.
- Execution path: The agent prepares the list. The owner decides in one session and opens the chosen
  access. The agent records the decisions and the aliases, and adds the follow-up tasks.
- Acceptance gates: Each listed source has a recorded decision with its reason. Each access given has
  an alias or a stored contract reference, and a follow-up task in the plan. No secret is in Git.
- Documentation target: `current/microelectronics-domain.md` listed in the
  [areas index](current.md#areas).

#### provide-space-source-accounts

Several space catalogues, patent and procurement services answer only a registered user.

- Serves: `space-elt` -- [Space ELT](../design/spec.md#space-elt)
- Lane: HUMAN
- Agent status: HUMAN-GATED
- Requires: `space-dashboards-implementation-audit`, `model-baseline-implementation-audit`
- Dependencies: The decision of the owner on each source: Space-Track (`row-11`), ESA DISCOS
  (`row-13`), ITU Space Explorer (`row-15`), Copernicus (`row-18`), NASA Earthdata (`row-19`), NASA
  TechPort (`row-20`), ESA-match (`row-22`), SAM.gov (`row-28`), EPO Open Patent Services
  (`row-29`), Lens (`row-30`), the ESA radiation reports, the ECSS downloads and NASA DONKI. The
  Space-Track account opens `space-source-space-track`. SPENVIS permits no automated collection and
  stays out.
- User-visible outcome: Each source has a decision: access given, not needed, or after the release.
- Scope boundary: Free accounts and keys for the listed sources. No crawler, no collection, and no
  credential in Git, logs or fixtures.
- Data and artifact paths: `.env` (not tracked), `domains/space/`, and the task record.
- Execution path: The agent prepares the list. The owner decides in one session and opens the chosen
  access. The agent records the decisions and the aliases, and adds the follow-up tasks.
- Acceptance gates: Each listed source has a recorded decision with its reason. Each access given has
  an alias or a stored contract reference, and a follow-up task in the plan. No secret is in Git.
- Documentation target: `current/space-domain.md` listed in the
  [areas index](current.md#areas).

#### provide-space-commercial-access

Market, launch and product databases of the space industry are sold, and KN has none of them.

- Serves: `space-elt` -- [Space ELT](../design/spec.md#space-elt)
- Lane: HUMAN
- Agent status: HUMAN-GATED
- Requires: `space-dashboards-implementation-audit`, `model-baseline-implementation-audit`
- Dependencies: The decision of the owner on each source: Space Insider (`row-8`), the two Novaspace
  products (`row-33`, `row-34`), Seradata SpaceTrak (`row-35`), The Space List (`row-36`) and
  satsearch (`row-23`). Paid plans of Launch Library 2 (`row-4`) and RocketLaunch.Live (`row-5`)
  when the free ones are too slow, and the API of SatBase (`row-6`) on request.
- User-visible outcome: Each source has a decision: access given, not needed, or after the release.
- Scope boundary: Paid access and written consent for the listed sources. No crawler, no collection,
  and no credential in Git, logs or fixtures.
- Data and artifact paths: `.env` (not tracked), `domains/space/`, and the task record.
- Execution path: The agent prepares the list. The owner decides in one session and opens the chosen
  access. The agent records the decisions and the aliases, and adds the follow-up tasks.
- Acceptance gates: Each listed source has a recorded decision with its reason. Each access given has
  an alias or a stored contract reference, and a follow-up task in the plan. No secret is in Git.
- Documentation target: `current/space-domain.md` listed in the
  [areas index](current.md#areas).

#### provide-gdelt-bigquery-access

The full GDELT history can be queried only in BigQuery, which needs a cloud account and can cost money.

- Serves: `gdelt-elt` -- [GDELT ELT](../design/spec.md#gdelt-elt)
- Lane: HUMAN
- Agent status: HUMAN-GATED
- Requires: `gdelt-dashboards-implementation-audit`, `model-baseline-implementation-audit`
- Dependencies: The decision of the owner on each source: GDELT v2 in BigQuery (`row-17`). The other
  GDELT sources need no account. The access would extend `gdelt-selective-native-streams`.
- User-visible outcome: Each source has a decision: access given, not needed, or after the release.
- Scope boundary: A cloud account with a hard limit on cost for the listed sources. No crawler, no
  collection, and no credential in Git, logs or fixtures.
- Data and artifact paths: `.env` (not tracked), `domains/gdelt/`, and the task record.
- Execution path: The agent prepares the list. The owner decides in one session and opens the chosen
  access. The agent records the decisions and the aliases, and adds the follow-up tasks.
- Acceptance gates: Each listed source has a recorded decision with its reason. Each access given has
  an alias or a stored contract reference, and a follow-up task in the plan. No secret is in Git.
- Documentation target: `current/gdelt-domain.md` listed in the
  [areas index](current.md#areas).

#### provide-roboai-source-accounts

Research, patent, trade and repository services for AI and robotics limit a user without a key.

- Serves: `roboai-elt` -- [AI and robotics ELT](../design/spec.md#ai-and-robotics-elt)
- Lane: HUMAN
- Agent status: HUMAN-GATED
- Requires: `roboai-dashboards-implementation-audit`, `model-baseline-implementation-audit`
- Dependencies: The decision of the owner on each source: Hugging Face Hub (`R03`, optional token),
  OpenAlex (`R08`), Semantic Scholar (`R09`), EPO Open Patent Services (`R13`), PatentsView (`R14`),
  UN Comtrade (`R23`) and GitHub (`R25`).
- User-visible outcome: Each source has a decision: access given, not needed, or after the release.
- Scope boundary: Free accounts and keys for the listed sources. No crawler, no collection, and no
  credential in Git, logs or fixtures.
- Data and artifact paths: `.env` (not tracked), `domains/roboai/`, and the task record.
- Execution path: The agent prepares the list. The owner decides in one session and opens the chosen
  access. The agent records the decisions and the aliases, and adds the follow-up tasks.
- Acceptance gates: Each listed source has a recorded decision with its reason. Each access given has
  an alias or a stored contract reference, and a follow-up task in the plan. No secret is in Git.
- Documentation target: `current/roboai-domain.md` listed in the
  [areas index](current.md#areas).

#### provide-roboai-commercial-access

Robot market figures, standard texts and investment data are sold under licences.

- Serves: `roboai-elt` -- [AI and robotics ELT](../design/spec.md#ai-and-robotics-elt)
- Lane: HUMAN
- Agent status: HUMAN-GATED
- Requires: `roboai-dashboards-implementation-audit`, `model-baseline-implementation-audit`
- Dependencies: The decision of the owner on each source: The full World Robotics report of IFR
  (`R21`), ISO standard texts (`R18`) and commercial investment databases (`R35`), whose licences
  usually forbid redistribution.
- User-visible outcome: Each source has a decision: access given, not needed, or after the release.
- Scope boundary: Paid access and written consent for the listed sources. No crawler, no collection,
  and no credential in Git, logs or fixtures.
- Data and artifact paths: `.env` (not tracked), `domains/roboai/`, and the task record.
- Execution path: The agent prepares the list. The owner decides in one session and opens the chosen
  access. The agent records the decisions and the aliases, and adds the follow-up tasks.
- Acceptance gates: Each listed source has a recorded decision with its reason. Each access given has
  an alias or a stored contract reference, and a follow-up task in the plan. No secret is in Git.
- Documentation target: `current/roboai-domain.md` listed in the
  [areas index](current.md#areas).

#### provide-distedge-source-accounts

Repository, research, procurement and trade services for the distributed edge need a key.

- Serves: `distedge-elt` -- [Distributed edge ELT](../design/spec.md#distributed-edge-elt)
- Lane: HUMAN
- Agent status: HUMAN-GATED
- Requires: `distedge-dashboards-implementation-audit`, `model-baseline-implementation-audit`
- Dependencies: The decision of the owner on each source: GitHub (`E06`), SOSA publications of The
  Open Group (`E17`), IEEE Xplore (`E21`), OpenAlex (`E22`), SAM.gov (`E32`) and UN Comtrade
  (`E34`).
- User-visible outcome: Each source has a decision: access given, not needed, or after the release.
- Scope boundary: Free accounts and keys for the listed sources. No crawler, no collection, and no
  credential in Git, logs or fixtures.
- Data and artifact paths: `.env` (not tracked), `domains/distedge/`, and the task record.
- Execution path: The agent prepares the list. The owner decides in one session and opens the chosen
  access. The agent records the decisions and the aliases, and adds the follow-up tasks.
- Acceptance gates: Each listed source has a recorded decision with its reason. Each access given has
  an alias or a stored contract reference, and a follow-up task in the plan. No secret is in Git.
- Documentation target: `current/distedge-domain.md` listed in the
  [areas index](current.md#areas).

#### provide-distedge-commercial-access

Some interface standards and radio datasets are closed without a payment or a licence.

- Serves: `distedge-elt` -- [Distributed edge ELT](../design/spec.md#distributed-edge-elt)
- Lane: HUMAN
- Agent status: HUMAN-GATED
- Requires: `distedge-dashboards-implementation-audit`, `model-baseline-implementation-audit`
- Dependencies: The decision of the owner on each source: Paid VITA standards (`E16`), O-RAN
  specifications under their own licence (`E15`) and the RadioML datasets of DeepSig (`E30`,
  non-commercial).
- User-visible outcome: Each source has a decision: access given, not needed, or after the release.
- Scope boundary: Paid access and written consent for the listed sources. No crawler, no collection,
  and no credential in Git, logs or fixtures.
- Data and artifact paths: `.env` (not tracked), `domains/distedge/`, and the task record.
- Execution path: The agent prepares the list. The owner decides in one session and opens the chosen
  access. The agent records the decisions and the aliases, and adds the follow-up tasks.
- Acceptance gates: Each listed source has a recorded decision with its reason. Each access given has
  an alias or a stored contract reference, and a follow-up task in the plan. No secret is in Git.
- Documentation target: `current/distedge-domain.md` listed in the
  [areas index](current.md#areas).
