# Current space technology vocabulary

## Work contract

Direct request of the project owner on 2026-12-30, after [record 0192](0192-adhoc-space-mission-engineering-vocabulary.md):

- Rebuild the local development data and database.
- Treat the provided space datasets as a guide for structure and ontology, not as a final dataset to
  import. They lack recent technology, such as the manufacture and technology of Starship.
- Extend the ontology, dictionaries, tags, knowledge base structure and data sources for space products,
  programs and missions.

## Failure cases

- Order and time: a definition with a number is refused by a test, so a dated fact cannot enter the
  vocabulary.
- Recovery: two rebuilds give the same content (`tests/integration/test_semantic_seeds.py`).
- Bad input: the authored manifest and crosswalk checks of record 0192 cover both sets.
- Scale: not applicable. The set has 180 rows.

## Implementation and decisions

**Knowledge layers.** The specification now separates structure, current facts, milestones and
leads. An older provided value is a lead until a current source confirms it.

**Vocabulary.** A second authored set adds six schemes with 158 concepts, five classes and 11
relations. The crosswalk grows by 53 links to 132, and by six pending links to 15. The set of record
0192 is unchanged.

**Dictionary.** The attribute design gains rows for launch vehicle versions, vehicle units, rocket engines,
refueling, optical terminals and computing payloads.

**Sources.** 18 candidates were added. All 43 candidates that an agent registered have a role. None
is approved.

**Book import.** The planned task to package the reference book again was removed, because the owner
does not want it as a dataset.

**Evidence for new concepts.** Opened or searched on 2026-12-30. These statements explain why a
concept exists. They are not loaded as facts.

| Observation | Concept | Source and quality |
| --- | --- | --- |
| Both stages of one Starship flight were caught by the tower in December 2026. The list counts vehicles by block | Full reuse, tower catch, design version, vehicle unit | [Wikipedia list][star], a lead. News pages refused an automated request |
| Transfer of propellant between two Starships was still planned. A transfer inside one vehicle was done in 2024 | Transfer milestones, dependence on technology | [Wikipedia list][star], a lead, and [NASA ISAM State of Play 2026][isam], section 3.6 |
| A Long March 10B booster was caught by cables at sea in July 2026 | Net or cable catch | [Wikipedia][cz], a lead that cites Reuters |
| Single boosters and landings are listed with results. No type exists for a tower or net catch | Vehicle unit, recovery method | [Launch Library 2 API][ll2], opened |
| The FCC adopted Part 100. Its guidance of October 2026 leaves the effective date open | Rule stage and effective date | [FCC guidance][fcc], found by search, page reachable |
| The EU Space Act was still a proposal | Rule stage | [Procedure page][eu], reachable. The stage comes from search results |
| Small computing demonstrations flew, with conflicting reports about scale | Orbital data center with its warning | Search results of low quality. No source was accepted |
| Reports about production rates mix targets and achieved values | Production observation | Search results of low quality. No source was accepted |

[star]: https://en.wikipedia.org/wiki/List_of_Starship_launches
[isam]: https://ntrs.nasa.gov/citations/20260008638
[cz]: https://en.wikipedia.org/wiki/Long_March_10B
[ll2]: https://ll.thespacedevs.com/2.3.0/
[fcc]: https://docs.fcc.gov/public/attachments/DA-26-1080A1.pdf
[eu]: https://oeil.europarl.europa.eu/oeil/en/procedure-file?reference=2025/0335(COD)

## Discovered work

| ID and affected path | Trigger, evidence, expected and observed behavior, impact, root cause | Verified fix and check result or linked task ID and acceptance check |
| --- | --- | --- |
| T-1 `space-lifecycle.yaml` | 18 sources of current technology had no catalogue row. Their terms are not reviewed | `space-reference-source-terms-review`: every source has a dossier or a rejection |
| T-2 `domains/space/contracts/` | Versions, units, tests, milestones and production rates have no table | `space-technology-records`: a value of one version never shows for another |
| T-3 `space.odcs.json` | `recovery_mode` and `reuse_capability` are free text, so one method can have several spellings and is part of a row key | `space-technology-records`: an unknown method is refused with its value |
| T-4 Launch Library 2 | The planned import does not load single boosters and landings | `space-source-launch-library-units`: a planned assignment never counts as a flight |

## Acceptance evidence

Status: accepted.

- `make db-rebuild` and `make db-verify`: the local development database has the current contracts,
  1,418 terms, 30 schemes, 201 mappings and 164 catalogue sources. Before the rebuild it held only
  seeds and catalogue rows.
- `make satcom-import` was refused, because the SATCOM package is not on this computer. The database
  had no SATCOM rows before.
- `make ci-task`: 5,112 tests and all static checks pass.
- `make test-heavy TESTS=tests/integration/test_model_baseline.py`: 1 passed.
- `make seed-check`: 1,620 rows reconciled and equal to the reviewed files.
- `make skos-reference-check`: every export is valid in Apache Jena RIOT.
- No definition of the set shares a run of six words with the reference book or the two NASA reports.
- Not run: `make ci-release`, which belongs to a group audit.

## Task review

Not required, the group audit reviews it.

## Handoff

New tasks: `space-technology-records`, which the space programs audit requires, and the optional
`space-source-launch-library-units`. Record 0192 names the others. The plan has 201 tasks, compared
with 197 before record 0192.
