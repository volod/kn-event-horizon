# InvenTree Upgrade Check

A new InvenTree release is adopted only after `kn inventree upgrade-check --release <tag>`
passes. The check starts that vl-itree release as the candidate stack beside the test stack,
seeds the synthetic catalogue, captures and diffs the schema against the current target, reports
a token-format change, runs the import and export suite, and writes a compatibility report. It
never changes the owner's instance, a tracked snapshot, or `deploy/versions.yaml`.

The [candidate stack](inventree-instance.md#candidate-stack) is instance
`kn-inventree-candidate`. `--release` is a vl-itree tag, branch, or commit. A local checkout is
taken with `VL_ITREE_SOURCE`, as the candidate prepare target already does.

## Run the check

```bash
source scripts/shared/common.sh && kn_load_env
uv run kn inventree upgrade-check --release v2.1.0
```

The command prepares, starts, gives access, seeds, and checks the candidate, then writes
`$DATA_DIR/exchange/upgrade-check/<run-id>/report.json` and `snapshot.json`. The API root and
the OpenAPI schema are archived in the WARC batch `inventree-schema`. The candidate stays up
afterwards; `make inventree-candidate-down` stops it and keeps the data.

The target checked against itself reports `compatible` and a passing suite. That is the
self-check of the current joint release.

## The report

| Field | Meaning |
| --- | --- |
| `status` | `compatible` when the mapped schema, the token format, and the suite all pass |
| `schema_status` | `matched`, `compatible`, or `schema_drift`, as the [schema registry](../impl/current/inventree-exchange.md#api-schema-registry) decides |
| `classification` | The mapped schema class: `compatible`, `compatible_with_review`, or `breaking` |
| `changes` | Each mapped change, with its class and the affected profile fields |
| `profile_changes` | The changes that need a profile edit before `vl-itree` may move |
| `token_format` | `v2` (`inv-` prefix), `v1` (40 hex characters), or `unknown`. The schema does not describe this |
| `suite` | Whether the seed catalogue, the mapped lists, the view-only refusal, and one seed write with read-back passed |
| `promotion` | `allowed` only when `status` is `compatible` |

A schema that is not `compatible`, a token format that differs from the target, or a failing
suite blocks promotion and exits with 1. The command prints each change and the profile work it
needs.

When a needed field became read-only or disappeared, the new profile marks that resource
read-only and the loss report names it. The joint target stays on the current release until the
owner accepts the loss.

## Promote a candidate

Promotion is a separate change, after a passing check:

1. Capture the candidate schema and store it as the tracked snapshot of its API version:
   delete `interchange/inventree/schemas/<api-version>/snapshot.json` if the digest changed,
   then `kn inventree schema capture --instance kn-inventree-candidate`.
2. Extend the current adapter profile, or add a new profile that names the new digest. Run
   `kn inventree profile` and fix every reported problem. Record any field InvenTree can no
   longer hold in the loss report.
3. Update the `inventree` section of `deploy/versions.yaml`: the vl-itree release tag and
   commit, the InvenTree version and API version, and the four image tags and digests.
4. Move KN's test and development stacks to that pin, and run `make test-inventree`.
5. The owner creates the matching `vl-itree` release tag. KN does not deploy or upgrade the
   owner's instance.

Until those steps land, instances stay on the current target. A later candidate is checked
again from the start.
