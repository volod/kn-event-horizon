# Space row writer

## Work contract

```markdown
#### space-row-writer

The canonical space tables have typed rows and fixtures, but no production writer fills them, and every
space source needs one.

- Serves: `space-elt` -- [Space ELT](../design/spec.md#space-elt)
- Agent status: CLEAR
- Discovered in: [Record 0177](records/0177-adhoc-space-portfolio-programs.md), D-1, and
  [record 0187](records/0187-data-contracts-compact-keys-implementation-audit.md), D-10
- Dependencies: The typed rows and `kn.domains.space.store.write`. Observed: the engine stores claims
  only, and the [space page](current/space-domain.md) states that no source loader or fact projection
  writes canonical space rows. `space.service.enabling_constellations` collects several objects in one
  text column without a declared key, and only a fixture writes it. `terminal_model.compatible_systems`
  names systems in the same way.
- User-visible outcome: Objects and observations of a mapped space source are in the `space` tables with
  their evidence.
- Scope boundary: One writer for every registered space table, driven by the table specs: object and
  set rows project the selected facts, and observation rows come from their claims. A table added
  later needs no writer change. No source parser.
- Data and artifact paths: `src/kn/domains/space/`, `src/kn/engine/`, `tests/domains/space/`,
  `tests/integration/test_space_model.py`.
- Execution path: Start from a synthetic curated source that states every table kind. Add the failing
  load, correction and rebuild, then the writer in the transaction of the batch.
- Acceptance gates: The synthetic source fills each table kind. A repeated load adds nothing. Observation
  keys are deterministic. A changed fact updates its projection and a new reading adds a row. A merge
  moves the rows of an object. A withdrawn claim leaves no current row. A rebuild gives identical rows.
  The constellations of a service and the systems of a terminal are rows with declared KN IDs, and
  `tests/integration/undeclared_keys.py` lists no planned exception.
  `make ci` and `make ci-local` pass.
- Documentation target: `current/space-domain.md` listed in the [areas index](current.md#areas).
```

## Failure cases

All cases run on one synthetic curated source whose mapping comes from the table specs, so each
registered table has a record (`tests/engine/test_space_rows.py`).

- Order and time:
  - A changed value of an object updates its row, and a changed value of a source record corrects its
    reading. A new source record adds a reading. A `scheduled` change keeps the reading before it.
  - A merge and a split move the rows of an object and every reference to it.
  - Two records state one reading of one subject, and two objects one identifier: both rows stay.
- Recovery:
  - The same file again, a replay of its archive run and a complete projection change no row.
  - A rebuild gives identical rows after a correction, a merge and a withdrawal.
  - A capture is withdrawn: its readings and the values that only it stated are gone at once.
- Bad input:
  - A reading without a required value, with half of a pair or with a value outside the contract gives
    no row. The run is `partial` with `row_incomplete`, and the other records load.
  - A mass from one source and its basis from another one never make one pair.
- Scale: a load reads only the records that it changed and the objects that it touched, by index, and
  never the other readings of an object.

## Implementation and decisions

`kn.domains.space.projection.project()` runs at the end of `kn.review.facts.refresh_from`, which every
load, merge, split, decision, withdrawal and rebuild already calls in its transaction. Object and set
rows come from the current selected facts, observation rows from the claims of their source record. The
table specs name the columns, keys, units, enums and null rules, so a new table needs no code.

- **A reading is what one source record states now.** The existing supersession rule already says
  that an unknown change is a correction, so a changed value corrects the row and a new record adds
  one. A `scheduled` change starts another reading. A source with a time series puts the date in its
  record key.
- **Several values are rows.** `constellation.service_tags`, `spacecraft_model.rf_bands`,
  `terminal_model.rf_bands`, `terminal_model.compatible_systems` and `service.enabling_constellations`
  held several values in one text column. They are now `constellation_service_tag`,
  `spacecraft_model_band`, `terminal_model_band`, `terminal_model_system` and `service_constellation`.
  The last two hold declared KN IDs. The contract has 34 tables and 430 fields.
- **Indexes are not unique.** Two records, two sources or a merge can state one reading or one
  identifier. A unique index would then stop the load, the merge or the rebuild of everything.
- **Refused values are reported, not guessed.** The claim stays stored. The row or the value is left
  out, the log names the table, subject and fields, and the run is `partial` with `row_incomplete`.
- **Work follows the change.** A load and a retention sweep read the source records that changed, by
  index. Only a merge, a split or a complete projection reads all records of an object.
- **A mapping can state every column.** It got the type `timestamp`, one object value for a registered
  relation that is not a set, and the times and revision kind of the record on relations.

No existing format is read in two ways: the contract changed in place and the local database was rebuilt.

## Discovered work

| ID and affected path | Trigger, evidence, expected and observed behavior, impact, root cause | Verified fix and check result or linked task ID and acceptance check |
| --- | --- | --- |
| D-1 `src/kn/domains/space/tables_craft.py`, `tables_objects.py` | Major. `constellation.service_tags`, both `rf_bands`, `terminal_model.compatible_systems` and `service.enabling_constellations` have the policy `accumulate` and one text column. Expected: each value has a place. Observed: a second value has none. Root cause: the model had no rows for a set of values | Fixed: five set tables. `test_every_table_is_filled_once_and_rebuilt_alike`; `undeclared_keys.py` has no planned exception |
| D-2 `src/kn/domains/space/emit.py` | Major. The table specs declared unique indexes on a grain, such as `space_weather_observation_issue_idx`. Two records of one forecast, two sources, or a merge of two objects with one identifier break them. Expected: both rows. Observed: the insert fails, and with it the whole load, merge or rebuild. Root cause: the grain of a source statement was taken for an identity | Fixed: indexes are not unique. `test_two_records_of_one_grain_keep_their_rows`, `test_a_forecast_and_an_observation_of_one_interval_stay_separate_rows` |
| D-3 `src/kn/domains/space/tables_objects.py` | Minor. `facility.geometry` and `geometry_precision` had no update policy, so no fact could select them. Root cause: a spec without a policy was not refused | Fixed: policy `priority`; the facility row of `test_every_table_is_filled_once_and_rebuilt_alike` |
| D-4 `src/kn/engine/mapping/values.py` | Major. No mapping type could state a timestamp, so `orbital_element_set`, `space_weather_observation` and `space_weather_alert`, which require a stated time, could not be filled, and the optional times of eight tables stayed empty. Root cause: the value types of mappings did not follow the contract types | Fixed: type `timestamp`, `test_a_timestamp_is_one_text_for_one_instant` |
| D-5 `src/kn/engine/loader.py` | Major. Every relation became a set, also for a field that holds one object. A changed target ended one member and added another one. Expected: the new provider of a service. Observed with the old rule: `provider_kn_id` is null after the change. Root cause: the mapping did not read the cardinality that the contract declares | Fixed: one object value for a registered field that does not accumulate. `test_a_registered_field_decides_how_many_targets_a_relation_has`, and the changed provider in `test_a_change_updates_a_row_and_a_new_record_adds_a_reading` |
| D-6 `src/kn/engine/mapping/records.py` | Minor. A relation had no claim times and no revision kind, although its record states them for all fields. A scheduled change of an operator applied at once. Root cause: relations were built beside the fields | Fixed: relations carry both; the same mapping test |
| D-7 `src/kn/engine/mapping/rules.py` | Minor. A mapping could state a KN ID, a content key or a version digest as plain text. Nothing needs that. Root cause: admission read the type of a field, not its key role | Fixed: refused at admission. `test_a_source_states_no_key_of_kn_and_relates_only_kn_ids` |
| D-8 `src/kn/domains/space/row_values.py` | Minor. A mapping does not check enums, whole numbers, partial dates in text fields, shapes or null rules. Such a claim has no place in a typed row | Fixed in the writer: refused and reported. `test_an_incomplete_reading_has_no_row_and_is_reported` |
| D-9 `src/kn/db/access.py` | Major. The loader role had no right to delete in `space`, so a correction, merge or withdrawal would fail outside a superuser session. Root cause: only inserts were known | Fixed: `DELETE` on the canonical tables only, not on the SATCOM snapshot |
| D-10 `src/kn/db/rebuild.py` | Minor. A human verification of a space row that a rebuild does not write again stayed `pending`, while the same case in `evidence` is `orphan`. Root cause: the list of contracts with derived rows was not extended | Fixed: `kn.space.model` is in the list. `test_a_review_of_a_replaced_row_has_no_target_after_a_rebuild` gave `pending` before |
| D-11 `src/kn/contracts/resources/evidence/claims/1.0.0.json` | Minor. Withdrawn claims had no index by source version, so each load would scan all of them | Fixed: `withdrawn_claims_version_idx` |

## Acceptance evidence

Status: accepted.

| Gate | Result |
| --- | --- |
| The source fills each table kind, a repeat adds nothing, keys are deterministic | `test_every_table_is_filled_once_and_rebuilt_alike`: 34 tables, each observation key equals the one derived again from its row |
| A changed fact updates its projection, a new reading adds a row | `test_a_change_updates_a_row_and_a_new_record_adds_a_reading`, `test_a_scheduled_change_keeps_the_reading_before_it`, `tests/domains/space/test_readings.py` |
| A merge moves the rows of an object | `test_a_merge_and_a_split_move_the_rows_of_an_object` |
| A withdrawn claim leaves no current row | `test_a_withdrawn_capture_leaves_only_what_another_one_states` |
| A rebuild gives identical rows | Every test of `tests/engine/test_space_rows.py` except the one for repeated grains rebuilds the database and compares all tables |
| Constellations of a service and systems of a terminal are rows with declared KN IDs | `service_constellation`, `terminal_model_system`; `undeclared_keys.py` has no planned exception |
| `make ci-local` on the final production code | Pass: 3258 unit and 764 database tests, 1 recovery history and SKOS |
| `make ci` | Pass, as part of `make ci-local` |
| `make ci-task` on the tree without the task in the plan | Pass: the static checks, 3311 unit and database tests and 3 heavy tests |
| `make test-integration`, all files | Pass: 764 tests |
| `make test-heavy` for the changed heavy tests, the model baseline, and the heavy rebuild, review and snapshot tests | Pass: 9 tests |
| `make db-rebuild` of the local `kn` | Pass. `kn_loader` and `kn_space_loader` may delete in the canonical tables and not in `satcom_rows` |
| Planted defects | With every relation as a set, the test of D-5 fails. With the earlier list of contracts, the test of D-10 fails |

No gate was skipped. The test of D-10 was added after `make ci-local` and passed in `make ci-task`;
no production code changed after it. An earlier run of `tests/engine` and `tests/integration` was
stopped at about 92% by its own time limit, with one failure that it did not name. It is no
evidence. The complete run above covers the same files.

## Task review

Not required, the group audit reviews it.

## Handoff

- Before: 195 tasks, 171 agent and 24 human, with 156 CLEAR and 13 from discovered work. After:
  194 tasks, 170 agent and 24 human, with 155 CLEAR and 12 from discovered work.
- `space-rows-implementation-audit` is ready. `late-relation-targets` names the new module
  `src/kn/engine/relations.py`. No new task was needed.
- Affected: `space-elt` and `ingestion-engine`. Registry status is unchanged, because no space
  source is enabled.
