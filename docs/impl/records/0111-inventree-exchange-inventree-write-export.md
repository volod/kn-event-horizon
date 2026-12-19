# InvenTree write export

## Work contract

Plan task `inventree-write-export` as it stood when work started. The planner and apply path were
started in this same change, before this record was opened.

```markdown
#### inventree-write-export

KN knowledge must reach InvenTree only through deterministic, approved, verifiable plans.

- Serves: `inventree-exchange` -- [InvenTree exchange](../design/spec.md#inventree-exchange)
- Agent status: CLEAR
- Dependencies: Package export writes price, stock, lead-time, parameter and substitute records
  ([package export](current/data-interchange.md#package-export)). InvenTree 1.7.6 creates a
  manufacturer part or a supplier part only for an existing
  InvenTree part ([API facts](../design/integrations/inventree.md#api-facts-the-adapter-relies-on)).
  While part creation is off, a plan reports such an object as not exportable when no bound part
  exists. Supplier price breaks have no metadata, so their binding is only in the ledger. Each
  price break and each parameter binds by its series, and a parameter template binds by its
  attribute-dictionary field. A write stores the counterpart scale on the intent, and a read-back
  at that scale is equal
  ([record 0110](0110-data-interchange-exchange-observation-bindings.md)). The
  [adapter profile](../current/inventree-exchange.md#adapter-profile) gives the owner, write scope
  and carrier of each field, and its loss report. Only staff may create a parameter template, so an
  account without that right needs the templates to exist.
- User-visible outcome: `kn inventree plan` writes a dry-run plan with per-field changes, owners,
  conflicts, a loss report, and a request estimate. `kn inventree apply --plan <id>` applies an
  approved plan in dependency order, with idempotent writes, metadata bindings, read-back checks,
  and receipts. Exchange conflicts reach the review queue.
- Scope boundary: Writes for companies, parameter templates, manufacturer parts, supplier parts,
  price breaks, parameters, and attachment links. Part and category creation sits behind an
  export-profile flag. No deletion. Only licence-filtered values. Throttling and request budgets
  apply. Apply refuses an instance profile without a write approval reference, and an instance
  whose schema digest differs from the profile.
- Data and artifact paths: `src/kn/interchange/inventree/export/`, `$DATA_DIR/exchange/inventree/`,
  `tests/interchange/inventree/`.
- Execution path: Work fixture-first with recorded responses, then run live on the test service.
- Acceptance gates: A plan is deterministic. A second apply is a no-op. Every written value reads
  back equal. A manual InvenTree edit to a KN-owned field is imported as an owner claim and never
  overwritten. A no-redistribution value never appears in a plan. An unapproved or drifted instance
  refuses to apply. The shared [book-rights fixture](../current/book-sources.md#export-exclusion)
  passes `check_export` for the plan.
- Documentation target: `current/inventree-exchange.md` listed in the
  [areas index](../current.md#areas).
```

## Implementation and decisions

`kn inventree plan` stores one document whose ID is the digest of its canonical JSON. Apply runs
that document through the exchange session, so read-back, scale and idempotence stay the journal's
rules. A second apply sends nothing when a `read_back_equal` receipt already holds the same value.

A blank counterpart field is filled. A counterpart value that KN has not written, and a later edit
of a field KN has written, become an owner claim (`owner_entered` against KN's `first_party`) and
an `owner_override` review item. They are not overwritten. An equal rank opens a `fact_conflict`
item and a journal review. Part and category creation stay off in `supply`. A price break adds the
supplier part it belongs to when the company, manufacturer part and part are already in the plan.

## Acceptance evidence

Status: accepted.

- `uv run pytest tests/interchange/inventree/test_write_export.py`: passed. The plan id is stable,
  a second apply sends nothing, a price rounded to scale 6 reads back equal, an owner edit is a
  claim and an `owner_override` review item, an unapproved profile and a drifted schema and an
  over-budget plan are refused, a manufacturer part without a part is blocked, and
  `check_export` passes for the book-rights fixture.
- `make test-inventree` was not the whole suite. The new live file was run on the seeded test
  stack: `tests/interchange/inventree/test_write_export_live.py` passed. The view-only token is
  `permission_denied`. The seed token creates a company, the read-back is equal, and a second
  apply sends nothing. The seed still matches its catalogue; the extra companies stay, because
  apply does not delete.
- `make ci`: passed. 2466 unit tests, and the catalog, contract, format, lint, type, complexity,
  fixture, documentation link, and spec-plan checks.

## Handoff

Before: 136 tasks, agent 114, human 22, agent tasks with human prerequisites 79. Statuses:
BLOCKED BY HUMAN 9, CLEAR 100, HUMAN-GATED 13, RUN NEEDED 14. Stages: DELIVERY 129, MODEL 7.
Priority agent task `inventree-write-export`. Priority human task `provide-supply-source-access`.

After: 135 tasks, agent 113, human 22, agent tasks with human prerequisites 79. Statuses:
BLOCKED BY HUMAN 9, CLEAR 99, HUMAN-GATED 13, RUN NEEDED 14. Stages: DELIVERY 128, MODEL 7.
Priority agent task `inventree-upgrade-check`. Priority human task `provide-supply-source-access`.

`inventree-exchange` stays open. `inventree-upgrade-check` and
`inventree-exchange-implementation-audit` no longer require this task.
`approve-inventree-write-exchange` requires `vl-itree-read-acceptance`.
The roles a write account needs are still the open item in the integration notes.
