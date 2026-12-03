# Tracked Claim Times and Sets

## Work contract

```markdown
#### tracked-claim-times-and-sets

Partial-update tracking builds every claim without its stated times and accepts one statement per
field. A tracked source therefore cannot feed two update-policy rules: a newer datasheet revision
kept as another record conflicts with the older one instead of replacing it, because neither claim
has a valid-from or published time, and a record that lists several items of an `accumulate`
field, such as documents or aliases, can claim only one of them.

- Serves: `object-identity` -- [Object identity](../design/spec.md#object-identity)
- Agent status: CLEAR
- Dependencies: Finding EMA-10 of the [evidence model
  audit](records/0053-evidence-model-evidence-model-implementation-audit.md#findings), the
  [partial-update tracker](current/object-identity.md#partial-update-tracking) and the
  [update-policy modes](current/evidence-model.md#canonical-selection).
- User-visible outcome: A mapped statement carries its event, published and valid times with their
  precision into its claim. A record can state several items of an `accumulate` field, each item
  claims separately, and an item that a later version drops loses that record's support only.
- Scope boundary: The statement and delivery shapes, item-level field hashes and change classes
  for set-valued fields, and the claims and confirmations they imply, added so that existing v1
  journal events and change sets keep their hashes. Mapping native fields to these shapes stays in
  `mapping-and-quality-rules`, and the selection rules do not change.
- Data and artifact paths: `src/kn/identity/tracking/`, `contracts/core/identity/`,
  `tests/identity/`, `tests/evidence/`.
- Execution path: Track two datasheet revisions as separate records with valid-from times and
  project the fact. Track a record whose document list gains and then loses an item across
  versions and project the `accumulate` fact.
- Acceptance gates: The newer revision replaces the older one with `data_time` as the deciding
  criterion. The `accumulate` fact holds the union of current items, and a dropped item leaves it
  only when no other record still states it. Existing v1 journals replay with unchanged hashes,
  change sets and claims. `make ci` passes.
- Documentation target: `current/object-identity.md` listed in the [areas index](current.md#areas).
```

## Implementation and decisions

- `Statement` and `SetItem` carry optional event, published and validity times as typed `Time`
  values. Each provided instant and precision participates in the reading hash and is stored on
  its claim. The existing priority policy now receives the data times it compares.
- Each `SetStatement` supplies complete membership for a single `accumulate` field. The member
  key comes from the normalized typed value and conditions. The reading hash additionally binds
  the original value, unit, conversion and times. Sorting by key makes source order irrelevant.
- An omitted field preserves support. An explicitly empty set removes all of that record's
  current members. Removing one member supersedes its claim with a `source_empty` claim and
  leaves every other record's support intact. A reappearance supersedes the removal. The first
  set statement for a previously scalar field supersedes that record's scalar claim.
- The v1 event envelope carries optional member hashes and per-member change keys. Absent
  extensions preserve scalar event serialization. The nullable `source_item_key` makes claim
  lookup and confirmation unambiguous. The claim key binds it when present and preserves scalar
  claim keys and existing record verification target hashes. The field is itself reviewable.
- The lineage golden exposed the added null item key in scalar output. Lineage now emits the
  member key when present and reproduces the existing scalar golden.

## Findings

| ID | Severity | Evidence and affected consumer | Disposition |
| --- | --- | --- | --- |
| EMA-10 | major | Before the change, the new priority and accumulate fixtures failed because deliveries refused stated times and set statements. Affected `mapping-and-quality-rules` and sources with revisions or set-valued fields. [Evidence audit](0053-evidence-model-evidence-model-implementation-audit.md#findings) | Fixed in object identity. The tracked revisions and union now pass through canonical projection, and the existing v1 fixture reproduces its original journal and evidence keys. |
| ISC-04 | major | The optional PostgreSQL identity submit benchmark measured a 2.076 warm median ratio against its 2.0 threshold. An isolated rerun of the original revision `c303c04` measured 1.685, and earlier original-tree runs also exceeded the threshold. [Prior measurements](0058-ingestion-engine-ingestion-state-contracts.md#findings) | Operations hardening owns the existing diagnosis and target-host check. [Performance gate](../plan.md#performance-gate) |

## Acceptance evidence

Status: accepted. The required CI gate and focused PostgreSQL checks passed.

- `make ci` passed with 1620 tests and 202 integration or heavy tests deselected by that target.
- The focused PostgreSQL run passed the existing scalar tracking, tracked set and time
  projection, and lineage CLI tests. The tracked set fixture verified a rolled-back removal,
  idempotent retry, selected facts and evidence, and identical stored rows and journal bytes
  after rebuilding and replaying the deliveries.
- The serial PostgreSQL run of `pytest -m "integration and not heavy"` passed all 200 tests.
  It reproduced the registry and review rebuild cases that hit cluster-wide role updates
  during the overlapping exploratory runs. See `integration-final.xml` in the run directory.
- The two standalone runs of `tests/integration/test_identity_write_scale.py` recorded warm
  medians of 25.48 ms and 52.89 ms at 5,000 and 50,000 objects on the working tree, and 34.29 ms
  and 57.77 ms on the original revision. See `scale-final.xml` and `scale-baseline.xml`. The
  original-revision control passed in this run. The working-tree ratio still exceeded the
  benchmark threshold, and profiling remains scheduled under `performance-gate`.
- The tracking tests exercise both `data_time` policy bases, set growth and removal, complete
  empty sets, omitted sets, reordered lists, updated time precision, reappearance, scalar
  promotion and malformed item hashes. They also replay and regenerate the captured v1 journal
  byte for byte and compare the claim and confirmation keys.
- The standalone heavy identity replay check passed:

  ```sh
  .venv/bin/python -m pytest -o cache_dir=.data/cache/pytest \
    tests/identity/test_replay_scale.py -m heavy
  ```

- `make db-up` started PostGIS. Its upgrade refused the existing development baseline. Database
  checks use a fresh disposable database and the normal Alembic baseline. The runner and JUnit
  reports are under `$DATA_DIR/identity-tracking/tracked-claim-times-and-sets/`.

## Handoff

The task leaves the forward plan, and `mapping-and-quality-rules` links to the available delivery
shapes. It owns mapping native data to these shapes. Raw ingestion replay remains with
`rebuild-from-raw`. The object identity capability remains planned pending its calibration gate.

`make plan-status` went from 114 to 113 tasks, from 101 to 100 agent tasks, with 13 human tasks.
`CLEAR` went from 87 to 86 and `DELIVERY` from 105 to 104. The next agent task is
`mapping-and-quality-rules`.
