# InvenTree schema registry

## Work contract

```markdown
#### inventree-schema-registry

The adapter must know which InvenTree API it is talking to, and must notice when an instance stops
matching the reviewed target.

- Serves: `inventree-exchange` -- [InvenTree exchange](../design/spec.md#inventree-exchange)
- Agent status: CLEAR
- Dependencies: The pinned test service: `make test-inventree` starts, seeds, and stops the test
  stack, and `kn.interchange.inventree.client` reaches it over verified loopback TLS
  ([record 0098](records/0098-inventree-exchange-inventree-test-service.md)).
- User-visible outcome: `kn inventree probe --instance <id>` reports the software version, API
  version, schema digest, and selected profile. `kn inventree schema capture` archives the API
  root and the OpenAPI schema to WARC and writes a normalized snapshot with its digest to
  `interchange/inventree/schemas/<api-version>/`. `kn inventree schema diff` reports the
  compatibility of two snapshots for the mapped subset.
- Scope boundary: The probe, capture, normalization into schema facts, and the reviewed snapshot
  of the target release. Classifier fixtures for the
  [documented change kinds](../design/integrations/inventree.md#diff-classifier-fixtures). The
  design page's verification items, checked on the target release. No snapshots of earlier
  releases.
- Data and artifact paths: `src/kn/interchange/inventree/`, `interchange/inventree/schemas/`,
  `tests/interchange/inventree/`, `tests/fixtures/inventree/`.
- Execution path: Capture the target release twice, compare the digests, and run the classifier
  over mutated copies of the snapshot.
- Acceptance gates: Two captures give identical normalized digests. Planted removals, renames,
  read-only changes, filter renames, and endpoint moves of mapped fields are `breaking`, and an
  added optional field is `compatible`. An unreachable or non-InvenTree host fails with a declared
  error code.
- Documentation target: `current/inventree-exchange.md` listed in the
  [areas index](current.md#areas).
```

## Implementation and decisions

- **Commands.** `kn inventree probe`, `schema capture`, and `schema diff`
  ([current state](../current/inventree-exchange.md#api-schema-registry)). The probe stores nothing.
  The capture archives both responses in one WARC batch before it normalizes them.
- **Snapshot scope.** The snapshot holds the twelve exchanged resources and the metadata endpoint,
  not all 292 paths. A plugin or an order module then cannot change the digest. Descriptions are
  left out because the server translates them: the raw schema has another SHA-256 for
  `Accept-Language: de` and `uk`.
- **Review.** A snapshot is reviewed only when a profile names its digest. Otherwise an instance on
  a new API version would count as reviewed as soon as someone captured it.
- **Mapped subset.** `schema diff` and the selected profile need a mapped subset, so this task adds
  `interchange/inventree/profiles/api-570.yaml` with operations, fields, and filters. Field IDs,
  owners, cursors, and the loss report stay in `inventree-adapter-profiles`.
- **Drift.** A capture never replaces a tracked snapshot. Drift goes to the data directory and gives
  exit status 1.
- **Token.** `GET /api/` is sent without the token, and the token only to a host that answered as
  InvenTree. The archive drops the header.
- **Reuse.** The diff is the existing `kn.interchange.evolution` classifier, the errors are the
  ingestion error codes, and the profile check is `kn.interchange.inventree.access`.

Defects found in the existing classifier while using it on a real schema, each with a failing test
first (`tests/interchange/test_evolution_external_names.py`):

| Defect | Effect before the fix |
| --- | --- |
| A field or filter built in Python without an ID kept an empty ID | Every field of an operation looked the same; only parsed documents were correct |
| A new required field was skipped when any other resource had a field of that name | A create call that starts to fail was `compatible` |
| An unmapped field that becomes required on create was ignored | The same |
| A removed field counted as moved when another resource had the name | The wrong change name in the report |
| A new field that every response has needed review | Reads would stop on a harmless addition |
| A mapped filter that changed type or lost a value was not reported | A failing or wider query was `compatible` |

## Acceptance evidence

Status: accepted on 2026-12-17.

| Gate | Command | Result |
| --- | --- | --- |
| Two captures give identical digests | Two captures of the test stack; `test_two_captures_give_the_reviewed_digest` in `make test-inventree` | `captured`, then `unchanged`, both `ca276b5dae77e2db4438d448430aa5389532a61122c8a01da13dc8f9122c082d`; the archive verifies with 2 batches and 4 captures |
| The probe reports versions, digest, and profile | `kn inventree probe --instance vl-itree` | `InvenTree 1.7.6 (API 570)`, `matched`, the same digest, profile `api-570` |
| The capture through the CLI | `kn inventree schema capture --instance vl-itree` with a temporary archive root | `unchanged`; nothing was added to the project's raw archive |
| Planted removals, renames, read-only changes, filter renames, and endpoint moves are `breaking`; an added optional field is `compatible` | `uv run pytest tests/interchange/inventree/test_schema_changes.py` | 8 documented and 7 planted cases pass on edited copies of the target snapshot |
| An unreachable or non-InvenTree host fails with a declared code | `tests/interchange/inventree/test_capture.py`; real sockets | Closed port `transient_network`; an HTTPS server that is not InvenTree `payload_invalid`, and it received no token; wrong CA `permission_denied`; invalid token `auth_failed`; plain HTTP, another fingerprint, or a missing CA file `configuration` |
| Design page verification items | `make test-inventree` and requests with the view-only token | [Verified on the target release](../../design/integrations/inventree.md#verified-on-the-target-release) |
| Live suite | `make test-inventree` | `16 passed` |
| Required gate and database integration tests | `make ci-dev` | `2264 passed`, then `254 passed`; format, lint, typing, complexity, shell lint, fixture, link, and plan checks clean |

The probe and capture of `vl-itree` read only the API root and the schema. The read-only schema
capture into the project's archive stays with `vl-itree-read-acceptance`.

## Handoff

- Plan before: 141 tasks (119 agent, 22 human). After: 140 tasks (118 agent, 22 human).
- Removed `inventree-schema-registry` from the `Requires` of `inventree-adapter-profiles` and
  `inventree-exchange-implementation-audit`.
- Findings passed on to open tasks:

| Finding | Owner |
| --- | --- |
| Supplier part lists return `available`, `availability_updated`, and `on_order`, which their schema does not declare | `inventree-adapter-profiles` |
| A manufacturer or supplier part needs an existing InvenTree part, and part creation is off by default | `inventree-write-export` |
| Supplier price breaks have no metadata | `inventree-write-export` |
| The test stack's host `localhost` does not fit an instance profile | `inventree-read-import` |
| The token format is not in the schema | `inventree-upgrade-check` |

- `inventree-exchange` stays `planned`.
