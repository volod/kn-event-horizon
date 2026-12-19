# vl-itree read acceptance

## Work contract

```markdown
#### vl-itree-read-acceptance

The owner's instance must import correctly on the target release before any write is proposed.

- Serves: `inventree-exchange` -- [InvenTree exchange](../design/spec.md#inventree-exchange)
- Agent status: RUN NEEDED
- Dependencies: The owner's local `vl-itree` instance is up, and
  `make inventree-check INSTANCE=vl-itree` passes
  ([InvenTree instance setup](../guide/inventree-instance.md#the-owners-instance)). It holds
  no data yet, so the owner enters or approves the records to import first. The
  [read import](current/inventree-exchange.md#read-import) runs once the profile is enabled as
  [Enable the import](../guide/inventree-instance.md#enable-the-import) describes: the catalogue
  registration and decisions under the owner's access decision of
  [record 0101](records/0101-inventree-exchange-provide-inventree-instance-access.md), and the
  `owner_entered` rank override. The first run reads the metadata of every object, so the request
  budget needs about one request per object besides the pages. The
  [adapter audit](records/0113-inventree-exchange-inventree-exchange-implementation-audit.md)
  found `vl-itree` on 1.7.6 with view-only access and its profile still a `candidate`.
- User-visible outcome: An archived schema capture and a read-only import of `vl-itree`, with the
  reviewed instance profile, and a report of losses, unmapped resources, identity matches, and
  update-policy outcomes.
- Scope boundary: Read-only capture and import within a request budget. No writes.
- Data and artifact paths: `interchange/inventree/instances/vl-itree.yaml`, `$KN_RAW_ARCHIVE_DIR`,
  `$DATA_DIR/exchange/vl-itree/<run-id>/`, and the task record.
- Execution path: Probe, confirm the target digest, capture, and import. Then replay the import
  without network.
- Acceptance gates: The probe matches the target snapshot digest over verified TLS. The replay gives
  identical KN objects. Every unmapped native field is listed with a reason. The request count stays
  within the budget.
- Documentation target: `current/inventree-exchange.md` listed in the
  [areas index](current.md#areas).
```

## Implementation and decisions

Work started on 2026-12-19. Plan counts before editing: 134 tasks, agent 112, human 22, agent
tasks with human prerequisites 79. Statuses: BLOCKED BY HUMAN 9, CLEAR 98, HUMAN-GATED 13,
RUN NEEDED 14. Stages: DELIVERY 127, MODEL 7. Priority agent task `vl-itree-read-acceptance`.

The owner's instance answers over verified TLS as InvenTree 1.7.6 (API 570), view-only, schema
digest `ca276b5dae77e2db4438d448430aa5389532a61122c8a01da13dc8f9122c082d`, status `matched`.
`LOGIN_ENFORCE_MFA` is `false`. Every allowlisted resource count is 0. The owner approved
importing the instance as it stands, including the empty catalogue.

`kn inventree schema capture --instance vl-itree` archived the API root and schema as run
`af0e62f2-a8c9-4a2f-aa8f-b1bdd730fe9c` under
`$KN_RAW_ARCHIVE_DIR/captures/microelectronics/microelectronics:vl-itree/`. Status `unchanged`;
the tracked snapshot kept the reviewed digest.

The profile `interchange/inventree/instances/vl-itree.yaml` is `enabled` with HTTPS
`terms_uri` `https://github.com/volod/vl-itree`, reviewer `source-owner`, and rights
`owner_private`. The microelectronics lifecycle registers `microelectronics:vl-itree` and
enables it with reference `vl-itree-read-acceptance-0114`. The rank table holds
`owner_entered` for that source. The passing JUnit report is
`interchange/inventree/vl-itree-import.xml`.

A development rebuild failed because `$DATA_DIR/exchange/` also holds upgrade-check reports,
export plans and audit evidence. `exchange_journals` treated every child as a counterpart
ledger and refused `0113-audit`. Discovery now keeps a directory only when it holds
`ledger-v1.jsonl` under a valid counterpart id. A ledger under an invalid name is still refused.

An empty listing previously left `unmapped_fields` empty, so the unmapped-field gate could not
be checked. The import report now unions the adapter profile's declared unmapped fields with
any extra field the instance sent. An empty catalogue still lists every profile field with its
reason.

`kn source run interchange/inventree/instances/vl-itree.yaml` imported the empty instance as
run `0ad79740-e2fa-4420-bc32-9bf51d74331d`: status `success`, 12 of 500 requests, 0 claims, 0
records, 0 bindings. The ledger holds 81 `owner` events. A second live run was `not_modified`
with the same request count. `kn source replay --archive-run-id` of the first import used 0
requests and returned `skipped`, because that archive batch was already applied. Two
development rebuilds restored the same empty KN objects, claims and facts.

## Acceptance evidence

Status: accepted.

| Gate | Result |
| --- | --- |
| Probe matches the target snapshot digest over verified TLS | `matched`, digest `ca276b5d...`, InvenTree 1.7.6, API 570, `https://inventree.localhost:18443` |
| Archived schema capture | `unchanged`, run `af0e62f2-a8c9-4a2f-aa8f-b1bdd730fe9c`; `kn raw verify` passed |
| Read import within budget | `success`, run `0ad79740-e2fa-4420-bc32-9bf51d74331d`, 12 of 500 requests, report `$DATA_DIR/exchange/vl-itree/0ad79740-e2fa-4420-bc32-9bf51d74331d/report.json` |
| Replay gives identical KN objects | Replay used 0 requests. Two rebuilds reproduced 0 objects, 0 claims and 0 facts |
| Every unmapped native field is listed with a reason | 50 profile fields, each with a reason; listings complete; unmapped resources empty |
| Request count stays within the budget | 12 of 500 on the first import and on the `not_modified` rerun |
| Journal discovery regression | `tests/interchange/test_sync_counterparts.py` |
| Empty listing unmapped fields | `tests/interchange/inventree/test_import_rules.py` |
| `make ci` | 2502 passed |

Evidence files: `$DATA_DIR/exchange/0114-read-acceptance/`.

## Handoff

Before: 134 tasks, agent 112, human 22, agent tasks with human prerequisites 79. Statuses:
BLOCKED BY HUMAN 9, CLEAR 98, HUMAN-GATED 13, RUN NEEDED 14. Stages: DELIVERY 127, MODEL 7.
Priority agent task `vl-itree-read-acceptance`. Priority human task
`provide-supply-source-access`.

After: 133 tasks, agent 111, human 22, agent tasks with human prerequisites 79. Statuses:
BLOCKED BY HUMAN 9, CLEAR 98, HUMAN-GATED 13, RUN NEEDED 13. Stages: DELIVERY 126, MODEL 7.
Priority agent task `identity-match-calibration`. Priority human task
`approve-inventree-write-exchange`.

`inventree-exchange` stays `planned` until `vl-itree` also passes write exchange.
`approve-inventree-write-exchange` and `identity-match-calibration` no longer require this
task. Calibration still needs identifier-bearing records: the archived owner catalogue is
empty. No commit or push was made.
