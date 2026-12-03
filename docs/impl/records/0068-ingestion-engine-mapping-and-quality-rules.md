# Mapping and Quality Rules

## Work contract

```markdown
#### mapping-and-quality-rules

Most source-specific behavior must live in configuration, not code.

- Serves: `ingestion-engine` -- [Ingestion engine](../design/spec.md#ingestion-engine)
- Agent status: CLEAR
- Dependencies: The [partial-update tracker, its timed statements and set statements, and its
  crawler mapping helpers](current/object-identity.md#partial-update-tracking).
- User-visible outcome: Crawler configurations map native fields to contract field IDs. They also
  map units with logged conversions, native codes to concepts with mapping types, classes and
  relations, identifiers and identity attributes, time semantics, and source record keys with
  field-level change sets. Quality rules quarantine records or stop batches as declared.
- Scope boundary: The general mapping and quality engine, with no source-specific branches. The
  units table covers the dimensions that contracts declare. Loads project the canonical facts of
  the subjects they touch through the [fact projection](current/evidence-model.md#fact-projection)
  and each field's declared policy.
- Data and artifact paths: `src/kn/engine/mapping/`, `src/kn/engine/quality/`, `tests/engine/`.
- Execution path: Fixture configurations exercise every mapping and rule type, plus the failure
  modes from the specification.
- Acceptance gates: A bad row is quarantined, a broken key stops the batch, an unmapped code stays
  a string, and an unknown value never becomes zero. Partial pagination leaves the cursor in place.
- Documentation target: `current/ingestion-engine.md` listed in the
  [areas index](current.md#areas).
```

## Implementation and decisions

- Parsers now return native records with JSON values, a JSON Pointer, an optional language and an
  optional native class. `kn.engine.mapping.rules` compiles the reviewed `mapping` block at
  admission. `kn.engine.mapping.records` maps each record to a tracker `Delivery`, an identity
  `Observation` and relation references, or returns value-free problems. The previous text-only
  `_delivery` path in the adapter is gone, so one rule set maps every HTTP source.
- Field types come from an optional `type` in the crawler schema (`text`, `number`, `boolean`,
  `date`, `concept`), defaulting to `number` with a unit and `concept` for coded fields. An
  optional `cardinality: many` maps a list to a tracker set statement. Both are additive schema
  properties; existing configurations keep validating. When a registered contract declares the
  field ID, its logical type and `kn.units` quantity bind the mapping at admission.
- `kn.engine.mapping.units` holds exact decimal factors and offsets. A conversion that would
  round is refused. The claim keeps the original value and unit, the normalized unit and the
  conversion rule, and each batch counts and logs conversions.
- A native code without a reviewed mapping stays the source string with language `zxx`.
  Mapping types are counted per batch. The claim does not carry the mapping type, because the
  evidence contract has no column for it and conditions would split the fact subject; the
  capture's configuration digest binds the reviewed mapping instead.
- Classes select the parser's identity profile per entity class. Relations resolve after every
  identity of the batch, so a relation can target a record of the same page. Authoritative
  identifiers become match keys. Weaker identifiers are refused at admission, because the
  registry matches only authoritative keys.
- One time parser, `kn.identity.tracking.mapping.stated_time`, reads every time field with its
  precision, including bare years and year-months. `updated_at` uses it too, so there is no
  second time rule.
- `kn.engine.quality` checks required fields and ranges, quarantines records and applies
  `batch_stop`. `schema_drift` and `integrity_lost` concern the whole batch and must be listed by
  a runnable profile. The report under `$DATA_DIR/ingestion/<run-id>/` contains no native values.
- A run with quarantined records advances the checkpoint and ends `partial`: every record of the
  snapshot was processed and the quarantine is recorded. A listing that stopped early loads its
  readable pages, ends `partial` with the failure code and keeps the checkpoint.
- Pagination runs all pages of one acquisition through one `Session`, so robots rules, budget
  and deadline are shared. Pages are archived as `page-NNNN` in the run's one batch. Replay and
  resume derive completeness from the retained pages through the same `Pagination.next`. A next
  link must keep the endpoint origin, and paged profiles refuse conditional requests.
- `kn.review.facts.refresh` gained a `touched` scope. The loader refreshes only the touched
  subjects of fields with a declared policy and skips the claim read when none has one.

## Findings

| ID | Severity | Evidence and affected consumer | Disposition |
| --- | --- | --- | --- |
| MQR-01 | minor | Claims carry no SKOS mapping type (`src/kn/engine/batch.py` counts them per batch). Affects consumers that need the type per claim. | Accepted. Known limitation on the [current-state page](../current/ingestion-engine.md#known-limitations); reopen when a consumer needs it per claim. |
| MQR-02 | minor | Relations load as object-valued set claims (`src/kn/engine/loader.py`); no `relation_assertions` rows open. Affects relation review and graph consumers. | Accepted. Known limitation; reopen when a consumer reads relation assertions. |
| MQR-03 | minor | `refresh` reads every stored claim when a touched field declares a policy (`src/kn/review/facts.py`). Affects high-volume policy fields. | Accepted. Known limitation; reopen when such a load exceeds its run budget. |
| MQR-04 | minor | Replay of a listing that ended on a transport failure reports `integrity_lost`, because the failure left no capture (`src/kn/engine/archived.py`). | Accepted and documented under [pagination](../current/ingestion-engine.md#pagination). |
| MQR-05 | minor | Identifiers below `authoritative` are refused at admission (`src/kn/engine/mapping/rules.py`). | Accepted. Known limitation; map them as identity attributes. |
| MQR-06 | minor | `make db-up` ends with `E_INPUT` from `kn db upgrade` on the existing local development database, before any change of this task. Tests use disposable databases and pass. | Not caused by this task. Reported to the owner; a `kn db rebuild` of the local development database is the owner's decision. |

## Acceptance evidence

Status: accepted.

- `tests/engine/test_mapped_run.py` and `test_paged_run.py` (disposable PostgreSQL, loopback
  HTTPS, mapped fixture parser):
  a row with `mass: "unknown"` is quarantined, the run ends `partial` with
  `quarantine_count: 1`, other records load, no zero is stored, and the report holds no native
  value. A missing key with `record_key_missing` listed, a quarantine above the limit, a
  duplicate key, and a short volume each end `failed` with `integrity_lost`, no batch, no claims
  and no checkpoint. Unlisted, a missing key quarantines the record. Code `Z9` without a
  mapping stays the text claim `Z9`. `176500 g` stores `176.5 kg` with `g-to-kg`. A relation
  targets the operator's KN ID, and the declared policy projects the mass fact. Two complete
  pages load and advance the checkpoint; a malformed second page, an exhausted budget, and a next
  link to another origin each end `partial` with the checkpoint unchanged. Replay after a rebuild
  reproduces the claims and the partial outcome without network access.
- `tests/engine/test_mapping.py`, `test_mapping_admission.py`, `test_quality.py` and
  `test_pagination.py` (network-free): every
  mapping type, each admission refusal, exact unit conversion, contract-bound types and units,
  units covering every contract-declared quantity type, each quality condition, the value-free
  report, and every pagination strategy.
- `pytest tests/engine tests/integration/test_ingestion_state.py
  tests/integration/test_review_refresh.py tests/integration/test_tracked_claim_projection.py`
  with the local database: 165 passed. The existing engine suite passes unchanged, including
  resume, replay, concurrency and sampling.
- `make ci`: passed, 1658 tests, with format, lint, typing, complexity, documentation links and
  spec-plan integrity.
- The wider local suites pass, except `test_postgresql_submit_cost_stays_flat`, a timing benchmark
  of identity submits that this task does not touch. It measured 2.23 against a limit of 2 here
  and fails the same way (2.27) on the unchanged tree.

## Handoff

The task left the plan. `curated-source-method` no longer requires it and links the mapping and
quality rules in `Dependencies`. `prefetched-dataset-method` and
`ingestion-engine-implementation-audit` no longer require it. The `ingestion-engine` capability
stays `planned` until its group's audit.

Initial `make plan-status`: 113 tasks, 100 agent, 13 human; BLOCKED BY HUMAN=3, CLEAR=86,
HUMAN-GATED=10, RUN NEEDED=14; DELIVERY=104, MODEL=9. Final: 112 tasks, 99 agent, 13 human;
BLOCKED BY HUMAN=3, CLEAR=85, HUMAN-GATED=10, RUN NEEDED=14; DELIVERY=103, MODEL=9. The next
required agent priority is `curated-source-method`.
