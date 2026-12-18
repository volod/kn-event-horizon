# InvenTree adapter profiles

## Work contract

```markdown
#### inventree-adapter-profiles

The target release needs one reviewed mapping to the interchange contract, with a safe policy for
instances that drift from it.

- Serves: `inventree-exchange` -- [InvenTree exchange](../design/spec.md#inventree-exchange)
- Agent status: CLEAR
- Dependencies: The [resource mapping](../design/integrations/inventree.md#resource-mapping), the
  facts [verified on the target](../design/integrations/inventree.md#verified-on-the-target-release),
  the [exchange ledger](current/data-interchange.md#exchange-ledger), and the
  [schema registry](current/inventree-exchange.md#api-schema-registry). The ledger keys bindings
  and field owners by counterpart resource, so the profile declares default owners per resource and
  uses the same resource names, such as `manufacturer_part` and `part`. The registry has the
  reviewed API 570 snapshot, and `interchange/inventree/profiles/api-570.yaml` already names the
  mapped operations, fields and filters and is selected by digest. This task extends that file.
  Supplier part availability is in the list response but not in its schema, so the profile must
  mark fields that a schema diff cannot check.
- User-visible outcome: The target profile in `interchange/inventree/profiles/` maps each resource
  in the design page to interchange field IDs. It records endpoints, filters, cursors, the binding
  location, capability flags, default field owners, and a loss report. The probed schema digest
  selects the profile.
- Scope boundary: The target profile, the drift policy (reads only on a compatible diff, writes
  refused), and a validator that resolves every mapped field in the target snapshot.
- Data and artifact paths: `interchange/inventree/profiles/`,
  `src/kn/interchange/inventree/profiles.py`, `tests/interchange/inventree/`.
- Execution path: Validate the profile against the target snapshot, and generate the loss report
  from the supply model.
- Acceptance gates: Every mapped field resolves in the target snapshot. The loss report classifies
  every supply field as native, parameter, metadata, or not representable. A drifted schema is
  refused for writes, and allowed for reads only with a compatible diff.
- Documentation target: `current/inventree-exchange.md` listed in the
  [areas index](current.md#areas).
```

## Implementation and decisions

- **One file.** `interchange/inventree/profiles/api-570.yaml` keeps `operations`, which limits a
  schema comparison, and gets `resources`, `excluded`, and `losses`
  ([current state](../current/inventree-exchange.md#adapter-profile)). The schema digest did not
  change.
- **Every listed field is explained.** A field has an interchange field ID and an owner, or a reason.
  The classification follows the InvenTree channel of the supply coverage matrix, and a test keeps
  the two equal.
- **Write calls carry exactly what KN owns.** The earlier create and update lists also had
  descriptions, links, and flags that belong to the owner. They are removed.
- **Derived records are read only.** The ledger gives a binding one class, so KN can own only fields
  of that class. The availability of an offer and the link of a manufacturer part belong to other
  classes. Their default owner is now the counterpart, and the
  [resource mapping](../../design/integrations/inventree.md#resource-mapping) says so.
- **The offer's variant.** InvenTree has no orderable variant. `SupplierPart.manufacturer_part` maps
  to `offer.variant` through `variant.part`, so no importer takes a manufacturer part for a variant.
- **Price class.** A price break is read with customer class `account`. It is the price that the
  owner gets, and `list` would present a private price as public.
- **Loss report.** It is derived, not stored, so it cannot become stale. Parameters hold only
  single-valued fields, because InvenTree keeps one parameter for each object and template.
- **Command.** `kn inventree profile [ID]` runs the checks and prints the loss report. `kn inventree
  probe` also says what the schema allows, from the same policy that an import and an export use.

## Findings

| ID | Severity | Evidence | Disposition |
| --- | --- | --- | --- |
| IAP-1 | major | A KN ID binds once to each counterpart resource. The second price break of one offer is refused as `duplicate_binding` (`observation-binding-probe.txt`). Parameters of one part have the same problem, and a parameter template has no KN ID at all | Closed by [record 0110](0110-data-interchange-exchange-observation-bindings.md): each observation binds by its series, and a template binds by its attribute field |
| IAP-2 | major | InvenTree stores 6 decimal places of a price. `0.0012345678` read back as `0.001235` gives `read_back_differs` (same file), and the write export must read every value back equal. This is the reopening condition of DIA-17 | Closed by [record 0110](0110-data-interchange-exchange-observation-bindings.md): the intent stores the scale, and read-back uses it |
| IAP-3 | minor | `exchange.field_ownership` in the crawler schema has no counterpart resource and allows the owner `shared`, which the ledger refuses | Added to the dependencies of `inventree-read-import`, which owns the instance profile schema |
| IAP-4 | minor | An `updated` cursor does not show deleted objects | Added to the dependencies of `inventree-read-import` |
| IAP-5 | minor | Stock of the owner's parts has no class in the interchange contract | Accepted: [known limits](../current/inventree-exchange.md#known-limits) |

## Acceptance evidence

Status: accepted on 2026-12-17. The probe is in
`$DATA_DIR/inventree-adapter-profiles/acceptance/`.

| Gate | Command | Result |
| --- | --- | --- |
| Every mapped field resolves in the target snapshot | `kn inventree profile`; `test_the_target_profile_is_valid` | `valid` against digest `ca276b5dae77e2db4438d448430aa5389532a61122c8a01da13dc8f9122c082d` |
| The validator refuses a wrong profile | `test_each_planted_mistake_is_reported` | 40 planted mistakes, each reported with its path and rule |
| The loss report classifies every supply field | `kn inventree profile`; `test_the_loss_report_classifies_every_supply_field_once` | 121 fields: 26 native, 38 parameter, 20 metadata, 37 not representable |
| A drifted schema is refused for writes, and allowed for reads only with a compatible diff | `uv run pytest tests/interchange/inventree/test_adapter_policy.py` | Added optional field: reads only. Removed field, and changed roles that need review: neither. No reviewed neighbour: neither |
| The probed digest selects the profile | `kn inventree probe --instance vl-itree` | `matched`, profile `api-570`, `The schema allows: read, write` |
| The ledger accepts the default owners | `test_the_ledger_accepts_every_default_owner` | Every row stored through `Session.own` |
| Live responses have every field that the profile reads, and the server sorts by each cursor | `make test-inventree` | `18 passed` |
| Required gate | `make ci`, `make lint-md` | `2348 passed`; format, lint, typing, complexity, shell lint, contract, fixture, link, plan, and Markdown checks clean (`ci.txt`). The database integration tests were not run: no database code changed |

## Handoff

- Plan before: 139 tasks (117 agent, 22 human). After: 139 tasks (117 agent, 22 human). Removed
  `inventree-adapter-profiles` and added `exchange-observation-bindings`.
- `inventree-read-import` has no open prerequisite and is the next agent task.
- `inventree-exchange` stays `planned`. Nothing reads or writes through the profile yet.
