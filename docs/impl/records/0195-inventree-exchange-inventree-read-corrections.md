# InvenTree read corrections

## Work contract

```markdown
#### inventree-read-corrections

Three cases let the InvenTree read import miss an owner's edit, store a wrong time or repeat work
without end.

- Serves: `inventree-exchange` -- [InvenTree exchange](../design/spec.md#inventree-exchange)
- Agent status: CLEAR
- Discovered in: [Record 0176](records/0176-evidence-model-documented-limits-sweep.md), L-55, L-61
  and L-66
- Dependencies: Observed:
  - A field that KN keeps in the metadata of an object, such as `part.description_long`, is not in a
    list answer. An owner edit is seen only when KN's own value changes.
  - `updated_at` in `imports/pages.py` reads the time of the server as UTC. An instance in another zone
    gets wrong event times, and an hour that a clock change repeats can hide a change.
  - While one object waits for review, each run ends `partial`, loads every record again and adds
    sightings and match records to the identity journal.
- User-visible outcome: The import sees every owner edit within a stated time, stores right times,
  and a repeated run without a change adds nothing.
- Scope boundary: The read import. The request budget stays, and list reads stay the main path. An audit
  cursor belongs to `inventree-change-feed`.
- Data and artifact paths: `src/kn/interchange/inventree/imports/`,
  `src/kn/sources/config/crawler.schema.json`, `tests/interchange/inventree/`,
  `tests/integration/test_inventree_import.py`.
- Execution path: Add the three failing cases with the scripted instance. Read metadata of bound
  objects in a rotation within the budget, take the time zone from the reviewed profile and refuse a
  profile without one, and compare a partial run with the last loaded content.
- Acceptance gates: An edited metadata field is imported after at most the stated number of runs. An
  instance in `Europe/Kyiv` gives right UTC times, and a change in the repeated hour is read. A second
  partial run without a change appends no event, and a decided review still loads. A rebuild gives the
  same data. `make ci` and `make test-inventree` pass.
- Documentation target: [InvenTree exchange](current/inventree-exchange.md).
```

## Failure cases

The scripted instance gives every case. The database tests use the normal entry point `kn source run`.

- Order and time, metadata: An owner edits `part.description_long` of a bound part between two runs.
  The edit is a claim after at most the stated number of runs, also when objects are added or deleted
  while the rotation is under way. A value that KN wrote stays an echo. An owner who removes the key
  empties the field.
- Order and time, zone: Supplier parts of an instance in `Europe/Kyiv` change in winter, in summer and
  in the hour that the clock change repeats. Each time is the right UTC time, or it is reported as
  unclear and stored nowhere. A cursor does not stop before a change in the repeated hour.
- Order and time, reviews: A second and a third run without a change after a `partial` one append
  nothing to the identity journal or the ledger. A decided review loads with the next run, also when
  the cursor has moved past the object.
- Recovery: A run that fails does not move the rotation. A lost or unreadable rotation file starts
  the rotation again. A rebuild gives the same claims, facts and journal bytes, also while a binding
  waits for an import.
- Bad input: A profile without a time zone or with an unknown one is refused before a request. A
  metadata value of another type is reported and changes nothing. A local time that the zone skips is
  no time.
- Scale: More bound objects than the share of the budget are read in several runs. A run never spends
  more than its share or the rest of the budget on metadata, and it always reads at least one object.

## Implementation and decisions

- Metadata: `rotation.py` gives bound manufacturer parts and attachments turns, the only bound resources
  whose metadata holds fields that KN writes. A run reads at most one tenth of `max_requests`, and one
  object at least. The result states `metadata_reads` with the runs of a full turn. `carried.py` builds
  one record for each object from its metadata, so an edit there has its own history and capture.
- Zone: `access.adapter.timezone` is required, and admission refuses an unknown one. `times.py` reads
  a time in that zone. A time in a repeated hour is stored only when the answer came before the second
  hour. Otherwise it is reported as `time_unclear`. A guess would store a wrong time.
- All three reviewed instance profiles state `UTC`. The settings of the `vl-itree` checkout at v2.1.0
  name no time zone, and KN's own stacks set none, so the InvenTree default applies.
- Repeats: when the listed content is the same, `unchanged.py` matches and maps the import with a
  resolver that cannot write, and compares each record with its last tracked content. Nothing new
  means no load. The result stays `partial` while an object waits, and names the last report.
- Update cursors: the report keeps the digests of the records that a cursor can leave out, so a shorter
  listing is no change. A resource with an object that can settle without an edit is listed in full.
- The digest of the import changed. No instance exists, and no local import was stored, so no data
  was rebuilt.

## Discovered work

| ID and affected path | Trigger, evidence, expected and observed behavior, impact, root cause | Verified fix and check result or linked task ID and acceptance check |
| --- | --- | --- |
| D-1 `imports/runner.py` | With `updated_since`, an object waits for review and a newer one changes. The cursor moved past the first, so the next run ended `success` without it, and a decided review would never load. Root cause: the cursor knew only times, not what was left out. | Fixed. `test_an_update_cursor_does_not_pass_an_object_that_waits` fails with `success` when the rule is taken out |
| D-2 `imports/fingerprint.py` | With `updated_since`, the run after an edit lists fewer records. The token covered only the listed ones, so each edit could cost one more full load. | Fixed with the kept digests. The same test fails with a second `success` when they are taken out |
| D-3 `imports/apply.py` | A rebuild while a binding waited for an import loaded an import that had been `not_modified`, and appended to the journals. The extended test failed on this before the change. | Fixed. `test_the_bindings_of_an_ended_class_open_again_with_the_next_import` compares the rebuild |
| D-4 `imports/fingerprint.py` | With `overlap_seconds: 0`, `last_changes` never stored a first time (`changed > changed`), so each listing was full. No data was wrong. | Fixed. `test_a_change_in_the_repeated_hour_is_read` uses an overlap of zero |
| D-5 `src/kn/review/identity.py` | A decision on an identity item with `--performed-at` before the observation was accepted and had no effect on a changed SKU: its attributes counted as older, so the object went back to review. Two older tests dated decisions so. | Fixed. Such a decision is refused before it is stored. `test_accepted_identity_match_records_link_keys_attributes_and_replays` |
| D-6 `export/choose.py`, `api-570.yaml` | `kn inventree profile` reports nine `parameter.*` fields as metadata that KN writes. `_observation_fields` sends only native fields, and the plan lists no omission. A limit reaches InvenTree as a plain value. The design promises these fields. | Planned: `inventree-parameter-details`. A limit, a condition set and a range survive an export and an import |

## Acceptance evidence

Status: accepted.

- Before the change, all six tests of `tests/integration/test_inventree_corrections.py` and the
  extended rebuild test of `test_identity_bindings.py` failed. All pass now.
- Metadata: seven bound objects with a share of four are read in the two stated runs, with 16 requests
  for each run. The edit and the removal of a field are claims. A failed run moves no position, and a
  rebuild gives the same claims and journal bytes.
- Zone: an instance in `Europe/Kyiv` gives the right UTC times in winter and in summer, a price in the
  repeated hour is reported as `time_unclear`, and an update cursor reads a change in that hour. A
  profile without a zone or with an unknown one is refused before a request.
- Repeats: repeated `partial` runs leave the identity journal and the ledger byte for byte the same,
  name the same report, and a decided review loads with the next run, also behind an update cursor.
- `make ci` passes as its two parts, `make ci-checks` and `make test`, with 5140 unit tests.
- `make test-inventree` passes with 26 tests on the live stack. The second live run takes 19
  requests, 12 for the lists and 7 for metadata.
- The four heavy tests of `test_inventree_import.py` and `test_inventree_categories.py` pass, and so
  do the database suites that decide identities, which D-5 affects.
- `make ci-task` passes on the final tree.
- Not run: `make ci-release` and `make ci-local`. The first belongs to the group audit, and this task
  does not name the second.

## Task review

Not required, the group audit reviews it.

## Handoff

Before: 200 tasks, 176 agent, 24 human; CLEAR=161. After: 200 tasks, 176 agent, 24 human; CLEAR=161.
`inventree-read-corrections` left the plan, and `inventree-parameter-details` joined it with D-6. The
`Requires` of `documented-limits-implementation-audit` changed the same way. No registry status
changed. The affected capabilities are `inventree-exchange` and `evidence-model`. Each instance profile
now needs `access.adapter.timezone`. Priority agent task: `withdrawn-evidence-rebuild`.
