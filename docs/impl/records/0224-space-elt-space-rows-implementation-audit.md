# Space rows implementation audit

## Work contract

```markdown
#### space-rows-implementation-audit

Every space source and program record goes through this writer, so its errors would repeat in each.

- Serves: `space-elt` -- [Space ELT](../design/spec.md#space-elt)
- Agent status: CLEAR
- Dependencies: The accepted task records of the group and the [implementation
  audit](../guide/planning-workflow.md#implementation-audits) checks.
- User-visible outcome: Space sources build on a verified writer with known limitations.
- Scope boundary: Focus: projections and observations, corrections, merges and splits, withdrawal,
  interrupted batches and rebuild order. Fixes only; new behavior becomes plan tasks.
- Data and artifact paths: `src/kn/domains/space/`, `src/kn/engine/`, `tests/`, `docs/impl/plan.md`,
  and the task record.
- Execution path: Rerun the group's acceptance commands, then work through the audit checks.
  Interrupt a batch between claims and rows, and replay a late correction.
- Acceptance gates: Claims and rows never disagree after a retry or a rebuild. Every finding has a
  severity, evidence, and a disposition, no `blocker` is accepted, and every fix starts from a failing
  regression test. `make ci` passes with the scheduled tasks in the plan.
- Documentation target: `current/space-domain.md` listed in the [areas index](current.md#areas).
```

The group is one task, [record 0223](0223-space-elt-space-row-writer.md). It started from revision
`0bf0fdf` and ends at `b39328b`.

## Failure cases

- Order and time: three versions of one tariff record, with a correction and a scheduled change,
  arrive in three orders and give the same readings (`tests/engine/test_space_recovery.py`).
- Recovery: a first load, a correction and a merge stop after the claims and facts and before the
  rows. Nothing of them is visible, the next load completes them, and a rebuild gives the same rows
  (same file). A withdrawn page that scheduled a change, renewed by two later pages, stays one change
  (`tests/domains/space/test_readings.py`).
- Bad input: a text that fits no key or index, a point outside the Earth, a validity that ends
  before it starts and a number in another unit leave out their own row or value. The other records
  load (`test_an_incomplete_reading_has_no_row_and_is_reported`,
  `tests/domains/space/test_row_values.py`).
- Scale: the order of the versions comes from the tracked history of the record that changed. No check
  reads another record.

## Implementation and decisions

- **The tracked history of a record decides its readings.** The writer ordered scheduled changes by
  their recording time and repaired that order from the chains of claims. A field without a predecessor
  has no chain, so its place was lost. `Fields.since` in `kn.identity.tracking.slots` gives the first
  version that states a claim, from the history that the tracker already keeps. `readings()` became one
  rule: a value holds from the scheduled version that stated it, or from that of the value it corrects,
  until a later one replaces it.
- **What says what a value means comes with the value.** `Table.qualified` names these columns. It
  is a rule of the writer and no part of the storage contract. An award without a currency keeps its
  amount.
- **A late version always projects its record.** The readings are a function of the history, so a new
  claim is not the only thing that changes them.
- **An observation states an unknown target as unknown.** The claim has `cannot_verify` and the key
  that the source gave. Selection never takes it as a value. A retired object is still named. Fields
  of objects keep the earlier rule, because each of them is a fact of its own.
- **Limits are checked before the insert.** PostgreSQL and the key derivation fail the statement, and
  with it the load of every other record.

Decisions that would be expensive to change later: the content key of an observation covers its values
and its claim, so a correction replaces a row and its human verification. Indexes are not unique. One
`missing_reason` serves a whole row. `kn.review` calls the space writer directly;
`supply-row-writer` decides whether a second domain needs a common seam.

## Audit checks

| Check | Result |
| --- | --- |
| Implementation validation | The gates of record 0223 reproduce through `make ci-release`. The current page matched, except for the limits below |
| Specification conformance | Planned and actual times, catalog and operational status, and the tariff amounts stay separate columns. Unknown values are null. D-3 and D-4 broke "stated value with currency and basis" and the range check of a shape |
| Design scope | The decisions above. A table or a column added to the specs needs no writer change. Sources need only a mapping |
| Corner cases | The failure cases above, and the cases of record 0223. Two processes cannot write at once, because every load takes the identity lock first |
| Best practices | Typed, logged without values, no new dependency. The loader role can delete only in the canonical tables |
| Debt | The repair of the recording order is gone. No open `TODO`, no skipped check |

## Discovered work

| ID and affected path | Trigger, evidence, expected and observed behavior, impact, root cause | Verified fix and check result or linked task ID and acceptance check |
| --- | --- | --- |
| D-1 `src/kn/review/settle.py` | Major. An identity decision moves the only record that states a class away from an object (`Unlink`). Expected: the object leaves the table of that class, as after a rebuild. Observed: the live `program` row stayed and a complete projection removed it, so claims and rows disagreed. Root cause: only a reclassification and a new class settled the typed rows | Fixed: an unlink settles them too. `test_an_object_has_rows_only_in_the_tables_of_its_classes` |
| D-2 `src/kn/domains/space/readings.py` | Major. A scheduled change states a field for the first time, for example 50 per month, then 60 with "three months free". Expected: the promotion only in the later reading. Observed: in both. Root cause: readings followed the chain of each claim, and a first claim has none | Fixed: the declared order of the versions decides. `test_a_field_that_a_scheduled_change_adds_is_not_in_the_reading_before_it`, `test_a_late_version_gives_the_readings_of_an_arrival_in_order` |
| D-3 `src/kn/domains/space/object_rows.py` | Major. One record states an award of 100 without a currency, another one only the currency EUR. Expected: no currency. Observed: 100 EUR. The same for the precision and source of a point, the scheme of a legal ID and the conditions of a power. Root cause: only pairs with a null rule were checked for one source record | Fixed: `Table.qualified`. `test_what_qualifies_a_value_comes_from_the_record_that_states_it` |
| D-4 `src/kn/domains/space/row_values.py` | Minor. `POINT(500 100)` was stored. The [space design](../../design/domains/space.md#coverage-geography-and-pricing-rules) promises a range check, and `ST_IsValid` has none. Root cause: the promise had no code | Fixed: the writer checks longitude and latitude. The same test as D-3 |
| D-5 `src/kn/domains/space/observation_rows.py` | Major. One text of 70,000 characters in `launch_performance.conditions`. Expected: that record has no row and the others load. Observed: `E_INPUT`, and no record of the page loads. Root cause: the size limit of a key was not checked before the derivation | Fixed: `fits_row_key`. `test_an_incomplete_reading_has_no_row_and_is_reported` |
| D-6 `src/kn/domains/space/row_values.py` | Major. An alias of 6,400 characters. Expected and observed as in D-5, with `E_DATABASE`, because an index entry has at most 2,704 bytes. Same root cause as D-5: a limit of the storage was not checked before the insert | Fixed: `oversized`, for keys and indexed columns. The same test |
| D-7 `src/kn/domains/space/row_values.py` | Major. A mapping gives `service_metric.value_typical` the unit `ms`, and the record states 50 and `ms`. Expected: 50 `ms`, or no row. Observed: 0.05 `ms`. Root cause: the unit was compared only for a column that declares one | Fixed: another unit than that of the column is refused, also when the column has none. `test_a_number_with_another_unit_than_its_column_is_refused` |
| D-8 `src/kn/domains/space/observation_rows.py` | Major. A version states only some fields and a validity from July. The other fields keep their claims with January to June. Expected: from July. Observed: July to June. A late version also replaced the validity by its own earlier one. Same root cause as D-2, and each end came from another claim | Fixed: one claim gives both ends, and a row whose validity ends before it starts is refused. `test_one_claim_gives_both_ends_of_the_validity_of_a_reading` |
| D-9 `src/kn/engine/mapping/rules.py` | Minor. A mapping can name a column that KN fills from the claim. With `observed_at` every row is refused, and with `projected_at` the claim is stored and never used, without a report. Root cause: admission read the key role of a field, not the time and evidence roles of its table | Fixed: refused at admission for every contract. `test_a_source_states_no_column_that_kn_fills_from_the_claim` |
| D-10 `src/kn/keys/kinds/space.py` | Minor. The key of `coverage_observation` holds its shape as text, so a shape above about 60,000 bytes has no key. Before D-5 it stopped the load, now it is reported. No planned source states such a shape | `space-coverage-shape-key`: a shape of 200,000 bytes has one row, and a repeat and a rebuild give the same. It needs a new key kind and a reset of the local database |
| D-11 `src/kn/domains/space/readings.py` | Major. A withdrawn page scheduled two fields, and two later pages renew one each. Expected: one change. Observed: two readings, one of them with a new amount and the old cost. Same root cause as D-2 | Fixed: a renewed claim keeps the place of the first version. `test_a_renewed_part_of_a_scheduled_change_stays_in_its_reading` |
| D-12 `tests/engine/` | Minor. No test stopped a batch between its claims and its rows, and none loaded a late version, although the gate of this audit names both. The behavior of the interrupted batch was right | Fixed: `tests/engine/test_space_recovery.py` |
| D-13 `docs/impl/current/ingestion-engine.md` | Minor. A limitation said that a refresh of touched facts reads every stored claim. It reads the claims of the touched objects (`related_claims`) | Fixed: removed. The cost of `kn review decide`, which projects every space row again, is now in the evidence page and in `performance-gate` |
| D-14 `tests/engine/space_source.py` | Minor. A failed comparison of all space tables printed their whole difference, which took minutes. Root cause: one comparison of everything | Fixed: `stays_projected` names the tables that differ |
| D-15 `src/kn/domains/space/readings.py` | Major. A late version repeats what a newer one states, and the newer one also schedules a change. Expected: a reading before the change, as in an arrival in order. Observed: none, because the late version leaves only a confirmation. Found by comparing random histories of two fields in every order of arrival: 58 histories differed. Same root cause as D-2: the order came from the claims, not from the history | Fixed: `Fields.since`. `test_a_late_version_that_repeats_a_newer_one_has_its_own_reading`. 2,390 comparisons of random histories then showed no difference |
| D-16 `tests/interchange/inventree/test_binding_moves.py` | Minor. The fix of D-1 reads the claims of the object that a record leaves. One test settled such an event with no connection at all and failed | Fixed: the test gives a database without claims and keeps its assertion |
| D-17 `src/kn/engine/loader.py`, `src/kn/domains/space/projection.py` | Blocker (review F-1). A late version makes no claim, or only one of an object field. Expected: the stored readings follow the history, as after a rebuild. Observed: nothing projected them, so a rebuild changed the rows. Root cause: D-2 and D-15 made the readings a function of the history, but only a new claim started a projection | Fixed: the record of every late version is projected. `test_a_late_version_without_a_new_observed_value_adds_its_reading`, also interrupted and rebuilt |
| D-18 `src/kn/engine/relations.py` | Major (review F-2). A tariff names a plan that KN does not know, with a new amount. Expected: no row, because no source stated the old plan with the new amount. Observed: that row. Root cause: an unresolved relation was left unstated, which a partial update reads as unchanged | Fixed: in a table whose rows cite evidence, the relation is stated as `cannot_verify` with the key of the source. `test_an_observation_never_keeps_the_object_of_an_earlier_version`. `late-relation-targets` brings the row back without a new version |
| D-19 `src/kn/engine/mapping/rules.py` | Minor (review F-3). Admission accepted `source_id` of an observation and a relation to the `kn_id` of a row. Same root cause as D-9 | Fixed: both refused. `test_a_source_states_neither_the_source_nor_the_object_of_a_row` |
| D-20 `src/kn/domains/space/readings.py` | Minor (review F-4). A withdrawal takes a part of a reading that a kept page states in part. The row goes, which is right, but nothing said so | Fixed: reported as `row_incomplete` with the lost columns, and described. `test_a_withdrawn_capture_leaves_only_what_another_one_states`, `test_a_reading_names_what_only_a_withdrawn_page_stated` |
| D-21 `tests/engine/space_source.py` | Minor (review F-5). No test wrote a space row with the rights of the loader, so a missing right to delete would show only in real use | Fixed: every load of the writer tests has these rights. Without the right in `kn.db.access`, `test_a_change_updates_a_row_and_a_new_record_adds_a_reading` fails |
| D-22 `docs/impl/current/ingestion-engine.md` | Minor (review F-6). One line still said that relations load as item sets | Fixed: corrected |
| D-23 `src/kn/engine/relations.py` | Major (recheck N-1), caused by the fix of D-18. A list names one unknown target twice. Expected: only its row stays out. Observed: `E_INPUT`, and no record of the page loads. Root cause: admission counts different targets, and the fix expected one entry | Fixed: the first entry counts, because all of them have one key. `test_an_observation_never_keeps_the_object_of_an_earlier_version` states the target twice |
| D-24 `src/kn/engine/relations.py` | Major (recheck N-2), caused by the fix of D-18. A person retires a service, and then another record of the page changes. Expected: the tariff keeps its row, because its source states the same. Observed: the row went. Root cause: the fix took an object that KN had retired for one that it never had | Fixed: `retired_object` in `kn.identity.matching.former` names the object by the rule that exists for records. `test_an_observation_keeps_an_object_that_a_person_retired` |

## Acceptance evidence

Status: accepted.

- `make ci-release` passed on the final code: 3,272 unit tests, 770 database tests, the long history,
  the SKOS exports, 21 recovery tests and 33 InvenTree tests, in 39 minutes. `make plan-status` reports
  that this pass covers the current content. Only documents and the plan changed after it.
- **Claims and rows agree after a retry or a rebuild.** `tests/engine/test_space_recovery.py` stops a
  load, a correction, a merge and a late version between the claims and the rows. `SpaceSource` compares
  the rows with a complete projection after each load of the writer tests.
- **Every fix starts from a failing test.** The tests in the table above failed on the source before
  their fix. D-8 and D-11 were also confirmed by running the old rule on the same claims. D-12, D-13,
  D-14, D-16 and D-22 change tests or documents.
- Random histories of two and three fields, in every order of arrival, gave the same readings: 2,390
  comparisons by the author and 768 by the reviewer.
- `make ci-task` and `make ci` passed on the tree without the audit in the plan.

## Task review

Range: `0bf0fdf` to the working tree on `b39328b`. Reviewer: a fresh subagent, model claude-opus-5-6.
Final verdict: pass, after two rechecks.

1. The review failed with F-1 to F-6. The reviewer read both records in full before its verdict, which
   the guide does not allow, and said so. It gave its own reproduction or code for each finding.
2. The first recheck closed F-1 and F-2 and failed, because the fix of F-2 caused N-1 and N-2. The owner
   then allowed up to five rechecks ([record 0225](0225-adhoc-audit-rechecks.md)).
3. The second recheck closed N-1 and N-2 with 14 probes and passed.

| ID | Severity | Finding and reproduction | Disposition |
| --- | --- | --- | --- |
| F-1 | blocker | A late version without a claim leaves stale readings, and a rebuild changes them | Fixed, D-17 |
| F-2 | major | An observation pairs the old object with new values when a target is unresolved | Fixed, D-18 |
| F-3 | minor | Admission accepts `source_id` and the object of a row | Fixed, D-19 |
| F-4 | minor | A withdrawal removes a reading without a report | Fixed, D-20 |
| F-5 | minor | No test covers the right of the loader to delete space rows | Fixed, D-21 |
| F-6 | minor | One documentation line is out of date | Fixed, D-22 |
| N-1 | major | One repeated unknown target stops the load of the page | Fixed, D-23 |
| N-2 | major | A page change after a retirement removes a valid observation | Fixed, D-24 |

An earlier reviewer was stopped before a verdict, so it counts as no review. A probe answered the two
questions that it had named: with the rights of `kn_loader` a load, a correction and an identity
decision succeed, and an empty or cleared set leaves no member row.

## Handoff

- Remaining work: `space-coverage-shape-key` (new, D-10) and `late-relation-targets` (extended, D-18).
  `performance-gate` now also measures a review decision with typed space rows (D-13).
- Counts: 194 tasks before, 170 for agents and 24 for people. The audit left and one task came, so the
  counts after are the same.
- The group `space-rows` left the plan. Its audit is no longer required by the four source tasks
  `space-source-celestrak-gp`, `space-source-launch-library`, `space-source-space-weather` and
  `space-source-operator-disclosures`, nor by `space-portfolio-reads` and `space-hsn-document`. The
  registry status of `space-elt` stays `planned`, because no source is enabled.
