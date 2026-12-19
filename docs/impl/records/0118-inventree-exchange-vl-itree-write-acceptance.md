# vl-itree write acceptance

## Work contract

```markdown
#### vl-itree-write-acceptance

The first write into the owner's inventory must apply exactly as approved and verify itself.

- Serves: `inventree-exchange` -- [InvenTree exchange](../design/spec.md#inventree-exchange)
- Agent status: RUN NEEDED
- Dependencies: The write approval of
  [record 0115](records/0115-inventree-exchange-approve-inventree-write-exchange.md), and a
  write-capable token for the `kn-exchange` user in the environment. Apply keeps the profile's
  rate limit and budget, and an apply that stops resumes without a second object
  ([write export](current/inventree-exchange.md#write-export)).
- User-visible outcome: The approved first plan is applied to `vl-itree` with receipts and
  read-back. A re-import shows the written values bound to unchanged KN IDs.
- Scope boundary: The approved plan only. Later exchanges use the same commands.
- Data and artifact paths: `$DATA_DIR/exchange/vl-itree/`, and the task record.
- Execution path: Re-plan, confirm the plan equals the approved one, apply, re-import, and compare.
- Acceptance gates: Every read-back is equal. A second apply is a no-op. KN IDs and bindings are
  unchanged after the re-import. Any read-only or lost field is in the report.
- Documentation target: `current/inventree-exchange.md` listed in the
  [areas index](current.md#areas).
```

## Implementation and decisions

Work started on 2026-12-19. Plan counts before editing: 131 tasks, agent 110, human 21, agent
tasks with human prerequisites 75. Statuses: BLOCKED BY HUMAN 9, CLEAR 98, HUMAN-GATED 12,
RUN NEEDED 12. Stages: DELIVERY 124, MODEL 7. Priority agent task `vl-itree-write-acceptance`.
Priority human task `provide-supply-source-access`.

The owner's instance still answers over verified TLS as InvenTree 1.7.6 (API 570), schema
digest `ca276b5dae77e2db4438d448430aa5389532a61122c8a01da13dc8f9122c082d`, status `matched`.
`make inventree-check INSTANCE=vl-itree` reported write-capable access. Every allowlisted
resource count is 0. The KN database holds 0 identity objects, 0 canonical facts and 0 claims.

`kn inventree plan --instance vl-itree` wrote the approved first plan of
[record 0115](0115-inventree-exchange-approve-inventree-write-exchange.md):
`c726b913de7189e94f84b437e150c08342f87be28cfe27ce3e5b94d35b8eab6a`. A second plan produced the
same ID. The plan has 0 objects, 0 blocked objects, 0 conflicts, 37 loss rows, and a request
estimate of 2. Because the approved plan has no objects, apply sent no field write and recorded
0 receipts. That is the approved first write: there was nothing KN was authorized to put into
the empty inventory.

`kn inventree apply --plan` of that ID returned `applied` with 0 receipts, 0 claims and 0
skipped fields. A second apply returned the same counts. The exchange ledger stayed 81 lines
with digest `7fc59c3bfeece8c2c352cb1d3ed4a916e76bca3366f00b4b44f89639d291b958`.

`kn source run interchange/inventree/instances/vl-itree.yaml` re-imported the instance as run
`e15c36a6-54fd-4677-81b9-4acef901f6c9`: status `success`, 12 of 500 requests, 0 claims, 0
records, 0 bindings, 0 echoes. KN IDs stayed empty. The ledger digest was unchanged. The
import report lists 50 unmapped native fields, each with a reason. The plan lists the 37
supply fields InvenTree cannot hold.

No production code change was needed. The live run matched the approved plan and the write
export gates already covered by the test stack.

## Acceptance evidence

Status: accepted.

| Gate | Result |
| --- | --- |
| `make inventree-check INSTANCE=vl-itree` | write-capable `part`, `part_category`, `purchase_order` |
| `kn inventree probe --instance vl-itree` | `matched`, digest `ca276b5d...`, InvenTree 1.7.6, API 570 |
| Re-plan equals the approved plan | `c726b913de7189e94f84b437e150c08342f87be28cfe27ce3e5b94d35b8eab6a`, 0 objects, 0 conflicts, 37 losses, estimate 2 |
| Apply | `applied`, 0 receipts, 0 claims, 0 skipped |
| Every read-back is equal | no field write; 0 receipts |
| A second apply is a no-op | `applied`, 0 receipts; ledger digest unchanged |
| Re-import | `success`, run `e15c36a6-54fd-4677-81b9-4acef901f6c9`, 12 of 500 requests, report `$DATA_DIR/exchange/vl-itree/e15c36a6-54fd-4677-81b9-4acef901f6c9/report.json` |
| KN IDs and bindings unchanged after the re-import | 0 KN IDs, 0 bindings, ledger digest unchanged |
| Read-only or lost fields in the report | 37 plan losses; 50 unmapped import fields, each with a reason |
| Instance counts after apply and re-import | all allowlisted resources 0 |
| `make ci` | 2531 passed |

Evidence files: `$DATA_DIR/exchange/0118-write-acceptance/`.

## Handoff

Before: 131 tasks, agent 110, human 21, agent tasks with human prerequisites 75. Statuses:
BLOCKED BY HUMAN 9, CLEAR 98, HUMAN-GATED 12, RUN NEEDED 12. Stages: DELIVERY 124, MODEL 7.
Priority agent task `vl-itree-write-acceptance`. Priority human task
`provide-supply-source-access`.

After: 130 tasks, agent 109, human 21, agent tasks with human prerequisites 75. Statuses:
BLOCKED BY HUMAN 9, CLEAR 98, HUMAN-GATED 12, RUN NEEDED 11. Stages: DELIVERY 123, MODEL 7.
Priority agent task `inventree-category-tag-import`. Priority human task
`provide-supply-source-access`.

`inventree-exchange` stays `planned` until the group audit. The counterpart-acceptance audit
now requires only `inventree-category-tag-import` and cites this record. Later exchanges use
the same plan and apply commands. No commit or push was made.
