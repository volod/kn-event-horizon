# Book package staged import

## Work contract

Direct request from the owner, with access to both repositories: make KN Event Horizon import a
book-ocr knowledge package at the pinned release candidate so that book-ocr's
`book-kn-consumer-acceptance` can run, fix what the run finds in either repository, and add
book-ocr audit and improvement tasks to this plan. book-ocr's integration design proposed the
KN tasks `book-package-source`, `book-scheme-proposal-import`, `book-evidence-locators`,
`book-obsidian-references`, and `approve-book-source`. None was in this plan, and the
specification did not mention books.

`prefetched-dataset-method`, which the design names as the import path, is open and waits on
`mapping-and-quality-rules` and `dataset-package-locations`. This change therefore delivers the
verification, locator, classification, and rights work as a staged import and plans the engine
path, the export-time exclusion, and the final re-pin as forward tasks.

## Implementation and decisions

- **Specification.** A new capability, `book-sources` (registry row 27, `planned`), with its
  section [Book sources](../../design/spec.md#book-sources) and the
  [book-ocr integration design](../../design/integrations/book-ocr.md). A new capability rather
  than tasks under `ingestion-engine`, `ontology-taxonomy`, and `evidence-model`, because it is a
  new product promise with its own evaluation, and `evidence-model` is shipped.
- **Pin.** `book-ocr==1.0.0rc1` in the `dev` extra from the `v1.0.0rc1` git tag; the lock added
  only book-ocr, numpy, opencv-python-headless, and pymupdf. The runtime never imports it.
- **Shared package reader.** `kn.engine.packages.files` reads a directory or ZIP under declared
  limits and refuses links, unsafe paths, directory entries, duplicates, encrypted members, and
  oversize. Its snapshot identity is the one SATCOM already used; SATCOM now imports it instead of
  keeping its own copy. `dataset-package-locations` extends this module.
- **Book import** (`kn.books`, `kn book import`): admission through `load_runtime_config`; the
  manifest, member digests, roles, pinned contract digests, and the class on every member; one
  evidence row per span of every document, split around markers, as `locator_kind: page` with
  `page=<n>;chars=<s>-<e>;doc=<doc-id>`, so the evidence contract needed no change; the scheme
  classification; the class bound to the reviewed rights; and a staged import keyed by snapshot,
  configuration, and code, so an unchanged package is `not_modified`.
- **Finding during the run.** The SKOS scheme carries the graph's typed terms (`entity:<hash>`)
  besides the ontology's concepts. The first draft compared it with the concepts only and refused
  the fixture as `skos_mismatch`; typed terms are now classified (`needs_mapping`: an identity
  question) and the SKOS check compares both. book-ocr's design table was corrected to say so.
- **Complexity.** `Document.refusal`, `_document`, `_check_members`, and `cli.main` were split to
  stay within the cognitive-complexity gate; `PackageError` shares the storage-error handler with
  `ArchiveError`.

## Acceptance evidence

Status: accepted for the staged import; the engine path and export-time checks are open tasks.
Host: the development laptop (RTX PRO 3000 Blackwell GPU, Intel Core Ultra 7 265HX), CPython
3.12.3, CPU only.

| Check | Result |
| --- | --- |
| `pytest tests/books tests/engine/test_package_files.py tests/domains` | 59 passed; the book suite builds the fixture from the pinned `book_ocr.testing` |
| Fixture import | 5 documents, 53 evidence rows, none without evidence; 21 concepts (20 `accepted`, 1 `duplicate`), 8 typed terms `needs_mapping`, 8 open proposals (5 `needs_mapping`, 3 `rejected` for marker text), 12 mappings and 7 relations `needs_mapping`; `local-only` with export audience `none`; markers 3 in the corpus and 3 in the summary |
| Repetition | `not_modified` for the same ZIP, its directory form, and a rebuilt ZIP |
| Refusals | digest, unlisted member, undeclared marker, SKOS drop, member class, contract drift, wider rights, hostile ZIPs, configuration admission |
| Target scan, six pilot pages | The book-ocr `v1.0.0rc1` run of PDF pages 18, 131, 258, 768, 963, 1006, packaged `local-only` (33 members, package SHA-256 `385e00c2...`): 7 documents, 80 evidence rows, 42 concepts `accepted`, 1 typed term, 16 open proposals, and 3 relations `needs_mapping`, no refused span; 0.77 s and 85 MB peak; repeat `not_modified` in 0.51 s |
| `make lint-spec-plan` | 0 findings |
| `make ci` | Passed: 0 catalog findings, format, lint, mypy, complexity, shell lint, fixture check, 0 broken links, 0 plan findings, 1,611 tests passed (193 local-only deselected) |

What would overturn it: a fixture or target package whose evidence span lands on a marker, or a
repeated import that is not `not_modified`.

## Handoff

- Plan: 106 to 115 tasks (agent 94 to 102, human 12 to 13). Added the required `book-sources`
  group (`book-package-archive-load`, `book-export-exclusion`, `book-ocr-release-repin`,
  `book-sources-implementation-audit`), the optional `book-extensions` group
  (`book-obsidian-references`, `book-concept-identity-matching`, `book-claim-extraction`, its
  audit), and the human task `approve-book-source`.
- Registry: `book-sources` added as `planned` with its current-state link.
- book-ocr's `book-kn-consumer-acceptance` counts this staged import as its consumer check, by
  the owner's change to book-ocr's Stage 3 evaluation; it closes once this revision is
  committed. The engine path and the export checks are KN's own tasks and do not gate book-ocr.
