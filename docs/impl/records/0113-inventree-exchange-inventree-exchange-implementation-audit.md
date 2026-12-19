# InvenTree exchange implementation audit

## Work contract

```text
#### inventree-exchange-implementation-audit

InvenTree is an uncontrolled third party, so drift, permission, and partial-failure handling must
hold before the owner's inventory depends on the adapter.

- Serves: `inventree-exchange` -- [InvenTree exchange](../design/spec.md#inventree-exchange)
- Agent status: CLEAR
- Dependencies: The accepted task records of the group and the [implementation
  audit](../guide/planning-workflow.md#implementation-audits) checks. The checks run against the
  test service on the target release. The
  [upgrade check](current/inventree-exchange.md#upgrade-check) is available.
  `vl-itree-read-acceptance` and `vl-itree-write-acceptance` stay open and are reviewed for the
  readiness of their inputs.
- User-visible outcome: Owner instance runs start from a verified adapter. The audit record gives
  every check a result and every finding a disposition. The current-state page lists known
  limitations, and each scheduled finding is a plan task.
- Scope boundary: Focus: probe and drift handling, with reads only on a compatible diff and writes
  refused; token expiry and permission errors per role; throttling with `429` and `Retry-After`;
  `limit` pagination under concurrent edits; locked objects (`409`); partial failure during apply,
  with resume and read-back; duplicated InvenTree objects and metadata KN IDs without bindings; echo
  suppression for values InvenTree normalizes; refusal of non-loopback plain HTTP; the upgrade check
  against the next release; the user and contact fields that list answers embed in the raw archive
  (finding IRI-1 of [record 0106](records/0106-inventree-exchange-inventree-read-import.md)).
  Fixes only; new behavior becomes plan tasks.
- Data and artifact paths: `deploy/inventree/`, `src/kn/interchange/inventree/`,
  `interchange/inventree/`, `tests/interchange/inventree/`, `docs/impl/plan.md`, and the task
  record.
- Execution path: Rerun the group's acceptance commands, then work through the audit checks. Stop an
  apply midway and resume it. Plant a `409`, a `429`, a revoked token, and an edited schema
  snapshot, and duplicate a bound part in the test service.
- Acceptance gates: An interrupted apply resumes without duplicate writes. Each planted error maps
  to its error code and stops or retries as the specification states. A duplicated bound part is a
  conflict. Every finding has a severity, evidence, and a disposition, no `blocker` is accepted, and
  every fix starts from a failing regression test. `make ci` passes with the scheduled tasks in the
  plan.
- Documentation target: `current/inventree-exchange.md` listed in the [areas
  index](current.md#areas).
```

The request also asks to run the audit, fix and improve the implementation, and then update the
documentation and the plan. `deploy/inventree/` does not exist; the stacks come from KN's clone of
the vl-itree release, and `deploy/versions.yaml` holds the pins.

## Findings

Every fixed defect began with a failing test or a failing live run. The failing reports are in the
evidence directory. The red runs used the unchanged sources with the new tests, so each report
shows the old behavior. `test_write_pacing.py` needs the new `Pacing` seam and failed at import;
`throttle-head-probe.txt` shows the old behavior instead: apply stopped on the first `429`.

| ID | Severity | Evidence and affected consumer | Owner and disposition |
| --- | --- | --- | --- |
| IEA-01 | major | An apply stopped between a create and its binding created the object again on resume: a revoked token before the metadata write left two `KN Resume` companies, and a create whose reply was lost (`502` after the work) made a second one. `vl-itree-write-acceptance` gates on "a second apply is a no-op". | InvenTree exchange. Fixed: `export/creates.py` records a create before it is sent; on resume `place._create` finds the object by the declared list filters of its body and binds it. `test_write_failures.py`, two cases (`apply-red.xml`); live `test_a_live_apply_stopped_after_its_create_resumes_with_one_object`. |
| IEA-02 | major | A plan that found an unbound counterpart object by its natural key listed an `update` with that key, and apply ignored the key and sent a create: a second company, or a `400` for a body without the required fields. | InvenTree exchange. Fixed: `place.place` binds the planned key and writes its metadata. `test_an_object_found_by_its_natural_key_is_bound_and_not_created` (`apply-red.xml`). |
| IEA-03 | major | `_done` returned on the first receipt of a field. After KN wrote `First`, then `Second`, a plan that set `First` again was skipped as done while InvenTree held `Second`. | InvenTree exchange. Fixed: the latest receipt decides. `test_a_value_set_back_after_a_change_is_written_again` (`apply-red.xml`). |
| IEA-04 | major | `organization.role` maps to two flags, and the HTTP writer took the first mapping for every value: writing `distributor` set `is_manufacturer`, and the read-back read that flag. | InvenTree exchange. Fixed: `http._field` picks the flag whose values hold the written value; `Writer.read` receives the intended value. `test_a_supplier_role_is_written_to_its_own_flag` (`apply-red.xml`). |
| IEA-05 | major | InvenTree makes a company created without roles a supplier. Every company KN created was a supplier, which the import would read as an owner-entered `distributor` role at the highest rank. The live write tests left such companies with KN metadata in the test stack. | InvenTree exchange. Fixed: a create states every role flag that KN owns. `test_a_new_manufacturer_is_not_left_a_supplier_by_default` (`apply-red.xml`); live check that a role-less company has neither flag. |
| IEA-06 | minor | The plan read a company with both flags as `manufacturer` only, so a KN `distributor` role was an `owner_edit` conflict. | InvenTree exchange. Fixed: both flags read as a set, and KN's value is equal when it is a member. `test_a_company_with_both_roles_holds_the_role_kn_wrote` (`roles-remote-red.xml`). |
| IEA-07 | major | Plan and apply sent requests without the profile's rate limit or budget, and apply stopped on the first `429` without waiting for `Retry-After` (`throttle-head-probe.txt`). InvenTree throttles a user, so a plan of real size would stop again and again. | InvenTree exchange. Fixed: `export/pacing.py` keeps `access.rate_limit` and `max_requests` in memory and honours `Retry-After` up to two minutes. A create is sent again only after `429`; reads and field updates also after a transient failure. `test_write_pacing.py`, six cases (`pacing-red.xml`). |
| IEA-08 | minor | `409` was `payload_invalid` with no hint. On 1.7.6 a locked part refuses a parameter change with `400` (`locked-probe.txt`), and only SCIM answers `409`, so the integration note was wrong. | InvenTree exchange. Fixed: `409` is `permission_denied` naming the lock; a refused write (`400`) is `payload_invalid` with a hint that names the lock of a part. `test_a_locked_object_stops_apply_and_names_the_lock` (`apply-red.xml`). The note is corrected. |
| IEA-09 | minor | `kn inventree plan` listed the instance without the drift policy, so a schema whose mapped subset broke was read with the reviewed mapping. | InvenTree exchange. Fixed: `gates.require_readable`. `test_a_plan_does_not_read_an_instance_whose_schema_broke` (`apply-red.xml`). |
| IEA-10 | major | An internal part whose metadata names a bound KN ID, but which has no manufacturer part, was skipped as `internal_part_only` and never reported. The specification makes every metadata KN ID without its binding a conflict. | InvenTree exchange. Fixed: `objects._copied` runs before the scope rules of an internal part. `test_a_part_copy_with_a_bound_kn_id_and_no_manufacturer_part_is_a_conflict` (`part-copy-red.xml`). |
| IEA-11 | minor | InvenTree 1.7.6 duplicates a part without its metadata (`duplicate-probe.txt`: the copy's metadata is `{}`). The specification and the integration note gave "a duplicated part" as the example of a metadata copy. | InvenTree exchange specification. Specification change: the example is now an object copied together with its metadata, and a copy without metadata is found by its natural key. The rule is unchanged. |
| IEA-12 | major | `make test-inventree` failed on a second run (`live-baseline.log`): the live import was `partial` with 132 claims, and the metadata check read a company with a KN binding. The companies that earlier live writes left were suppliers with KN metadata (IEA-05). | InvenTree exchange tests. Fixed: IEA-05 leaves role-less companies out of the import, and the metadata check reads a seed object. The three leftover companies and the probe's part copy were deleted from KN's test stack. Two consecutive live runs pass (`live-green.log`, `live-green-rerun.log`). |
| IEA-13 | minor | A delete and a create between two pages of a full listing keep the count and repeat nothing, so the pass is complete while one object was skipped. | InvenTree exchange. Accepted: a skipped bound object is read by its key, so no binding is marked missing, and an unbound one is read by the next run. `test_a_delete_and_a_create_between_pages_never_lose_a_bound_object`. Listed under known limits. |
| IEA-14 | minor | IRI-1 again (`personal-fields-probe.txt`): company lists return contact, e-mail and phone; attachments the upload user, also with `user_detail=false`; parameters `updated_by_detail`, which the undeclared `updated_by_detail=false` drops. | InvenTree exchange. Accepted: an undeclared option is invisible to the schema comparison. The known limit states the facts; it reopens when a release declares an option. |
| IEA-15 | minor | InvenTree 1.7.7 is stable since 2026-12-17; no vl-itree release pins it. The upgrade check of a local checkout that pins it reports `compatible` (`upgrade-1.7.7-report.json`). | InvenTree exchange. Accepted: the owner tags a vl-itree release, and `approve-release` runs the check on the newest stable release. Listed under known limits. |
| IEA-16 | minor | A metadata `PATCH` merges keys into the stored metadata; restoring `{}` left a key behind until a `PUT`. | InvenTree exchange. Accepted: KN only adds or replaces its `kn` key and the fields under `fields`, so binding writes are unaffected. Recorded as a verified fact. |
| IEA-17 | minor | Writes need more than the three view roles: the test stack's writer is staff with view, add and change, and only staff may create a parameter template. The narrowest write account is still open. | Owner decision. Accepted: `approve-inventree-write-exchange` now names the template rule in its dependencies; the integration note's open item says what is verified. |
| IEA-18 | minor | The plan estimate counted one request for each binding stored on an object, and none for an update that binds; each binding reads and writes the metadata. | InvenTree exchange. Fixed: `METADATA_CALLS` per binding. `test_an_object_found_by_its_natural_key_is_bound_and_not_created` asserts 2. |
| IEA-19 | minor | `apply.py` grew past 350 lines with the fixes, and `build.py` imported `echoes` inside a function. | InvenTree exchange. Fixed without a behavior change: object placement moved to `export/place.py` (`apply.py` 178 lines, `place.py` 203), and the import is at module level. `session.py` stays at 311 lines: the connection, its retries and one exchange form one transport. |
| IEA-20 | minor | The specification maps part categories to a KN scheme through analyst crosswalks and tags to tag concepts. The profile lists both as unmapped, and no task owned the gap. | InvenTree exchange. Scheduled feature: `inventree-category-tag-import`, required by `counterpart-acceptance-implementation-audit`. |

No finding is a `blocker`.

## Specification conformance

Each clause of [InvenTree exchange](../../design/spec.md#inventree-exchange) and the test that
names it. Test files are under `tests/interchange/inventree/` unless the path says otherwise.

| Clause | Test |
| --- | --- |
| One target release by tag and digest in `deploy/versions.yaml` | `test_release.py`; live `test_the_server_runs_the_pinned_image` |
| Probe and capture archive both responses; normalized digest; a capture never replaces a reviewed snapshot; `probe` stores nothing | `test_capture.py` (two captures, drifted capture, edited snapshot, commands); live `test_two_captures_give_the_reviewed_digest` |
| A different digest allows reads only on a compatible mapped diff; writes stop | `test_adapter_policy.py`; `tests/integration/test_inventree_run.py::test_drift_of_a_mapped_field_stops_before_any_list`; `test_write_export.py` gates; `test_write_failures.py` drifted plan (IEA-09) |
| Upgrade check | `test_upgrade_check.py`; live runs of `v2.1.0` (record 0112) and 1.7.7 (IEA-15) |
| Mapping of companies, manufacturer parts, supplier parts, price breaks, parameters and templates, attachments; part binding; loss report | `test_adapter_profile.py`, `test_adapter_policy.py`, `tests/integration/test_inventree_import.py`; categories and tags are IEA-20 |
| Binding in the ledger and in metadata; a metadata KN ID without its binding is a conflict | `test_import_rules.py`, `tests/integration/test_inventree_matching.py` (IEA-10) |
| Import: `adapter_api`, `owner_private`, `owner_entered` rank with `owner_override`, echoes give no claim | `tests/integration/test_inventree_matching.py` |
| Resource allowlist, `limit` pagination, cursors or record hashes | `test_import_reading.py` (IEA-13), `tests/integration/test_inventree_run.py`, `test_inventree_import.py` |
| Identity order: binding, source record, natural key, scored match | `tests/integration/test_inventree_matching.py` |
| A vanished bound object marks `counterpart_missing`; nothing deleted or recreated | `tests/integration/test_inventree_matching.py::test_a_deleted_part_marks_its_binding_and_deletes_nothing`; live `test_the_live_instance_confirms_a_missing_object` |
| Plan content; apply in dependency order, idempotent, read back, receipts; creation of parts and categories off by default | `test_write_export.py`, `test_write_failures.py` (IEA-01 to IEA-05), live `test_write_export_live.py` |
| HTTPS with verification; CA file; plain HTTP refused | `test_capture.py::test_the_commands_name_a_declared_error`, `test_client.py`, `tests/integration/test_inventree_run.py`, live `test_another_ca_refuses_the_live_instance` |
| Test service, seed, recorded fixtures, `make test-inventree` | `test_test_stack.py`, `test_seed.py`, `test_live_import.py` (IEA-12) |
| Boundary: no deletion, no personal data requested, no write without an approved plan | No `DELETE` in `src/kn/interchange/inventree/`; `tests/integration/test_inventree_import.py::test_only_allowlisted_resources_are_requested`; `test_write_export.py` approval gate; IEA-14 |
| Evaluation: no-redistribution values never leave KN | `test_write_export.py::test_the_plan_passes_the_book_rights_fixture` |
| Evaluation: `vl-itree` read and approved write exchange | Open: `vl-itree-read-acceptance`, `vl-itree-write-acceptance` |
| Negative result: a needed field that became read-only or disappeared | `test_upgrade_check.py` planted read-only and removal changes |

## Audit checks

1. **Implementation validation.** On the starting tree, the unit suites passed 458 cases with 23
   live-only skips (`baseline.xml`) and the three import integration files 32 cases
   (`baseline-integration.xml`). `make test-inventree` failed 2 of 23 (`live-baseline.log`, IEA-12).
   The gates of records 0098 to 0112 reproduce in those files and in the live suite after IEA-12.
   The current-state page matched the commands and paths. It now describes the pace, the resume and
   the create log, the error rows for `409` and a refused write, and the new limits.
2. **Specification conformance.** Every clause maps to a test or a listed gap in the table above.
   The gaps are scheduled (IEA-20) or owned by the counterpart acceptance tasks. Consumers:
   - `vl-itree-read-acceptance`: `make inventree-check INSTANCE=vl-itree` passes over verified TLS
     on 1.7.6, view-only (`vl-itree-check.txt`). The profile is still a `candidate` with no
     `owner_entered` override and no catalogue decision, which its dependencies already name.
   - `approve-inventree-write-exchange` and `vl-itree-write-acceptance`: apply resumes, keeps the
     profile's pace, and states role flags (IEA-01 to IEA-07). The write account question is
     IEA-17.
   - `security-test-suite` consolidates the counterpart properties checked here.
3. **Design scope.** These decisions would be expensive to change later.
   - The create log `$DATA_DIR/exchange/<instance>/creates-v1.jsonl`, keyed by resource, KN ID and
     series. It is beside the ledger, not in it, so the ledger contract is unchanged; a rebuild
     does not read it.
   - Natural-key lookup through the declared list filters of each resource, so a new resource only
     needs filters in its profile.
   - `Writer.read` with the intended value, which keeps the sync session's counterpart protocol
     unchanged.
   - Error codes stay the ingestion set: `409` is `permission_denied`, a refused write
     `payload_invalid`.

   A new InvenTree release adds a snapshot and a profile, as the 1.7.7 check shows. A second
   instance adds an instance profile and its own journal and create log.
4. **Corner cases.**
   - Interruption: a stop after a create, a lost create reply, a refused create, a stop before a
     receipt (journal intents), a stop during an import load (records 0106).
   - Retry: `429` with `Retry-After` on a create and a metadata read; a pause over two minutes; a
     transient failure of a field update; never a second create in one run.
   - Concurrent edits: pages that change count, repeat or reorder objects; a delete and a create
     between pages (IEA-13).
   - Duplicates: a copied manufacturer part, a copied internal part (IEA-10), several objects that a
     stopped create may have made (`integrity_lost`).
   - Normalized values: trimmed text, a rounded price, a padded quantity, both role flags (IEA-06).
   - Hostile and malformed input, time zones, and rebuilds are covered by records 0103 and 0106.
5. **Best practices.** Production code is typed and passes `mypy`. Limits are named constants
   (`REPEATABLE`, `LOCKED`, `METADATA_CALLS`, `MAX_WAIT_SECONDS`). No dependency was added.
   Diagnostics name the call, never a value or the token. The create log is written with mode 600
   and synced before the create. Tests are deterministic and network-free apart from the live
   suite. Code and documents are ASCII.
6. **Debt.** A search of `src/kn/interchange/inventree` found no `TODO`, `FIXME`, `noqa`,
   `type: ignore` or `print`; `access.py` prints through its own `_print` for the shell helper.
   The function-local import in `build.py` is gone (IEA-19).

## Acceptance evidence

Status: accepted on 2026-12-19. Every gate passed. No blocker remains.

Evidence is under `$DATA_DIR/exchange/0113-audit/`: `baseline.xml`, `baseline-integration.xml`,
`live-baseline.log`, the failing reports `apply-red.xml`, `pacing-red.xml`,
`roles-remote-red.xml` and `part-copy-red.xml`, the probes `throttle-head-probe.txt`,
`locked-probe.txt`, `duplicate-probe.txt`, `personal-fields-probe.txt` and `vl-itree-check.txt`,
the upgrade run `upgrade-1.7.7.log` and `upgrade-1.7.7-report.json`, and the green runs.

| Gate | Evidence |
| --- | --- |
| An interrupted apply resumes without duplicate writes | `test_write_failures.py`: a revoked token after the create, a lost create reply, and a refused create each leave one company with its binding and read-back; live `test_a_live_apply_stopped_after_its_create_resumes_with_one_object` |
| Each planted error maps to its code and stops or retries as specified | `409` `permission_denied` and stop; `400` `payload_invalid` and stop; `429` waits for `Retry-After` and continues, over two minutes `rate_limited`; a revoked token `auth_failed` and stop; an edited snapshot refused (`test_capture.py::test_an_edited_snapshot_is_refused`); import failures in `tests/integration/test_inventree_run.py` |
| A duplicated bound part is a conflict | A copy that carries the bound KN ID is a `metadata_without_binding` conflict, also as an internal part without a manufacturer part (IEA-10); a duplicated manufacturer part is a `same_object` conflict (`test_a_copied_part_is_a_conflict_and_changes_nothing`). On 1.7.6 the web UI's duplicate copies no metadata and no manufacturer part (`duplicate-probe.txt`), so that copy binds nothing and is left out as `internal_part_only` (IEA-11) |
| Every finding has a severity, evidence and a disposition; no blocker accepted; fixes start red | The findings table; the red reports above |
| `make ci` passes with the scheduled tasks in the plan | See the verification commands |

### Verification commands

From the checkout, load `scripts/shared/common.sh` and run `kn_load_env`. For PostgreSQL, also run
`kn_db_test_env`.

- `uv run pytest tests/interchange`: 484 passed, 24 live-only skipped.
- `uv run pytest tests/integration/test_inventree_import.py tests/integration/test_inventree_matching.py
  tests/integration/test_inventree_run.py tests/integration/test_exchange_sync.py
  tests/integration/test_exchange_ledger.py`: 37 passed (`integration-green.xml`), 32 of them the
  three import files at the start.
- `make test-inventree`: 24 passed, twice in a row on the same stack (`live-green.log`,
  `live-green-rerun.log`).
- `VL_ITREE_SOURCE=<checkout pinning 1.7.7> uv run kn inventree upgrade-check --release
  kn-audit-inventree-1.7.7`: `compatible`, API 570, digest
  `ca276b5dae77e2db4438d448430aa5389532a61122c8a01da13dc8f9122c082d`, token `v2`, suite passed,
  promotion `allowed`.
- `make inventree-check INSTANCE=vl-itree`: view-only on 1.7.6.
- `make ci`: passed every check and 2,499 lightweight tests (`ci.log`), 2,481 at record 0112.
- `make lint-md`, `make plan-status`, `git diff --check`: passed.

## Handoff

Before: 134 tasks, agent 112, human 22, agent tasks with human prerequisites 79. Statuses:
BLOCKED BY HUMAN 9, CLEAR 98, HUMAN-GATED 13, RUN NEEDED 14. Stages: DELIVERY 127, MODEL 7.
Priority agent task `inventree-exchange-implementation-audit`. Priority human task
`provide-supply-source-access`.

After: 134 tasks, agent 112, human 22, agent tasks with human prerequisites 79. Statuses:
BLOCKED BY HUMAN 9, CLEAR 98, HUMAN-GATED 13, RUN NEEDED 14. Stages: DELIVERY 127, MODEL 7.
Priority agent task `vl-itree-read-acceptance`. Priority human task
`provide-supply-source-access`.

The audit left the plan with its group heading removed. `inventree-category-tag-import` joined the
counterpart acceptance group before its audit, which now requires it. `vl-itree-read-acceptance`,
`vl-itree-write-acceptance` and `security-test-suite` no longer require the audit;
`approve-inventree-write-exchange` and both acceptance tasks name what the audit found. The
`inventree-exchange` registry row stays `planned` until `vl-itree` passes read and write exchange.
IEA-13 to IEA-17 are known limits or verified facts. The candidate stack was already running and
now runs InvenTree 1.7.7 from the scratch checkout; `make inventree-candidate-down` stops it. No
commit or push was made.
