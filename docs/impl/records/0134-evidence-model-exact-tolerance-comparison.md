# Exact tolerance comparison

## Work contract

```markdown
#### exact-tolerance-comparison

Whether two numbers agree within a tolerance depends on the active decimal context, so a claim can
corroborate or a counterpart edit can count as an echo when the exact difference exceeds the
tolerance.

- Serves: `evidence-model` -- [Evidence model](../design/spec.md#evidence-model)
- Agent status: CLEAR
- Dependencies: [Record 0133](records/0133-evidence-model-exact-unit-conversion.md), discovered
  work D-3. Observed: `agree` in `src/kn/evidence/candidates.py` computes
  `abs(first.number - second.number) <= tolerance` in the ambient context. At 28 digits,
  `10000000000.000000000000000001` and `0` agree under `valueTolerance` `10000000000`; at precision
  1, `12` and `0` agree under `10`. `_same_number` in `src/kn/interchange/sync/echo.py` compares
  `abs(left - right)` with half a unit of the declared scale in the same way, and its `quantize` also
  uses the ambient context: at precision 1, `echoes('0.051', '0.0', value_kind='decimal', unit=None,
  scale=1)` returns `True`.
- User-visible outcome: Tolerance agreement and scale echoes give the exact answer at any context
  precision.
- Scope boundary: The difference and comparison in `agree` and `_same_number`. Update policies,
  tolerances, selection rules and the echo scale rule stay unchanged.
- Data and artifact paths: `src/kn/evidence/`, `src/kn/interchange/sync/`, `tests/`.
- Execution path: Add failing regressions with the values above at context precisions 1, 6, 28 and
  60 through `agree` and `echoes`. Then compare the exact difference without a context that rounds.
- Acceptance gates: The values above disagree at every precision, values exactly at the tolerance
  still agree, and a declared-scale echo keeps its half-unit rule. `make ci` passes.
- Documentation target: [Evidence model](current/evidence-model.md).
```

## Failure cases

Record opened before implementation. Initial `make plan-status`: 162 tasks, 140 agent, 22 human;
BLOCKED BY HUMAN=9, CLEAR=125, HUMAN-GATED=13, RUN NEEDED=15; DELIVERY=152, MODEL=10. Priority
agent task: `exact-tolerance-comparison`. Work started from revision
`1f5106c3c6ab0f998d49db52e20a028666bb6935`. Dependency met: record 0133 is accepted and its
discovered work D-3 names this task.

- Order and time: The answer does not depend on the active decimal context. At precisions 1, 6, 28
  and 60, `10000000000.000000000000000001` and `0` disagree under tolerance `10000000000`, `12` and
  `0` disagree under `10`, in either argument order, and a selection over `12` and `0` under
  `valueTolerance` `10` stays conflicted. `echoes('0.051', '0.0', scale=1)` is `False`, and so is
  a 41-digit last write that exceeds the half unit only past the 28th digit. Tests:
  `test_agreement_is_exact_at_any_precision`, `test_selection_does_not_depend_on_the_context`,
  `test_scale_echoes_are_exact_at_any_precision`.
- Boundary: Values exactly at the tolerance agree at every precision, including
  `10000000000.000000000000000001` and `0.000000000000000001` under `10000000000`, and a zero
  tolerance with equal values. A declared-scale echo keeps its half-unit rule: a difference of
  exactly half a unit is an echo, a larger one is not, and a counterpart off the declared scale is
  not. An on-scale counterpart that needs more digits than the context holds (`1.2` against `1.23`
  at precision 1) is still an echo. Tests: `test_values_at_the_tolerance_agree`,
  `test_scale_echoes_keep_the_half_unit_rule`.
- Bad input: A tolerance that no decimal context can hold exactly, below `1E-999999999999999999`,
  is refused with `ValueError` instead of a rounded answer; for an echo the refusal means no echo,
  the safe direction that record 0133 chose for a conversion that would round. Tests:
  `test_tolerances_outside_the_decimal_range_are_refused`, `test_large_declared_scales`.
- Recovery: Not applicable: a comparison holds no state. Selections and echo decisions that
  depended on the context before are not revised; a rebuild derives them.
- Scale: Hostile exponents (`1E+999999999` against `-1E-999999999`) and a declared scale of
  2000000 decide in bounded time and memory, because the comparison rounds directionally at the
  tolerance's digit count instead of computing every digit of the difference. Tests:
  `test_hostile_exponents_compare_in_bounded_work`, `test_large_declared_scales`.

## Implementation and decisions

`kn.contracts.model.within_tolerance(first, second, tolerance)` is the one exact tolerance
comparison. It subtracts both ways in a context rounding toward +infinity, with the tolerance's own
digit count as precision and the widest exponent range. Rounding is monotone and the tolerance is
representable in that context, so a rounded difference exceeds the tolerance exactly when the exact
difference does. The answer is therefore exact at any ambient context, and the work is bounded by
the tolerance's digits rather than the exponent gap between the operands. It sits beside
`decimal_text`, the other context-free decimal rule, because both evidence and interchange use it.

A tolerance that no context holds exactly, non-finite or with an adjusted exponent below
`MIN_EMIN` (smaller than `1E-999999999999999999`), is refused with `ValueError` instead of
returning a possibly rounded answer. Making that range exact would need precisions near `10**18`
digits; refusing keeps the comparison honest in bounded memory.

- `kn.evidence.candidates.agree` compares numbers in one unit with `within_tolerance`. Selection,
  planning and grouping already go through `agree`, so they inherit it. Policies, tolerances and
  selection rules are unchanged.
- `kn.interchange.sync.echo._same_number` keeps the scale rule: the counterpart must lie on the
  declared scale and differ from KN's last write by at most half a unit. The on-scale test now reads
  the digits (`_on_scale`), where `quantize` used the ambient context and refused an on-scale value
  with more digits than the context holds (`1.2` against `1.23` at precision 1). The half unit is
  built from its digit tuple, where `scaleb` used the ambient exponent range. A half unit that
  cannot be built or held exactly (a declared scale near `10**18`) is no echo, the safe direction
  record 0133 chose for a conversion that would round.

Selections and echo decisions that depended on the context before are not revised; a rebuild
derives them.

## Discovered work

| Note and evidence | Outcome |
| --- | --- |
| D-1: `UpdatePolicy.value_tolerance` accepts any non-negative decimal, including one that `within_tolerance` refuses, such as `1E-1000000000000000005`. With such a policy, `choose` now raises `ValueError` "use a finite tolerance in the decimal exponent range"; on the base revision it returned a selection, but `policy.digest()` already raised `PydanticSerializationError` because `decimal_text` refuses text over 1000 digits, so no fact could be stored under that policy either way. Checked with `policy(valueTolerance='1E-1000000000000000005')` | Recorded drop: the value is unusable before and after the change, and both paths fail loudly before any fact is written. A load-time bound on policy tolerances would change the policy model, which this task leaves unchanged, and no real policy comes near the bound. Reopen if policies gain an input path that skips the digest |

## Acceptance evidence

Status: accepted.

- Failing first: on the base code the new evidence and echo tests failed 15 cases:
  `test_agreement_is_exact_at_any_precision` at precisions 1, 6 and 28,
  `test_selection_does_not_depend_on_the_context` at precision 1,
  `test_scale_echoes_are_exact_at_any_precision` at 1 and 6,
  `test_scale_echoes_keep_the_half_unit_rule` at 1 (`1.23` against `1.2` was refused by `quantize`),
  and `test_hostile_exponents_compare_in_bounded_work` and `test_large_declared_scales` at every
  precision. `tests/contracts/test_tolerance.py` tests the new function, which the base lacks.
- Gate, the D-3 values disagree at every precision: `test_agreement_is_exact_at_any_precision`
  (both pairs, both argument orders), `test_selection_does_not_depend_on_the_context` and
  `test_scale_echoes_are_exact_at_any_precision`, each at precisions 1, 6, 28 and 60.
- Gate, values exactly at the tolerance agree: `test_values_at_the_tolerance_agree`, including
  `10000000000.000000000000000001` and `0.000000000000000001` under `10000000000`.
- Gate, the half-unit rule holds: `test_scale_echoes_keep_the_half_unit_rule` (exactly half, below,
  above, off the scale, no scale, negative scale) and the existing
  `tests/interchange/test_sync_echo.py` cases, unchanged.
- Bad input and scale: `tests/contracts/test_tolerance.py` (hostile exponents, a 100-digit
  tolerance, the largest and smallest exponents, refusal of non-finite and out-of-range tolerances)
  and `test_large_declared_scales`.
- `make ci`: exit 0, 2837 passed, before the review; again after the review fix and the plan and
  record update (see the handoff).
- Not run: `make ci-local` and `make test-integration`. The task gate names `make ci`, and the
  change touches no SQL path or service.

## Task review

Reviewed the working tree on base `1f5106c3c6ab0f998d49db52e20a028666bb6935` in a fresh
general-purpose subagent (reviewer reported Claude Opus 5.5, the author's model). Verdict: `pass`.
The reviewer ran `tests/contracts/test_tolerance.py`, `tests/evidence` and `tests/interchange`, nine
mutation probes on a temporary copy (ambient `abs`, default rounding, one subtraction direction, a
full unit, no refusal, ambient `quantize`, ambient echo difference, precision 28 and `_on_scale`
ignoring trailing zeros), each failing a new test, and an 80000-case randomized comparison against
`Fraction` with no mismatch.

| ID | Severity | Finding and reproduction | Disposition |
| --- | --- | --- | --- |
| F-1 | minor | A finite tolerance above `MAX_EMAX` was said to raise `InvalidOperation` from `within_tolerance` instead of `ValueError`; reproduction `within_tolerance(Decimal(0), Decimal(0), Decimal((0, (1,), 10**18)))` | Rejected: does not reproduce. The `InvalidOperation` comes from the `Decimal((0, (1,), 10**18))` constructor before the call; no finite decimal has an adjusted exponent above `MAX_EMAX`. Added the upper-edge case to `test_hostile_exponents_compare_in_bounded_work` (`9E+999999999999999999` as tolerance, and an overflowing difference). The same reviewer rechecked, confirmed the rejection and the test, verdict `pass` with no open finding |

The reviewer also noted D-1 independently, as no finding: the outcome for such a policy did not get
worse.

## Handoff

No remaining work in this task. D-1 is a recorded drop.

Plan: `exact-tolerance-comparison` removed from `compact-keys` and from the `Requires` of
`compact-keys-implementation-audit`. No task added. Before: 162 tasks (140 agent, 22 human;
BLOCKED BY HUMAN=9, CLEAR=125, HUMAN-GATED=13, RUN NEEDED=15; DELIVERY=152, MODEL=10). After: 161
tasks (139 agent, 22 human; BLOCKED BY HUMAN=9, CLEAR=124, HUMAN-GATED=13, RUN NEEDED=15;
DELIVERY=151, MODEL=10). Priority agent task: `uuid7-integer-timestamp`. Capability
`evidence-model` keeps its registry status.
