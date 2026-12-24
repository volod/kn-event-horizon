# Exact decimal key input

## Work contract

```markdown
#### exact-decimal-key-input

Two distinct exact decimals can share one key, because the canonical decimal text is rounded before
hashing.

- Serves: `data-contracts` -- [Data contracts](../design/spec.md#data-contracts)
- Agent status: CLEAR
- Dependencies: [Record 0124](records/0124-adhoc-compact-key-study.md) finding F-8. Observed:
  `decimal_text` in `src/kn/supply/rows.py` calls `Decimal.normalize()`, which rounds at the context
  precision of 28 digits. `12345678901234567890.123456789012345671` and `...672` both become
  `12345678901234567890.12345679`. `src/kn/interchange/export/render.py` and
  `src/kn/evidence/lineage.py` also call `normalize()`. `src/kn/review/targets.py` uses
  `str(Decimal)` and `src/kn/review/model.py` uses a third rule. Impact: distinct `NUMERIC(38,18)`
  values in identifying supply parameters and conditions can merge under one key.
- User-visible outcome: Every identifying decimal uses one exact formatter that never rounds and
  writes each value in one canonical text.
- Scope boundary: One shared formatter with the specification's decimal grammar, used in records,
  supply rows and parameters, lineage, interchange rendering and review targets. It replaces the
  three rules in place. Keys and review versions that change are not mapped to their earlier values.
  Non-identifying display formatting is out of scope.
- Data and artifact paths: `src/kn/`, `tests/`.
- Execution path: Add a failing regression with the two values above at several context
  precisions, then route every identifying decimal through the formatter.
- Acceptance gates: The two values give different canonical text and keys at every context precision.
  `1.50`, `1.5` and `1.500` give one text, `100.000` gives `100`, and every zero gives `0`. No
  identifying path calls `Decimal.normalize()` or `str(Decimal)`. `make ci` passes.
- Documentation target: [Data contracts](current/data-contracts.md).
```

## Failure cases

Record opened before implementation. Initial `make plan-status`: 162 tasks, 140 agent, 22 human;
BLOCKED BY HUMAN=9, CLEAR=125, HUMAN-GATED=13, RUN NEEDED=15; DELIVERY=152, MODEL=10. Priority
agent task: `exact-decimal-key-input`. Work started from revision
`617410194614aaae3ab87e20a4a13208f9646073`. Dependency met: record 0124 finding F-8 exists and its
observation reproduces (both 38-digit values normalize to `12345678901234567890.12345679`).

The grammar is kn-ontology `3.1.0`'s exact decimal form, as its key module checks it
(`kn_ontology/keys/_scalars.py`): `-?(0|[1-9][0-9]*)(\.[0-9]*[1-9])?`, never `-0`, no exponent.

- Order and time: The text does not depend on the active decimal context. The two F-8 values give
  different text, condition sets, parameter observation keys, review versions, lineage values and
  interchange values at context precisions 1, 6, 28 and 60. Tests:
  `test_distinct_exact_decimals_keep_distinct_text`, `test_identifying_paths_keep_distinct_values`.
- Recovery: Keys and review versions that change are not mapped to their earlier values, as the
  scope boundary says; a rebuild derives the new keys. No test applies beyond the gates above.
- Bad input: NaN, signaling NaN and infinities are refused with `ValueError`. Negative zero and
  every zero exponent give `0`; exponent forms give plain digits. Tests:
  `test_non_finite_decimals_are_refused`, `test_equal_decimals_share_one_text`.
- Scale: Values at the `NUMERIC(38,18)` limits (20 integer and 18 fractional digits, and the
  smallest step `1E-18`) stay exact. Test: `test_storage_limits_stay_exact`. A static check finds
  no `.normalize()` call left in `src/kn/`: `test_no_source_rounds_through_normalize`.

## Implementation and decisions

`kn.contracts.model.decimal_text` is the one formatter. It reads `Decimal.as_tuple()` digits, so it
uses no decimal context and cannot round. It writes the grammar above and refuses non-finite values
and values that would write more than `DECIMAL_TEXT_DIGITS` (1000) digits, with `ValueError`. It
lives beside `canonical` because every caller hashes or stores canonical JSON, and
`kn.contracts.model` imports nothing from KN, so review, evidence, supply and interchange code can
all use it without a cycle. kn-ontology's `_scalars.decimal_text` checks the same grammar but is
private, so KN keeps its own copy and the tests pin the grammar.

Routed through it, replacing the earlier rules in place:

- `supply/rows.py`: the `normalize()` rule is removed; supply conditions, dimension and curve texts
  and the three InvenTree wire modules import the shared formatter.
- `evidence/lineage.py` `jsonable` and `interchange/export/render.py` `_value`: `normalize()`
  replaced. An integer decimal value now renders as `5`, where `format(5, "f")` gave `5.000000`.
  Any other non-text value is left for contract validation to refuse instead of being formatted
  with six rounded places.
- `review/targets.py`: `content_version` (and so every `Record.key`) and `_key_part` replace
  `str(Decimal)`. `review/model.py` `KeyPart` replaces its third rule.
- `interchange/inventree/imports/fingerprint.py`: content tokens replace `str(Decimal)`. A value past
  the digit bound gets a short exact `<coefficient>E<exponent>` token, so a hostile page still has a
  deterministic token while its value is ignored.
- `ExactDecimal`, a pydantic type with a JSON-mode serializer through the formatter, is used by
  `NumberValue.number` and `UpdatePolicy.value_tolerance`. Every digest of their JSON dumps now uses
  the grammar: tracking field hashes and set item keys, interchange `field_version`, and
  `policy_digest`. Before, pydantic wrote `str(Decimal)`: `0E-18` and `-0E-18` hashed differently
  and `0` and `0.0` gave different policy digests.

Changed keys are not mapped, as the scope boundary says. During the task the owner stated that
stored legacy data is not preserved, so the change to journal hashes was not a reason to defer the
pydantic dumps. The golden tracking journal `tests/identity/data/tracking-v1.jsonl` was regenerated
by replaying its first two lines, and `tests/e2e/fixtures/lineage-cli.json` was regenerated. Both
differ from the base only in 64-hex values and in listings ordered by them (checked as token
multisets with hashes masked); every outcome, criterion and conflict is unchanged. The local
`$DATA_DIR/identity/events-v1.jsonl` is empty, so no stored data needed deleting.

`docs/design/identifiers.md` now links the current-state section instead of describing the defect.

## Discovered work

| Note and evidence | Outcome |
| --- | --- |
| D-1: unit conversion rounds. `Unit.convert` (`src/kn/engine/mapping/units.py`) and InvenTree `wire._number` compute `number * factor + offset` in the ambient 28-digit context. Both F-8 values become `12345678901234567890.123456790000000000` through the identity rule `V`, and `NumberValue` accepts the result. Affects supply parameter values and keys, claim numbers and InvenTree quantities. Capability: evidence model. This is arithmetic, not formatting, so it is outside the boundary | Forward task `exact-unit-conversion` in `compact-keys`. It replaces this task in the `Requires` of `compact-key-contract` and `compact-keys-implementation-audit` |
| D-2: tracking statement digests and `policy_digest` used pydantic's JSON-mode `str(Decimal)` (`0E-18` vs `-0E-18`; `0` vs `0.0`). Found while sweeping for the gate; the reviewer reported the policy and `field_version` cases too | Fixed in this task under the gate "no identifying path calls `str(Decimal)`", after the owner said stored data is not preserved. Drafted first as a separate task, which was dropped before it entered the plan |
| D-3: `interchange/inventree/imports/semantic_store.py` `_wire_value` writes `format(value, "f")`, and `statements._stated` keeps `str(value)` as the original text | Dropped. Both are exact and not identifying: the semantic snapshot stores typed columns of fixed scale, and the original text preserves what the source wrote |

## Acceptance evidence

Status: accepted.

- Failing first: before the change, `conditions_json` and `jsonable` gave equal output for the two
  F-8 values at precisions 6 and 28 (scratch probe), and `tests/contracts/test_decimal_text.py`
  could not import the formatter. The review's oversized-input regressions failed with
  `MemoryError` under a 4 GB address limit before the bound was added.
- Gate, distinct values: `test_distinct_exact_decimals_keep_distinct_text` and
  `test_identifying_paths_keep_distinct_values` at precisions 1, 6, 28 and 60, covering conditions,
  a parameter observation key, review version, typed review key, lineage and interchange render.
  `test_content_tokens_read_one_decimal_text` covers InvenTree content tokens.
- Gate, one text: `test_equal_decimals_share_one_text` (`1.50`, `1.5`, `1.500` give `1.5`;
  `100.000` gives `100`; six zero spellings give `0`) and
  `test_json_dumps_of_identifying_values_use_the_decimal_text` (`0`, `-0` and `0E+3` give one item
  key; tolerances `0` and `0.0` give one `policy_digest`).
- Gate, no `normalize()` or `str(Decimal)`: `test_no_source_rounds_through_normalize` scans
  `src/kn/`. The `str(Decimal)` sites in `review/targets.py` and the fingerprint are replaced, and
  the pydantic JSON dumps go through `ExactDecimal`.
- Bad input and scale: `test_non_finite_decimals_are_refused`, `test_storage_limits_stay_exact`,
  `test_hostile_exponents_are_refused_before_writing_digits`,
  `test_the_digit_bound_counts_written_digits`, and in
  `tests/interchange/inventree/test_decimal_values.py` the hostile-exponent and export-path tests.
- `make ci`: exit 0, 2779 passed. `make test-integration`: exit 0, 297 passed.
- Not run: `make ci-local`'s heavy tests and Jena SKOS check. The task gate names `make ci`, and the
  integration suite covers the PostgreSQL paths whose keys changed.

## Task review

Reviewed the working tree on base `617410194614aaae3ab87e20a4a13208f9646073` in a fresh
general-purpose subagent (model not reported; same family as the author). First verdict: `fail`.
Recheck of the fixes by the same reviewer: `pass`. The reviewer ran mutation probes on a temporary
copy. Each of these reverts failed a test: lineage, render, supply conditions, review `_wire`, the
fingerprint branch, the formatter itself, wire, the bound, the fingerprint fallback, and
`ExactDecimal` on either field.

| ID | Severity | Finding and reproduction | Disposition |
| --- | --- | --- | --- |
| R-1 | major | Oversized decimals exhaust memory: `wire_value` on `1e999999999` built a 10**9-character string and `1e99999999999999999` raised `MemoryError`, which `statements._stated` does not catch. Before, `normalize()` raised `Overflow`, which it does catch | Fixed: `DECIMAL_TEXT_DIGITS` bound with `ValueError`, plus the bounded fingerprint token. Regressions failed with `MemoryError` first. Recheck: pass |
| R-2 | minor | Weak tests: changing `http._filters`, `http._plain` or `remote._one` to `str(value)` passed `tests/interchange` | Fixed: `test_export_reads_and_filters_carry_the_decimal_text`; each mutant fails it on recheck |
| R-3 | note | Reverting `targets._key_part` to `str(value)` still passes, because `KeyPart` makes the text canonical | Accepted: the result is correct either way, and `_key_part` keeps the shared formatter so it has no rule of its own |
| R-4 | note (out of scope) | InvenTree `wire._number` conversion rounds at 28 digits | Discovered work D-1, task `exact-unit-conversion` |
| R-5 | note (out of scope) | `policy_digest` and `field_version` hash `str(Decimal)` through pydantic JSON mode | Discovered work D-2, fixed in this task; recheck confirmed |
| R-6 | note | After the bound, a counterpart decimal over 1000 written digits stops an export plan with `ValueError`, where larger values already stopped it with `Overflow` | Accepted: only hostile input reaches it, and refusal matches the contract |

## Handoff

No remaining work in this task. `exact-unit-conversion` owns conversion rounding (D-1).

Plan: `exact-decimal-key-input` removed; `exact-unit-conversion` added to `compact-keys` and to the
`Requires` of `compact-key-contract` and `compact-keys-implementation-audit` in its place. Before:
162 tasks (140 agent, 22 human; BLOCKED BY HUMAN=9, CLEAR=125, HUMAN-GATED=13, RUN NEEDED=15;
DELIVERY=152, MODEL=10). After: 162 tasks (140 agent, 22 human; same statuses and stages). Priority
agent task: `exact-unit-conversion`. Capability `data-contracts` stays `planned`.
