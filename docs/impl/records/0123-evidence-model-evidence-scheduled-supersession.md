# Scheduled supersession

## Work contract

```markdown
#### evidence-scheduled-supersession

A known future change, such as a new tariff, must not hide the value that still applies.

- Serves: `evidence-model` -- [Evidence model](../design/spec.md#evidence-model)
- Agent status: CLEAR
- Dependencies: none.
- User-visible outcome: Claim reads and canonical selection at an explicit valid time return the
  value in force at that time, including a scheduled change from the same or another source.
- Scope boundary: `claims_as_of` and canonical selection at an explicit valid time. Fact
  projection, `facts_current_idx` and current-view readers stay unchanged. Each successor
  carries `revision_kind` (`correction` or `scheduled`) from its mapping rule, curated row or
  review decision; unknown means `correction`.
- Data and artifact paths: `src/kn/evidence/`, `tests/evidence/`.
- Execution path: Add failing regressions for every case in [selection at a valid
  time](../design/spec.md#selection-at-a-valid-time), then filter eligibility by validity before
  ranking and keep a scheduled successor from retiring its predecessor early.
- Acceptance gates: Every listed case returns its stated result, including a future-effective
  claim from another source under `latest_observed`, a corrected effective date and a
  postponed change. A query without a valid time is unchanged. Two rebuilds select identically.
- Documentation target: [Evidence model](current/evidence-model.md).
```

## Implementation and decisions

Record opened before implementation. Initial `make plan-status`: 157 tasks, 135 agent, 22 human;
BLOCKED BY HUMAN=9, CLEAR=121, HUMAN-GATED=13, RUN NEEDED=14; DELIVERY=149, MODEL=8. Priority
agent task: `evidence-scheduled-supersession`.

`kn.core.evidence` gained nullable `revision_kind` on claims. Null stays omitted from the claim
key, so existing keys are unchanged. Mapping rules, curated or native rows, and decided claims
can set `correction` or `scheduled`. Unknown means `correction`. Dates alone never decide the
kind. A scheduled field hash includes the kind; `correction` and an omitted kind hash alike.

At an explicit valid time, `claims_as_of` and `select` keep a claim only when its validity covers
that instant, and they apply that filter before ranking. A correction successor retires its
predecessor at every valid time. A scheduled successor retires its predecessor only from the
`valid_from` of the head of its correction chain, so a postponed change leaves the prior value
in force. After a successor ends, the predecessor does not return. A query without a valid time
keeps latest-recorded supersession. Fact projection still calls `select` without a valid time.

A decided claim may name a predecessor so a review decision can schedule a change. Lineage JSON
omits a null `revision_kind`, matching the other optional claim keys.

The rebuild integration check now expects both SATCOM and canonical space tables. That assertion
was left stale by `space-domain-contracts` and failed the local rebuild test.

Existing development databases need `KN_ENVIRONMENT=development make db-rebuild` to install the
new column. The evidence contract digest is
`fea5bee227c1db2a3e931a1f7c503ba78b083316eab5d0db9009d65adf96a37d`.

## Acceptance evidence

Status: accepted. Initial `make plan-status`: 157 tasks, 135 agent, 22 human; BLOCKED BY HUMAN=9,
CLEAR=121, HUMAN-GATED=13, RUN NEEDED=14; DELIVERY=149, MODEL=8. Priority agent task:
`evidence-scheduled-supersession`.

| Gate | Evidence |
| --- | --- |
| Every listed selection case returns its stated result | `tests/evidence/test_valid_time.py` covers the spec table, including a future-effective claim from another source under `latest_observed`, a corrected effective date and a postponed change |
| A query without a valid time is unchanged | `test_a_query_without_a_valid_time_keeps_the_latest_recorded_claim`; `claims_as_of` without a valid time still returns the scheduled successor |
| `claims_as_of` keeps the value in force | `tests/integration/test_evidence_valid_time.py`: scheduled predecessor until March, correction that moves the date, postponed change |
| Two rebuilds select identically | After each of two `KN_ENVIRONMENT=development make db-rebuild` runs, the same scheduled pair selected claim `141dc8ef...` at mid-February and `aa226f00...` at mid-March, both in `claims_as_of` and `select` |

Commands:

- `uv run pytest tests/evidence/test_valid_time.py tests/engine/test_mapping.py
  tests/engine/test_mapping_admission.py tests/identity/test_tracked_claims.py`: passed
- `uv run pytest tests/integration/test_evidence.py tests/integration/test_evidence_valid_time.py
  tests/integration/test_lineage_cli.py tests/integration/test_rebuild.py`: passed
- `KN_ENVIRONMENT=development make db-rebuild` twice, then the scheduled claim query above:
  identical keys
- `make db-verify`: Database schemas and roles verified
- `make ci`: 2579 passed

## Handoff

The task left the plan. After removal, `make plan-status` reports 156 tasks, 134 agent, 22
human; BLOCKED BY HUMAN=9, CLEAR=120, HUMAN-GATED=13, RUN NEEDED=14; DELIVERY=148, MODEL=8.
Priority agent task: `evidence-origin-corroboration`. Remaining space-model work is
`evidence-origin-corroboration` and `space-model-implementation-audit`.
