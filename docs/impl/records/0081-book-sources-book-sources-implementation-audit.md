# Book sources implementation audit

## Work contract

```text
#### book-sources-implementation-audit

A book is the first source whose evidence is a page and span of a document KN did not fetch, so a
defect in its verification, locators, or rights would cite or export text KN cannot stand behind.

- Serves: `book-sources` -- [Book sources](../design/spec.md#book-sources)
- Agent status: CLEAR
- Dependencies: The accepted task records of the group, the book-ocr consumer acceptance record,
  and the [implementation audit](../guide/planning-workflow.md#implementation-audits) checks.
- User-visible outcome: Every clause of the book sources specification names its test, and every
  finding has a disposition.
- Scope boundary: Focus: package identity against `not_modified` across directory and ZIP forms
  and importer changes; locators against citation sidecars and markers; classification against
  KN's reviewed vocabulary; the class on every member and the export audience; replay and rebuild;
  hostile archives. Fixes only; new behavior becomes plan tasks.
- Data and artifact paths: `src/kn/books/`, `src/kn/engine/packages/`, `tests/books/`,
  `docs/impl/plan.md`, and the task record.
- Execution path: Rerun the group's acceptance commands, plant a marker-overlapping evidence
  span, a member with another class, a rebuilt ZIP, and a changed configuration, and import a
  whole recovered book on the owner's host.
- Acceptance gates: Each planted hazard is refused or classified as the specification states; the
  whole-book import's counts, time, and peak memory are recorded; every finding has a severity,
  evidence, and a disposition, and no `blocker` is accepted. `make ci` passes.
- Documentation target: [Book sources](current/book-sources.md).
```

## Findings

Every fixed finding began with a failing test, and each failing JUnit report is in the evidence
directory. Probe scripts planted the hazards in copies of the fixture package first.

| ID | Severity | Evidence and affected consumer | Owner and disposition |
| --- | --- | --- | --- |
| BSA-01 | major | A citation block that starts inside a marker another block declares produced the evidence span `page=1;chars=395-454`. The span began with `{book-ocr-marker:unresolved:...}}`. `evidence_spans` split a block only at markers that start inside it. Evidence consumers would cite unresolved text. | Book sources. Fixed: a block splits around every marker it overlaps. `test_a_block_over_a_marker_never_puts_marker_text_in_evidence`. |
| BSA-02 | minor | A document metadata member whose `source_uri` and `payload_digest` name another book imported with 53 evidence rows under this book's origin. Only `source_sha256` was compared. | Book sources. Fixed: `source_mismatch` for any of the three fields. `test_metadata_that_names_another_book_is_refused`. |
| BSA-03 | minor | A ZIP rebuilt with `zip -r` or `shutil.make_archive` was refused as `directory_entry`, against the specification's rebuilt-ZIP promise. The pre-audit code refused the whole book rebuilt with `zip -r` the same way (`baseline-rebuilt.json`). | Ingestion engine reader, shared with SATCOM. Fixed: an empty folder entry holds no member. A folder with data, a link, an unsafe name, or a file collision is still refused. `test_a_zip_with_directory_entries_has_the_directory_identity` and five hostile cases. |
| BSA-04 | major | The staged import had its own verification sequence. It accepted a duplicated concept ID that `kn source run` refuses (`duplicate_proposal`). It skipped `quality.expected_volume`. It crashed on a review summary without `markers` (`KeyError` traceback, not `E_PACKAGE`). | Book sources. Fixed: both paths run `kn.books.verification.verify_book`. `test_the_staged_import_applies_the_run_checks` and `test_the_staged_import_checks_the_expected_document_count`. |
| BSA-05 | major | A fractional sidecar offset was truncated to an integer. A float ontology offset produced the unparseable locator `page=2;chars=12.0-33`. Through `kn source run` the blob was committed, then the load failed with `E_INPUT` on every retry. | Book sources. Fixed: pages and offsets must be JSON integers and are refused as `member_shape` before commit. `test_a_page_or_offset_that_is_not_an_integer_is_refused` (4 cases) and the archive case. |
| BSA-06 | minor | A document named `spaced name.md` gave 18 evidence locators that `parse_locator` rejects. The archive load and `export_evidence` would fail after commit. | Book sources. Fixed: `citation_document` for a name that a locator cannot carry. `test_a_document_name_that_cannot_be_a_locator_is_refused`. |
| BSA-07 | major | After a reviewed label `Spacecraft` was added, both the staged import and `kn source run` returned `not_modified`. `Spacecraft` stayed `accepted` instead of `needs_mapping`. The import key and capture code digest covered only `kn.books` and `kn.engine.packages`. | Book sources. Fixed: the importer digest covers the reviewed labels and `kn.semantic.terms`. `test_a_reviewed_vocabulary_change_classifies_again` and `test_a_reviewed_vocabulary_change_archives_a_new_classification`. |
| BSA-08 | minor | When the first `Bus` concept had no evidence (`rejected`), the second, evidenced `Bus` became a `duplicate` of a rejected concept. No `Bus` concept was importable. | Book sources. Fixed: a rejected concept does not claim its label. `test_a_label_after_a_rejected_concept_is_not_its_duplicate`. |
| BSA-09 | minor | Two identical staged imports racing to publish: the loser raised `OSError: Directory not empty` (`E_INPUT`). | Book sources. Fixed: the loser returns `not_modified` and leaves no staging directory. `test_a_concurrent_identical_import_is_not_modified`. |
| BSA-10 | minor | The specification promises open markers per page. The quality result kept totals and a page count, and dropped the summary's per-page rows. Marker consistency compared totals only. | Book sources. Fixed: strict `pages` rows and per-page consistency. `tests/books/test_quality_report.py` (3 cases). |
| BSA-11 | major | A manifest without `language` crashed the staged import. Its archive `prepare` passed, so `kn source run` would commit the blob and fail in the load. A missing `run_id`, `book_ocr_version`, or `kn_ontology_version` crashed the staged import. | Book sources. Fixed: the header check requires these text fields. `test_a_manifest_without_a_field_the_import_reads_is_refused` (5 cases) and the archive case. |
| BSA-12 | minor | A malformed `graph.json` node or edge, or `mappings.json` row, was reported as `member_shape` on `ontology/ontology.json`. | Book sources. Fixed: each member's rows are checked under its own name. `test_a_malformed_row_names_its_own_member` (3 cases). |
| BSA-13 | minor | `src/kn/books/schemes.py` was 280 lines before the audit and 287 after BSA-12, above the project's size guideline. | Book sources. Fixed: the SKOS copy check moved to `kn.books.skos` (269 lines remain in `schemes.py`). |
| BSA-14 | minor | Specification clauses without a test: the class on members other than `graph.json`, and the evidence capture time, importer and contract digests. Nothing tested that the runtime never imports book-ocr, or that a book writes no decision or human verification. A document without its citations sidecar was untested too. | Book sources tests. Fixed: the class test covers all seven class-carrying members. The evidence test asserts the three fields. `test_the_runtime_never_imports_book_ocr` was added, the shared `projection()` check asserts no review or human-verification decision, and `test_a_document_without_its_citations_is_refused` was added. |
| BSA-15 | minor | A development rebuild reprojects retained captures with the current code and reviewed vocabulary. After a vocabulary change, an older capture's rebuilt reconciliation can classify differently from its live run. Evidence IDs and proposal keys do not change. | Ingestion engine rebuild semantics. Accepted, listed under [known limitations](../current/book-sources.md#known-limitations). It reopens if a review decision depends on a reconciliation status. |
| BSA-16 | minor | The pinned `kn-ontology.ontology` contract does not require relationship triples to be unique. A relation row's book ID is its triple, so a repeated asserted triple refuses the package as `duplicate_proposal`. The fixture and the whole recovered book have none. | Book sources. Accepted, listed under known limitations. A book-ocr package that carries a repeated triple reopens it. |

No finding is a `blocker`. No finding needs a new plan task.

## Specification conformance

Each clause of [Book sources](../../design/spec.md#book-sources) and the test that names it. Test
files are under `tests/books/` unless the path says otherwise.

| Clause | Test |
| --- | --- |
| `bulk_file` source pinning the package contract and schema digests | `test_rules.py`, `test_import.py::test_a_source_that_is_not_a_reviewed_book_profile_is_refused`, and `test_an_unreviewed_contract_is_refused` |
| Admitted as `kn source run` admits a source | The same test (`enabledState`), and the archive suites' enabled lifecycle decision |
| Missing, changed, unlisted member refused before staging | `test_archive_load.py::test_book_run_refuses_manifest_members_without_committing`, `test_a_member_whose_digest_disagrees_is_refused`, and `test_rules.py::test_the_command_names_a_refused_member` |
| Link or unsafe path refused | `tests/engine/test_package_files.py` hostile cases and `test_a_directory_with_a_link_is_refused` |
| Contract digest not reviewed | `test_an_unreviewed_contract_is_refused` |
| A member that records another class | `test_a_member_with_another_class_is_refused` (7 members), `test_metadata_that_names_another_book_is_refused` |
| Page-and-span evidence with origin, capture time, importer and citation contract digests | `test_the_fixture_imports_with_page_and_span_evidence`, and `test_archive_load.py` (archive record ID) |
| A span touching a marker is refused as evidence | `test_rules.py` locator cases, `test_a_block_over_a_marker_never_puts_marker_text_in_evidence`, and `test_an_undeclared_marker_is_refused` |
| Native, unverified scheme; every row classified with a reason | `test_every_proposal_is_classified_with_a_reason` |
| No mapping accepted on import; relations are reported assertions awaiting review | The same test, and `test_archive_load.py` (open `relation_candidate` items, zero relation assertions) |
| A label equal to a reviewed KN concept is a mapping question | `test_rules.py::test_a_label_equal_to_a_reviewed_kn_concept_is_a_mapping_question`, and both vocabulary-change tests |
| Class bound to reviewed rights; `local-only` needs `forbidden` or `owner_private` | `test_local_only_has_no_export_audience` and `test_rights_wider_than_the_declared_class_are_refused` |
| No dashboards, Obsidian exports, or interchange packages unless the owner opts in; KN's export policy decides for `redistributable` | `test_export_rights.py` through the shared book-rights fixture, rerun by the later export tasks |
| Open review work reported as a quality result | `test_quality_report.py` |
| The same package, configuration, and code is `not_modified` as a directory or a rebuilt ZIP | `test_an_unchanged_package_is_not_modified_in_either_form` (includes `shutil.make_archive`), `test_a_changed_configuration_imports_again`, `test_an_importer_change_imports_again`, and `test_archive_load.py` |
| A book-ocr review decision never becomes a human verification | The shared `projection()` check in every archive test (zero review and human-verification decisions) |
| KN mints its own IDs; book IDs are source-qualified | `test_every_proposal_is_classified_with_a_reason` (`book-ocr:<sha256>:` book IDs, KN term IDs) |
| Boundary: no recovery, OCR, or model inside KN | `test_rules.py::test_the_runtime_never_imports_book_ocr` |
| Boundary: no book content in the repository | Holds by construction: the fixture is generated at test time from `book_ocr.testing` |
| Boundary: no automatic promotion to reviewed vocabulary or canonical fact | `test_archive_load.py` (zero claims and canonical facts), and `test_export_rights.py` (reviewed SKOS export holds no book identifier) |
| Evaluation: archived as a blob and replayed to the same evidence and proposal keys | `test_archive_load.py::test_book_run_replays_offline_and_rebuilds` and `test_scan_condition_survives_archive_replay` |
| Evaluation: tampered, unlisted, hostile, drifted, and wider-rights packages refused with stable reasons | The refusal tests above, and `test_package_hazards.py`, `test_locator_hazards.py`, and `test_archive_hazards.py` |
| Negative result: evidence that cannot be a page and span is refused | `test_a_document_without_its_citations_is_refused`, `test_a_document_name_that_cannot_be_a_locator_is_refused`, and the non-integer cases |

## Audit checks

1. **Implementation validation.** The group's suites passed at the start on PostgreSQL:
   67 cases, including the four archive cases (`baseline.xml`). They cover records
   [0064](0064-adhoc-book-package-staged-import.md), [0067](0067-book-sources-book-package-archive-load.md),
   [0077](0077-book-sources-book-ocr-release-repin.md), [0078](0078-book-sources-book-package-scan-condition.md),
   and [0080](0080-book-sources-book-export-exclusion.md). The whole-book run below reproduces
   [0079](0079-book-sources-approve-book-source.md). The current-state page lacked eleven error reasons
   and described `directory_entry` and the import key before these fixes. It now lists every
   reason the readers raise.
2. **Specification conformance.** Every clause maps to a test in the table above. book-ocr's
   consumer acceptance (its record 0056, accepted at KN `1ab0e55`) found no fixture or target span
   on a marker, and the whole recovered book confirms it. BSA-01 closes the hostile case. No
   package contract changed, so that acceptance does not reopen. The export filters and the
   shared rights fixture match the export tasks that consume them.
3. **Design scope.** The decisions that would be expensive to change are listed here.
   - The import key and capture code digest: snapshot identity, configuration, and the importer
     digest with the reviewed vocabulary.
   - The `page` locator text, whose document ID must round-trip through `parse_locator`.
   - The proposal key: capture record ID, kind, and book ID.
   - Book IDs of the form `book-ocr:<sha256>:<id>` and the `<domain>.book_<16 hex>` scheme namespace.
   - The `E_PACKAGE` reason codes.
   - The `PackageAdapter` seam that SATCOM shares, `verify_book`, and the `reader_audience` and
     `export_*` filters with the `book_rights_cases` fixture for export tasks.

   A new book-ocr contract changes `PINNED_CONTRACTS` and the template. A new domain adds a
   `kn.domains.<domain>.books:parse` entry point and reads its own reviewed labels. Neither needs
   a breaking change.
4. **Corner cases.**
   - Empty or oversized input: a package below or above its expected document count, the reader
     limits, and the whole book well inside them.
   - Missing input: members, citations, manifest fields, and summary fields.
   - Duplicates: ZIP names, manifest members, proposals, and repeated pages through scan condition.
   - Out of order: ZIP entry order, and summary pages on another page.
   - Malformed input: non-integer values, JSON, encoding, Turtle, and scan-condition records.
   - Hostile input: links, unsafe paths, folder collisions, encrypted members, compression methods,
     and lying sizes.
   - Time zones: capture times with offsets are normalized to UTC, and a naive time is refused
     (`kn.review.model.utc`).
   - Unicode: text decodes strictly as UTF-8. Offsets are code-point indices in both projects,
     and the whole book resolved with no refused span. KN never extracts a member, so case and
     normalization collisions cannot reach a filesystem.
   - Interruption, retry, and concurrency: staging renames, the race fix, the archive retry
     (BPA-02), and the source lock.
   - Reruns: `not_modified` in every form. Rebuilds: identical rows and reconciliation bytes for
     the fixture and the whole book.
5. **Best practices.** Production code is typed and passes mypy. It adds no dependency or storage
   contract. Named constants (`_HEADER_TEXT`, `_CODE_FILES`) and strict pydantic rows for the
   summary and scan condition validate untrusted input. Tests are deterministic and need no
   network, and the code is ASCII. Private evidence stays under `DATA_DIR` with mode `0700`.
6. **Debt.** A search of `src/kn/books`, `src/kn/engine/packages`, and `tests/books` found no
   `TODO`, `FIXME`, skip, `noqa`, or `type: ignore`. No book module branches on a source ID.
   BSA-04 removed the parallel verification sequence, and BSA-13 the oversized module. The archive
   suite's database fixture moved to `tests/books/conftest.py`, so the new archive cases share it.
   `test_archive_load.py` went from 293 to 197 lines. The tests assert CLI results, files, and
   database rows.

## Acceptance evidence

Status: accepted on 2026-12-09. Every gate passed. No blocker remains.

Evidence is under `$DATA_DIR/book-import/0081-audit/`. It holds the baseline and failing JUnit
reports (`baseline.xml`, `red.xml`, `archive-red.xml`, `quality-red.xml`, `manifest-red.xml`, and
`member-red.xml`) and the final `green.xml`. The whole-book receipts with `.time` files are there,
along with `whole-book-summary.json`, the projection hashes, and the launcher `kn-audit.sh`.
The earlier cycles are in `first-cycle/` and `second-cycle/`.

### Planted hazards

| Hazard | Result |
| --- | --- |
| Marker-overlapping evidence span | No evidence span touches a marker token (BSA-01) |
| Member with another class | `member_licence` on each of seven members; `source_mismatch` for another book's metadata |
| Rebuilt ZIP | `not_modified` with the same import key for the fixture and the whole book, as a directory, a Python ZIP, a `shutil.make_archive` ZIP, and a `zip -r` ZIP |
| Changed configuration | A new import beside the first (staged), and a second capture at checkpoint revision 2 (archive) |
| Changed importer or reviewed vocabulary | A new import key or a new capture, with the new classification |
| Hostile archives | Every reader case refused with its reason |

### Whole recovered book

On 2026-12-08 the host was an Intel Core 5 210H (12 CPUs, 14 GiB) laptop with CPython 3.12.16,
CPU only. The audit checkout held this revision's code and record 0079's lifecycle registry and
profile. It used a fresh database `kn_book_audit_0081`, its own archive, and the 80 MiB
`full-knowledge-package.zip`.

| Step | Result | Wall time | Peak RSS |
| --- | --- | --- | --- |
| `kn source validate` | `valid` | 0.75 s | 83 MiB |
| `kn book import` | `success`: 857 documents, 12,932 evidence spans, 42 documents whose blocks are all repeated pages. Concepts: 1,459 `accepted` and 2 `needs_mapping`. Entities: 584 and proposals: 398, all `needs_mapping`. Relations: 81 `needs_mapping`. Export audience `none` | 3.15 s | 396 MiB |
| Repeat, directory form, `zip -r` ZIP with 3 folder entries | `not_modified`, one import key | 2.07 s, 2.10 s, 2.21 s | 344 to 346 MiB |
| `kn source run` | `success`: 857 records, 12,932 evidence rows, 81 review items, 0 claims | 14.53 s | 410 MiB |
| Repeat, and with the `zip -r` ZIP | `not_modified` at revision 1 | 3.60 s, 3.67 s | 223 MiB |
| `kn raw verify` | 1 capture verified | 0.72 s | 82 MiB |
| `kn source replay --archive-run-id` | `skipped` | 5.15 s | 410 MiB |
| `kn db rebuild` after removing the reconciliation | `verified`; evidence and review row hashes identical, reconciliation SHA-256 `f4a4de1e...41611` identical | 17.14 s | 415 MiB |
| `kn source run` after the rebuild | `not_modified` | 3.58 s | 223 MiB |

The counts equal record 0079's. Every run wrote zero claims, canonical facts, review decisions,
and human-verification decisions. The pre-audit code at `dfa6255` refused the same `zip -r` ZIP as
`directory_entry` on `corpus/`. Afterwards the audit database was dropped. The audit archive and
the unpacked and rebuilt package copies were removed. The owner's 0079 deployment was not
modified.

### Verification commands

From the checkout, load `scripts/shared/common.sh`, run `kn_load_env` and then `kn_db_test_env`.

- `pytest tests/books tests/engine/test_package_files.py tests/engine/test_package_layout.py
  tests/engine/test_package_staging.py tests/domains tests/integration/test_rebuild_cli.py -m ''`
  passed 133 cases with PostgreSQL, with no skips (`green.xml`).
- `make ci` passed all checks and 1,749 lightweight tests, and deselected 237 local-only cases
  (`ci.log`).
- `make lint-md` passed.

## Handoff

The plan moved from 99 tasks (88 agent, 11 human) to 98 tasks (87 agent, 11 human). The count of
agent tasks with human prerequisites stays at 55. The `book-sources` group is complete. Its
registry row is now `shipped`. `book-obsidian-references`, `book-concept-identity-matching`, and
`book-claim-extraction` no longer require this audit. The next agent task is
`vendor-information-coverage`. No finding added a plan task. BSA-15 and BSA-16 are known
limitations with their reopening conditions.
