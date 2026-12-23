# Space Domain Model

The [space domain model](../../design/domains/space.md#domain-model) is the registered storage
contract `kn.space.model` in the `space` schema. It holds the canonical pilot tables beside the
SATCOM snapshot projection `kn.space.satcom`. `kn.domains.space` supplies table specs, ODCS
emission, uncalibrated match profiles, IEEE band placement, SATCOM mapping extension points,
representative fixtures and an idempotent writer. No source parser writes these tables yet.
Importing SATCOM does not reinterpret snapshot rows as canonical facts.

## Check the model

```bash
source scripts/shared/common.sh && kn_load_env
uv run pytest tests/domains/space
make contract-check
KN_ENVIRONMENT=development make db-rebuild
```

`kn.domains.space.contract.binding_problems()` compares the reviewed table specs with the
registered contract. `satcom_boundary_problems()` refuses a shared table name or field ID.
`make ci` runs both through `tests/domains/space`. They fail when a reviewed column, type,
field ID or selection policy differs, or when SATCOM and canonical space share a table or ID.

## Storage contract

The packaged source is `src/kn/contracts/resources/space/1.0.0.json`. Reviewed copies under
`domains/space/contracts/` stay byte-identical. The registry still loads only files beside
`registry.json`; space ODCS contracts are package resources. The local reference catalog
resolves entity classes, match profiles, units and lineage. The contract registers 29 tables
and 415 fields after SATCOM in the [deployment set](data-contracts.md#deployment-set).
Canonical field IDs are `space.<table>.<column>`. SATCOM field IDs stay `space.satcom.*`.
Every table declares external human verification coverage.

The design page names `entity_id` as the object key. Canonical projections use `kn_id`, matching
the identity and supply contracts.

| Kind | Tables | Rows |
| --- | --- | --- |
| Object projections | `organization`, `launch_vehicle`, `launch_event`, `constellation`, `spacecraft_model`, `spacecraft`, `facility`, `terminal_model`, `service`, `tariff_plan`, `regulatory_record`, `program`, `contract_award` | One row per KN ID with selected facts, `kn.entityClass`, `kn.identity` and its match profile |
| Set projections | `organization_alias`, `organization_role`, `spacecraft_identifier` | One accumulated alias, role or qualified identifier, with `projected_at` and `fact_digest` |
| Observations | `launch_performance`, `launch_payload`, `orbital_shell`, `orbital_element_set`, `tariff_observation`, `service_metric`, `coverage_observation`, `delivery_path_segment`, `maturity_assessment`, `visibility_statistic`, `space_weather_observation`, `space_weather_alert`, `system_band_assignment` | One dated reading; never overwritten |

Projection and set rows carry `projected_at` and `fact_digest`, with lineage to
`kn.core.evidence.canonical_facts`. Observation rows carry claim, source, evidence, assertion
type, observed and recorded times, and an optional missing reason. Canonical observations do
not claim SATCOM snapshot lineage. Visibility statistics record derived lineage
`space.visibility-geometry-v1`. Unknown is never stored as zero. SQL foreign keys stay inside
this contract.

PostgreSQL enforces separate planned and actual launch times, cataloged and operational
spacecraft status, recurring versus activation and equipment tariff amounts, dry versus launch
mass, and terminal mass with its basis. A launch payload names exactly one spacecraft or
unresolved manifest entry. Coverage observations require `coverage_kind` and
`availability_status`. Visibility statistics and space-weather rows have neither field.

## SATCOM boundary

SATCOM keeps its 31 snapshot tables and `space.satcom.*` IDs. Canonical tables use the design's
singular names, so the two contracts share `space` without sharing a table. No rename or
backfill was required. `SATCOM_MAPPINGS` names candidate source tables; `IMPORT_WRITES_CANONICAL`
is false. A source spacecraft-model row may carry NORAD and COSPAR IDs; those IDs belong on
`spacecraft`, not `spacecraft_model`.

## Band, maturity, visibility and weather

`system_band_assignment.ieee_band` is the reviewed derived matrix column. A known frequency
range uses its center, so a range that crosses a band edge lands in one column. Otherwise the
stated designation maps to its IEEE letter band. Optical assignments fill `optical`. Lineage
records `space.ieee-band-v1`. One assignment fills exactly one role-by-band cell.

The maturity ladder is `simulation`, `bench`, `field`, `orbital_demonstration` and
`repeat_operation`. Current and historical-peak assessments stay separate rows.

`visibility_statistic` stores geometric visibility. `space_weather_observation` stores observed
or forecast indices. `space_weather_alert` stores issued watches, warnings, alerts and
summaries. None of these tables writes coverage or availability.

## Identity and seeds

Thirteen object classes have uncalibrated match profiles under
`domains/space/contracts/match-profiles/`. Weak attributes cannot block a match alone. Profiles
are not calibrated.

Reviewed space seeds add the missing `kb_extension` classes for the new tables. Regulatory
`licenses` maps to Organization and Facility; `Activity` is not an entity class. EUSPA
`serves_application` stays unmapped because an application segment is a concept, not a class.

## Fixtures and rebuild

`one_of_each()` writes one representative row of every canonical table. The combined
[model baseline](data-contracts/model-baseline.md) replays those rows with the SATCOM mixture.
The real SATCOM sample keeps model versus individual identity, mass bases, claim qualifiers
including `min`, `typical`, `max` and `nominal`, financial bases and missing reasons.

## Verification

- `uv run pytest tests/domains/space`: contract binding, SATCOM boundary, separate fields,
  IEEE placement, maturity bases, derived lineage, SATCOM mixture meanings and seed decisions.
- `tests/integration/test_space_model.py`: fixture insert, idempotent rewrite, presence and
  enum refusals on PostgreSQL.
- `make model-baseline`: two rebuilds with one row of every registered table, including the
  29 canonical space tables.
- `make seed-check`: reviewed space seeds match the staged proposal conversion.

Known limitations: no source loader or fact projection writes canonical space rows yet.
Match profiles stay uncalibrated. Geometry fixtures currently store null; PostGIS checks still
apply when a later writer supplies WKT.
