# Data interchange implementation audit

## Work contract

```text
#### data-interchange-implementation-audit

The interchange contract is the versioned external boundary, so a design flaw found after
counterparts depend on it costs a major contract version.

- Serves: `data-interchange` -- [Data interchange](../design/spec.md#data-interchange)
- Agent status: CLEAR
- Dependencies: The accepted task records of the group and the [implementation
  audit](../guide/planning-workflow.md#implementation-audits) checks.
- User-visible outcome: Counterpart adapters build on a verified, versioned boundary. The audit
  record gives every check a result and every finding a disposition. The current-state page lists
  known limitations, and each scheduled finding is a plan task.
- Scope boundary: Focus: semver rules and the diff classifier; upgrade steps across every supported
  version; package integrity and partial packages; binding uniqueness and field ownership; echo
  suppression under rounding, unit, and whitespace normalization; three-way conflict states; lost or
  duplicated receipts; a package from a newer contract version; loss reports; a second counterpart
  type through adapter profiles without contract changes. Fixes only; new behavior becomes plan
  tasks.
- Data and artifact paths: `contracts/interchange/`, `contracts/core/interchange/`,
  `src/kn/interchange/`, `tests/interchange/`, `docs/impl/plan.md`, and the task record.
- Execution path: Rerun the group's acceptance commands, then work through the audit checks.
  Classify planted compatible and breaking diffs, import a package twice and out of order, plant an
  echo that differs only by rounding, and import a package that declares a newer minor version.
- Acceptance gates: Every planted diff gets its expected class. Repeated and reordered imports are
  idempotent. An echo never becomes a new claim. A package from an unknown major version is refused
  with a report. The shared [book-rights fixture](current/book-sources.md#export-exclusion) passes
  again. Every finding has a severity, evidence, and a disposition, no `blocker` is accepted, and
  every fix starts from a failing regression test. `make ci` passes with the scheduled tasks in the
  plan.
- Documentation target: `current/data-interchange.md` listed in the [areas index](current.md#areas).
```

The request also asks for a review of the whole `data-interchange` group: improve and clean up
code, handle edge cases, and check that the specification is complete and correct.

## Findings

Every fixed defect began with a failing test. The failing reports are in the evidence directory.
Tests that need a new seam were run red against a detached checkout of `HEAD` (`38e81c9`), with
`PYTHONPATH` pointing at its sources, so each red report shows the old behavior and not an import
error.

| ID | Severity | Evidence and affected consumer | Owner and disposition |
| --- | --- | --- | --- |
| DIA-01 | major | Import did not use the frame checks of `kn interchange validate`. A manifest with `files: []` made import read every `*.jsonl` member without a hash. An extra member, and a file `count` that disagreed with its lines, were accepted. A package of another version skipped the manifest checks. Two readers of one rule had drifted. Every counterpart that sends packages, starting with `inventree-read-import`, depends on this. | Data interchange. Fixed: `kn.interchange.package_files.read_frame` is the one reader for validation and import, for every version. `tests/interchange/test_package_integrity.py`, four cases (`integrity-red.xml`). |
| DIA-02 | major | A member with a bad CRC raised `zipfile.BadZipFile`, and a record line that is not UTF-8 raised `UnicodeDecodeError` from `validate`, both as tracebacks. Neither reader bounded the unpacked size, so a deflated member could fill memory. Link members and other compression methods were not refused. | Data interchange. Fixed: the hardened prefetched-package reader with `MAX_PACKAGE_FILES` and `MAX_UNPACKED_BYTES`, and value-free diagnostics. Three cases in `test_package_integrity.py` (`integrity-red.xml`). |
| DIA-03 | minor | A record line with a repeated key kept the last value, while contract documents refuse duplicate keys. Two parsers could read one line differently. | Data interchange. Fixed: package JSON uses `kn.contracts.document.parse_json`. `test_a_record_line_with_a_duplicate_key_is_refused` (`integrity-red.xml`). |
| DIA-04 | major | A planted echo became a claim and opened a review on a KN-owned field when it differed only by rounding (`0.123456` written, `0.1235` read), trailing zeros, unit (`0.01` m and 10 mm), or whitespace (`echo-head-probe.txt`). The gate "an echo never becomes a new claim" failed. `inventree-read-import` requires that a value KN wrote creates no claim. | Data interchange. Fixed: `kn.interchange.sync.echo.echoes` with the catalog kind and unit and `Observation.counterpart_scale`. `tests/interchange/test_sync_echo.py` (`echo-red.xml`). |
| DIA-05 | minor | A counterpart that stores `0.1` as `0.100000`, or in millimetres, gave `read_back_differs` and a changed sync state. The `inventree-write-export` gate "every written value reads back equal" would fail on a padded decimal. | Data interchange. Fixed: read-back uses the echo rule by kind and unit. `test_a_read_back_in_the_counterpart_form_is_equal` (`readback-red.xml`). |
| DIA-06 | major | Two sessions performing one write both sent it: the intent check ran outside the journal lock. Two recoveries appended two receipts with different read-back values for one operation, and the fold silently kept the later one. | Data interchange. Fixed: the intent append claims the call, and a receipt is appended under the lock only when the operation has none. `tests/interchange/test_sync_concurrency.py` (`concurrency-red.xml`: two writes, two receipts). |
| DIA-07 | major | A delta imported before its full package made every earlier field of the object engine history. Each field was a version of one per-object record, ordered by its own fetch time. More than 22 current facts of the supply part were missing, among them MPN, lifecycle, compliance and physical fields. | Data interchange. Fixed: each field is its own tracked record with the object record as parent, and a field emptied on first sight is not delivered. `tests/integration/test_interchange_reorder.py` (`reorder-red.xml`). |
| DIA-08 | minor | After the DIA-07 fix, a reordered import lacks only the delta's `source_empty` claim, because a value older than the field's current version stays history and an empty first sight is an omission. A second import of the delta adds it. | Object identity. Accepted: the documented engine limit for late versions. Current facts agree, and a rebuild replays packages in fetch order. Listed under known limitations. It reopens when the engine claims late versions. |
| DIA-09 | minor | A newer-minor package with a record of a new class was refused with `use a known class`, although a new optional class is additive and a newer minor is accepted. | Data interchange. Fixed: such records are extensions `class:<id>`, kept in the archived package. A current-version package with an unknown class is still refused. `test_newer_minor_record_of_an_unknown_class_is_reported_and_not_kept` (`minor-class-red.xml`). |
| DIA-10 | minor | `load_chain` accepted a step past the current version, and a step that does not reach it. Such a chain silently supports no older version instead of failing CI. | Data interchange. Fixed: every step must lead to the current version. `test_every_step_leads_to_the_current_version`, three cases (`chain-red.xml`). A two-step rename chain upgrades and maps back (`test_a_two_step_chain_upgrades_and_maps_back`). |
| DIA-11 | minor | The manifest scope listed only classes with records. A class that was filtered out, a class outside the reader, and a class without records looked the same. | Data interchange. Fixed: the scope lists every object class the export covered. `test_the_scope_names_every_class_the_export_covered_even_without_records` (`scope-red.xml`). The delta test now expects the unchanged organization class in scope without a file. |
| DIA-12 | minor | A package that listed one object twice, with different values, passed validation and import. | Data interchange. Fixed: `unique_objects` in both readers. `test_an_object_listed_twice_is_refused` (`duplicate-object-red.xml`). |
| DIA-13 | major | `bindings.resource` holds the interchange class, and the counterpart resource is only text in the key. One KN ID has one active binding per counterpart and class, and field owners are per class. The InvenTree mapping binds a manufacturer part to `ManufacturerPart` and, optionally, to `Part`. The second binding is refused as `duplicate_binding` (`binding-resource-probe.txt`). The specification names the counterpart resource in a binding. | Data interchange. Scheduled bug: [`exchange-binding-resources`](0104-data-interchange-exchange-binding-resources.md), required by `inventree-adapter-profiles`. It changes the ledger contract's keys in every table, which is more than an audit fix. |
| DIA-14 | major | Export writes object classes only. The specification makes relations records, and `inventree-write-export` writes price breaks and parameters, which adapters must take from the contract. | Data interchange. Fixed: package export reads current claims and writes the observation and relation classes. [Record 0109](0109-data-interchange-interchange-observation-export.md). |
| DIA-15 | minor | `kn interchange diff` classifies a field newly allowed on another class as breaking, although the table lists a new optional field as additive. A reader at the older version refuses that known field on that class, so additive would let a minor bump break older readers. | Data interchange. Accepted: the conservative class keeps older readers safe. Listed under known limitations. It reopens when readers keep a known field on a new class as extension data. |
| DIA-16 | minor | Export to an older version (`export_version`) has no CLI option, and `kn interchange validate` accepts the current version only. | Data interchange. Accepted: `0.1.0` is the only committed version, so there is no older target. Listed under known limitations. It reopens when a second version is committed. |
| DIA-17 | minor | A receipt has no counterpart scale, so a write the counterpart rounds reads back as `read_back_differs`. | Data interchange. Closed by [record 0110](0110-data-interchange-exchange-observation-bindings.md): the intent stores the counterpart scale, and read-back uses it. The receipt still records the text it read. |
| DIA-18 | minor | `kn.interchange.sync.codec.encode` and the old export verifier imported modules inside functions without a cycle to avoid. After DIA-05 and DIA-06, `sync/calls.py` grew to 297 lines. | Data interchange. Fixed without a behavior change, so no new test: module-level imports, and the pure ledger-row builders moved to `sync/rows.py` (139 lines; `calls.py` 175). The journal, concurrency and echo tests cover both modules. |
| DIA-19 | minor | The specification did not state echo equality under representation, what an import keeps from a newer minor, the meaning of the manifest scope, the shared frame checks, or reordered imports. | Data interchange specification. Specification change: [Data interchange](../../design/spec.md#data-interchange) now states each rule as verified here, and two evaluation items name the reorder and integrity checks. |

No finding is a `blocker`. DIA-13 and DIA-14 add two plan tasks, and each gates its consumer.

## Specification conformance

Each clause of [Data interchange](../../design/spec.md#data-interchange) and the test that names
it. Test files are under `tests/interchange/` unless the path says otherwise.

| Clause | Test |
| --- | --- |
| Three layers; adapters never read KN tables | Holds by construction: no adapter exists, and `test_compile.py::test_runtime_package_does_not_import_supply` keeps the wire package off storage modules |
| Object record content, missing reasons, provenance, record version | `test_records.py`, `test_rejections.py`, `test_catalog.py` |
| Relations are records; retired and merged objects are state | `test_records.py` (relation fixture); `test_package_export.py::test_rebuilt_objects_keep_merged_and_retired_identity`; `test_observation_export.py` and `tests/integration/test_interchange_observation_export.py` (DIA-14) |
| Human-verification metadata; foreign review is an assessment | `test_rejections.py` stamp cases; `test_package_export.py` stamp losses; import stamps in `tests/integration/test_interchange_import.py` |
| Package: ZIP, manifest, one JSON Lines file per class, deterministic | `test_package_export.py::test_two_exports_of_one_snapshot_match_and_verify` |
| Manifest scope and filters | `test_package_export.py::test_the_scope_names_every_class_the_export_covered_even_without_records` (DIA-11) |
| Full or delta, atomic, verified, never partial | `test_package_export.py` delta, publish and tamper tests; `test_package_integrity.py` (DIA-01, DIA-02, DIA-12) |
| `validate` against the declared version | `test_package_cli.py`, `test_package_integrity.py`; older versions are DIA-16 |
| `import` through the engine; no clearing by omission | `tests/integration/test_interchange_import.py`, `tests/integration/test_interchange_reorder.py` (DIA-07) |
| Diff classes and the bump gate | `test_evolution_contract.py`, `test_evolution_cli.py` |
| Upgrade steps are pure data with fixtures; readers chain steps | `test_evolution_package.py`, including the two-step chain and connectivity (DIA-10) |
| Newer-minor fields and classes kept; newer major refused | `test_evolution_package.py`, `test_package_import.py` (DIA-09) |
| Older-version export only when every field maps back, else a loss report | `test_evolution_package.py` unmappable and mappable cases; CLI wiring is DIA-16 |
| External schema facts and classes | `test_evolution_external.py`, `test_sync_counterparts.py` (a second API shape) |
| Adapter profiles select by version and digest; `schema_drift` | Gap owned by `inventree-adapter-profiles` and `inventree-schema-registry`; the diff limited to a profile exists |
| Ledger: bindings, sync state, plans, receipts; one owner per field | `test_ledger_contract.py`, `test_ledger_replay.py`, `test_sync_journal.py`; counterpart resource is DIA-13 |
| Echo suppression | `test_sync_compare.py`, `test_sync_echo.py` (DIA-04, DIA-05) |
| Three-way states and actions | `test_sync_compare.py::test_each_three_way_fixture_uses_its_declared_action` |
| Boundary: no message bus, no deletion propagated | Holds by construction: no transport, and import never retires by omission (`tests/integration/test_interchange_import.py`) |
| Evaluation: deterministic compile; diff fixtures; undersized bump fails | `test_compile.py`, `test_evolution_contract.py`, `test_evolution_cli.py` |
| Evaluation: byte-identical exports; round trip into an empty rebuild | `test_package_export.py`, `tests/integration/test_interchange_import.py` |
| Evaluation: reordered and repeated imports; frame refusals | `tests/integration/test_interchange_reorder.py`, `test_package_integrity.py` |
| Evaluation: `0.1.0` through the chain; newer minor round-trips; newer major refused | `test_evolution_package.py` |
| Evaluation: restricted fields absent and counted | `test_package_rights.py` (shared book-rights fixture), `test_package_export.py` |
| Evaluation: snapshot diff fixtures | `test_evolution_external.py` |
| Evaluation: three-way fixtures, ledger replay, echo creates no claim | `test_sync_compare.py`, `test_sync_journal.py`, `test_sync_echo.py`, `tests/integration/test_exchange_sync.py` |
| Negative result: a lossy step needs a major with a loss report | `test_evolution_package.py::test_unmappable_older_export_is_refused_with_a_loss_report` |

## Audit checks

1. **Implementation validation.** On the starting tree, `pytest tests/interchange` passed 107 cases
   (`baseline.xml`). The exchange and import integration files and the lineage receipt test passed
   7 cases (`baseline-integration.xml`). The gates of records 0088 to 0093 reproduce in those
   files. The current-state page matched the commands and interfaces. It described exact echo
   equality, a scope of classes with records, and per-object field tracking, which DIA-04, DIA-11
   and DIA-07 changed. It now has a package frame section and updated limits.
2. **Specification conformance.** Every clause maps to a test or a listed gap in the table above.
   The gaps are scheduled (DIA-13, DIA-14), owned by the InvenTree group (profile selection), or
   accepted (DIA-16). Consumers:
   - `inventree-schema-registry` and `inventree-adapter-profiles` use the external diff and its
     profile limit, which is counterpart-neutral (`test_sync_counterparts.py`).
   - `inventree-read-import` needs echo suppression (DIA-04) and multi-resource bindings (DIA-13).
   - `inventree-write-export` needs read-back equality (DIA-05), idempotent writes (DIA-06), and
     observation export (DIA-14).
   - `development-model-baseline` replays the exchange journal and archived packages in rebuild.
3. **Design scope.** These decisions would be expensive to change later.
   - The wire contract `kn.interchange` `0.1.0`: field IDs equal to matrix field IDs, the record
     shapes, and the frame (manifest, loss report, one file per class).
   - The ledger contract `kn.core.interchange` `1.0.0`, its natural keys and idempotency keys. The
     binding key is DIA-13 and is scheduled before any adapter writes a binding.
   - The journal format `ledger-v1.jsonl` with strict dataclass bodies. A new intent field is a
     format change (DIA-17).
   - Imported field records `<producer>:<kn-id>#<field-id>` under the object record (DIA-07).
     No released data depends on the earlier key. A development rebuild replays archived packages
     through the new key (`test_supply_package_round_trip_is_idempotent_and_replays`).
   - The CLI surface `kn interchange diff|export|validate|import` and its rules and hints.

   A second counterpart type adds a profile, snapshots and a journal directory, with no contract
   change (`test_sync_counterparts.py`). A new contract version adds a directory and a chain step.
   A new class is an extension for older readers (DIA-09).
4. **Corner cases.**
   - Empty: an empty snapshot exports a valid package with its scope; an empty file is zero lines.
   - Missing: a missing manifest, loss report, listed file or count; a first-sight empty field.
   - Duplicate: duplicate ZIP names, duplicate JSON keys, a repeated object (DIA-12), a repeated
     import (no new claims), repeated journal lines, concurrent performs (DIA-06).
   - Out of order: a delta before its full package (DIA-07, DIA-08).
   - Partial: a truncated ZIP, a partial journal line, an intent without a receipt.
   - Oversized: the declared unpacked size and member count (DIA-02).
   - Malformed and hostile: bad CRC, invalid UTF-8, traversal, links, encryption, NaN and infinity
     in echo comparison, forbidden licences, credentials in origins.
   - Time: UTC instants with explicit offsets; impossible calendar times; replay in fetch order.
   - Unicode: no-break space and tabs fold in text echoes; case does not.
   - Interruption and retry: crash between write and receipt (`test_sync_journal.py`).
   - Rebuild: the import round trip and the exchange journal replay identically after a rebuild.
5. **Best practices.** Production code is typed and passes `mypy`. Limits and names are constants
   (`MAX_PACKAGE_FILES`, `MAX_UNPACKED_BYTES`, `NUMBER_KINDS`, `TEXT_KINDS`). No dependency was
   added. Diagnostics never repeat a rejected value. Tests are deterministic and network-free,
   except the declared integration files. Code and documents are ASCII. `kn.interchange` writes
   no console output. Files over about 250 lines remain where no seam exists: `schema.py`,
   `records.py`, `import_identity.py`, `import_read.py`, and the ledger modules.
6. **Debt.** A search of `src/kn/interchange` and its tests found no `TODO`, `FIXME`, skip,
   `noqa`, `type: ignore` or `print`. The parallel package reader is gone (DIA-01), and so are the
   function-local imports (DIA-18). One function-local import remains on purpose:
   `kn interchange import` loads the importer lazily in `export/command.py`, so `diff` and
   `validate` do not load the ingestion engine.

## Acceptance evidence

Status: accepted on 2026-12-16. Every gate passed. No blocker remains.

Evidence is under `$DATA_DIR/interchange/0094-audit/`: `baseline.xml`, `baseline-integration.xml`,
the failing reports `integrity-red.xml`, `echo-red.xml`, `concurrency-red.xml`,
`minor-class-red.xml`, `reorder-red.xml`, `chain-red.xml`, `scope-red.xml`, `readback-red.xml` and
`duplicate-object-red.xml`, the probes `echo-head-probe.txt` and `binding-resource-probe.txt`, the
final `green.xml` and `integration.xml`, and the `make ci` logs.

| Gate | Evidence |
| --- | --- |
| Every planted diff gets its expected class | `test_evolution_contract.py` fixtures for every class; `classifier-probe.txt`: documentation compatible, an open-enum value additive, and a field on a new class, a widened closed enum, a removed alias, undeprecation and required to optional breaking (DIA-15) |
| Repeated and reordered imports are idempotent | `test_interchange_reorder.py`: equal current facts in order, reordered and repeated; repeated equals in order exactly; DIA-08 is the one accepted claim difference |
| An echo never becomes a new claim | `test_sync_echo.py`: rounding at a declared scale, trailing zeros, JSON numbers, units and whitespace |
| A package from an unknown major version is refused with a report | `test_package_import.py::test_newer_major_is_refused`, `test_evolution_package.py::test_newer_major_is_refused_without_echoing_the_version` |
| A newer minor is imported | `test_package_import.py`: unknown fields and classes are counted extensions |
| The shared book-rights fixture passes again | `test_package_rights.py::test_the_package_holds_every_book_rule` |
| Every finding has a severity, evidence and a disposition; no blocker accepted; fixes start red | The findings table; the red reports above |
| `make ci` passes with the scheduled tasks in the plan | See the verification commands |

### Verification commands

From the checkout, load `scripts/shared/common.sh` and run `kn_load_env`. For PostgreSQL, also run
`kn_db_test_env`.

- `uv run pytest tests/interchange tests/identity/test_lineage_receipts.py`: 154 passed
  (`green.xml`), 107 interchange cases at the start.
- `uv run pytest tests/integration/test_interchange_import.py
  tests/integration/test_interchange_reorder.py tests/integration/test_exchange_ledger.py
  tests/integration/test_exchange_sync.py`: 7 passed (`integration.xml`), with the new
  reorder test.
- `make ci`: passed every check and 2,067 lightweight tests, with 261 local-only cases deselected
  (`ci.log`). The first run failed only `format-check` on three new tests, fixed with
  `make format` (`ci-1.log`).
- `make lint-md`: passed after four long lines in the new text were wrapped.
- `make plan-status`, `make lint-doc-links`, `make lint-spec-plan`, `git diff --check`: passed.

## Handoff

The plan went from 143 tasks (119 agent, 24 human) to 144 (120 agent, 24 human), with 81 agent
tasks that have human prerequisites before and after. This audit left the plan with its group
heading. `exchange-binding-resources` joined before `inventree-adapter-profiles`, which now
requires it. `interchange-observation-export` joined before `inventree-write-export`, which now
requires it. Both serve `data-interchange` and sit in the InvenTree group next to their
consumers. `inventree-schema-registry`, `inventree-read-import` and
`development-model-baseline` no longer require the audit. The `data-interchange` registry row is
now `shipped`. Statuses went from BLOCKED BY HUMAN=10, CLEAR=105, HUMAN-GATED=14, RUN NEEDED=14,
DELIVERY=136, MODEL=7 to BLOCKED BY HUMAN=10, CLEAR=106, HUMAN-GATED=14, RUN NEEDED=14,
DELIVERY=137, MODEL=7. The next agent task is `inventree-test-service`. DIA-08, DIA-15 and DIA-16
are known limitations with their reopening conditions. DIA-17 closed in
[record 0110](0110-data-interchange-exchange-observation-bindings.md). No commit or push was made.
