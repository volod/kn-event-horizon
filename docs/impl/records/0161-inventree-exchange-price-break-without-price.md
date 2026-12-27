# Price break without price

## Work contract

```markdown
#### price-break-without-price

An InvenTree plan can create a price break without its price when the audience may not receive the
price.

- Serves: `inventree-exchange` -- [InvenTree exchange](../design/spec.md#inventree-exchange)
- Agent status: CLEAR
- Dependencies: [Record 0146](records/0146-data-interchange-interchange-key-independent-order.md),
  discovered work D-4. Observed: with `price.unit_price` restricted and the other fields permitted,
  `build_plan` creates a `supplier_price_break` from currency and quantity and counts one excluded
  reading.
- User-visible outcome: A price break is planned only with its price. Otherwise the plan reports it as
  blocked and names the missing field.
- Scope boundary: Creation of price breaks in the InvenTree plan. An update of a bound price break
  still sends only the changed fields.
- Data and artifact paths: `src/kn/interchange/inventree/export/`, `tests/interchange/inventree/`.
- Execution path: Add failing plans with a restricted price, an emptied price and a missing quantity.
  Then block the creation when a field that InvenTree requires is absent.
- Acceptance gates: Each plan has a blocked entry and no create for the price break, and no supplier
  part is created only for it. A complete price break is planned as before. `make ci` passes.
- Documentation target: [InvenTree exchange](current/inventree-exchange.md).
```

## Failure cases

Record opened before implementation. Initial `make plan-status`: 163 tasks, 141 agent, 22 human;
BLOCKED BY HUMAN=9, CLEAR=126, HUMAN-GATED=13, RUN NEEDED=15; DELIVERY=153, MODEL=10. Work started
from revision `471ec77`.

The cases are in `tests/interchange/inventree/test_price_breaks.py`.

- Order and time:
  - An incomplete and a complete price break of one offer, in either order of their series: the
    complete one is created with one supplier part, and the other is blocked.
- Recovery:
  - A bound price break whose price is restricted or emptied still updates its other changed fields and
    is not blocked.
  - A bound price break that InvenTree no longer has would be created again, so it is blocked like a
    new one when its price is absent.
  - A stored plan keeps the blocked entry and its plan ID.
- Bad input:
  - The price is restricted, emptied or never stated, the quantity or the currency is missing, or
    several are. Each plan names the missing fields, has no create for the price break and no supplier
    part, and does not hold the restricted value.
  - A price of zero is a price.
  - The required fields cover those that the reviewed InvenTree schema requires on create.
- Scale: The check reads the fields of one planned object and repeats nothing over the history.

## Implementation and decisions

- **Required fields.** `REQUIRED` in `src/kn/interchange/inventree/export/bodies.py` names the
  fields of a price break. The reviewed schema requires the quantity and the price on create.
- **Currency.** The schema does not require it, and InvenTree then takes its default currency, so a
  price in EUR could be stored as USD. The supply contract defines a price break by quantity, unit
  price and currency. The currency is therefore required too, which goes beyond the words of the task.
- **Order of the checks.** The plan looks for the counterpart object first. When there is none and a
  field is absent, it blocks the price break before it plans a supplier part for it.
- **Reason.** The blocked entry has the reason `missing <field IDs>`. It holds no value, and the
  form of the plan document does not change.

## Discovered work

| Note and evidence | Outcome |
| --- | --- |
| D-1: Apply stops at each parameter observation and each document reference. `wire` in `src/kn/interchange/inventree/export/bodies.py` names the object itself as its owner. The plan of a company and a part applies; with one parameter observation it stops with `reference`, and the later objects and the review items are not recorded. `kn interchange import` accepts both classes, so a package reaches this path. | Task `unappliable-plan-objects`. Threshold: the specification promises to apply an approved plan with parameters and links, and this fails for input that current commands accept |
| D-2: With `organization.name` restricted and `organization.website` permitted, the plan creates a company without a name. The reviewed schema requires the name on create. | The same task, for the same condition: `--permit` reaches this path |

## Acceptance evidence

Status: accepted.

Before the change 11 cases failed: every incomplete price break was planned as a create. The cases
of a complete price break and of an update of a bound one passed before and after.

| Gate | Evidence |
| --- | --- |
| A blocked entry, no create and no supplier part for a restricted price, an emptied price and a missing quantity | `test_an_incomplete_price_break_is_blocked_and_names_the_missing_fields`, also for an unstated price, a quote, a missing currency and two missing fields |
| A complete price break is planned as before | `test_a_complete_price_break_is_created_with_its_supplier_part`, and beside an incomplete one |
| A bound price break sends only its changed fields | `test_a_bound_price_break_still_updates_its_changed_fields` |
| Defects are noticed | 6 planted defects, each fails at least one test |
| `make ci` | Exit 0, 4113 unit tests passed |
| `make ci-task` | Exit 0: 905 selected tests, and 25 live tests on the disposable InvenTree stack |

The first run of `make ci-task` stopped after its 905 tests, because this computer had no prepared test
stack. `make inventree-test-prepare` prepared the pinned release, and the gate then ran completely.

Not run: `make ci-release`. It belongs to the group audit.

## Task review

Not required, the group audit reviews it.

## Handoff

No work remains in this task. Plan tasks: 163 before and after (agent 141, human 22; CLEAR 126). This
task left the plan, and `unappliable-plan-objects` joined the group and the `Requires` of
`compact-keys-implementation-audit`. Next agent task: `exchange-conflict-decision`. The capability
`inventree-exchange` keeps its status.
