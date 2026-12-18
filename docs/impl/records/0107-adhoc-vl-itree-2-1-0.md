# Bind the vl-itree release v2.1.0

## Work contract

Direct request of 2026-12-18: bind KN to the vl-itree release
[`v2.1.0`](https://github.com/volod/vl-itree/releases/tag/v2.1.0), which fixes the web UI that
`v2.0.0` left without static files (INVE-E1). Take into account that the release changes volume
ownership: before its first `make up` on 2.1.0, KN must hand its volume to its own user once
(`sudo chown`, or the container command of the vl-itree upgrade page), then run `make verify`.

InvenTree stays at `1.7.6` (API 570) with the same four image pins, so this is not an InvenTree
upgrade and `inventree-upgrade-check` does not apply.

## Implementation and decisions

- **Pin.** `deploy/versions.yaml` names `v2.1.0` at `ae70590abae5eebd1e0483ca72263c9001e70170`.
  The release's `docker/versions.env` keeps the pins that the manifest and the
  [target release](../../design/integrations/inventree.md#target-release) table record.
- **Commands in the server run as the data owner.** vl-itree 2.1.0 runs every container as
  `ITREE_UID:ITREE_GID` (default: the user who runs `make`) and refuses a volume with files of
  another owner. KN's account step ran `docker exec` as root, which could leave root-owned files.
  `kn_inventree_owner` computes the owner as vl-itree does, from the stack's `.env` or `id -u` and
  `id -g`, and `kn_inventree_account` passes it as `docker exec --user`, for `kn-exchange` and for
  the test-only `kn-seed`. A release whose defaults lack `ITREE_UID` keeps the root exec, because
  its containers run as root; a candidate stack can still run an earlier ref.
- **Verify in access.** `inventree-dev-access` and `inventree-test-access` run vl-itree's
  `verify` with the exported CA right after `export-ca`, when the release has
  `scripts/lib/verify.sh`. It checks without a token that `GET /api/` reports the pinned version
  and that the web UI bundle loads over that CA, so a broken UI or a stale CA stops access before
  the account step. `make inventree-check` stays the token and role check.
- **No automatic owner change.** KN does not run `chown` or `sudo`. The
  [guide](../../guide/inventree-instance.md#from-vl-itree-200) gives the one-time commands for the
  development volume, and says to start the disposable test and candidate stacks over. The
  test-stack reset now uses a plain `rm -rf`, with the container command kept for a 2.0.0 volume.
- **Size.** `scripts/shared/inventree-local.sh` grows to 261 lines. The owner and verify steps
  belong to its access flow, so it is not split; the new tests are in their own file,
  `tests/scripts/test_inventree_owner_shell.py`.

## Acceptance evidence

Status: accepted on 2026-12-18.

| Gate | Result |
| --- | --- |
| Checkout at the pinned release | `make inventree-dev-link` after the stack was stopped with the 2.0.0 checkout: `vl-itree v2.1.0`, `HEAD` `ae70590` |
| Volume belongs to the user | No file under the development volume belongs to another user or group (`find ... ! -uid ... -o ! -gid ...` gives 0). The volume on this host was created fresh under 2.1.0 at 18:28 that day, by the owner during the release work, so no `chown` was needed here and the 2.0.0 refusal was not observed on this host; the vl-itree release audit (its record 0009) covers it |
| `make up` collects static files | `make inventree-dev-up`: all containers healthy, "Static files collected"; every process of the five containers runs as the host user |
| `verify` in access | `make inventree-dev-access`: `OK API (/api/): InvenTree 1.7.6 (the pin), API version 570`, `OK Web UI (/web/): /static/web/assets/index-IgIktkoT.js (HTTP 200)`; the token of the earlier volume was refused and replaced |
| Account step as the owner | After access, still no foreign-owned file; a second `make inventree-dev-up` accepted the volume |
| Profile check | `make inventree-check INSTANCE=vl-itree`: 1.7.6, API 570, view-only `part`, `part_category`, `purchase_order` |
| Test stack on v2.1.0 | `make inventree-test-prepare`: `release v2.1.0 (ae70590...)`. `make test-inventree`: verify passed on `https://inventree-test.localhost:28443`, seed counts as expected, `21 passed`; its volume has no foreign-owned file |
| Shell helpers | `tests/scripts/test_inventree_owner_shell.py`: verify before the account, exec as `id -u:id -g` or as `ITREE_UID:ITREE_GID`, a failed verify stops before any account call, a pre-2.1 release keeps the root exec and skips verify, the seed writer runs as the stack owner |
| Gate | `make ci`: see the handoff |

## Handoff

- No plan task changes: the plan has no task for this release, and `inventree-upgrade-check`
  still owns the next InvenTree target.
- The owner's web UI needs an admin account for logins: vl-itree `docs/kn-api-user.md`,
  "Admin access", with `docker exec -it -u "$(id -u):$(id -g)" inventree-server invoke superuser`.
