# Align the vl-itree instance with the pinned release

## Work contract

```markdown
#### align-vl-itree-release

`vl-itree` must run exactly the target InvenTree release that KN is tested against, over TLS, and
with changed passwords, because it can run on another machine.

- Serves: `inventree-exchange` -- [InvenTree exchange](../design/spec.md#inventree-exchange)
- Lane: HUMAN
- Agent status: HUMAN-GATED
- Dependencies: The `vl-itree` release `v2.0.0` pins InvenTree `1.7.6` and meets the
  [vl-itree requirements](../design/integrations/inventree.md#vl-itree-requirements) in the
  repository, and the KN test stack runs it
  ([record 0098](records/0098-inventree-exchange-inventree-test-service.md)). The instance holds
  no data, so the owner deploys it from empty volumes: `make init` for a strong database password
  in `.env`, TLS settings, and `make up`. The owner then reports the HTTPS
  site URL, the certificate mode, and, in `internal` mode, the root certificate fingerprint. A
  later target passes `inventree-upgrade-check` and gets a new `vl-itree` release tag.
- User-visible outcome: `vl-itree` runs the target release from pinned images, serves HTTPS to
  other machines, and refuses to start with unchanged passwords. The owner instance runs the
  release that `deploy/versions.yaml` records: InvenTree `1.7.6`, its image digest, and the
  `vl-itree` release tag `v2.0.0`.
- Scope boundary: The
  [vl-itree requirements](../design/integrations/inventree.md#vl-itree-requirements) and their
  deployment, in the `vl-itree` repository. KN never deploys `vl-itree`.
- Data and artifact paths: The `vl-itree` release tag `v2.0.0`, `deploy/versions.yaml`, and the
  task record.
- Execution path: The owner deploys the release. The agent records the versions that
  the instance reports over HTTPS.
- Acceptance gates: The instance reports version `1.7.6` and API version 570 over verified TLS
  from another machine. Its image reference matches `deploy/versions.yaml`. The launcher refuses
  a default password.
- Documentation target: `current/inventree-exchange.md` listed in the
  [areas index](current.md#areas).
```

Scope changes by the owner on 2026-12-17: the instance is the local checkout on the KN host
([record 0101](0101-inventree-exchange-provide-inventree-instance-access.md)), so "from another
machine" no longer applies. The checkout uses the release `v2.0.0`, and its path can differ between
development hosts.

## Implementation and decisions

- **Release.** The owner published `v2.0.0` again on 2026-12-17. The tag moved from `5cbbd3f` to
  `d94ec75`, and KN's pin moved with it. The image pins, scripts, defaults, and `Caddyfile` are
  identical. The Compose files differ: every mount now fails when its source is missing, so a data
  disk that is not mounted at boot no longer gives an empty database. Evidence of 2026-12-17 in
  records 0098 and 0101 names the tag's first commit. The instance was restarted from the new
  commit; its CA, token, and data stayed.
- **Moved tag.** `git fetch --tags` keeps an old tag (`would clobber existing tag`), so another host
  would stay on the first `v2.0.0`. `make inventree-dev-link` fetches the one tag with force and
  accepts it only at the pinned commit.
- **Setup on a host.** `make inventree-dev-setup VL_ITREE_DIR=/abs/path` clones or updates the
  checkout, saves its path in `.env`, prepares and starts the instance, and gives KN access.
  It prints the two `sudo` commands that trust the CA and does not run them.
- **Path.** `KN_VL_ITREE_DIR` in `.env` names the checkout, by default `../vl-itree` beside the KN
  checkout. `VL_ITREE_DIR=/abs/path` still overrides it for one command. Messages and tracked files
  no longer contain a path of one host.
- **Release guard.** `make inventree-dev-prepare` and the new `make inventree-dev-up` refuse a
  checkout at another commit than the pin, or with changed release files, and print the command
  that fixes it. `make inventree-dev-down` stops the instance and keeps its data.
- **Test safety.** The default path is a real instance on a development host, so the shell test
  helper always sets `KN_VL_ITREE_DIR` to an absent path under the test directory.

## Acceptance evidence

Status: accepted on 2026-12-17.

| Gate | Result |
| --- | --- |
| The instance runs the pinned release | `git rev-parse HEAD` in the checkout gives `d94ec750a74c3744566b1589e4b1592999816ed7`, the commit in `deploy/versions.yaml` |
| Version `1.7.6` and API version 570 over verified TLS | `make inventree-check INSTANCE=vl-itree` after `make inventree-dev-up`: both as expected, no warning; `curl` with the system trust store gets 200 |
| Image references match `deploy/versions.yaml` | All five running containers use the pinned tag and digest |
| The launcher refuses a default password | `scripts/itree.sh check` of a throwaway copy of `v2.0.0` refuses `inventree`, an empty password, and a short one |
| Another checkout path | `inventree-dev-prepare` and `inventree-test-prepare` passed with `KN_VL_ITREE_DIR` set to a clone in a directory with a space; an absent path fails and names the variable |
| Another release | Before the tag moved, `inventree-dev-up` refused the checkout at another commit than the pin |
| A host with the old tag | `make inventree-dev-setup` on this host, whose local `v2.0.0` was still `5cbbd3f`: the tag moved to `d94ec75`, the instance restarted, and the check passed |
| A new host | `kn_inventree_dev_link` and `kn_inventree_dev_prepare` from a throwaway KN root cloned the release from GitHub, saved the path, and a second call without a path found it. The instance was not started there, because this host already runs it |
| Test stack from the new commit | `make inventree-test-prepare`: `release v2.0.0 (d94ec750...)` |
| `make ci`, `make test-inventree` | `2197 passed`; `4 passed` on the test stack beside the running instance |

## Handoff

- Plan before: 142 tasks (119 agent, 23 human). After: 141 tasks (119 agent, 22 human). The task
  was removed from the `Requires` of `vl-itree-read-acceptance` and from every
  `Human prerequisites` list.
- A later `vl-itree` release goes through `inventree-upgrade-check`, which moves the pin.
