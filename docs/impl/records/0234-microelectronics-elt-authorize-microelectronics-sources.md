# Authorize microelectronics sources

## Work contract

```markdown
#### authorize-microelectronics-sources

Microelectronics sampling needs the owner's authorization.

- Serves: `microelectronics-elt` -- [Microelectronics ELT](../design/spec.md#microelectronics-elt)
- Lane: HUMAN
- Agent status: HUMAN-GATED
- Requires: `open-source-approval-implementation-audit`
- Dependencies: The checked dossiers and the
  [decision sheet](../../domains/microelectronics/sources/dossiers/decision-sheet.md) with its three
  questions, proposed scope, budget and raw retention, prepared by an agent. No account, key or
  saved page is needed. The owner can add a saved copy of a terms page that the agent could not
  read. Without it that source waits for `provide-supply-source-access`.
- User-visible outcome: One recorded decision for each open source: benchmark results, research
  datasets, publication metadata, manufacturer pages and documents, and official policy publications.
  Each names scope, route, raw retention, request budget and expiry. Catalogue state
  `sampling_authorized` where approved.
- Scope boundary: Bounded sampling of the open sources only, not full collection.
- Data and artifact paths: `domains/microelectronics/sources/dossiers/`, and the task record.
- Execution path: The owner reviews the decision sheet in one session and approves, narrows or rejects
  each source.
- Acceptance gates: Each source has a decision. The record names every result of the
  [MVP](../design/spec.md#microelectronics-mvp) that a rejection removes.
- Documentation target: `current/microelectronics-domain.md` listed in the
  [areas index](current.md#areas).
```

[Record 0233](0233-microelectronics-elt-open-source-approval-implementation-audit.md) checked the
dossiers and closed the task in `Requires`.

## Implementation and decisions

The owner answered the three questions of the
[decision sheet](../../../domains/microelectronics/sources/dossiers/decision-sheet.md) on 2027-01-02.

| Question | Answer | Effect |
| --- | --- | --- |
| 1. Is the use of KN private and non-commercial? | Yes | Private copies of Bosch Sensortec, Sensirion and Cologne Chip are possible. NXP and ams OSRAM can enter as curated values |
| 2. May KN request author names from Crossref? | No | The author field stays out of each request. Publications have publisher and funders, and no institutes |
| 3. Do the Ukrainian phrases match? | Yes, without a change | The phrases in `watch-topics.json` are confirmed |

The owner then wrote: "All usages of KN are private and non-commercial, so please also apply for Sources
to decide". This is read as acceptance of each proposal of the sheet. Nothing was narrowed or rejected.

| Decision | Sources | Scope, route, retention and budget | Expiry |
| --- | --- | --- | --- |
| Sample authorized | `D16` MLPerf Tiny, `D04` CORDIS, `D15` Crossref, `raspberry-pi`, `V17` Bosch Sensortec, `V20` Sensirion, `V07` Cologne Chip | The row of the sheet and the sampling decision in each dossier | 2027-07-01, 180 days |
| Sample authorized | `eu-cellar`, `us-federal-register`, `us-ecfr-bulk`, `ca-justice-laws` | The row of the sheet and the common rules of `trade-policy.md` | 2028-01-02, 365 days |
| Curated observations approved | `V03`, `V04`, `V13` NXP, `V18` ams OSRAM, `V08` NanoXplore, `V09` Blumind, `V10` SPARK | A person reads, KN sends no request, and only the cited values are kept. At most 20 documents for NXP and 10 for each other | None |
| On hold | `D14` arXiv, `V24` Boreas, `V22` Teledyne DALSA, `V23` Teledyne e2v, `uk-legislation`, `ua-rada-open-data` | No collection | - |

- The registry has the approver `source-owner` and the reference `authorize-microelectronics-sources-0234`.
- The approval accepts the inferences that the sheet lists.
- No source was rejected, so no result of the MVP is lost. The sources on hold remove none either:
  Crossref covers publications, `C05` keeps ams OSRAM, and the market panel is outside the MVP. That
  panel lacks the United Kingdom and Ukraine.
- The terms of NXP and ams OSRAM say "personal". The owner decides again when others work with KN.
- The samples wait for engine tasks. One that has not run before its expiry needs a new decision.

## Discovered work

None.

## Acceptance evidence

Status: accepted.

| Gate | Evidence |
| --- | --- |
| Each source has a decision | The table above covers all 24 sources. After `make db-upgrade`, `kn --json source list` shows 11 `sampling_authorized`, 7 `approved` and 6 `investigating` |
| The record names every result of the MVP that a rejection removes | No source was rejected. The effect of each hold is stated above |

- `make ci-task`: passes with 3,315 unit tests.
- `make ci-release` was not run. It belongs to a group audit, and the pass of record 0233 was recorded
  before these decisions changed the registry and the dossiers.
- No new test. The change adds reviewed data and no rule.

## Task review

Not required. This is a human task and changes no code.

## Handoff

- Next: the source tasks wait for the engine and the domain contracts, and no longer for this decision.
  `supply-crawler-nxp` can close without a request.
- Counts before: 217 tasks, 193 agent and 24 human. Counts after: 216 tasks, 193 agent and 23 human.
  Agent tasks with human prerequisites: 106 before, 98 after. Affected capability:
  `microelectronics-elt`, which stays planned.
