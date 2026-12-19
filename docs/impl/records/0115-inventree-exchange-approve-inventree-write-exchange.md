# Approve InvenTree write exchange

## Work contract

```markdown
#### approve-inventree-write-exchange

Writing KN knowledge into the owner's inventory is the owner's authorization.

- Serves: `inventree-exchange` -- [InvenTree exchange](../design/spec.md#inventree-exchange)
- Lane: HUMAN
- Agent status: HUMAN-GATED
- Dependencies: The accepted [read import](current/inventree-exchange.md#read-import) of
  [record 0114](records/0114-inventree-exchange-vl-itree-read-acceptance.md). An agent prepares a
  dry-run plan against `vl-itree` with its loss report and conflicts, and proposes the export
  profile and field ownership. The owner's instance currently holds no catalogue records, so a
  dry run of current KN knowledge reports no counterpart objects. On InvenTree 1.7.6 only staff
  may create parameter templates, so an export profile that writes parameters needs a staff
  account or templates that the owner creates first
  ([write export](current/inventree-exchange.md#write-export)).
- User-visible outcome: An approval reference in the instance profile, a write-capable token for
  `kn-exchange` with the fewest roles the export profile needs, and the approved first plan ID.
- Scope boundary: Write authorization, the export profile, field ownership, and whether part and
  category creation is enabled.
- Data and artifact paths: `interchange/inventree/instances/vl-itree.yaml`, and the task record.
- Execution path: The owner reviews the dry run, then approves, narrows, or rejects it.
- Acceptance gates: The decision is recorded, and `kn source validate` accepts the instance profile
  with its write approval.
- Documentation target: `current/inventree-exchange.md` listed in the
  [areas index](current.md#areas).
```

## Implementation and decisions

Work started on 2026-12-19. Plan counts before editing: 133 tasks, agent 111, human 22, agent
tasks with human prerequisites 79. Statuses: BLOCKED BY HUMAN 9, CLEAR 98, HUMAN-GATED 13,
RUN NEEDED 13. Stages: DELIVERY 126, MODEL 7. Priority human task
`approve-inventree-write-exchange`. Priority agent task `identity-match-calibration`.

The owner's instance still answers over verified TLS as InvenTree 1.7.6 (API 570), schema
digest `ca276b5dae77e2db4438d448430aa5389532a61122c8a01da13dc8f9122c082d`, status `matched`.
Every allowlisted resource count is 0. `LOGIN_ENFORCE_MFA` is `false`. The KN database holds 0
identity objects and 0 readings, so the dry run has nothing to write.

`kn inventree plan --instance vl-itree --profile supply` wrote plan
`6a35b006a1b011a62ba802afe26963d7b497d47097e0f48da92f7692e2501454`. A second plan produced the
same ID. The plan has 0 objects, 0 blocked objects, 0 conflicts, 0 rights exclusions, 37 loss
rows, and a request estimate of 2. Apply of that plan is not part of this task.

Proposed export profile: `supply` (`create_parts: false`, `create_categories: false`).
Proposed field ownership: the adapter profile defaults, with `field_ownership: []`.
Proposed direction after approval: `bidirectional`.

The reviewed API 570 snapshot names these write scopes:

| Resource | Create | Update |
| --- | --- | --- |
| company | `add:purchase_order` | `change:purchase_order` |
| manufacturer part, supplier part | `add:part` and `add:purchase_order` | `change:part` and `change:purchase_order` |
| supplier price break | `add:purchase_order` | `change:purchase_order` |
| part | `add:part` | `change:part` |
| part category | `add:part_category` | `change:part_category` |
| parameter, attachment | `g:write` | `g:write` |
| parameter template | staff | staff |
| metadata | `change` on a covering role | `change` on a covering role |

On 2026-12-19 the owner approved writes and enabled part creation, and chose a staff
`kn-exchange` account so KN can create parameter templates. Category creation stays off.
Field ownership stays the adapter profile defaults. The instance profile is bidirectional,
export profile `vl-itree`, write approval `approve-inventree-write-exchange-0115`.
`interchange/inventree/exports/vl-itree.yaml` sets `create_parts: true` and
`create_categories: false`. Plan uses that profile by default and refuses `supply`. Apply
refuses a plan of another export profile.

The approved first plan is
`c726b913de7189e94f84b437e150c08342f87be28cfe27ce3e5b94d35b8eab6a`: export profile
`vl-itree`, 0 objects, 0 conflicts, 37 losses, estimate 2. `kn source validate` accepts the
write-approved instance profile.

The fewest roles for that export profile are view on `part_category`, `part`, and
`purchase_order`, plus add and change on `part` and `purchase_order`. `kn-exchange` is staff
and not superuser. Delete is unused. The owner then asked for a local grant so later tasks
do not need the Admin Center. `make inventree-write-access INSTANCE=vl-itree`
([record 0116](0116-inventree-exchange-inventree-write-access.md)) granted those roles and
stored a new token. `make inventree-check INSTANCE=vl-itree` then reported write-capable
access.

## Acceptance evidence

Status: accepted.

| Check | Result |
| --- | --- |
| `make inventree-check INSTANCE=vl-itree` before approval | view-only `part`, `part_category`, `purchase_order` |
| `kn inventree probe --instance vl-itree` | `matched`, digest `ca276b5d...` |
| Allowlisted resource counts | all 0 |
| KN snapshot | 0 objects, 0 readings |
| Review dry-run plan | `6a35b006a1b011a62ba802afe26963d7b497d47097e0f48da92f7692e2501454`, profile `supply` |
| Owner decision | approve writes, enable part creation, staff `kn-exchange` |
| `kn source validate` | `enabled`, `valid` |
| Approved first plan | `c726b913de7189e94f84b437e150c08342f87be28cfe27ce3e5b94d35b8eab6a`, profile `vl-itree`, 0 objects, 0 conflicts, 37 losses, estimate 2 |
| `--profile supply` after approval | refused: use the export profile named by the instance |
| `make inventree-write-access INSTANCE=vl-itree` | stored a new token, mode 600 |
| `make inventree-check INSTANCE=vl-itree` after the grant | write-capable `part`, `part_category`, `purchase_order` |
| `make ci` | passed after the plan update |

Evidence files: `$DATA_DIR/exchange/0115-write-approval/` and
`$DATA_DIR/exchange/0116-write-access/`.

## Handoff

Before: 133 tasks, agent 111, human 22, agent tasks with human prerequisites 79. Statuses:
BLOCKED BY HUMAN 9, CLEAR 98, HUMAN-GATED 13, RUN NEEDED 13. Stages: DELIVERY 126, MODEL 7.
Priority agent task `identity-match-calibration`. Priority human task
`approve-inventree-write-exchange`.

After: 132 tasks, agent 111, human 21, agent tasks with human prerequisites 75. Statuses:
BLOCKED BY HUMAN 9, CLEAR 98, HUMAN-GATED 12, RUN NEEDED 13. Stages: DELIVERY 125, MODEL 7.
Priority agent task `identity-match-calibration`. Priority human task
`provide-supply-source-access`.

`vl-itree-write-acceptance` no longer requires this task. Apply of the approved first plan
stays in that task. No commit or push was made.
