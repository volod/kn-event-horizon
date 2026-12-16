# InvenTree target release 1.7.6

## Work contract

Direct request: move the joint InvenTree target to the newest stable InvenTree release, first in
the `vl-itree` repository and then in KN, using the `vl-itree` release
[`v1.0.0`](https://github.com/volod/vl-itree/releases/tag/v1.0.0). The owner states that the
`vl-itree` instance holds no data, so no data migration is needed.

## Implementation and decisions

The newest InvenTree release on 2026-12-16 was `1.7.6` (GitHub release 2026-12-10, not a
pre-release). `vl-itree` `v1.0.0` (commit `72d9ed4`) pins `inventree/inventree:1.7.6` at the
multi-arch index digest
`sha256:f41bf1b301a50533a07a9d83450284b19cdde0a3e586e5f8048d0122e5d7521a`, read from
`registry-1.docker.io` (`Docker-Content-Digest`). The same lookup returned the earlier `1.7.3` pin
exactly, and `stable` had the `1.7.6` digest. The PostgreSQL, Redis and Caddy pins are unchanged.

Upstream comparison of the tags `1.7.3` and `1.7.6`:

- `api_version.py` declares API version 570 in both.
- `contrib/container/docker-compose.yml`, `.env` and `Caddyfile` are byte-identical (Caddyfile
  SHA-256 `df6ca810...2544` in both). `InvenTree/settings.py` is identical.
- No migration file changed. The company, part and common serializers and `common/models.py`,
  which the coverage matrix read at `1.7.3`, are unchanged, so the matrix evidence stays valid.
- 1.7.4 lets a user with only `view` permission read model metadata. 1.7.5 fixes the magic-link
  email URL (security patch). 1.7.6 adds permission checks for custom exporters.

The specification asks a later target to pass `inventree-upgrade-check` first. That check, the
test service and every adapter artifact are still planned, so nothing in KN was built against
`1.7.3` and there is nothing to check yet. The target moved before the first InvenTree task.

KN changes: the target in the [specification](../../design/spec.md#inventree-exchange), the
[InvenTree design](../../design/integrations/inventree.md#target-release) (target table, deployment
facts, requirement column, permission note, fixture note and verification items), and the
`inventree-test-service` and `align-vl-itree-release` tasks. The deployment is a fresh start from
empty volumes instead of the one-time migration. `deploy/versions.yaml` has no InvenTree entry yet;
`inventree-test-service` adds it.

## Acceptance evidence

Status: accepted on 2026-12-16.

- `vl-itree`: `bash tests/test-launcher.sh` passed 34 of 34, including the vendored Caddyfile
  against upstream `1.7.6`; `shellcheck` and `git diff --check` passed. The owner merged the change
  and released `v1.0.0`, whose `docker/versions.env` holds the pins above.
- KN: `make lint-md`, `make lint-doc-links`, `make lint-spec-plan` and `git diff --check` passed.

## Handoff

The plan keeps 144 tasks (120 agent, 24 human) and its statuses. The next agent task is
`inventree-test-service`, which pins the four images of `v1.0.0` in `deploy/versions.yaml`.
