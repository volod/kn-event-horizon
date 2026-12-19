# InvenTree development stack

## Work contract

Plan task `inventree-dev-stack` as it stood when work started:

```markdown
#### inventree-dev-stack

KN development acts on the owner's production InvenTree. `make inventree-dev-*` writes the `.env`
of the owner's vl-itree checkout, moves that checkout to the pinned tag, starts and stops the
owner's stack, and creates accounts in it, although the specification says KN does not deploy or
upgrade `vl-itree`. Development needs its own disposable instance, and the owner's instance must
change only by the owner's hand.

- Serves: `inventree-exchange` -- [InvenTree exchange](../design/spec.md#inventree-exchange)
- Agent status: CLEAR
- Dependencies: The named-stack tooling of the
  [test and candidate stacks](../guide/inventree-instance.md#test-stack), and the data ownership
  and `verify` of the vl-itree release `v2.1.0`
  ([record 0107](records/0107-adhoc-vl-itree-2-1-0.md)). The owner's instance on this host keeps
  its `.env`, data, CA and the `kn-exchange` token in `$DATA_DIR/secrets/inventree/`, so KN keeps
  its read access without an owner action. A later production account or token is the owner's
  (vl-itree `docs/kn-api-user.md`). Fetching a release needs the network once, like the image pull.
- User-visible outcome: `make inventree-dev-prepare`, `up`, `down`, `access`, `seed`, `check` and
  `reset` run the instance `kn-inventree-dev` from the pinned release under
  `$DATA_DIR/inventree-dev/`, at `https://inventree-dev.localhost:48443` (ports 48443, 48080 and
  45433 by default), with its own containers, network, data, CA and tokens. Its data stays between
  runs until `reset`. KN fetches vl-itree into its own clone under `$DATA_DIR/inventree-release/`
  from the manifest repository, and accepts the pinned tag only at the pinned commit. The
  development, test and candidate stacks extract their release from that clone, so no stack needs
  the owner's checkout. A candidate `RELEASE=<ref>` comes from the same remote, or, read-only, from
  a local git checkout named by `VL_ITREE_SOURCE=/abs/path`. A tracked profile
  `interchange/inventree/instances/kn-inventree-dev.yaml` (read-only, `candidate`) lets
  `kn inventree probe` and `kn inventree schema capture` reach the development stack with that
  stack's CA and token, in the same shell where `make inventree-check INSTANCE=vl-itree` reaches
  the owner's instance through the `KN_INVENTREE_*` variables, without editing `.env`.
- Scope boundary: The development profile of the named-stack tooling, the release clone,
  per-instance access for KN's own stacks, the removal of `inventree-dev-link`, of the checkout
  guard and of `KN_VL_ITREE_DIR`, and the references to the development instance in the guide,
  design, current-state page, plan and `.env.example`. Out of scope: any command that writes,
  checks out, starts, stops or upgrades the owner's checkout or instance; moving the owner's
  instance to other ports or another node; changes in the vl-itree repository.
- Data and artifact paths: `scripts/shared/inventree-*.sh`, `Makefile`,
  `src/kn/interchange/inventree/instance.py`,
  `interchange/inventree/instances/kn-inventree-dev.yaml`, `$DATA_DIR/inventree-release/`,
  `$DATA_DIR/inventree-dev/`, `tests/scripts/`, `tests/interchange/inventree/`, `.env.example`,
  `docs/guide/inventree-instance.md`, `docs/design/integrations/inventree.md`.
- Execution path: Add failing shell tests with a local file remote as the release repository and the
  stubbed `docker` of `tests/scripts/inventree_shell_support.py`, then the release clone, the
  development profile and the per-instance access. Then run the stacks on this host beside the
  owner's instance.
- Acceptance gates: A test runs every `inventree-*` target with `KN_VL_ITREE_DIR` naming a fake
  checkout, whose files and git state stay unchanged, and `.env` with that variable gets a notice.
  Without any vl-itree checkout on the host, `make inventree-dev-prepare`,
  `make inventree-test-prepare` and `make test-inventree` pass, and a tag at another commit than
  the pin is refused. Live: the development stack runs beside the owner's instance and the test
  stack, `make inventree-dev-access` passes vl-itree's `verify`, `kn inventree probe --instance
  kn-inventree-dev` and `make inventree-check INSTANCE=vl-itree` pass in one shell, and the owner's
  containers keep their start time through the development and test runs. `make ci` passes, and
  `make test-inventree` passes locally.
- Documentation target: `current/inventree-exchange.md` listed in the
  [areas index](current.md#areas).
```

## Implementation and decisions

- **Release clone.** `scripts/shared/inventree-release.sh` keeps KN's own bare clone,
  `$DATA_DIR/inventree-release/vl-itree.git`, of the manifest `repository`. It fetches every branch
  and tag with force, so a tag published again is followed, and only when the clone lacks the
  pinned tag or holds it at another commit; the pinned tag is accepted only at the pinned commit.
  The development and test stacks extract the pinned release from it with `git archive`. A
  candidate `RELEASE` is fetched first, so a moved branch is followed, or read from
  `VL_ITREE_SOURCE=/abs/path`, which must be the top level of a git checkout (a directory inside
  another repository is refused) and is never written. A `RELEASE` that starts with `-` is refused,
  so it cannot reach `git` as an option. Progress lines go to stderr, because the commit is read
  from stdout.
- **Development profile.** `DEV` is now a named stack like `TEST` and `CANDIDATE`: instance
  `kn-inventree-dev`, `$DATA_DIR/inventree-dev/`, `https://inventree-dev.localhost:48443`, ports
  48443, 48080 and 45433. `make inventree-dev-prepare`, `up`, `access`, `seed`, `check`, `down` and
  `reset` use the same functions as the test stack, with the same named-instance guard.
  `inventree-dev.sh` (link, setup, the checkout guard and `KN_VL_ITREE_DIR`) is deleted, and so are
  the `inventree-dev-link` and `inventree-dev-setup` targets: setup existed to link and start the
  owner's checkout, and the plan lists no replacement.
- **Reset.** `kn_inventree_stack_reset` stops a named stack and deletes its `.data/` and `secrets/`,
  keeping the release files and `.env`. The test and candidate stacks got the same target, which
  replaces the manual `rm -rf` of the guide. Files of another owner, which vl-itree 2.0.0 left,
  are deleted in a container of the release's pinned PostgreSQL image, `--network none`, that
  mounts only the stack directory; KN still runs no `sudo`. The live run needed this: the running
  test stack held a 2.0.0 volume with root- and postgres-owned files and no static files, so its
  `verify` failed.
- **Per-instance access.** `kn.interchange.inventree.instance` reaches `kn-inventree-dev`, `-test`
  and `-candidate` at the profile's endpoint with the CA and token in
  `$DATA_DIR/inventree-<stack>/secrets/`, and reads none of the `KN_INVENTREE_*` variables for
  them, not even the token variable that the profile's `auth_env` names, because in `.env` those
  describe another instance. The tracked profile
  `interchange/inventree/instances/kn-inventree-dev.yaml` is a read-only `candidate` with the
  resources, parser and schema digest of the owner's profile. `make inventree-check
  INSTANCE=kn-inventree-<stack>` and `make inventree-<stack>-check` check a KN stack with its own
  access, against its profile when it has one; access now ends with that check.
- **Owner's instance.** The `KN_INVENTREE_*` defaults keep reaching the owner's instance at
  `https://inventree.localhost:18443` with the CA and token already in
  `$DATA_DIR/secrets/inventree/`. Every target runs `kn_inventree_notice`, which prints a notice
  while `.env` sets `KN_VL_ITREE_DIR`.
- **Size.** `inventree-stacks.sh` is 235 lines and `inventree-local.sh` 237; the release code moved
  to its own file. `tests/scripts/test_inventree_dev_shell.py` is 255 lines and was not split: it
  holds one subject, the development stack and the release clone.

## Acceptance evidence

Status: accepted on 2026-12-18.

| Gate | Result |
| --- | --- |
| Every target leaves a checkout alone | `tests/scripts/test_inventree_make_targets.py` runs all 22 `inventree-*` targets through the real `Makefile` in a KN root whose `.env` sets `KN_VL_ITREE_DIR` to a fake checkout with an `.env` and an untracked file, with `docker` and `curl` stubs on `PATH`. The checkout's files, `git status --porcelain --ignored` and `git show-ref --head` are unchanged, every target prints the notice, no stub call names the checkout, and dev prepare, up and access succeed |
| No checkout needed | `tests/scripts/test_inventree_dev_shell.py`: the development and test stacks prepare from a local file remote with no checkout; after the remote is removed, a second prepare works from the clone without a fetch. Live: `make inventree-dev-prepare` and `make inventree-test-prepare` fetched `https://github.com/volod/vl-itree` into the clone and extracted `v2.1.0` (`ae70590`); nothing in KN reads `../vl-itree` any more |
| A tag at another commit is refused | Shell tests: a pin of another commit stops with "`v9.9.9` is `<commit>` in `<repository>`, but deploy/versions.yaml pins ...", and a missing tag with "has no release tag"; a republished tag is fetched and followed |
| Development stack beside the others | `make inventree-dev-up` started `kn-inventree-dev-*` (healthy, static files collected) while the owner's `inventree-*` and `kn-inventree-test-*` ran; all 15 containers healthy at once |
| `verify` in dev access | `make inventree-dev-access`: `OK API (/api/): InvenTree 1.7.6 (the pin), API version 570`, `OK Web UI (/web/): /static/web/assets/index-IgIktkoT.js (HTTP 200)`, then `Profile kn-inventree-dev allows: ...` and view-only `part`, `part_category`, `purchase_order` |
| One shell | After `kn_load_env`, and again with `KN_INVENTREE_URL`, `KN_INVENTREE_CA_FILE` and `KN_INVENTREE_TOKEN_FILE` exported for the owner: `kn inventree probe --instance kn-inventree-dev` gave `matched` with digest `ca276b5d...`; `kn inventree schema capture --instance kn-inventree-dev` gave `unchanged`; `make inventree-check INSTANCE=vl-itree` passed at `https://inventree.localhost:18443`; `kn inventree probe --instance vl-itree` gave `matched` |
| Seed, persistence | `make inventree-dev-seed`: every count as expected. After `inventree-dev-down` and `up`, `inventree-dev-check` passed with the stored token and a second seed created 0 objects |
| `make test-inventree` | After `make inventree-test-reset` removed the 2.0.0 volume through the container: `21 passed`; the run started, seeded and stopped the stack. The test stack was then started again, as it ran before the work |
| Owner untouched | The owner's five containers kept `StartedAt` `2026-12-18T18:25:12Z` through the development and test runs; the owner's checkout kept its `HEAD`, a clean `git status`, and its `.env` mtime and digest |
| Per-instance access | `tests/interchange/inventree/test_instance.py`: a KN stack uses its own CA and token beside the owner's variables, the owner's instance follows them, a stack without its CA is refused |
| Gate | `make ci`: all checks passed, `2436 passed`. `make lint-md` passed; `git diff --check` clean |

## Handoff

- Plan: 139 tasks before, 138 after; agent lane 117 to 116, human lane 22. `inventree-dev-stack`
  is removed, and `inventree-exchange-implementation-audit` no longer requires it. The link of
  `vl-itree-read-acceptance` points at the guide's new "The owner's instance" section.
- Capability affected: `inventree-exchange` (instance access and the test service).
- The owner's checkout on this host is at `v2.0.0` (`d94ec75`), not the pinned `v2.1.0`, and its
  instance still reports InvenTree 1.7.6 (API 570), so `make inventree-check INSTANCE=vl-itree`
  passes. Moving it is the owner's, by the vl-itree `docs/upgrade.md`.
- The development stack is stopped with its data kept under `$DATA_DIR/inventree-dev/`; start it
  with `make inventree-dev-up`.
