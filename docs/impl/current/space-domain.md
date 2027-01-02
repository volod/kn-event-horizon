# Space Domain Model

The [space domain model](../../design/domains/space.md#domain-model) is the registered storage
contract `kn.space.model` in the `space` schema. It holds the canonical pilot tables beside the
SATCOM snapshot projection `kn.space.satcom`. `kn.domains.space` supplies table specs, ODCS
emission, uncalibrated match profiles, IEEE band placement, SATCOM mapping extension points,
representative fixtures and the [writer](#writer) that fills every table from claims and selected
facts. No source of the space domain is enabled yet, so a synthetic source exercises it. Importing
SATCOM does not reinterpret snapshot rows as canonical facts.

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
The same suite regenerates the contract, its reference catalog and the 13 match profiles from
the table specs with `kn.domains.space.odcs.contract_document()`, `references_document()` and
`kn.domains.space.profiles.profile_document()`, and requires the committed bytes. An edit to an
enum, required flag, presence rule, index, unit or policy parameter therefore fails until
`write_reviewed()` and `write_profiles()` regenerate the files.

## Storage contract

The packaged source is `src/kn/contracts/resources/space/1.0.0.json`. Reviewed copies under
`domains/space/contracts/` stay byte-identical. The registry still loads only files beside
`registry.json`; space ODCS contracts are package resources. The local reference catalog
resolves entity classes, match profiles, units and lineage. The contract registers 33 tables
and 426 fields after SATCOM in the [deployment set](data-contracts.md#deployment-set).
Canonical field IDs are `space.<table>.<column>`. SATCOM field IDs stay `space.satcom.*`.
Every table declares external human verification coverage.

The design page names `entity_id` as the object key. Canonical projections use `kn_id`, matching
the identity and supply contracts.

| Kind | Tables | Rows |
| --- | --- | --- |
| Object projections | `organization`, `launch_vehicle`, `launch_event`, `constellation`, `spacecraft_model`, `spacecraft`, `facility`, `terminal_model`, `service`, `tariff_plan`, `regulatory_record`, `program`, `contract_award` | One row per KN ID with selected facts, `kn.entityClass`, `kn.identity` and its match profile |
| Set projections | `organization_alias`, `spacecraft_identifier`, `constellation_service_tag`, `spacecraft_model_band`, `terminal_model_system`, `terminal_model_band`, `service_constellation` | One accumulated alias, qualified identifier, tag, band or related object, with `projected_at` and `fact_digest` |
| Observations | `launch_performance`, `launch_payload`, `orbital_shell`, `orbital_element_set`, `tariff_observation`, `service_metric`, `coverage_observation`, `delivery_path_segment`, `maturity_assessment`, `visibility_statistic`, `space_weather_observation`, `space_weather_alert`, `system_band_assignment` | One reading that a source record states, with its claim and evidence |

The roles of a space organization are [classifications](object-identity.md#classifications) with
concepts of `space.organization_roles.scheme`.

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
range uses its center, so a range that crosses a band edge lands in one column. A center outside
the reviewed bands, from 3 MHz to 110 GHz, gives `unknown` with method `center_frequency`; the
stated designation never overrides a known range. A bound of zero or less, or a high bound below
the low bound, is refused. Without a range the stated designation maps to its IEEE letter band.
Optical assignments fill `optical`. Lineage records `space.ieee-band-v1`. One assignment fills
exactly one role-by-band cell. PostgreSQL requires both frequency bounds or neither; `ieee_band`
and `assignment_cell()` check the rest before a write.

The maturity ladder is `simulation`, `bench`, `field`, `orbital_demonstration` and
`repeat_operation`. Current and historical-peak assessments stay separate rows.
`maturity_pair_problems()` compares them by subject, configuration, basis and assessment date, so a
failed replication adds a later `current` row and leaves `historical_peak` unchanged.

`visibility_statistic` stores geometric visibility. `space_weather_observation` stores observed
or forecast indices with `kind` and `issue_time`, so an observation and a forecast of one interval,
and a later forecast for that interval, are separate rows.
`space_weather_alert` stores issued watches, warnings, alerts and summaries. None of these tables
writes coverage or availability.

## Writer

`kn.domains.space.projection.project()` keeps every table equal to the stored claims and facts.
`kn.review.facts` calls it in the transaction of each load, merge, split, review decision,
withdrawal and rebuild, so the rows and their claims commit or roll back together. The table specs
drive it: a table added to them needs no code here. A source needs only its
[mapping](ingestion-engine.md#mapping-rules).

- **Object tables** have a row for each object that has the class of the table and a selected value in
  it. A column without a selected value is null: unknown, in conflict or cleared. A value under
  conditions or for another audience does not fill a column. A reclassified object loses the rows of
  its former class, and a retired one keeps its rows.
- **Set tables** have a row for each member of an accumulated fact. A table with two member columns,
  such as the scheme and value of `spacecraft_identifier`, needs one source record for each member.
- **Observation tables** have a row for each reading. A reading is what one source record states
  now. A changed value corrects it. A `scheduled` change starts another reading and keeps the one
  before it, also when the change states a field for the first time. The declared order of the
  versions decides this, so a late version gives the same readings as an arrival in order. A source
  that reports a time series needs a record key with the date of the reading.
- A column that names an object holds the KN ID that stands for it now, so a merge moves the rows and
  the references. A reference to a split object keeps the KN ID that it named, because no source says
  which part it means.
- Two records can state one reading, and two objects one identifier. Both rows stay, so the indexes of
  the tables are not unique.

A human verification belongs to the exact row that the person saw. After the row changes, a rebuild
reports that verification as `orphan`.

The key of an observation is a content key of its claim and values. `valid_from` and `valid_to` come
from the claim times when the source maps no column for them, `received_at` from the capture time, and
`missing_reason` from a stated unknown number when no number is known. One claim gives both ends of the
validity: that of the newest version before the next scheduled change that states one. The precision
of these times stays with the claim.

A row that the claims do not fill is reported as `row_incomplete`, and the run is `partial`. An
observation has no row when a required value is missing, half of a pair is missing, a value is
outside its enum, type, unit or shape, its validity ends before it starts, or the band derivation
refuses it. It has none either when it names an object that KN does not know and the column requires
one, or when a withdrawn page was the only one that stated a part of it. The kept pages did not
state that reading. An object keeps its row, and only the value that does not fit is null. A mass
and its basis, or a time and its precision, fill their columns only when one source record states
both.

- A number has the unit of its column. A column without a unit, such as `service_metric.value_typical`,
  takes only a number without one, because another column names its unit.
- A shape has longitudes from -180 to 180 and latitudes from -90 to 90.
- A text in a key or an index has at most 1,000 bytes, and the texts of one observation at most 60,000
  together. Without this check one such text would stop the load of every record.
- Some columns say what a value means (`Table.qualified`): the currency and basis of an award, the
  precision and source of a point, the scheme of a legal identifier and the conditions of a power. Such
  a column is null when no source record states it together with the value.

An object row shows the newest recorded fact, also when a `scheduled` change has not started yet.
`evidence.canonical_facts` has its `valid_from`.

## Identity and seeds

Thirteen object classes have uncalibrated match profiles under
`domains/space/contracts/match-profiles/`. Weak attributes cannot block a match alone. Profiles
are not calibrated.

Reviewed space seeds add the missing `kb_extension` classes for the new tables. Regulatory
`licenses` maps to Organization and Facility; `Activity` is not an entity class. EUSPA
`serves_application` stays unmapped because an application segment is a concept, not a class.

## Fixtures and rebuild

`one_of_each()` gives one representative row of every canonical table. The combined
[model baseline](data-contracts/model-baseline.md) replays those rows with the SATCOM mixture.
`kn.domains.space.store.write()` inserts such given rows in the caller's transaction. A repeated row
is a no-op. A different row under a stored key fails the whole batch with `ValueError`, so a second
reading never silently replaces or loses the first. PostgreSQL compares the values, so a geometry
given as EWKT, such as `SRID=4326;POINT(30.5234 50.4501)`, repeats as a no-op. The real SATCOM
sample keeps model versus individual identity, mass bases, claim qualifiers including `min`,
`typical`, `max` and `nominal`, financial bases and missing reasons.

## Verification

- `uv run pytest tests/domains/space`: contract binding, SATCOM boundary, separate fields,
  IEEE placement, maturity bases, derived lineage, SATCOM mixture meanings and seed decisions.
- `tests/domains/space/test_readings.py`: the readings of a record after corrections and scheduled
  changes, also when one arrives late or a later page renews it, what a withdrawn page took from
  one, and the validity of each.
- `tests/domains/space/test_row_values.py`: a number whose unit is not that of its column.
- `tests/engine/test_space_rows.py`: one curated source whose mapping comes from the table specs
  fills every table. It covers repeats, corrections, new readings, scheduled changes, merge, split,
  reclassification, a record that leaves its object, withdrawal, reviews of a replaced row, incomplete
  readings, values qualified by another record, repeated grains and rebuilds. Each step compares the
  stored rows with a complete projection.
- `tests/engine/test_space_recovery.py`: a load, a correction and a merge that stop between the claims
  and the rows, and three versions in every order that matters, each with a rebuild.
- `tests/integration/test_space_model.py`: fixture insert, idempotent rewrite, refusal of
  changed content and of a moved point, a geometry round trip, separate weather observations
  and forecasts, and presence and enum refusals on PostgreSQL.
- `make model-baseline`: two rebuilds with one row of every registered table, including the
  34 canonical space tables.
- `make seed-check`: reviewed space seeds match the staged proposal conversion.
- `tests/integration/test_contract_governance.py` treats an unknown geometry warning as an error and
  checks that a type change is refused. Verification and the transactional rebuild in
  `tests/integration/test_satcom.py` register the PostGIS geometry type on the engine for SQLAlchemy
  and Alembic reflection. Verification checks geometry types and SRIDs directly against the
  PostgreSQL catalogue.

Known limitations: a `coverage_observation` whose shape has more than about 60,000 bytes of text has
no row and is reported, because its key holds the shape as text. The planned task
`space-coverage-shape-key` owns this.

Boundaries: no space source is enabled yet, and match profiles stay uncalibrated.
Representative fixtures store null geometry; the facility round trip covers a point, and PostGIS type,
SRID and `ST_IsValid` checks apply to every writer. Each observation row has one `missing_reason`; a
reading with one known and one unknown amount keeps the unknown as null without its own reason.
