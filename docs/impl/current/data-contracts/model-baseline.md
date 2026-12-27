# Registered Model Baseline Check

`make model-baseline` provides combined-registry fixture validation for governance, the source
catalogue, SATCOM, the canonical space model, semantic, human verification, identity, evidence,
ingestion state, prefetched dataset bookkeeping, supply and the exchange ledger. These define 143
tables and 1,605 fields. The full checkpoint in the [plan](../../plan.md#development-model-baseline)
also requires the exchange file journal. Each delivery group extends the subset check. The
integrated result and its audit gate release approval.

## Run and evidence

```bash
make db-up
make model-baseline
```

The target loads `.env` and resolves `DATA_DIR` through the shared shell helpers. Each invocation
creates `$DATA_DIR/model-baseline/check-XXXXXXXX/`, with a JUnit `results.xml` and pytest fixtures
under `fixtures/`. The test's directory contains `compiled/<contract-id>/` and `rebuild-1.json` and
`rebuild-2.json`. JSON uses ASCII escapes and tagged decimal, date and timestamp values. These
artifacts preserve source text and exact typed values, including nulls, zero and false.

The integration harness supplies a development-mode, caller-owned transaction. Both rebuilds,
seed loads and imports roll back at test teardown, preserving the shared database. No live fetch
runs, and source SQL and formulas stay inert. Deferred fixture references are
checked explicitly before the next rebuild; the test does not alter unrelated constraint timing.
The check also runs as part of `make test-integration` and `make ci-local`.

## Coverage

`tests/integration/test_model_baseline.py` compiles and checks the entire registered set, then
performs two all-schema rebuilds through the normal Alembic path. Each rebuild loads the
reviewed source catalogue and vocabulary seeds, imports the reference-closed 168-row real SATCOM
mixture as the space loader, and loads the synthetic semantic fixture as the semantic loader.
The system loader opens the committed SATCOM package blob and checks its shared import, file
and cell rows against the original source projection. The evidence loader writes one
consistent row of every evidence table. Reimporting SATCOM and rewriting the evidence rows
must be no-ops. The fixture supplies decimal weights, condition values, aware timestamps,
multilingual labels, nulls and a translation review reference alongside the reviewed seeds.

All 143 tables must contain representative data. Every typed SATCOM row and original CSV cell must
equal the source fixture, and every semantic field must equal the reviewed seed or native fixture
value. The catalogue must match the reviewed seeds, including the 119 proposals and the
SATCOM lifecycle registration. Canonical space fixtures supply one row of every
`kn.space.model` table. The test reads every column and
orders rows by the contract's primary keys. The two rebuilds must yield identical snapshots,
including snapshot identifiers, semantic keys, review references, original human decision
times/actors/IDs and every field of each contract marker.
Database governance and role verification run after each replay. SATCOM tables retain their
snapshot meaning and existing field IDs. Canonical space tables keep their own names and
`space.<table>.*` field IDs.

## Extending the checkpoint

`FIXTURE_OWNERS` explicitly names contracts with fixture replay. A newly registered owner fails
this suite until it supplies representative fixture data and assertions. Add its replay under
the owning loader role, resolve its deferred references, and compare it with independently
authored expected data. The table snapshot automatically includes every registered column;
empty-table and fixture-owner checks prevent silent coverage gaps.

The owning model tasks must first establish shared keys, measurements, seed references, coverage,
permissions, canonical/source ownership and replay semantics. Their cross-owner checks,
interchange evolution and explicit shared-database
recovery/backfill evidence remain required before the full checkpoint can leave the plan. Existing
specialized
semantic/SATCOM review fields are not universal human verification stamps.

[Record 0030](../../records/0030-data-contracts-development-model-baseline.md) preserves the
original
work contract, the marker-verification regression and run evidence. Generated contract artifacts
are refreshed when a prerequisite registers a model.

The [shared review projection](../evidence-model.md#current-verification-reads) is checked for
one representative row and every field of each table. The fixture writes decisions for semantic
labels, a mapping, a SATCOM terminal field and a decision-log row before the two measured rebuilds.
Each rebuild restores the original events and stamps from the same journal after the required
inputs arrive. The test retains intermediate and final replay reports in the fixture directory's
`human-verification/` subdirectory. Alternate locales, an edited label and a new SATCOM snapshot
expose null stamps. The source fixture and archived files are compared byte for byte.

The [identity fixture](../object-identity.md) seeds the durable journal before either rebuild.
Identity replay precedes SATCOM import; all lifecycle events, record versions, match features,
change sets, ownership and flattened redirects survive the two complete snapshots.

The [ingestion fixture](../ingestion-engine.md#verification) restores interrupted and retried
attempts, ordered errors, HTTP request reservations and cooldowns, a batch linked to a committed
archive manifest, and its checkpoint.
The test restores the rows as the system loader, checks the deferred references, and compares
the restored values after each rebuild.

The [supply fixture](../part-supply-model.md#typed-rows-and-writes) writes one row of every supply
table as the supply loader after the evidence rows: two manufacturer parts, packaging variants
and offers, documents, every declaration and observation kind, and a typed parameter reading.
Rewriting the rows changes nothing, and each rebuild's supply snapshot must equal the
independently built fixture rows.

The [exchange ledger fixture](../data-interchange.md#exchange-ledger) writes one batch of bindings,
field owners, comparison versions, plans, approvals, conflicts and receipts as the interchange
loader. The batch covers every binding status, sync state, plan status, receipt outcome and
conflict kind. Rewriting it changes nothing. Each rebuild's ledger snapshot must equal the
projected rows, including all three comparison versions and the resumable operation keys.
