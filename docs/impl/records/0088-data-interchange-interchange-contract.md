# Interchange contract

## Work contract

```markdown
#### interchange-contract

Exchange with any counterpart needs one versioned, documented shape for KN objects.

- Serves: `data-interchange` -- [Data interchange](../design/spec.md#data-interchange)
- Agent status: CLEAR
- Execution stage: MODEL
- Dependencies: The [supply contract and identity keys](current/part-supply-model.md#identity-keys).
- User-visible outcome: The versioned interchange record and package-manifest schemas at `0.1.0`
  compile to JSON Schema before a runtime exporter exists. Stable object, field and verification
  records give every adapter one early compatibility boundary.
- Scope boundary: Object, identifier, field, relation, missingness, provenance, human verification,
  lifecycle, full/delta manifest and loss-report definitions. Snapshot queries, ZIP writing and
  CLI behavior belong to `interchange-package-export`.
- Data and artifact paths: `contracts/interchange/`, `src/kn/interchange/`, `tests/interchange/`.
- Execution path: Compile the record and manifest definitions; validate synthetic examples for
  each supply class, composite key, lifecycle state, field change and optional verification scope.
- Acceptance gates: Valid fixtures round-trip exactly; invalid references, missing reasons,
  versions and verification metadata fail with diagnostics. Full/delta and rights/loss metadata
  have fixed schemas. No runtime tracker, human projection, raw replay or counterpart is needed.
  `make ci` passes.
- Documentation target: A new `current/data-interchange.md` page listed in the
  [areas index](current.md#areas).
```

## Implementation and decisions

Status: accepted. Initial `make plan-status`: 149 tasks, 125 agent, 24 human; agent tasks with
human prerequisites 81; BLOCKED BY HUMAN=10, CLEAR=111, HUMAN-GATED=14, RUN NEEDED=14;
DELIVERY=139, MODEL=10. Priority agent task: `interchange-contract`.

`kn.interchange` loads ODCS `contracts/interchange/0.1.0/` plus the frozen field and class
catalogs, checks the interchange profile, and compiles five Draft 2020-12 documents under
`generated/interchange/0.1.0/`. The storage compiler still requires a table profile, so this
contract is not in the deployment registry and emits no DDL. There is no CLI.

The readable ODCS source is split across `tests/interchange/contract_source.py` and the element
modules it assembles. `tests/interchange/catalog_oracle.py` derives the catalogs from the supply
matrix and the match profiles. Runtime code does not import `kn.supply`, so a storage change
cannot silently change the wire catalog. Every matrix field is exposed at the same ID with
`compatibility` `stable`, an empty alias list, and `storage_field_id` equal to `field_id`.

Wire verification is omitted or complete, not a nullable triple. External attribution is stored
as an attributed assessment and does not create local acceptance. Decimal values are exact
strings. A quantity unit is required only when a value is present and must be the catalog unit.
`not_stated` carries no value, missing reason, or provenance. `removed` is not a change.
`parameter.field_id` is free text. Price, stock, and lead time observe `core.supplier_offer`
only. Parameters observe the six object classes other than document references.
`loss_report_sha256` is a digest shape here; fixtures hash the loss-report artifact bytes,
including the trailing newline. Package file bytes belong to
[`interchange-package-export`](../plan.md#interchange-package-export).

## Acceptance evidence

Status: accepted.

| Gate | Evidence |
| --- | --- |
| Valid fixtures round-trip exactly | `tests/interchange/test_records.py` compares each committed fixture with the builder and validates the parsed document |
| Invalid references, missing reasons, versions, and verification fail with diagnostics | `tests/interchange/test_rejections.py` covers unknown fields, wrong class, value and missing reason together or neither, `source_empty` misuse, bad version, partial and null stamps, record and field scope, lifecycle redirects, KN IDs, blocking keys, credential URIs, self-substitutes, `removed`, month 13, unsorted and hostile paths, and full/delta watermarks. Hints do not echo the rejected value |
| Full, delta, rights, and loss metadata have fixed schemas | Manifest and loss fixtures validate, including an empty snapshot. Exclusion reasons are the three required names |
| No runtime tracker, human projection, raw replay, or counterpart | The package exposes load, compile, and validate only |

- `uv run pytest tests/interchange tests/contracts/test_document.py`: passed.
  `parse_json` refuses duplicate keys.
- `make ci`: passed. 1,953 unit tests passed and 254 integration or heavy tests were deselected.
  The first collection failed because `tests/interchange/test_diagnostics.py` collided with
  `tests/contracts/test_diagnostics.py`; the interchange module is now `test_rejections.py`.

## Handoff

The task left the plan. `interchange-schema-evolution`, `exchange-ledger-contracts`, and
`interchange-package-export` no longer require it and name the
[interchange contract](../current/data-interchange.md) in `Dependencies`.
`data-interchange-implementation-audit` keeps its other requirements.

`data-interchange` stays `planned`. The registry row links the current-state page. Packages and
three-way sync were still open. The next agent priority was interchange schema evolution, accepted
in [record 0089](0089-data-interchange-interchange-schema-evolution.md).

Final `make plan-status`: 148 tasks, 124 agent, 24 human; agent tasks with human prerequisites
81; BLOCKED BY HUMAN=10, CLEAR=110, HUMAN-GATED=14, RUN NEEDED=14; DELIVERY=139, MODEL=9.
