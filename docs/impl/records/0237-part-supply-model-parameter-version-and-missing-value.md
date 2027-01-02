# Parameter Version and Missing Value

## Work contract

```markdown
#### parameter-version-and-missing-value

A parameter observation cannot say which product version it applies to, and it cannot record that a
source leaves an expected value out.

- Serves: `part-supply-model` -- [Part and supply model](../design/spec.md#part-and-supply-model)
- Agent status: CLEAR
- Execution stage: MODEL
- Dependencies: The
  [specification design](../design/domains/space-portfolio.md#product-specifications). Observed in
  `src/kn/supply/parameters.py`: `raw_value` is required and no column names a version.
- User-visible outcome: A specification of any domain keeps the product version that it applies to,
  or the reason why its value is missing.
- Scope boundary: The optional columns `subject_version` and `missing_reason` of the shared
  `parameter_observations`, their part in the row key, the row checks, the comparison rule, and the
  description of the subject, which can be any KN object. No new table and no domain attribute.
- Data and artifact paths: `src/kn/supply/`, `src/kn/keys/kinds/supply.py`,
  `src/kn/contracts/resources/supply/`, `contracts/core/supply/`, `tests/supply/`,
  `tests/integration/test_supply.py`.
- Execution path: Add failing row, key and comparison tests, change the contract, then rebuild the fixtures.
- Acceptance gates: A row with a value and a missing reason, or with neither, is refused by the row
  type and by PostgreSQL. Two versions of one product give two rows and are not compared as one. A
  missing value is never compared or read as zero. The reasons are those of evidence claims, from
  one definition. Existing readings keep their meaning. `make model-baseline` and `make ci-local`
  pass.
- Documentation target: [Part and supply model](current/part-supply-model.md).
```

## Failure cases

The promised results come from the task and from the
[product specifications](../../design/domains/space-portfolio.md#product-specifications).

- Order and time: the key holds the version and the reason, so no order of arrival changes a row.
  - One source version states the same value for two product versions: two rows in any order
    (`test_two_versions_of_one_product_give_two_rows`).
- Recovery: a repeated write of a missing value and of a versioned reading adds nothing
  (`test_rows_are_idempotent_and_projections_refresh`), and two rebuilds give the same rows
  (`make model-baseline`).
- Bad input:
  - A value and a reason, and neither: refused by the row type, the wire schemas and PostgreSQL. So
    is a reason beside only a minimum, a text value or a unit, without a raw value.
  - A reading that gives a reason and numbers is refused. The numbers are never dropped in silence.
  - A reason outside the list of evidence claims is refused.
  - A missing value compared with a value, with zero and with itself: never comparable.
  - A version on one side only, for one product: not comparable, as for a condition.
- Scale: does not apply. One row is checked by itself, and no query or batch changes.

## Implementation and decisions

- **Row.** `subject_version` and `missing_reason` are structural columns under `supply.`, as the
  jurisdiction of a compliance declaration is. They are no fields of the vendor coverage matrix, so the
  interchange catalog does not change. `raw_value` is optional now and counts as the value.
- **Missing value.** It has no number, text, unit or raw value. The evidence record that it cites keeps
  what the source printed. Qualifier and conditions stay, because they say which value is missing.
- **Null rule.** The contract language had `exactly_one` and `all_or_none`. Neither can say that a reason
  excludes several optional value columns, so PostgreSQL would have stored a reason beside a number.
  The new rule `excludes` compiles to SQL, JSON Schema and Pydantic. The space rows check their rules
  with the same function now.
- **Key.** The [key rules](../current/data-contracts/keys.md#key-registry) ask for a new kind when a
  recipe changes. `parameter` has the code `0x22C` and the code `0x223` is gone. Both new members and
  the raw value are optional, so an absent one is not part of the key.
- **Comparison.** The version matters only between two readings of one product. Two products with
  different version names stay comparable, because a version names a state of its own product. A version
  on one side only is a difference, as for a condition. No profile can switch these rules off.

## Discovered work

| ID and affected path | Trigger, evidence, expected and observed behavior, impact, root cause | Verified fix and check result or linked task ID and acceptance check |
| --- | --- | --- |
| D-1 `src/kn/contracts/` (`data-contracts`) | A row with `missing_reason` and `value_min`, without a raw value, passes each null rule that the contract language has. Expected: PostgreSQL refuses it. Root cause: no rule for one field that excludes several optional ones. | Fixed: the rule `excludes`. `tests/contracts/test_presence.py` and `test_postgresql_refuses_a_missing_value_beside_a_value` |
| D-2 `src/kn/engine/mapping/` (`part-supply-model`) | Found by reading the code: no claim field or condition states the version of a reading, so a mapped source cannot fill `subject_version`. Nothing writes supply rows yet, so nothing is lost today. Root cause: the writer of these rows does not exist. | Planned: `supply-row-writer`, with a gate on three versions of one parameter, one of them missing, through load, export and rebuild |

## Acceptance evidence

Status: accepted.

| Gate of the task | Check |
| --- | --- |
| A value and a reason, or neither, refused by the row type and PostgreSQL | `test_an_observation_row_keeps_its_value_shape`, `test_a_missing_value_is_alone_in_its_row`, `test_postgresql_refuses_a_missing_value_beside_a_value` |
| Two versions give two rows, not compared as one | `test_two_versions_of_one_product_give_two_rows` |
| A missing value is never compared or read as zero | `test_a_missing_value_keeps_its_reason_and_is_never_compared` |
| The reasons of evidence claims, from one definition | The row uses `kn.evidence.vocabulary.MissingReason`. `test_typed_vocabularies_equal_the_contract_enums` compares the contract with it |
| Existing readings keep their meaning | The earlier tests of `tests/supply/` and `tests/engine/test_unit_conversion.py` pass unchanged |

- The new tests failed before the change, for the absent columns and the unknown rule.
- `make model-baseline`: pass. Its supply fixture now holds a missing value of one product version.
- `make ci-local`, which runs `make ci`: pass with 3305 unit tests, 790 database tests, the recovery
  history and the SKOS check.
- `make ci-task`: pass. It reused that group pass for the same content and repeated the static checks.
- `make ci-release` was not run. The group audit runs it.
- The local development database was built under the earlier key registry, so `make db-rebuild`
  refused it. The owner confirmed the reset. `make db-reset`, `make db-rebuild` and `make db-verify`
  passed. It held reference data only and no object.

## Task review

Not required, the group audit reviews it.

## Handoff

Tasks: 225 before (193 agent, 32 human) and 224 after (192 agent, 32 human).
`parameter-version-and-missing-value` left the plan. `data-integrity-implementation-audit` no longer
requires it, and `supply-row-writer` has one more gate.
