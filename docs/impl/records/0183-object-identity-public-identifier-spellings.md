# Public identifier spellings

## Work contract

```markdown
#### public-identifier-spellings

Two spellings of one public identifier give two objects without a review.

- Serves: `object-identity` -- [Object identity](../design/spec.md#object-identity)
- Agent status: CLEAR
- Discovered in: [Record 0172](records/0172-data-interchange-shared-identifier-issuers.md), D-2
- Dependencies: Observed: one source states an LEI, and another states it in lower case with another
  name. KN then holds two organizations, because values compare as exact text. The same holds for
  `organization.lei` beside `lei`, and for one GTIN with 13 and with 14 digits.
- User-visible outcome: One LEI or GTIN gives one object, however a source writes it.
- Scope boundary: The public namespaces of `src/kn/identity/issuers.py` and their names, in ordinary
  sources and the InvenTree import. Private namespaces keep exact values. The match profiles do not
  change.
- Data and artifact paths: `src/kn/identity/issuers.py`, `src/kn/identity/matching/`,
  `src/kn/identity/calibration/pairs.py`, `tests/identity/test_issuers.py`,
  `tests/integration/test_identity_resolution.py`.
- Execution path: Add the failing loads. Then give each public namespace one name and one normal form,
  reuse the normalizers of the match profiles, and define the result for a malformed value. Earlier
  local journals are rebuilt from the sources, not converted.
- Acceptance gates: Each pair of spellings gives one KN ID in each order of arrival. A malformed value
  links nothing and is reported. A repeated load adds nothing, and a rebuild gives the same objects
  and claims. `make ci` passes.
- Documentation target: [Object identity](current/object-identity.md).
```

## Failure cases

- Order and time: Load records from different issuers under each public name and field alias in both
  orders, including a late observation. Use different object names in the mapped load. The second
  record finds the first holder. Check private values and issuers separately in `test_issuers.py`.
- Recovery: Repeat a mapped load, replay the capture and rebuild from the archive. Check the
  journal, objects, links and original claims in `test_public_identifiers.py`. Run the scripted
  InvenTree matching and import tests for its scoped natural keys.
- Bad input: A bad public code must fail validation before matching, including beside a good key.
  Only the bad record is reported by the mapped load. Two names of one key on one row must not break
  the batch. Check these in the mapped load and issuer tests.
- Scale: Lookup must still use one indexed key per identifier. Check one registered interval across
  repeated spellings, calibration grouping and masking in `test_issuers.py` and the existing replay
  checks. No new history pass or batch operation is needed.

## Implementation and decisions

The task has no outstanding prerequisite. The public registry lists the short names, profile fields,
issuers and existing normalizers once. Keys and journal identifiers validate before indexing. A
public name uses its short form. The issuer remains evidence. Other names, values and issuers stay
exact. The pinned InvenTree mapping supplies scoped natural keys only. No new adapter fields,
profile changes or journal conversions are needed.

The
[GLEIF format](https://www.gleif.org/media/pages/lei-data/access-and-use-lei-data/abc9a3c5e4-1746444974/2022-02-22_cdf_questions_and_answers_v2.4.pdf#page=19)
and [CelesTrak catalog formats](https://celestrak.org/SATCAT/search.php) inform the local checks. A
bad check digit or invalid format refuses the observation. Source mapping reports `value_invalid`
for that row. A missing or empty field continues to supply no key.

## Discovered work

| ID and affected path | Trigger, evidence, expected and observed behavior, impact, root cause | Verified fix and check result or linked task ID and acceptance check |
| --- | --- | --- |
| D-1, identity matching and storage | Record 0172 D-2 and the raw tuple in `State.identifiers` show that spelling changes miss the holder. Unchecked public values can become authoritative. The same key must find one holder and bad values must never bind. | Fixed at key and identifier validation. Seven pairs in both orders now find one holder each. The mapped load gives no link or claim to the bad row. |
| D-2, calibration | `mask_fields` maps no short GTIN name to the source-qualified `part.gtin` and `variant.gtin` readings. The proof can affect its own score. The aliases and the short form must mask the same fields. | Fixed by using the public name table for masking. Both part and variant samples form one pair and hide the GTIN. |
| D-3, source mapping | `map_record` constructs the observation outside the validation handler. Two mapped names that collapse to one key can raise a duplicate-key error and stop the batch. Preserve the duplicate refusal and report the affected row. The first handler blamed the revision field, as the mapping regression showed. | Fixed by handling observation validation separately. The mapping test reports only `value_invalid` and the mapped run loads the other four rows. |
| D-4, lineage and merge proofs | Qualified lookup splits the supplied name and value and reads the index verbatim. With a canonical holder a field alias or short GTIN would no longer find it. A direct identifier event could also bypass key validation. Use the same rule for journal identifiers and lookup. | Fixed with the same canonical key for validated holdings, proofs and each possible qualifier. The issuer and export tests pass, including a short GTIN proof. |
| D-5, test identifiers | Existing identity fixtures include `fixture-lei`, `42`, short LEI tokens and unchecked sequential GTINs and LEIs. They cannot exercise the valid load path once public validation applies. The first full unit run also found three export tests constructing one-digit GTINs in `test_export_identifiers.py`. Replacing the invalid LEI in the shared history also changed the two chained digests in `test_identity_lookup_goldens`. Supply valid codes and refresh only the affected digests while retaining the original cases. | Fixed with checked LEIs and GTINs. The two CLI tests and four export identifier tests pass. The history event differs only in `previous` and `event_id`. |
| D-6, event schema | Sharing fields by model inheritance reordered the required identifier properties, failing the schema assertion in `test_all_event_kinds_round_trip_and_replay_to_identical_rows`. Keep the declared wire order and share the validation rule. | Fixed by sharing the validator and preserving the model declarations. The schema and replay test passes with the unchanged contract. |
| D-7, gate environment | The first task gate stopped at `env-check`. The frozen uv check identified only an outdated editable install of this checkout. | Fixed by `make bootstrap`. The subsequent gate passed the environment check with no lockfile change. |

## Acceptance evidence

Status: accepted.

Before the change, both directions of all seven spelling pairs minted different IDs. The mapped run
with a bad GTIN next to a good LEI wrote five claims and reported no invalid row. Including a row
with both names of one LEI in that batch gave `E_INPUT` instead of a row report. The mapping unit
case isolates that duplicate. Both short-GTIN masking checks failed.

`make test-integration TESTS="tests/engine/test_public_identifiers.py
tests/integration/test_inventree_matching.py tests/integration/test_inventree_import.py"
PYTEST_WORKERS=4` passed all 16 cases. Four valid records supplied two objects and four name claims.
Two rows were quarantined, one for a bad GTIN beside a valid LEI and one for a duplicate LEI under
two names. The repeated fetch and replay added nothing. Two archive rebuilds preserved the journal,
objects, claims, facts and review items. The scripted InvenTree imports retained their private
natural keys.

- `make ci` passed all static checks and 4,299 unit tests.
- `make ci-task` passed the same units and 40 service tests, then all three heavy tests in the
  changed files. These checked replay growth, the references at 50,000 objects, and the lowercase
  LEI after a merge, split and database rebuild. No required test skipped.
- `make ci-local` and `make ci-release` belong to group checks. No adapter contract, access or write
  changed, so this task used scripted imports and did not run `make test-inventree`.

## Task review

Not required, the group audit reviews it.

## Handoff

The plan went from 199 tasks (175 agent, 24 human, 160 CLEAR) to 198 (174 agent, 24 human, 159
CLEAR). No new task was needed. `identity-effects-implementation-audit` now requires only
`natural-key-export` and `object-entity-classes`. Human prerequisites and registry status are
unchanged. The existing `object-identity` capability now resolves public spellings consistently. The
source mapper reports invalid records, and the obsolete interchange limitation was removed.
