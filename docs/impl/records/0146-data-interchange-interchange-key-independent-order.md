# Key-independent interchange order

## Work contract

```markdown
#### interchange-key-independent-order

An export or a first load can pick a different value for the same data when keys change, because
some ties are still broken by a record ID, an event ID, a fact key or a fetch ID.

- Serves: `data-interchange` -- [Data interchange](../design/spec.md#data-interchange)
- Agent status: CLEAR
- Dependencies: [Record 0138](records/0138-evidence-model-key-independent-tie-breaks.md), discovered
  work D-1 and D-2, and the replay order rule of the
  [identifier design](../design/identifiers.md#lake-files). Observed:
  - `_later` in `src/kn/interchange/export/observations.py` picks the greater `record_id` when two
    current statements share their change time.
  - `_rows` in `src/kn/interchange/export/query.py` orders `identity.attributes` by event ID, and
    `_table_attributes` keeps the last row, so an older reading can be exported.
  - `_object_fields` in `src/kn/interchange/inventree/export/choose.py` keeps the last reading of a
    field, and readings of one field under several condition sets arrive in `fact_key` order.
  - `iter_metadata` in `src/kn/archive/__init__.py`, `LedgerRow.order` and `kn.archive.ledger` order
    captures of one instant by fetch ID. `_groups` in `src/kn/interchange/import_load.py` orders
    deliveries by version text, which can be a fetch ID.
- User-visible outcome: Exports, replays and first loads give the same values under any key scheme,
  and a tie that no rule decides is reported.
- Scope boundary: Every selection or load order that decides meaning from a key in the interchange,
  archive, engine and book code. Sorting by key for deterministic output stays.
- Data and artifact paths: `src/kn/interchange/`, `src/kn/archive/`, `src/kn/engine/`,
  `src/kn/books/`, `tests/`.
- Execution path: Add failing fixtures for each observed case and rerun them under replaced keys
  with `tests/key_schemes.py`. Search the scoped packages for further uses. Then give each a declared
  rule, a causal order or an explicit conflict, and give archive replay a declared capture order.
- Acceptance gates: Every fixture gives the same exported values, conflicts and current versions
  under the original and the replaced keys. Archive-only and ledger-backed replay give the same order
  for captures of one instant. A search for key comparisons in the scoped packages finds only output
  ordering. `make ci` passes.
- Documentation target: [Data interchange](current/data-interchange.md) and
  [Raw archive](current/raw-archive.md).
```

The work started from revision `a1037fa`.

## Failure cases

- Order and time:
  - Two current statements of one field, subject and condition set share their time. Different values
    are a reported loss and the record is left out; equal values are exported under every key scheme;
    a value stands before an empty statement. Times with and without fractional seconds compare as
    times. (`tests/interchange/test_interchange_key_independence.py`)
  - A merged object states an identity attribute that its survivor took over twice. The one journaled
    last is exported, whatever the event IDs.
  - One field of an object has readings under several condition sets. The reading without conditions
    is exported; without one, none is, and each reading left out is reported by the package and the
    InvenTree plan.
  - A package states two values of one observation field at one fetch time, or two missing reasons
    without a value. Validation and import refuse it. Equal values, or a value and an empty
    statement, load with the same current version.
  - Captures of one instant replay in one declared order from the archive and from the ledger, under
    replaced archive IDs. (`tests/archive/test_capture_order.py`)
- Recovery: Two batches of one source and instant that the journal does not name are reported by a
  rebuild. A rebuild after two captures of one instant follows the journal in both archive orders. A
  scoped reindex merges carried rows into the same order.
- Bad input: An observation or relation whose every field is in dispute exports no record and does
  not stop the export. Added after the task review: an original condition set and its imported form
  are one record, and missing reasons of two condition sets do not become one record. An index
  written before this change is refused as `index_schema`, and a full reindex replaces it.
- Scale: Each choice reads only the readings of one record or the records of one package. The capture
  order sorts the same rows as before and reads no further file.

## Implementation and decisions

- **Statements of one time.** `src/kn/interchange/export/ties.py` holds the rules for exported
  readings. The latest time wins, then a value, then a missing reason, then an empty statement.
  Times are compared as instants. Different values of one time, or different missing reasons without
  a value, leave out the whole observation or relation and report each disputed field, because a
  price break without its price, or a relation with a guessed target, would state something no
  source said. `Statement` no longer has a record ID. `_claims` reads in journal order, which
  settles only which of several equal statements is cited.
- **Identity attributes and identifiers.** `assemble` puts table rows in the journal order of the
  events that name them. The rows matter for a survivor that has no attribute events of its own.
- **Condition sets of an object field.** The contract holds one reading of a field on an object. The
  reading without conditions is the general one. Package export and the InvenTree plan share
  `one_per_field`. Before, several condition sets stopped a package export with an error, and the plan
  took the last.
- **InvenTree plan.** `ExportPlan` has an `undecided` list, and the command prints its count. A
  parameter template was one object per part, with the rights of the part whose KN ID came first. It
  is one object per series, with the rights that its parameters share, or `owner_private`.
- **First load.** `src/kn/interchange/import_order.py` orders the deliveries of a package by fetch
  time and strength. Different values of one field, record and time, or different missing reasons
  without a value, are refused in validation and import, with a clause in the specification. A
  package that KN exports holds no such pair: the export groups statements by their wire conditions,
  as import does, and leaves out and reports a record with conditions that has no value to carry
  them.
- **Capture order.** `capture_order` in `src/kn/archive/model.py` is the one order of
  `iter_metadata`, reindex and ledger queries: capture time, batch key, commit order. The ledger stores
  the commit position, so its version is 2. The archive format did not change, because a manifest lists
  its captures in commit order.
- **Replay ties.** `as_loaded` already takes equal times from the journal. It now warns when several
  batches of one source and instant are absent from the journal.

Search of the scoped packages for sorts, comparisons, `order_by`, first or last picks and
last-wins mappings. Uses outside the cases above:

| Use | Result |
| --- | --- |
| Class, field, KN ID and series sorts in export, plan, packages and ledger replay | Output order |
| `visible_receipts` in `sync/receipts.py` by time and receipt ID | Output order of a listing |
| `sorted(items, key=int)` in the InvenTree imports | Counterpart primary keys, output and request order |
| Exchange ledger `fold` and mappings by key | Journal order |
| `Group.fields[0].rights` in the plan | Field ID order, not a key |
| `parameters` of the InvenTree profile | No parameter belongs to two resources, so a template has one subject |
| Checkpoints, attempts, retention, sweeps, curated and package replay | Revision numbers, sets or output order |
| `src/kn/books/` | Digest comparisons are for equality; sorts are output order |

## Discovered work

| Note and evidence | Outcome |
| --- | --- |
| D-1: A part keeps one substitute in an export. `collect_observations` groups relation claims by subject and condition set, so with two substitutes without conditions the later replaces the earlier, and at one time both are left out and reported. Import keeps them apart by target. | Task `substitute-relation-grouping` |
| D-2: An observation with conditions and no value cannot be exported, because the contract allows conditions only beside a value. The export reports it, and the importing instance keeps the earlier value of a stock record of `warehouse: a` that its source emptied. | Task `emptied-observation-conditions` |
| D-3: Package import drops the validity of a field. `field_statement` in `src/kn/interchange/import_values.py` passes no `valid_from` or `valid_to`, although the contract carries them and `Statement` accepts them. The tie check of a package does not compare them either. | Task `interchange-import-validity` |
| D-4: A price break is planned without its price when the audience may not receive the price. With `price.unit_price` restricted, the plan creates `supplier_price_break` from currency and quantity. | Task `price-break-without-price` |
| D-5: `LedgerView.last_writes` keeps the first of two receipts of one time, and `_journal` in `export/prepare.py` the last. | Dropped: one apply writes a field once, and each apply has its own time |

## Acceptance evidence

Status: accepted.

The new tests ran against revision `a1037fa` in a separate copy, with the earlier `Statement`
signature: each observed case failed there. The two cases that already gave one result, equal values
and a later value, passed.

| Gate | Evidence |
| --- | --- |
| Same exported values, conflicts and current versions under replaced keys | `tests/interchange/test_interchange_key_independence.py`, under the original keys and eight schemes of `tests/key_schemes.py`. `tests/integration/test_interchange_observation_export.py` checks the journal order of claims in PostgreSQL |
| Archive-only and ledger-backed replay give one order | `tests/archive/test_capture_order.py`, under the same schemes of archive IDs and after a scoped reindex |
| Only output ordering is left | The search table above |
| `make ci` passes | Part of `make ci-task`, which widened to the group gate and the adapter tests: 3,416 unit tests, 338 database tests, the recovery history, the SKOS check and 25 InvenTree tests |

Not run: the scale tests of `make ci-release`. No gate names them.

## Task review

Reviewer: a fresh subagent, `claude-opus-5-6`, on the uncommitted tree over `a1037fa`. First
verdict: fail, with two major findings and one minor. The recheck passed and added two minor notes,
F-4 and F-5. The reviewer saw this record before the verdict; it reproduced each finding itself.

| ID | Severity | Finding and reproduction | Disposition |
| --- | --- | --- | --- |
| F-1 | major | Two different missing reasons of one time were settled by their text, and export and import picked opposite ones | Fixed: they are a reported conflict in export and are refused in a package. The `different-reasons` and `reasons` cases failed before the fix |
| F-2 | major | An original condition set and its imported `series` form were two records in the export and one in the package, so different prices of one time made the export refuse its own package | Fixed: the export groups by wire conditions. `test_original_and_imported_conditions_name_one_exported_record` failed before the fix. The same check would have refused missing reasons of two condition sets, so such records are reported: `test_an_observation_that_cannot_carry_its_conditions_is_reported` |
| F-3 | minor | Eleven documented rules could be broken without a failing test | Fixed: each planted change now fails in `tests/interchange/test_interchange_key_independence.py` |
| F-4 | minor | A record with conditions and no value no longer travels, and the specification promises missing reasons without an exception | Task `emptied-observation-conditions` lets it travel |
| F-5 | minor | Two new branches had no failing test: the written counts of a record left out, and one value under two condition sets of one record | Fixed: both planted changes now fail in `tests/interchange/test_interchange_key_independence.py` |

## Handoff

No work remains in this task.

Plan: `interchange-key-independent-order` removed from `compact-keys` and from the `Requires` of
`compact-key-adoption` and `compact-keys-implementation-audit`. `substitute-relation-grouping`,
`emptied-observation-conditions`, `interchange-import-validity` and `price-break-without-price` added
to the group and to the `Requires` of its audit. Before: 166 tasks, 144 agent, 22 human; CLEAR=129.
After: 169 tasks, 147 agent, 22 human; CLEAR=132. The other statuses did not change. Priority agent
task: `out-of-range-instants`. Capabilities `data-interchange` and `inventree-exchange` keep their
registry status.
