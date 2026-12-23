# Origin-aware corroboration

## Work contract

```markdown
#### evidence-origin-corroboration

Two outlets copying one report must not make a claim look independently confirmed.

- Serves: `evidence-model` -- [Evidence model](../design/spec.md#evidence-model)
- Agent status: CLEAR
- Dependencies: none.
- User-visible outcome: A fact is corroborated only by independent origins, as the
  [update policy](../design/spec.md#update-policy) already defines.
- Scope boundary: Verification state and candidate support in canonical selection. Origins come
  from cited source, curated citation and reviewed origin-group decisions. Ranking rules and the
  source rank table stay unchanged.
- Data and artifact paths: `src/kn/evidence/`, `tests/evidence/`.
- Execution path: Add failing regressions for syndicated copies under different source IDs and for
  curated rows citing one source, then count distinct origins instead of source IDs.
- Acceptance gates: Copies and curated rows citing one origin stay `unreviewed`. Two independent
  origins give `corroborated`. Reviewed claims stay `verified`. Two rebuilds select identically.
- Documentation target: [Evidence model](current/evidence-model.md).
```

## Failure cases

Record opened before implementation. Initial `make plan-status`: 165 tasks, 143 agent, 22 human;
BLOCKED BY HUMAN=9, CLEAR=128, HUMAN-GATED=13, RUN NEEDED=15; DELIVERY=155, MODEL=10. Priority
agent task: `evidence-origin-corroboration`. Work started from revision
`297d8ef6ac26988ae4e6e7787d066fb4bde1c68c`.

- Order and time: Arrival order of copies and independent reports must not change verification.
  An origin-group decision recorded later must not rewrite earlier fact versions. Tests:
  `test_copy_verification_is_independent_of_arrival_order`,
  `test_an_origin_group_recorded_later_does_not_rewrite_earlier_versions`.
- Recovery: Rerunning selection and two development rebuilds must select the same claim keys and
  verification states. Tests: `test_two_independent_origins_corroborate`, rebuild queries in the
  acceptance evidence.
- Bad input: An empty origin-group ID is refused. An assignment for an unknown claim key does not
  change a fact. A reviewed claim stays `verified` even when copies share its origin. Tests:
  `test_an_empty_origin_group_id_is_refused`,
  `test_an_unknown_origin_assignment_does_not_change_selection`,
  `test_a_reviewed_claim_stays_verified_when_copies_share_its_origin`.
- Scale: Origin counting walks the claims of one candidate and the origin-group assignments of
  those claims. History replays only at origin-group times that change those claims. Tests:
  `test_syndicated_copies_under_different_source_ids_stay_unreviewed`,
  `test_an_origin_group_recorded_later_does_not_rewrite_earlier_versions`.

## Implementation and decisions

`kn.evidence.origins` counts independent origins for verification and candidate support. A claim's
default origin is its curated `cited_source_id` when present, otherwise its cited `source_id`.
Reviewed origin-group assignments in `Context.origins` union claims that copy one report. Claims
of one source remain one origin, so grouping one claim of that source also joins its other claims
in the same candidate. Ranking, same-source data-time comparisons and the source rank table still
use source IDs.

`select` reads the origins already visible on `Context`, matching review snapshots. `history`
replays at origin-group recording times and applies `Origins.at`, so a later grouping or
revocation does not rewrite earlier versions. Empty or whitespace group IDs are refused. An
assignment for an unknown claim key does not change a fact.

Fact refresh does not yet load origin-group decisions from a journal. Persistence belongs to
investigation evidence review. Until a caller supplies `Context.origins`, distinct source IDs
remain independent origins.

The review found two weak tests. The ranking test now also requires grouped copies with different
values to conflict. The independent-origins test now first requires the grouped copies alone to
stay `unreviewed`.

## Acceptance evidence

Status: accepted. Initial `make plan-status`: 165 tasks, 143 agent, 22 human; BLOCKED BY HUMAN=9,
CLEAR=128, HUMAN-GATED=13, RUN NEEDED=15; DELIVERY=155, MODEL=10. Priority agent task:
`evidence-origin-corroboration`.

| Gate | Evidence |
| --- | --- |
| Copies and curated rows citing one origin stay `unreviewed` | `test_syndicated_copies_under_different_source_ids_stay_unreviewed`, `test_curated_rows_citing_one_source_stay_unreviewed` |
| Two independent origins give `corroborated` | `test_two_independent_origins_corroborate` |
| Reviewed claims stay `verified` | `test_a_reviewed_claim_stays_verified_when_copies_share_its_origin` |
| Two rebuilds select identically | After each of two `KN_ENVIRONMENT=development make db-rebuild` runs, copies `cb47db86...` stayed `unreviewed`, curated rows `3add8293...` stayed `unreviewed`, independent origins `fb9b0817...` were `corroborated`, and the reviewed copy `fb47a7c0...` stayed `verified` |

Commands:

- `uv run pytest tests/evidence/test_origins.py tests/evidence/test_selection.py
  tests/evidence/test_candidates.py tests/evidence/test_selection_modes.py
  tests/evidence/test_projection.py tests/evidence/test_valid_time.py
  tests/evidence/test_projection_corrections.py -q`: passed
- `uv run pytest tests/integration/test_evidence.py tests/integration/test_evidence_selection.py
  tests/integration/test_evidence_valid_time.py tests/integration/test_review_refresh.py
  tests/integration/test_rebuild.py -q`: passed
- `KN_ENVIRONMENT=development make db-rebuild` twice, then the origin selection query above:
  identical keys and verification states
- `make db-verify`: Database schemas and roles verified
- `PYTEST_WORKERS=0 make ci`: 2660 passed

## Task review

Reviewed revision: working tree from `297d8ef6ac26988ae4e6e7787d066fb4bde1c68c`. Reviewer model:
Grok 4.7. First verdict: pass, with two minor weak-test findings. Recheck verdict: pass.

| ID | Severity | Finding and reproduction | Disposition |
| --- | --- | --- | --- |
| R1 | minor | `test_ranking_still_uses_source_ids_when_origins_are_grouped` still passed if ranking treated a shared origin group as one source. Mutating `ranking.py` to use the origin-group ID as `source_id` left the original test green, while grouped aggregators with values `1300` and `1250` then selected by `data_time` instead of `conflict`. | Fixed: the test now requires those grouped copies to conflict on `tie`. The same mutation then failed. |
| R2 | minor | `test_two_independent_origins_corroborate` still passed if origin groups were ignored, because the three claims already had three source IDs. Skipping the origin-group union left that test green; the copies regression failed. | Fixed: the test now first asserts that the grouped copies alone stay `unreviewed`. The same mutation then failed. |

## Handoff

The task left the plan. After removal, `make plan-status` reports 164 tasks, 142 agent, 22 human;
BLOCKED BY HUMAN=9, CLEAR=127, HUMAN-GATED=13, RUN NEEDED=15; DELIVERY=154, MODEL=10. Priority
agent task: `space-model-implementation-audit`. Remaining space-model work is that audit.
Investigation evidence review still owns persistence of origin-group decisions. The
`evidence-model` capability remains available; origin-aware corroboration is now part of
canonical selection.
