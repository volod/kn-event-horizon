# Exchange binding ledger

## Work contract

```markdown
#### exchange-binding-ledger

Repeated exchanges need durable bindings and sync state, so nothing is resent blindly or
overwritten unseen.

- Serves: `data-interchange` -- [Data interchange](../design/spec.md#data-interchange)
- Agent status: CLEAR
- Dependencies: The [exchange ledger](current/data-interchange.md#exchange-ledger).
- User-visible outcome: The append-only exchange ledger in `$DATA_DIR/exchange/<counterpart>/`
  records bindings, per-field sync state, plans, and receipts, and rebuild replays it into the
  `interchange` schema. `kn lineage` shows outbound receipts.
- Scope boundary: The ledger format and replay, field ownership, echo suppression of values KN
  wrote, the three-way comparison, redirect handling for bindings of merged objects,
  duplicate-binding detection, and crash recovery that reads counterpart state instead of resending.
  No counterpart adapter.
  Consume the early exchange-ledger contract for every binding, version, plan and receipt; this
  task owns synchronization behavior rather than a second schema definition.
- Data and artifact paths: `contracts/core/interchange/`, `src/kn/interchange/ledger/`,
  `$DATA_DIR/exchange/`, `tests/interchange/`.
- Execution path: Use fixture ledgers and a fake counterpart that records calls. Cover every sync
  state and a crash between a call and its receipt.
- Acceptance gates: Replay reproduces bindings and sync state. Each three-way fixture gives its
  declared action. A counterpart value equal to KN's last write creates no claim, and a different
  value becomes a counterpart claim. Two bound objects that merge produce one redirect and one
  duplicate-binding conflict, and no write. A simulated crash recovers without a duplicate call.
- Documentation target: `current/data-interchange.md` listed in the
  [areas index](current.md#areas).
```

## Implementation and decisions

Status: accepted. Initial `make plan-status`: 145 tasks, 121 agent, 24 human; agent tasks with
human prerequisites 81; BLOCKED BY HUMAN=10, CLEAR=107, HUMAN-GATED=14, RUN NEEDED=14;
DELIVERY=138, MODEL=7. Priority agent task: `exchange-binding-ledger`.

`kn.interchange.sync.Session` appends `$DATA_DIR/exchange/<counterpart-id>/ledger-v1.jsonl`.
The ledger package stays a projection. Sync decisions, counterpart calls and lineage loading stay
in `kn.interchange.sync`. SQL is the last event for each natural key. `claim` and `intent` stay
in the file because they are not ledger tables. A changed binding keeps its binding id, so replay
projects the journal from empty on rebuild rather than updating a row in place.

Echo equality is canonical JSON (`value_text` and its SHA-256). Rounding, units and whitespace
are left for the interchange audit. A counterpart claim is a `StoredClaim` journal event.
`evidence.claims` stays with package import. A claim that loses or ties on a KN-owned field
appends a ledger `conflicts` row of kind `review`. Rank order is `RANK_ORDER`, highest first.
Equal ranks open that review and leave the field unchanged.

`perform` fsyncs the intent before the counterpart write. An intent without a receipt means the
call may have landed, so recovery and a retry read the counterpart and append one receipt.
A different after-hash is a new plan version and may write. `merge` redirects the non-survivor
at the same binding version and records one `duplicate_binding` conflict. `kn lineage` receives
receipts from `lineage_operation`. `kn.identity.lineage` stays on identity data. The English
heading is `Outbound receipts: {count}`, including zero. `cli.*` keys stay English-only.

## Acceptance evidence

Status: accepted.

| Gate | Evidence |
| --- | --- |
| Replay reproduces bindings and sync state | `tests/interchange/test_sync_journal.py` binds, owns and observes, then `project` twice. `tests/integration/test_exchange_sync.py` passed: rebuild loads the journal into the `interchange` schema |
| Each three-way fixture gives its declared action | `tests/interchange/test_sync_compare.py` covers every state, owner, echo, winning claim, losing claim and equal ranks |
| An echo creates no claim, and a different value does | The journal test observes the last KN write, then a different value, and checks one `StoredClaim` |
| A losing KN-owned claim opens review and writes nothing | The journal test stores kind `review` and projects the batch |
| A merge redirects one binding and writes nothing | The journal test checks one `redirected` binding, one `duplicate_binding` conflict, and no intent or receipt |
| A crash recovers without a duplicate call | One journal test recovers after the raised write and does not call write again. Another retries `perform`, reads once, and leaves the write count at one |
| `kn lineage` shows outbound receipts | `tests/identity/test_lineage_receipts.py` and the four English goldens in `tests/e2e/fixtures/lineage-cli.json` |
| Commands | See the command block below |

```bash
source scripts/shared/common.sh && kn_load_env
uv run pytest tests/interchange/test_sync_compare.py \
  tests/interchange/test_sync_journal.py \
  tests/identity/test_lineage_receipts.py \
  tests/identity/test_lineage.py \
  tests/e2e/test_lineage_cli.py
uv run pytest tests/integration/test_exchange_sync.py
```

- `make ci`: passed. 2,012 unit tests passed and 257 integration or heavy tests were deselected.
  Catalog, contract, format, lint, typing, complexity, shell, fixture, doc-link, and spec-plan
  checks passed. The SQL rebuild test above is integration, so `make ci` does not run it. It
  passed separately against the local development database.

## Handoff

The task left the plan. `data-interchange-implementation-audit` now requires only
`interchange-package-import`. Its dependency on this task is closed.

`data-interchange` stays `planned`. Package import is still open, and the capability needs that
round trip as well as this sync behavior. Echoes that differ only by rounding, units or
whitespace remain a claim. A counterpart adapter remains later work.

The next agent priority is `interchange-package-import`, then
`data-interchange-implementation-audit`.

Final `make plan-status`: 144 tasks, 120 agent, 24 human; agent tasks with human prerequisites
81; BLOCKED BY HUMAN=10, CLEAR=106, HUMAN-GATED=14, RUN NEEDED=14; DELIVERY=137, MODEL=7.

Affected capability: `data-interchange`.
