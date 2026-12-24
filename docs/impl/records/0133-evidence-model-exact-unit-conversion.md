# Exact unit conversion

## Work contract

```markdown
#### exact-unit-conversion

A unit conversion rounds a reading at the active decimal context, so two distinct exact readings can
store one normalized value and share one key.

- Serves: `evidence-model` -- [Evidence model](../design/spec.md#evidence-model)
- Agent status: CLEAR
- Dependencies: [Record 0132](records/0132-data-contracts-exact-decimal-key-input.md), discovered
  work D-1. Observed: `Unit.convert` in `src/kn/engine/mapping/units.py` and `_number` in
  `src/kn/interchange/inventree/imports/wire.py` compute `number * factor + offset` under the
  ambient context of 28 digits. With the identity rule `V`, `12345678901234567890.123456789012345671`
  and `...672` both become `12345678901234567890.123456790000000000`, and `NumberValue` accepts the
  rounded value because it fits the column scale. InvenTree `physical.height` in `nm` turns both
  into `12345678901.23456789012345679`. The units module promises that a conversion never rounds.
  Supply parameter `value_min`, `value_typ`, `value_max`, dimension and curve texts, claim normalized
  numbers, condition comparisons and InvenTree imported quantities use these conversions.
- User-visible outcome: A conversion is exact at any context precision, or it is refused with the
  existing rounding diagnostic.
- Scope boundary: Unit conversion arithmetic in the mapping engine and the InvenTree wire reader,
  and their callers' refusal paths. Unit tables, rules and the decimal text stay unchanged.
- Data and artifact paths: `src/kn/engine/mapping/`, `src/kn/supply/`,
  `src/kn/interchange/inventree/imports/`, `tests/`.
- Execution path: Add a failing regression with the two values above through the identity rule and
  a scaling rule at context precisions 1, 6, 28 and 60, in both conversion paths. Then route both
  through one conversion that cannot round silently.
- Acceptance gates: The two values give distinct normalized numbers, parameter value texts,
  observation keys and InvenTree wire values at every context precision. A conversion whose exact
  result exceeds the claim scale is refused as before. `make ci` passes.
- Documentation target: [Evidence model](current/evidence-model.md).
```

## Failure cases

Record opened before implementation. Initial `make plan-status`: 162 tasks, 140 agent, 22 human;
BLOCKED BY HUMAN=9, CLEAR=125, HUMAN-GATED=13, RUN NEEDED=15; DELIVERY=152, MODEL=10. Priority
agent task: `exact-unit-conversion`. Work started from revision
`e41b695c13f41bdb287569c11b773bb344945d1b`. Dependency met: record 0132 is accepted and its
discovered work D-1 names this task.

The two values are record 0124 F-8's `LOW = 12345678901234567890.123456789012345671` and
`HIGH = ...672`. They fill `NUMERIC(38,18)`, so only a rule that keeps the integer and fractional
digit counts can carry them unchanged into a claim: the identity rule `V` and the offset rule
`degC-to-K`. The scaling rule `kV-to-V` takes the pair `12345678901234567.890123456789012345` and
`...346`, whose exact results differ only past the 28th digit. The InvenTree wire has no column
scale, so `physical.height` in `nm` takes `LOW` and `HIGH` themselves.

- Order and time: The result does not depend on the active decimal context. At precisions 1, 6, 28
  and 60 the pairs give distinct `NumberValue` numbers (identity, offset and scaling rules),
  distinct supply `value_min`, dimension texts, curve texts, condition comparisons and observation
  keys, and distinct InvenTree wire values in `m` and `nm`; each result equals the exact product.
  Tests: `test_conversions_are_exact_at_any_precision`,
  `test_parameter_values_and_keys_stay_distinct`, `test_wire_quantities_stay_distinct`.
- Recovery: Not applicable: a conversion holds no state. Keys and values that were rounded before
  are not mapped to the new ones; a rebuild derives them, as record 0132 decided for keys.
- Bad input: A result past the claim scale is refused as before: `NumberValue` raises `ValueError`
  and a supply reading or condition raises `DictionaryError` "would round", at every precision.
  Test: `test_results_past_the_claim_scale_are_refused`.
- Scale: A hostile exponent whose exact result would need about 10**9 digits (`1E+999999999 degC`)
  is refused with `ValueError` in bounded memory, in both paths. Test:
  `test_hostile_exponents_are_refused_without_rounding`.

## Implementation and decisions

`Unit.to_normalized` in `src/kn/engine/mapping/units.py` is the one unit conversion. It computes
`number * factor + offset` inside `localcontext(_EXACT)`, a context of `DECIMAL_TEXT_DIGITS` (1000)
digits with the widest exponent range and `Inexact` trapped. Any result that would round therefore
raises, at every ambient precision, and a hostile exponent whose exact result needs more digits is
refused in bounded memory. The decimal signal becomes `ValueError("conversion from <symbol> would
round")`, the error every caller already handles. The bound is the exact decimal text's, because
every converted number is written by `decimal_text`. `localcontext` copies `_EXACT`, so no shared
context collects flags.

Routed through it:

- `Unit.convert` (claim numbers through `typed_value`, supply parameter values, dimension and curve
  texts) builds its `NumberValue` from `to_normalized`.
- InvenTree `wire._number` calls `to_normalized`; its `ValueError` is the reader's `value_invalid`.
- `ConditionQuantity.normalized` goes through `parameters._convert`, so a condition that would round
  is a `DictionaryError` "would round" like a value, where before it escaped as a pydantic
  `ValidationError`. It returns the unit's normalized symbol directly.
- `interchange/sync/echo._quantity` calls `to_normalized` and treats a refusal as no echo (D-1).

`kn.evidence.records.exact` now checks the integer digits before it quantizes (D-2). Unit tables,
rules and the decimal text are unchanged. Values and keys that were rounded before are not mapped;
a rebuild derives them, as record 0132 decided.

## Discovered work

| Note and evidence | Outcome |
| --- | --- |
| D-1: `interchange/sync/echo._quantity` held a third copy of `number * known.factor + known.offset` under the ambient context. A counterpart quantity in `nm` that differs from KN's last write past the 28th digit rounds to it and counts as an echo, so a person's edit can be lost. Outside the listed paths, but it is the same conversion of the same table | Fixed in this task: AGENTS.md forbids parallel implementations of one rule, and the task's execution path routes conversions through one function. Test: `test_wire_quantities_stay_distinct` (echo assertions) |
| D-2: `kn.evidence.records.exact` quantized at 40 digits before checking integer digits. A value of 41 or more digits, such as a `kV` conversion of the F-8 value or `NumberValue(number=1E+25)`, raised `decimal.InvalidOperation`, which no caller catches: `Reading(typical=1E+25)` escaped pydantic as a raw `InvalidOperation` on the base revision | Fixed in this task as the callers' refusal path: a converted result past the claim scale must be refused with `ValueError`. Tests: `tests/evidence/test_model.py` cases `1E+25` and `1E+999999999`, and `test_results_past_the_claim_scale_are_refused` |
| D-3: tolerance comparisons subtract in the ambient context. `kn.evidence.candidates.agree` computes `abs(first.number - second.number) <= tolerance`: at 28 digits, `10000000000.000000000000000001` and `0` agree under tolerance `10000000000`, and at precision 1, `12` and `0` agree under `10`. `interchange/sync/echo._same_number` has the same form, and the task review reproduced it: under `localcontext(prec=1)`, `echoes('0.051', '0.0', value_kind='decimal', unit=None, scale=1)` returns `True` (`False` at 28). Selection and echo decisions then depend on the decimal context. Not unit conversion, so outside the boundary | Forward task `exact-tolerance-comparison` in `compact-keys` |

## Acceptance evidence

Status: accepted.

- Failing first: on the base code, `tests/engine/test_unit_conversion.py` failed 17 of 20 cases: the
  distinct-value tests at precisions 1, 6 and 28 (at precision 1 the identity rule gave `1E+19`),
  the refusal test at every precision (a condition escaped as `ValidationError`, and `kV` of the F-8
  value raised `InvalidOperation`), and the hostile-exponent test at every precision (`Overflow`
  instead of `ValueError`). The base `exact` raised `InvalidOperation` for `1E+25`.
- Gate, distinct values: `test_conversions_are_exact_at_any_precision` (claim numbers through the
  identity, offset and scaling rules and `typed_value`), `test_parameter_values_and_keys_stay_distinct`
  (`value_min`, observation keys, dimension and curve texts, condition comparisons) and
  `test_wire_quantities_stay_distinct` (InvenTree wire in `m` and `nm`, echo), each at precisions 1,
  6, 28 and 60, asserting the exact results.
- Gate, refusal past the claim scale: `test_results_past_the_claim_scale_are_refused` (fractional
  and integer digits; supply value and condition `DictionaryError` "would round") and the existing
  `test_readings_outside_the_dictionary_rules_are_refused` case `nA` "would round".
- Bad input and scale: `test_hostile_exponents_are_refused_without_rounding` and the
  `tests/evidence/test_model.py` cases `1E+25` and `1E+999999999`.
- `make ci`: exit 0, 2801 passed, before the review and again after the plan and record update.
- Not run: `make ci-local` and `make test-integration`. The task gate names `make ci`, and the
  change touches no SQL path; values that fit the claim scale and do not round are unchanged.

## Task review

Reviewed the working tree on base `e41b695c13f41bdb287569c11b773bb344945d1b` in a fresh
general-purpose subagent (model not reported; same family as the author). Verdict: `pass`, with no
blocker, major or minor finding. The reviewer ran 1001 tests in `tests/engine`, `tests/supply`,
`tests/interchange` and `tests/evidence` (96 live InvenTree tests skipped without a stack), probed
overflow, hostile exponents with an offset, results over 1000 digits and subnormal results, and ran
mutation probes on a temporary copy. Each of these reverts failed a test: the conversion in the
caller's context, `wire.py`, `echo.py`, the condition path, the `Inexact` trap and the old `exact`
order.

| ID | Severity | Finding and reproduction | Disposition |
| --- | --- | --- | --- |
| R-1 | note (out of scope) | `echo._same_number` subtracts and quantizes in the caller's context: at precision 1, `echoes('0.051', '0.0', value_kind='decimal', unit=None, scale=1)` is `True` | Discovered work D-3, forward task `exact-tolerance-comparison` |

## Handoff

No remaining work in this task. `exact-tolerance-comparison` owns context-dependent tolerance
comparisons (D-3).

Plan: `exact-unit-conversion` removed from `compact-keys`, and from the `Requires` of
`compact-key-contract` and `compact-keys-implementation-audit`. `exact-tolerance-comparison` added
to `compact-keys` and to the audit's `Requires`. Before: 162 tasks (140 agent, 22 human; BLOCKED BY
HUMAN=9, CLEAR=125, HUMAN-GATED=13, RUN NEEDED=15; DELIVERY=152, MODEL=10). After: 162 tasks (140
agent, 22 human; same statuses and stages). Priority agent task: `exact-tolerance-comparison`.
Capability `evidence-model` keeps its registry status.
