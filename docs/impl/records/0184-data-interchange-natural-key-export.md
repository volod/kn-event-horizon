# Natural key export

## Work contract

```markdown
#### natural-key-export

`kn interchange export` fails after an InvenTree read import.

- Serves: `data-interchange` -- [Data interchange](../design/spec.md#data-interchange)
- Agent status: CLEAR
- Discovered in: [Record 0172](records/0172-data-interchange-shared-identifier-issuers.md), D-1
- Dependencies: Observed with the scripted instance: the export stops with `E_CONTRACT`,
  `$/identifiers/0/namespace: schema: use the required pattern`. The import registers natural keys
  under namespaces such as `part.mpn`, with a KN ID in the value, and the contract allows no dot in
  a namespace. The snapshot that the InvenTree plan reads is not affected. The export also merges
  the records that state one substitute field by field, so a relation can show the kind of one
  source beside the declarer of another
  ([record 0176](records/0176-evidence-model-documented-limits-sweep.md), L-19).
- User-visible outcome: KN exports the objects that an InvenTree import identified.
- Scope boundary: Identifiers that the contract cannot carry or that hold a KN ID. The natural keys and
  the matching of the InvenTree import do not change.
- Data and artifact paths: `src/kn/interchange/export/identifiers.py`,
  `src/kn/interchange/export/query.py`, `tests/interchange/test_package_export.py`,
  `tests/integration/test_inventree_matching.py`.
- Execution path: Add the failing export after a scripted read import. Then leave out and count such
  a key, or give it a form that the contract carries.
- Acceptance gates: The kind and the declarer of a relation come from one source record. The export
  succeeds and validates, and holds each object with its fields. No identifier in it contains a KN
  ID. The manifest or the log tells what was left out. `tests/integration/test_integrity_history.py`
  exports its whole snapshot, with the identifiers that it removes now. `make ci` and
  `make test-history` pass.
- Documentation target: [Data interchange](current/data-interchange.md).
```

## Failure cases

- Order and time. Interleaved records for the same substitute can have different fetch times per
  field. The kind and declarer must cite one record even under different key schemes. Equal-time
  disagreement must still be a loss. A value must outrank a missing reason. Check in
  `test_relation_grouping.py`.
- Recovery. After interruption, retry and two rebuilds, export the whole snapshot for both audiences
  in `test_integrity_history.py`. Keep the existing rights and withdrawal checks.
- Bad input. In `test_package_export.py`, omit dotted namespaces, invalid native IDs and embedded KN
  IDs even in upper case. Keep valid identifiers, their authority and dates. A partial substitute
  must not borrow fields from another record.
- Scale. In `test_inventree_matching.py`, export the entire scripted catalogue and validate it.
  Check each object's class and fields and count each rejected identifier once, even when the
  journal and registry both state it.

## Implementation and decisions

Filter during package selection after class filtering and journal resolution. Use the compiled
identifier schema and the same semantic checks as validation. The existing KN ID matcher handles
upper-case and embedded forms. The loss report counts omissions by reason and object. The original
snapshot, matching and natural keys stay intact.

For each relation target, compare whole source records by the times and strengths of their
statements, newest first. Keep the existing dispute check across records tied for the latest
revision. Break remaining ties by citation and journal order.

The assertion for the first journaled target in
`test_equal_statements_of_two_records_cite_the_first_journaled` stays. Its former kind assertion
required mixing records when statements interleave. The same test failed on the mixed provenance and
now checks the selected record for both fields and the declarer.

## Discovered work

| ID and affected path | Trigger, evidence, expected and observed behavior, impact, root cause | Verified fix and check result or linked task ID and acceptance check |
| --- | --- | --- |
| D-1, data-interchange, export/render.py | Record 0172 D-1. Reproduced E_CONTRACT at $/identifiers/0/namespace after the scripted import. A space in a private value also fails the pattern, and both cases of an embedded KN ID pass through. Object rendering copies every identifier including dotted natural keys verbatim. The contract refuses the entire ZIP on part.mpn. A legal namespace can also carry a KN ID inside its native value. Export must omit and count these while keeping the object. | Fixed. The scripted CLI export validates. Package tests check the count, redaction and retention of a valid identifier with its authority and dates. |
| D-2, data-interchange, export/observations.py | Record 0176 L-19. All nine key schemes produced upgrade with manufacturer instead of distributor. For one target, _current chooses each field separately across records. A later kind and an earlier declarer can describe a combination no record stated. Keep a single record's statements together. | Fixed. The revised and partial declarations stay separate in all nine key schemes. The interleaved citation test passes. |
| D-3, data-interchange, export/observations.py | The first whole-record selection broke an equal-time tie by citation alone. With not_found journaled before drop_in, the regression got no kind. Preserve the preference for stated values when choosing one record. | Fixed. The equal-time regression keeps drop_in and existing dispute cases pass. |
| D-4, data-interchange, export/observations.py | The first CI run with cache access reported complexity 16 for _relation_record. It combined dispute checks with tie breaking. Keep both checks readable and within the limit. | Fixed. Extracted _preferred_record for tied revisions. The complexity gate passes. |
| D-5, documentation links | Removing the two resolved limits broke the known-limits links from records 0157 and 0179, as lint-doc-links reported. Point readers to the current export rules. | Fixed. Both links now reach package export. The link gate reports zero findings. |

## Acceptance evidence

Status: accepted.

- The CLI regression first failed at `$/identifiers/0/namespace` after the scripted import. It now
  exports and validates the ZIP. The package test independently checks the manifest count and that
  no rejected value appears in the ZIP.
- The relation regression first showed an upgrade attributed to the wrong declarer. Both the
  complete and the partial declaration cases now pass under every key scheme. Equal-time conflicts
  still omit the relation.
- `make test-history` failed once the identifier workaround was removed and passed after the fix.
  The final run also passed with `PYTEST_WORKERS=0`. The public and internal exports now take the
  same whole snapshot before and after the two rebuilds.
- `make ci` passed static checks and 4,313 unit tests. The sandbox initially blocked the uv cache
  and Docker socket. With access to those resources the checks used the existing environment and
  running database service.
- `make ci-task` passed static checks, 994 unit tests, 14 service tests and the heavy history test.
  The scripted CLI check compared object classes, identity attributes, field IDs and claim
  references with the snapshot and reconciled the omitted identifiers with the loss report. No
  required check skipped.
- `make ci-local` and `make ci-release` belong to group checks. The task used the scripted instance
  and did not run `make test-inventree` because no adapter compatibility, access or write behavior
  changed.

## Task review

Not required, the group audit reviews it.

## Handoff

The plan moves from 198 tasks (174 agent, 24 human, 159 CLEAR) to 197 (173 agent, 24 human, 158
CLEAR). `identity-effects-implementation-audit` requires only `object-entity-classes`. The change
affects the existing `data-interchange` capability. No new task, registry status change or human
prerequisite is needed.
