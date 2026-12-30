# Space mission engineering vocabulary

## Work contract

Direct request of the project owner on 2026-12-30: analyze two local datasets about space mission
engineering by structure and with little reading, then use them to update the space and cross-domain
ontology, the organization of the space domain, its data-source list, the directories and the specification.

The datasets are private files under `$DATA_DIR`: the recovered edition of a reference book, and a
copy of its companion website. The [design page](../../design/domains/space-engineering.md) names
the book.

## Failure cases

- Order and time: the sheets are read by manifest position and the output is sorted, so two runs are
  equal. `make seed-check` compares them byte for byte.
- Recovery: a rebuild loads only the packaged reviewed files. `tests/integration/test_semantic_seeds.py`
  rebuilds twice and compares.
- Bad input: an authored manifest with a workbook, no record or another set name is refused. A crosswalk
  with an unknown concept, a duplicate or a target in the wrong domain is refused. Both are in
  `tests/semantic/test_authored_seeds.py`.
- Scale: not applicable. The set has 267 rows.

## Implementation and decisions

**Analysis.** Only derived layers were read: manifests, table of contents, index ontology, captions,
the classification tables and the website file list. No chapter was read in full.

| Dataset | Size | Useful structure | Not usable |
| --- | --- | --- | --- |
| Reference book, merged edition | 2.5 GB, 8,662 files | 30 chapters with numbered sections and pages, 1,584 index concepts, 156 table captions | The index is alphabetical, with 248 relations and no taxonomy. Package format 2.1.0 is not readable by KN |
| Companion website copy | 24 MB, 145 files | Names of reference tables and tools | 71 spreadsheets with 2011 assumptions, dated vendor and vehicle tables. The site is offline |

**Vocabulary.** An authored proposal set adds eight schemes with 213 concepts, three classes and 14
relations. A crosswalk file adds 79 analyst links and keeps nine pending. No row, identifier or
provenance entry of the earlier vocabulary changed.

**Rights.** The repository gets common terms, original definitions, and section and page locators. A
check of 244 texts found six that shared a run of six words with the book. They were rewritten. The
book, its package and the website are not catalogue sources.

**Sources.** 25 candidates were registered by an agent, with no approval. Each row has the result of
its page check.

**Organizations.** 30 public bodies are leads for identity review. The dated supplier tables of the website
were not used.

**Reader.** The authored-manifest reader was planned in `domain-seed-import`. This work delivers it,
because the space set needs it. That task keeps the import of `roboai` and `distedge`.

## Discovered work

| ID and affected path | Trigger, evidence, expected and observed behavior, impact, root cause | Verified fix and check result or linked task ID and acceptance check |
| --- | --- | --- |
| D-1 `space-lifecycle.yaml` | 25 useful public sources had no catalogue row. Their terms are not reviewed | `space-reference-source-terms-review`: every source has a dossier or a rejection |
| D-2 `domains/space/contracts/` | The three new classes have no table, so KN can name but not store such objects | `space-mission-records`: a class gets a table only when a reviewed source fills it |
| D-3 `11_reference_organizations.json` | 30 organizations need identity decisions. The import creates no entity | `space-mission-records`: each is matched, created or rejected |
| D-4 source pages | On 2026-12-30 the NSSDCA catalog returned 503, IADC refused the request, and DONKI did not answer. The ESA radiation reports need a login | `space-reference-source-terms-review`: pages are tried again and the result recorded |
| D-5 private book package | The merged edition has package format 2.1.0. KN reads 3.0.0 | Fixed: the owner decided on 2026-12-30 that the provided data guides the structure and is not imported. No task is needed |
| D-6 `space-portfolio.md` | The product attributes had no row for propulsion, power parts and navigation sensors | Fixed: rows and two units added to the design used by `space-product-attributes` |
| D-7 `test_oecd_failures.py` | The case for a missing OECD mapping removed the last mapping of the whole snapshot. With a second crosswalk it removed an unrelated row and tested nothing | Fixed: the case removes the OECD mapping that it names |
| D-8 crosswalk to unloaded domains | Nine links point to `roboai` and `distedge`, whose vocabulary is not loaded | `domain-seed-import`: no link stays pending |
| D-9 `src/kn/db/governance.py` | A local database with older contracts made `make db-up` fail with "check input files, options, and configuration". The operator could not see the cause. The checks raised a plain error, which the CLI hides on purpose | Fixed: the checks raise a contract error with a rule and the rebuild hint. `tests/contracts/test_drift_diagnostic.py` failed before the fix |

## Acceptance evidence

Status: accepted. Database checks ran on a disposable server with its own data directory, because
the local development database has older contracts.

- Before the change, the unit tests of the semantic, source and seed areas passed.
- Additions only: every space row and provenance entry of the last commit is still present and
  equal. The reviewed files of the other domains are byte-identical.
- `make seed-check`: 1,440 rows reconciled and equal to the reviewed files.
- `make ci-task`: all static checks, unit tests and named service tests pass.
- `make test-heavy TESTS=tests/integration/test_model_baseline.py`: 1 passed.
- `make skos-reference-check`: every export is valid in Apache Jena RIOT.
- Not run: `make ci-release`, which belongs to a group audit, and any check that this change does
  not touch.

The first `make ci-task` failed on the inventory of hashes and on the complexity of three functions.
The new digest has an inventory entry, and the functions were split.

## Task review

Not required, the group audit reviews it.

## Handoff

Remaining work is in `space-reference-source-terms-review`, `space-mission-records` and
`domain-seed-import`. [Record 0193](0193-adhoc-current-space-technology-vocabulary.md) adds the technology
that the reference lacks and changes the counts of this record.
