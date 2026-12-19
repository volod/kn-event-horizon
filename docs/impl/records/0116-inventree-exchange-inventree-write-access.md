# Local InvenTree write access

## Work contract

Grant the approved write roles on a local development InvenTree instance without the Admin
Center, so later exchange tasks can run without a manual owner step.

- Scope: a Make target for a loopback instance whose profile is write-approved. KN stacks stay
  view-only. The target does not start, stop, or upgrade the instance, and it does not apply a
  plan.
- Acceptance: `make inventree-write-access INSTANCE=vl-itree` grants the approved roles, stores a
  new token, and `make inventree-check INSTANCE=vl-itree` passes.

## Implementation and decisions

The owner's local `vl-itree` still had a view-only `kn-exchange` token after write approval.
The current token cannot grant itself more rights. `make inventree-write-access` uses a Django
session in the running server container, the same path KN stacks already use for `kn-exchange`.
It grants view on the profile roles, add and change on the export-profile write roles, staff
when the profile allows parameter templates, never superuser, and no delete. An existing
password stays. The target refuses KN stacks and remote URLs.

## Acceptance evidence

Status: accepted.

| Check | Result |
| --- | --- |
| `tests/scripts/test_inventree_grant_shell.py` | grant stores a token; KN stacks and remote URLs are refused |
| `make inventree-write-access INSTANCE=vl-itree` | write-capable `part`, `part_category`, `purchase_order` |
| Token file | `$DATA_DIR/secrets/inventree/token`, mode 600 |

Evidence files: `$DATA_DIR/exchange/0116-write-access/`.

## Handoff

The grant unblocked `approve-inventree-write-exchange`. Apply stays in
`vl-itree-write-acceptance`. No commit or push was made.
