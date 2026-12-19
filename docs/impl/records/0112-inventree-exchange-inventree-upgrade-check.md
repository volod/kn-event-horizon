# InvenTree upgrade check

## Work contract

```markdown
#### inventree-upgrade-check

InvenTree releases arrive on their own schedule. Each candidate must be checked before `vl-itree`
or the joint target moves to it.

- Serves: `inventree-exchange` -- [InvenTree exchange](../design/spec.md#inventree-exchange)
- Agent status: CLEAR
- Dependencies: The candidate release image, pulled by tag and digest. The candidate stack exists:
  `make inventree-candidate-prepare RELEASE=<ref>` and its `up`, `access`, `seed`, `check`, and
  `down` targets run a vl-itree release as instance `kn-inventree-candidate` beside the test stack
  ([InvenTree instance setup](../guide/inventree-instance.md#candidate-stack)). The
  [schema registry](current/inventree-exchange.md#api-schema-registry) captures and compares a
  schema; the check also reports a change of the token format, which no schema describes.
- User-visible outcome: `kn inventree upgrade-check --release <tag>` starts the candidate beside
  the target, seeds it, captures and diffs its schema, runs the import and export suite against
  it, and writes a compatibility report. The report lists the profile changes needed before
  `vl-itree` may move.
- Scope boundary: The command, the report, and the procedure for promoting a candidate to the joint
  target (new snapshot, new or extended profile, version manifest, and the matching `vl-itree`
  tag). No change to a live instance.
- Data and artifact paths: `src/kn/interchange/inventree/upgrade.py`,
  `$DATA_DIR/exchange/upgrade-check/<run-id>/`, `docs/guide/inventree-upgrade.md`,
  `tests/interchange/inventree/`.
- Execution path: Run the check with the target as its own candidate, then with a fixture
  candidate whose schema carries planted changes.
- Acceptance gates: The target checked against itself reports `compatible` and a passing suite.
  The fixture candidate reports each planted change with its class and the affected profile
  fields. A failing suite blocks promotion.
- Documentation target: `current/inventree-exchange.md` listed in the
  [areas index](current.md#areas).
```

## Implementation and decisions

`kn inventree upgrade-check --release <tag>` starts the candidate stack, seeds it, captures the
schema into the run directory, diffs it against the reviewed target, classifies the token format,
runs the import and export suite, and writes the report
([current state](../current/inventree-exchange.md#upgrade-check)). A capture never writes a
tracked snapshot. Promotion stays a separate change
([upgrade guide](../../guide/inventree-upgrade.md)).

The suite verifies the seed catalogue, lists the mapped resources, refuses a view-only write, and
writes one company with the seed token. The full import of an enabled source stays on the test
stack, because a candidate may not yet have a reviewed profile.

The target checked against itself reports `compatible` even when the schema digest matches, so
the upgrade status is distinct from the probe status `matched`.

## Acceptance evidence

Status: accepted.

- `uv run pytest tests/interchange/inventree/test_upgrade_check.py`: passed. The target snapshot
  against itself is `compatible` with a passing suite. Each planted fixture reports its class and
  the affected profile fields. A failing suite and a token-format change block promotion.
- `uv run kn inventree upgrade-check --release v2.1.0`: `compatible`, digest
  `ca276b5dae77e2db4438d448430aa5389532a61122c8a01da13dc8f9122c082d`, token `v2`, suite passed,
  promotion allowed. Report
  `.data/exchange/upgrade-check/88ac7e43-70d1-400f-b7fb-3506bfea363b/report.json`. The candidate
  ran beside the test stack.
- `make ci`: passed. 2481 unit tests, and the catalog, contract, format, lint, type, complexity,
  fixture, documentation link, and spec-plan checks.

## Handoff

Before: 135 tasks, agent 113, human 22, agent tasks with human prerequisites 79. Statuses:
BLOCKED BY HUMAN 9, CLEAR 99, HUMAN-GATED 13, RUN NEEDED 14. Stages: DELIVERY 128, MODEL 7.
Priority agent task `inventree-upgrade-check`. Priority human task `provide-supply-source-access`.

After: 134 tasks, agent 112, human 22, agent tasks with human prerequisites 79. Statuses:
BLOCKED BY HUMAN 9, CLEAR 98, HUMAN-GATED 13, RUN NEEDED 14. Stages: DELIVERY 127, MODEL 7.
Priority agent task `inventree-exchange-implementation-audit`. Priority human task
`provide-supply-source-access`.

`inventree-exchange` stays open. `inventree-exchange-implementation-audit` no longer requires
this task. The candidate stack started for the live check was left running.
