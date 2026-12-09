# Supply model contracts

## Work contract

```markdown
#### supply-model-contracts

Parts, orderable variants, and supplier offers need typed, identity-aware contracts that every
domain and counterpart shares.

- Serves: `part-supply-model` -- [Part and supply model](../design/spec.md#part-and-supply-model)
- Agent status: CLEAR
- Execution stage: MODEL
- Dependencies: The proposed [vendor coverage matrix](current/part-supply-model.md), including its
  attribute dictionary decisions and licence findings.
- User-visible outcome: The `supply` schema holds organization roles, product families and models,
  manufacturer parts, orderable variants, and supplier offers. It also holds price, stock, and
  lead-time observations, declared lifecycle, compliance and trade claims, physical and packaging
  attributes, document references, and substitute relations. Each identity class has a match
  profile.
- Scope boundary: Contracts, constraints, selection policies for supply fields, and fixtures.
  Own the shared attribute dictionary, typed measurement/observation shapes, unit/condition rules
  and comparison-profile interfaces from the vendor coverage work. Domains extend these definitions
  instead of supplying a competing base later. Author match profiles against the early identity
  profile schema; no scored matcher or source parser is needed to validate the model.
- Data and artifact paths: `contracts/core/supply/`, `src/kn/supply/`, `tests/supply/`.
- Execution path: Write the contracts from the coverage matrix, compile, and rebuild. Fix its
  proposed field IDs, types, units, and condition names, including the 136 supply-owned attribute
  dictionary rows, and set the matrix status to `fixed`. Add fixture-first tests for the
  specification's rules.
- Acceptance gates: One MPN from two manufacturers is two parts. Packaging variants give one
  manufacturer part, two orderable variants, two offers, and one part count. A price break without
  quantity, currency, or observed time is rejected. Stock observations form a time series with
  stale labels. A substitute never merges identities. Origin is never inferred from headquarters.
- Documentation target: `current/part-supply-model.md` listed in the
  [areas index](current.md#areas).
```

## Implementation and decisions

The prerequisite vendor coverage matrix (record 0083) was available with its licence findings and
attribute dictionary decisions. Registered `kn.core.supply` adds 24 tables and 255 fields to the
`supply` schema after the evidence claims, bringing the deployment set to 106 tables and 1,046
fields. The editable baseline stays at `1.0.0`; no dependency or Alembic revision was added,
because the baseline creates every registered contract from its metadata.

- Matrix fixed: status `fixed`; 121 field IDs (114 proposed plus `family.manufacturer`,
  `model.manufacturer`, `model.family`, `part.model`, `parameter.value_text`,
  `parameter.normalized_unit`, `parameter.conversion_rule`). Quantity fields store the registry's
  normalized unit (`m`, `kg`, `K`, `s`), dates are partial ISO dates, and
  `parameter.conditions` is a canonical JSON condition set. The CMRT and material declaration
  became cited URIs on compliance declarations. The 119 parameter rows name one registry `unit`,
  alternative `units`, or `unit_rule: by_modality`; the six modality rows gained the `modality`
  condition and both curves an `x_unit`. Checks refuse units outside the shared registry.
- Contract: one column per matrix field with the same stable ID; structural keys and provenance
  use `supply.<table>.<column>`. Seven object projections carry `kn.entityClass`, `kn.identity`
  with their match profile, `projected_at`, `fact_digest` and lineage to canonical facts. Set
  projections hold roles, brands, aliases, tax IDs and part aliases. Claim-backed tables hold the
  offer time series, cited declarations, parameter observations, document links, media, vendor
  categories and substitute relations, with source, source version, evidence, assertion type and
  observed and recorded times. Presence rules give one statement per compliance or trade row, a
  notice ID with its kind and a normalized unit with its rule; unique indexes give one part per
  manufacturer and normalized MPN and one offer per supplier and SKU.
- Selection policies: every matrix field declares `kn.updatePolicy` under the specification's
  mode table (10 fixed, 16 latest observed, 42 accumulate, 53 priority; 22 high impact). Compliance
  and trade fields require primary evidence, so an inferred origin is never eligible.
- Match profiles: product family, product model and document reference join the four existing
  supply class profiles, uncalibrated. Names never discriminate.
- `kn.supply`: typed projection and claim-backed rows reusing the evidence `Record` keys, the
  attribute dictionary with domain extension that refuses redefinition, `observe` for exact
  parameter normalization, `compare` under `supply.parameter-strict-v1`, offer series freshness
  labels with source thresholds, `declared_origin`, the matrix binding check, the domain
  extension check, and a savepoint writer. The evidence writer's row function became public
  `write_row` for reuse. The shared unit registry gained the dictionary's units.
- Design choices: projections store current selected facts, while every reading and declaration
  is its own claim-backed row, so time series never overwrite. Parameter claims are observations
  with `accumulate` policies; comparison happens only under a profile. No projection engine or
  source loader was in scope.
- Review findings during implementation: the cognitive complexity gate (limit 15) flagged the
  matrix unit check (17) and parameter value typing (18); both were split at the shape and unit
  seams. A planted invalid month passed PostgreSQL's partial-date check, which validates the shape
  only, as record 0044 noted; the integration test plants a malformed shape. Degrees per hour
  have no exact factor to degrees per second, so the registry normalizes angular rate to `deg/h`.

## Acceptance evidence

Status: accepted. Initial `make plan-status`: 147 tasks, 123 agent, 24 human; BLOCKED BY HUMAN=10,
CLEAR=109, HUMAN-GATED=14, RUN NEEDED=14; DELIVERY=136, MODEL=11.

| Gate | Evidence |
| --- | --- |
| One MPN from two manufacturers is two parts | `tests/supply/test_gates.py` compares identity keys, case and blank variants of one manufacturer's MPN, and the manufacturer in every part blocking key; `tests/integration/test_supply.py` stores both parts and refuses a third row for the same manufacturer and normalized MPN through `manufacturer_parts_identity_idx` |
| Packaging variants give one part, two variants, two offers and one part count | `parts_offered` returns one part; the PostgreSQL join counts 2 variants, 2 offers and 1 part |
| A price break without quantity, currency or observed time is rejected | Typed rows refuse each omission, a zero break, a lowercase currency, a negative or float price and a naive time; the generated JSON Schema and PostgreSQL `NOT NULL` refuse each omission |
| Stock observations form a time series with stale labels | Two readings have distinct keys and are both stored; `label` gives `superseded`, `current` and `stale` with the age, honours a source threshold, and ignores readings not yet observed or recorded at the as-of time |
| A substitute never merges identities | A substitute of a part with itself is refused, the relation keeps both KN IDs, and no match profile reads a `substitute.` field; substitutes use `accumulate` |
| Origin is never inferred from headquarters | `declared_origin` returns nothing for an organization seated in DE without a declaration and the declared country with one; derived, reported and observed trade rows are refused; the origin policy needs primary evidence; no channel maps an origin and `hq_country` maps only to `organization.country` |
| Field IDs, types, units, conditions and the 136 supply rows are fixed; status `fixed` | `binding_problems` finds no difference and reports planted ones; the coverage checks refuse unregistered units and missing modality conditions; the dictionary types all 119 parameters |
| Each identity class has a match profile | Seven profiles validate against the profile schema and use matrix fields |

- `make contract-compile`: 80 `kn.core.supply` artifacts generated and reviewed; other contracts
  unchanged. The CLI contract-list goldens gained the supply line.
- `uv run pytest tests/supply`: 110 passed; planted-defect cases cover each refusal.
- PostgreSQL acceptance used disposable databases with the normal baseline; `make db-up` refused
  the changed contract set on the shared development database, as designed, and it was not
  rebuilt. After `source scripts/shared/common.sh`, `kn_load_env` and `kn_db_test_env`, the
  runner is `.venv/bin/python "$DATA_DIR/supply/contracts-20261209/run_acceptance.py" [targets]`.
  The supply tests and combined model baseline passed 14 of 14
  (`$DATA_DIR/supply/acceptance-a31ec062/`). The full `tests/integration` run passed 174 of 175
  (`$DATA_DIR/supply/acceptance-5fb42cdc/`). The one failure is the identity write-scale benchmark
  at a 2.311 ratio against its 2.0 limit, the pre-existing finding ISC-04 of record 0058 that
  [`performance-gate`](../plan.md#performance-gate) owns; this change does not touch identity
  submission.
- `make ci`: passed, 1,863 unit tests, with the integration tests deselected and run separately as
  above (`$DATA_DIR/supply/contracts-20261209/ci-2.log`). The first run failed the complexity gate,
  fixed as recorded above.
- `make lint-md lint-doc-links lint-spec-plan`, `git diff --check`: passed.

## Handoff

The task left the plan. `part-supply-model-implementation-audit` lost its only `Requires` entry and
names the supply contracts in `Dependencies`; `microelectronics-domain-contracts` links the
shared definitions on the current-state page. Final `make plan-status`: 146 tasks, 122 agent,
24 human; BLOCKED BY HUMAN=10, CLEAR=108, HUMAN-GATED=14, RUN NEEDED=14; DELIVERY=136, MODEL=10.
Next required agent priority is `part-supply-model-implementation-audit`.

`part-supply-model` remains `planned` until its audit; the registry row now links the current-state
page. The integrated development baseline covers supply fixtures. Source loaders, the canonical
fact projection into the object tables, InvenTree unit mapping and interchange exposure belong to
the crawler, exchange and interchange tasks. No commit or push was made.
