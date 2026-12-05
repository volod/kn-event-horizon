# Fragment Claims Follow Splits

## Work contract

```markdown
#### fragment-claims-follow-splits

A weak-key fragment claims through its parent record's link and has no link of its own, so a split
cannot assign its claims. They leave lineage and canonical selection until the raw replay tracks
the fragment again.

- Serves: `object-identity` -- [Object identity](../design/spec.md#object-identity)
- Agent status: CLEAR
- Dependencies: Finding OIA-05 of the [object identity
  audit](records/0049-object-identity-object-identity-implementation-audit.md#findings) and the
  `claim_successor_missing` gap of the [lineage lookup](current/object-identity.md#lineage-lookup).
- User-visible outcome: After a split, each claim of a weak-key fragment belongs to the successor
  that holds its parent record, in `kn lineage` and in the fact projection, without a rebuild.
- Scope boundary: Durable fragment-to-parent lineage in the identity journal, added as an optional
  field so existing v1 event hashes stay valid, and its use by the lineage view and the fact
  projection. Splits still assign links, identifiers and attributes. Tracking never runs the
  matcher.
- Data and artifact paths: `src/kn/identity/`, `src/kn/evidence/`, `contracts/core/identity/`,
  `tests/identity/`, `tests/evidence/`.
- Execution path: Start from `test_a_fragment_claim_that_no_split_successor_holds_is_a_gap`. Track a
  parent and a fragment, split the parent's object, then project facts and look up both successors.
- Acceptance gates: The fragment's claims appear under exactly one successor in lineage and the
  fact projection, and no `claim_successor_missing` gap remains. A parent record relinked to another
  object takes later fragment claims with it. Existing v1 journals replay with unchanged hashes.
  `make ci` passes.
- Documentation target: `current/object-identity.md` listed in the [areas index](current.md#areas).
```

## Implementation and decisions

Fragment versions written through a parent's active link store that link's event ID as the optional
`parent_link_id`. Replay validates that it names another record in the same source and that the
fragment had no active link of its own at that position. Omitting the field preserves earlier
v1 event bytes and hashes. The identity event projection already stores the complete payload,
so the journal and wire schema carry the reference without a database migration.

The lineage view and fact refresh use the recorded link's ownership to select one terminal
successor. A replacement parent link can resolve the remaining branch when its current owner is a
terminal of the recorded link's last owner. Later deliveries use the link active for that
delivery. Replaying the original delivery after a split still uses its recorded link and journal
position. Earlier v1 fragment versions without parent provenance retain the documented gap.

OIA-05 (major, object identity) was reproduced by the two red lineage tests. Each reported
`claim_successor_missing` for a fragment that should have followed its parent, leaving
`kn lineage` and price-break fact selection without a successor. The recorded link and shared
placement fix it for fragment versions written with parent provenance. The tests also exercise
an assigned link closed by a subsequent relink, then merged with another object.

## Acceptance evidence

Accepted.

JUnit output and logs are under `$DATA_DIR/fragment-claims-follow-splits/check-xookN3an/`.
The pre-fix command below failed both cases on the planted `claim_successor_missing` gap.

```sh
.venv/bin/python -m pytest -q tests/identity/test_lineage_trace.py -k 'fragment_claim'
```

- `.venv/bin/python -m pytest tests/identity tests/evidence tests/e2e/test_lineage_cli.py`
  with `-m 'not integration and not heavy'` passed 380 tests, with one heavy test deselected.
  Coverage includes split placement, rights filtering, parent relinks, replay of original claim
  keys and journal bytes, invalid parent links, and the existing v1 byte fixture.
- After loading the environment with `kn_load_env` and `kn_db_test_env`,
  `.venv/bin/python -m pytest tests/integration/test_tracked_claim_projection.py
  tests/integration/test_lineage_cli.py tests/integration/test_review_refresh.py` passed five
  PostgreSQL tests. The new regression exercises the tracker, reviewed split and fact refresh
  with a rolled-back fragment delivery retried after the split. The current fact and SQL
  lineage resolve to a single successor before any rebuild.
- `make ci` passed all checks and 1,699 tests, with 227 local-only tests deselected by the
  standard CI selection.
- `make lint-md` and `make lint-spec-plan` passed.

## Handoff

The plan moves from 106 to 105 tasks and from 94 to 93 agent tasks. It retains 12 human tasks
and 55 agent tasks with human prerequisites. The ingestion-engine audit now links to this record
and is the next ready agent task. Object identity and ingestion engine retain their planned
registry status pending their remaining acceptance work.
