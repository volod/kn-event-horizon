# Identity match calibration

## Work contract

```markdown
#### identity-match-calibration

Match probabilities mean something only after they are measured on real records.

- Serves: `object-identity` -- [Object identity](../design/spec.md#object-identity)
- Agent status: RUN NEEDED
- Research: yes
- Dependencies: Archived authorized samples that carry authoritative identifiers. The
  [vl-itree read import](current/inventree-exchange.md#read-import) of
  [record 0114](records/0114-inventree-exchange-vl-itree-read-acceptance.md) archived an empty
  catalogue, so that archive currently holds no identifier-bearing records. Calibration starts
  from owner records on `vl-itree` once they exist, or from the first vendor sources.
  Owner-labeled pairs are optional. The
  [match resolution](current/object-identity.md#match-resolution) gates, including the veto by a
  disagreeing discriminating attribute, define which held-out pairs count as automatic links.
- User-visible outcome: A calibration report per class gives precision and recall at both
  thresholds and the calibration error per probability band. Profiles that meet the gate are marked
  `calibrated` and may auto-link.
- Scope boundary: Ground truth comes from pairs proven by authoritative identifiers, with those
  identifiers masked, plus reviewer decisions. Weights and thresholds change only through reviewed
  profile edits. No learned matcher.
- Data and artifact paths: `contracts/core/identity/match-profiles/`,
  `$DATA_DIR/identity-eval/<run-id>/`, `tests/identity/`, and the task record.
- Execution path: Replay the archived samples, build masked pair sets, and fit and evaluate weights
  on held-out folds.
- Acceptance gates: Each calibrated class reaches at least 0.99 precision at the link threshold on
  at least 200 held-out positive pairs. A class that misses the gate stays review-only. That is a
  valid negative result, recorded in the closed-research register.
- Documentation target: `current/object-identity.md` listed in the [areas index](current.md#areas).
```

## Implementation and decisions

Work started on 2026-12-19. Plan counts before editing: 132 tasks, agent 111, human 21, agent
tasks with human prerequisites 75. Statuses: BLOCKED BY HUMAN 9, CLEAR 98, HUMAN-GATED 12,
RUN NEEDED 13. Stages: DELIVERY 125, MODEL 7. Priority agent task `identity-match-calibration`.
Priority human task `provide-supply-source-access`.

The closed-research register had no earlier `identity-match-calibration` section.

`kn identity calibrate` replays the identity journal and the latest archived InvenTree import of
each enabled source, builds masked pair sets, scores the shipped profile, and fits weights on
held-out folds. The run writes `$DATA_DIR/identity-eval/<run-id>/report.json` and
`samples.jsonl`. It does not rewrite profile files. A class meets the gate only when auto-link
precision under the match-resolution gates is at least 0.99 on at least 200 held-out positive
pairs. Marking `calibrated` stays a reviewed profile edit.

Authorized samples exclude the synthetic InvenTree development, test and candidate stacks.
Enabled sources at acceptance were `microelectronics:vl-itree` and `space:satcom`. SATCOM does
not emit identity match observations.

Live `vl-itree` still answers as InvenTree 1.7.6 (API 570). Every allowlisted resource count is
0. The archived imports `0ad79740-e2fa-4420-bc32-9bf51d74331d`,
`f0e835fb-a3e0-4a05-8671-a592324881dc` and `a4d8e3b4-5f10-47b1-88e4-77d64f2c15ee` list empty
pages. The identity journal is empty.

## Acceptance evidence

Status: accepted. Negative result: every class stayed review-only.

| Check | Result |
| --- | --- |
| `tests/identity/test_calibration.py` | masked identifiers, discriminator veto, name-only refusal, 200-pair gate, reviewer labels, CLI report, enabled-source filter |
| `kn inventree probe --instance vl-itree` | InvenTree 1.7.6, API 570, digest `ca276b5d...`, `matched` |
| Live allowlisted counts | company, manufacturer part, supplier part, price break, parameter, attachment, part, category and tag all 0 |
| `kn identity calibrate --run-id 0117-identity-match-calibration` | 0 records; every class `review_only` with `held_out_positive_pairs_below_200` |
| Profile files | all seven remain `calibrated: false` |
| Report | `$DATA_DIR/identity-eval/0117-identity-match-calibration/report.json` |

The negative-result rule is satisfied: a class that misses the gate stays review-only. The
question is closed in the
[closed-research register](../future-research.md).

## Handoff

Before this plan edit: 132 tasks, agent 111, human 21, agent tasks with human prerequisites 75.
Statuses: BLOCKED BY HUMAN 9, CLEAR 98, HUMAN-GATED 12, RUN NEEDED 13. Stages: DELIVERY 125,
MODEL 7. Priority agent task `identity-match-calibration`. Priority human task
`provide-supply-source-access`.

After: 131 tasks, agent 110, human 21, agent tasks with human prerequisites 75. Statuses:
BLOCKED BY HUMAN 9, CLEAR 98, HUMAN-GATED 12, RUN NEEDED 12. Stages: DELIVERY 124, MODEL 7.
Priority agent task `vl-itree-write-acceptance`. Priority human task
`provide-supply-source-access`.

`identity-match-calibration` left the plan. `counterpart-acceptance-implementation-audit` no
longer requires it and cites this record. `object-identity` stays planned because no class met
the calibration gate. No commit or push was made.
