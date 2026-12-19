# Space domain contracts

## Work contract

```markdown
#### space-domain-contracts

Canonical space tables must represent the preserved source examples without conflating their meanings.

- Serves: `space-elt` -- [Space ELT](../design/spec.md#space-elt)
- Agent status: CLEAR
- Execution stage: MODEL
- Dependencies: [Space domain model](../design/domains/space.md#domain-model) and the initial
  [space example dataset](current/data-contracts.md#source-preservation-and-import).
- User-visible outcome: The `space` schema holds every pilot table, with claim links,
  coverage-kind and availability vocabularies, and space selection policies.
- Scope boundary: Contracts, domain policies, and fixtures. No source parsers.
  Adopt common identity, evidence and verification traits and declare extension points for source
  mappings. SQL/fixture rebuilds validate this task without a running ingestion pipeline.
  Resolve the physical/field-ID boundary between existing SATCOM snapshot projections and
  canonical space tables now. Never register two contracts over the same table or reinterpret
  imported rows as canonical facts. Any required internal rename has an explicit adapter/backfill
  mapping that preserves all source files, cells and snapshot identifiers. Add the
  `delivery_path_segment`, `maturity_assessment` and `system_band_assignment` tables.
  Decide whether space ODCS contracts are package resources or load through a reviewed
  registry path rule for `domains/space/contracts/`.
- Data and artifact paths: `domains/space/contracts/`, `src/kn/domains/space/`,
  `tests/domains/space/`.
- Execution path: Write the contracts from the design page, add the missing ontology classes as
  reviewed seed rows as needed, compile, and rebuild. Resolve the two pending seed relations
  (regulatory Activity and EUSPA concept endpoints) without conflating classes and concepts.
- Acceptance gates: Every table compiles and rebuilds. Fixtures prove that planned and actual
  launches, cataloged and operational status, and recurring and one-time tariff amounts cannot be
  stored in the same field. Reuse the real SATCOM mixture to preserve model versus individual
  spacecraft identity, mass bases, claim qualifiers, financial bases and missing reasons.
  A band assignment fills exactly one matrix cell, the maturity ladder has no commercial
  stage, and current and historical-peak maturity stay separate. A reviewed derived IEEE band
  field places each assignment by its center frequency, with lineage. The
  `visibility_statistic`, `space_weather_observation` and `space_weather_alert` tables keep
  geometry, forecasts and observations apart from coverage and from each other.
- Documentation target: A new `current/space-domain.md` page listed in the
  [areas index](current.md#areas).
```

## Implementation and decisions

Registered `kn.space.model` with 29 tables and 415 fields in schema `space`, after SATCOM.
Canonical tables use singular names and `space.<table>.*` field IDs. SATCOM keeps its 31
snapshot tables and `space.satcom.*` IDs. The names do not collide, so no rename or backfill
was required. Object projections use `kn_id`, matching identity and supply, rather than the
design page's `entity_id`. Set projections carry `projected_at` and `fact_digest`. Canonical
observations keep claim and evidence provenance and do not claim SATCOM snapshot lineage.
Visibility statistics record derived lineage `space.visibility-geometry-v1`.

Space ODCS contracts are package resources under `src/kn/contracts/resources/space/`. Reviewed
copies under `domains/space/contracts/` stay byte-identical. The registry still loads only
files beside `registry.json`.

`delivery_path_segment`, `maturity_assessment` and `system_band_assignment` are registered.
`ieee_band` is derived from center frequency, then stated designation, with lineage
`space.ieee-band-v1`. Match profiles are uncalibrated. SATCOM mappings are extension points
and do not write canonical rows.

Reviewed seeds add 13 `kb_extension` classes. `licenses` maps to Organization and Facility.
`Activity` is not a class. `serves_application` stays unmapped because an EUSPA segment is a
concept.

The real SATCOM mixture uses claim qualifiers `min`, `typical`, `max` and `nominal`; those
values joined the closed qualifier vocabulary.

## Acceptance evidence

Status: accepted. Initial `make plan-status`: 158 tasks, 136 agent, 22 human; BLOCKED BY HUMAN=9,
CLEAR=122, HUMAN-GATED=13, RUN NEEDED=14; DELIVERY=149, MODEL=9. Priority agent task:
`space-domain-contracts`.

| Gate | Evidence |
| --- | --- |
| Every table compiles and rebuilds | `kn contract lint` and `make contract-compile` registered `kn.space.model` digest `985487dad7a3ad5d4b9b5443f5341aeb4e4f6b9f0353f24f63adfc32d493a8e4`. `KN_ENVIRONMENT=development make db-rebuild` and `make db-verify` succeeded. `make model-baseline` replayed one row of every registered table, including the 29 canonical space tables. |
| Planned and actual launches, cataloged and operational status, and recurring and one-time tariff amounts cannot share a field | `tests/domains/space/test_contract.py` and `test_fixtures.py`; PostgreSQL presence checks in `tests/integration/test_space_model.py` |
| Real SATCOM mixture keeps model versus individual identity, mass bases, claim qualifiers, financial bases and missing reasons | `tests/domains/space/test_fixtures.py` reads `tests/domains/space/satcom/real_sample.json` |
| A band assignment fills exactly one matrix cell; IEEE band uses center frequency with lineage | `tests/domains/space/test_policies.py`; contract lineage `space.ieee-band-v1` |
| Maturity ladder has no commercial stage; current and historical-peak stay separate | `test_policies.py`; PostgreSQL refuses stage `commercial` |
| Visibility and weather stay apart from coverage and each other | Contract field sets in `test_contract.py` |
| Missing ontology classes and pending seed relations | `make seed-check`; space terms 316; `licenses` accepted; `serves_application` still `needs_mapping` |

Commands:

- `uv run pytest tests/domains/space`: 42 passed
- `uv run pytest tests/integration/test_space_model.py tests/integration/test_semantic_seeds.py`:
  6 passed
- `make model-baseline`: 1 passed
- `make seed-check`: reviewed space seeds match staged conversion
- `make contract-check`: registered contracts lint and generated output match
- `make ci`: 2563 passed

## Handoff

The task left the plan. After removal, `make plan-status` reports 157 tasks, 135 agent, 22
human; BLOCKED BY HUMAN=9, CLEAR=121, HUMAN-GATED=13, RUN NEEDED=14; DELIVERY=149, MODEL=8.
Priority agent task: `evidence-scheduled-supersession`. Remaining space-model work is
`evidence-scheduled-supersession`, `evidence-origin-corroboration` and
`space-model-implementation-audit`. No source parser writes canonical space rows yet.
