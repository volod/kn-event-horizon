# Topics for periodic review

## Work contract

The owner supplied four Ukrainian priority papers and asked for English translations, an assessment
of relevant topics and changes to the domain design and MVP plan. The owner then limited the
assessment to ontology coverage, tags and topics for periodic information. Pilot evaluation,
calculations and external research are outside the final design.

## Implementation and decisions

- The [topic list](../../design/domains/topic-watches.md) uses the owner's documented priorities in
  [record 0226](0226-adhoc-microelectronics-mvp-priority.md),
  [record 0082](0082-adhoc-roboai-distedge-domains.md) and
  [record 0177](0177-adhoc-space-portfolio-programs.md). These establish interests in
  microelectronics, distributed edge, robotics and space. The proposed order reflects overlap with
  the open MVP sources.
- The field sensing paper (pp. 2-6 and 17-23) motivates event detection, inspection and intermittent
  connectivity. The physical AI paper (pp. 5-9) adds optical sensing and computation near the
  sensor. The startup requests and BraveTech EU paper (pp. 1 and 5-9) connects these subjects to
  Earth observation, onboard processing and robot fleets. The BRAVE1 paper (pp. 1-3, especially
  section 10) reinforces the component topics. The English working translations under
  `$DATA_DIR/prior/en/` condense repeated text and tables and keep the source page references.
- Existing classes identify the objects. The gaps concern how to select them for periodic reading.
  The [seed review](../current/ontology-taxonomy/seeds.md#unmapped-rows-and-ownership) leaves watch
  proposals as guidance. The design reuses those proposals and separates search phrases from
  classifications. No source, schedule, seed or runtime behavior changed.

## Discovered work

| ID and evidence | Impact and disposition |
| --- | --- |
| D-1. The microelectronics [watch proposals](../../../domains/microelectronics/seeds/proposals/data_sources_v1/04_prospective_signals.json) omit acoustic and inertial tags from W01. Broad optics and compute tags also miss distinctions needed for narrower topics. | Relevant records can be missed or an ambiguous term can attract unrelated results. `microelectronics-source-terms-review` maps each priority to a proposed filter and source or a gap. `microelectronics-source-cordis` applies the approved filters locally. `microelectronics-source-publications` checks phrase matches and ambiguous terms separately. |
| D-2. The planned watch listed only new projects and publications, with no way to tell a quiet period from missing coverage. | Readers could miss revised products or benchmark results. `microelectronics-comparison-marts` checks first sightings, revisions, overlap and replay across two periods. `microelectronics-comparison-dashboards` checks coverage and identical entries in both languages. |

## Acceptance evidence

Status: accepted for design and planning.

- Checked all 61 distinct codes on the topic page against the corresponding domain vocabulary, watch
  and source files. The distributed edge and robotics terms remain proposals.
- Compared the plan with the previous revision. Five tasks changed. All IDs, their order and
  prerequisites are unchanged. The MVP acceptance task still has 55 predecessors.
- `make plan-status` passes. The first task remains `microelectronics-source-terms-review`.
- `make ci-task` and `git diff --check` pass. The task gate selected documentation checks only.

## Task review

Direct design request. No group audit.

## Handoff

Tasks before and after remain 219, with 195 agent and 24 human tasks. The affected capabilities are
`microelectronics-elt` and `microelectronics-dashboards`. Both keep their status.
