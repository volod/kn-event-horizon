# Exchange ledger contracts

## Work contract

```markdown
#### exchange-ledger-contracts

Bindings, plans and receipts must have stable storage before synchronization algorithms or a live
counterpart begin creating durable references.

- Serves: `data-interchange` -- [Data interchange](../design/spec.md#data-interchange)
- Agent status: CLEAR
- Execution stage: MODEL
- Dependencies: The ledger and synchronization states in the specification, using synthetic
  counterpart IDs and authored object/version fixtures rather than a live service. Field and
  class IDs come from the [interchange contract](current/data-interchange.md).
- User-visible outcome: Registered contracts define counterpart bindings, field ownership,
  three-way versions/hashes, plans, approvals, receipts, conflicts and resumable operation keys.
- Scope boundary: Schema, deterministic keys, uniqueness and version constraints, provenance,
  rights and verification references, and model-only replay. Counterpart calls, sync decisions,
  crash recovery and merge handling remain in `exchange-binding-ledger`.
- Data and artifact paths: `contracts/core/interchange/`, `src/kn/contracts/resources/`,
  `src/kn/interchange/ledger/`, `tests/interchange/`, `tests/integration/`.
- Execution path: Compile and rebuild the ledger with synthetic rows covering every state and
  every later receipt field; plant duplicate bindings, mismatched versions and incomplete keys.
- Acceptance gates: The compiled model preserves all three comparison versions and idempotency
  keys, rejects duplicate active bindings, and round-trips approvals/receipts with provenance.
  Fixture replay is deterministic without lineage CLI, a sync engine or a counterpart endpoint.
  `make ci` and integration checks pass.
- Documentation target: `current/data-interchange.md` listed in the
  [areas index](current.md#areas).
```

## Implementation and decisions

Status: accepted. Initial `make plan-status`: 147 tasks, 123 agent, 24 human; agent tasks with
human prerequisites 81; BLOCKED BY HUMAN=10, CLEAR=109, HUMAN-GATED=14, RUN NEEDED=14;
DELIVERY=139, MODEL=8. Priority agent task: `exchange-ledger-contracts`.

Registered storage contract `kn.core.interchange` 1.0.0 lives in schema `interchange`. It has
eight tables and 137 fields. Digest
`7a7cd6ae9f22fa39c72e9365ec81de84619f09928d3c0c664c2b2f313413e24e`. The readable source is
`contracts/core/interchange/ledger.odcs.json`, copied to
`src/kn/contracts/resources/interchange/1.0.0.json`. The wire contract `kn.interchange` 0.1.0
stays unregistered and table-free. `kn.interchange` does not import the ledger package.

`kn.interchange.ledger.project` checks a fixture batch and returns primary-key-ordered rows.
`apply` inserts them in the caller's transaction as `kn_interchange_loader`. A repeated batch
stores nothing. The same idempotency key with different content fails with rule `idempotency`.
Operation keys cover the action and the natural key. A changed payload keeps the key.
`plan_operations.idempotency_key` is the primary key because a foreign key must target the full
primary key. An approved plan may keep an operation that has no receipt yet.

Active bindings are `ended_at` null. Replay and the partial unique indexes
`bindings_active_object_idx` and `bindings_active_subject_idx` refuse a second active object or
subject. A closed row with the same keys is history. Receipt versions must equal the matching
`field_sync` row. PostgreSQL stores the authored `sync_state` and the three comparison columns.
Version agreement is a replay rule. Comparison values are canonical JSON text. Replay checks the
hash and the field ID. Wire-schema validation stays with the package contract.

Every ledger table uses human-verification strategy `external`. A receipt may store a verification
reference. That reference does not insert `evidence.human_verification_decisions`. Foreign keys are
deferred. The model baseline drains them before the next rebuild. Counterpart calls,
sync-action selection, crash recovery, merge handling, the file journal under
`$DATA_DIR/exchange/<counterpart>/`, and `kn lineage` stay in `exchange-binding-ledger`.

The deployment set is now 114 tables and 1,183 fields.

## Acceptance evidence

Status: accepted.

| Gate | Evidence |
| --- | --- |
| Compiled model keeps three versions and idempotency keys | `tests/interchange/test_ledger_contract.py` and `tests/interchange/test_ledger_replay.py` |
| Duplicate active bindings, mismatched versions, and incomplete keys fail | Replay rejects them before a write. PostgreSQL rejects a second active object and a second active subject. A closed duplicate is allowed. A null `field_id` fails. Hints do not echo the rejected value |
| Approvals and receipts round-trip provenance | The fixture projection keeps claim key, origin, fetch time, licence, record version, approval target digest, and external verification references |
| Replay is deterministic and model-only | Two projections match. Ledger modules do not import a counterpart client, `kn.identity.lineage`, or `kn.cli` |
| Rebuild is repeatable and creates no local verification | `tests/integration/test_exchange_ledger.py`: two passed. `make model-baseline`: one passed |

- `make ci`: passed. 1,979 unit tests passed and 256 integration or heavy tests were deselected.
  Catalog, contract, format, lint, typing, complexity, shell, fixture, doc-link, and spec-plan
  checks passed.
- `uv run pytest tests/integration/test_exchange_ledger.py`: 2 passed.
- `make model-baseline`: 1 passed. The full `make test-integration` suite was not re-run.

## Handoff

The task left the plan. `exchange-binding-ledger` names the
[exchange ledger](../current/data-interchange.md#exchange-ledger) in `Dependencies`.
`data-interchange-implementation-audit` no longer requires this task.

`data-interchange` stays `planned`. Package export, import, and three-way sync remain open.
The next agent priority is `interchange-package-export`.

Final `make plan-status`: 146 tasks, 122 agent, 24 human; agent tasks with human prerequisites
81; BLOCKED BY HUMAN=10, CLEAR=108, HUMAN-GATED=14, RUN NEEDED=14; DELIVERY=139, MODEL=7.

Affected capability: `data-interchange`.
