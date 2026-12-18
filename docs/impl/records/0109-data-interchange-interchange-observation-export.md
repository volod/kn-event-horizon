# Observation export

## Work contract

Plan task `interchange-observation-export` as it stood when work started:

```markdown
#### interchange-observation-export

Counterparts take price breaks, stock, lead times, parameters and substitutes from the interchange
contract, never from KN tables, so the package export must carry them.

- Serves: `data-interchange` -- [Data interchange](../design/spec.md#data-interchange)
- Agent status: CLEAR
- Dependencies: Finding DIA-14 of the
  [data interchange audit](records/0094-data-interchange-data-interchange-implementation-audit.md),
  the [package export](current/data-interchange.md#package-export), and the supply observation
  and substitute rows. No loader writes those rows yet: the
  [InvenTree read import](current/inventree-exchange.md#read-import) and package import write
  claims, and a price, an availability or a parameter is told apart by its claim conditions
  (finding IRI-2 of [record 0106](records/0106-inventree-exchange-inventree-read-import.md)). The
  reader takes them from the claims, or this task projects the rows first.
- User-visible outcome: `kn interchange export` writes the price, stock, lead-time and parameter
  observation classes and the substitute relation class from one snapshot, under the rights,
  delta and loss rules of object records. Today only object classes are exported, so
  `inventree-write-export` has no contract source for price breaks and parameters.
- Scope boundary: The SQL reader, selection and rendering of observation and relation records, the
  manifest scope, and the loss report. Import already reads these classes. No adapter.
- Data and artifact paths: `src/kn/interchange/export/`, `tests/interchange/`,
  `tests/integration/test_interchange_import.py`.
- Execution path: Add failing export fixtures for one row of each observation and relation class,
  then the reader.
- Acceptance gates: Two exports of one snapshot are byte-identical. A full export imported into an
  empty rebuild reproduces each observation and relation with its subject, values and provenance. A
  delta keeps only later observations. A restricted price is absent and counted as excluded.
  `make ci` passes, and the interchange integration tests pass locally.
- Documentation target: [Data interchange](current/data-interchange.md).
```

## Implementation and decisions

- **Claims, not supply rows.** No loader writes `supply.*`. Export reads current claims whose
  field belongs to exactly one observation or relation class (finding IRI-2). A canonical fact of
  such a field is not written on the object. Stock that stays `review_pending` still exports.
- **One record per condition set.** Claims that share a subject, a class and a canonical condition
  set are one record. One field in that set keeps the later evidence fetch time, then the higher
  record id. A claim another claim supersedes is not current.
- **Import keeps breaks apart.** Package import's source key for an observation or relation is the
  digest of class, owner, relation target, and the condition sets when any field has them. Two
  price breaks are two tracked records, so neither supersedes the other. A later package with the
  same conditions is a new version of that record. An observation with no conditions keeps the
  previous digest of class, owner and target.
- **Wire conditions.** Keys that match `^[a-z][a-z0-9_]*$` and scalar values are copied. Any other
  set, including InvenTree's `price.quantity`, is written as `series` with the SHA-256 of the
  canonical set. Import stores it, and the next export groups the same way. Empty conditions are
  omitted.
- **Rights and delta.** Each field uses the object rights and loss rules. A record whose fields
  are all excluded is omitted and counted. A delta includes the record only when its latest fetch
  is strictly after the watermark, and then includes every field the audience may receive.
- **Scope and order.** The manifest scope lists every catalog class the export covered. Class
  files sort objects by KN ID, observations by subject and canonical fields, and relations by
  source, target and canonical fields. A decimal is the shortest exact text.
- **Losses name no value.** A subject of the wrong class, or a relation whose target is missing or
  the wrong class, is `unrepresentable`.

## Acceptance evidence

Status: accepted.

- `uv run pytest tests/interchange/test_observation_export.py
  tests/interchange/test_package_export.py`: passed. Two exports match; a delta keeps the later
  stock observation; a restricted price is
  absent and both of its fields are `rights_excluded`; dotted conditions stay two breaks; a later
  statement replaces the earlier; a substitute without its target is a loss.
- `uv run pytest tests/integration/test_interchange_import.py
  tests/integration/test_interchange_reorder.py
  tests/integration/test_interchange_observation_export.py`: 5 passed. The new test imports one
  row of each class, exports twice with identical bytes, and imports that export into an empty
  rebuild. Subjects, values, conditions and provenance locators match. The offer object does not
  carry `price.unit_price`. The supply-package round trip stayed idempotent.
- `make ci`: passed. 2443 lightweight tests passed, and the checks before them passed.

## Handoff

The plan went from 138 tasks (116 agent, 22 human) to 137 (115 agent, 22 human). Agent tasks with
human prerequisites stayed 79. Statuses went from BLOCKED BY HUMAN=9, CLEAR=102, HUMAN-GATED=13,
RUN NEEDED=14 to BLOCKED BY HUMAN=9, CLEAR=101, HUMAN-GATED=13, RUN NEEDED=14. Stages went from
DELIVERY=131, MODEL=7 to DELIVERY=130, MODEL=7. `inventree-write-export` now requires only
`exchange-observation-bindings`. The next agent task is `exchange-observation-bindings`.
`data-interchange` stays `shipped`. No commit or push was made.
