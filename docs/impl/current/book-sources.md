# Book Sources

KN verifies an owner-supplied [book-ocr](https://github.com/volod/book-ocr) knowledge package and
stages it for review with page-and-span evidence for every document and a reconciliation report
that classifies every proposed concept, typed term, open proposal, mapping, and relation. The
contract is in the [book-ocr integration design](../../design/integrations/book-ocr.md).

KN reads package schema `3.0.0`, which book-ocr `3.0.0` and `3.1.0` write, and refuses every other
version. KN pins the `v3.1.0` release. Use the current
[book source template](../../guide/templates/book-source.yaml) to pin its schema fingerprint and
list the identity members. book-ocr has no migration tool: write an earlier package again from its
recovery run with `book-ocr package`, after building its review queue again. Every document,
concept, and mapping ID is new, so it imports as a new package.

## Run and replay an enabled book source

```bash
export KN_BOOK_EXAMPLE_PACKAGE=local/books/package.zip
kn --json source run BOOK-SOURCE.yaml
kn --json source replay BOOK-SOURCE.yaml --archive-run-id FETCH_RUN_ID
kn --json db rebuild
```

Configure PostgreSQL, the [raw archive root](raw-archive.md#configure-and-verify), and the
[reviewed lifecycle decision](source-management.md#reviewed-lifecycle-registry) for the book.
Use the profile's `access.package.location_env` in the environment or checkout's `.env`.
A relative location resolves from the checkout root. The default directory comes from
`access.package.default_directory` under `DATA_DIR`. Keep the package and rights materials private.
The deployed enabled decision references a checkout-relative profile and its enablement evidence.

The engine validates the package and commits one blob under
`$KN_RAW_ARCHIVE_DIR/captures/<domain>/<source-id>/<archive-run-id>/snapshot/`.
The blob is a ZIP of the verified members, with their bytes intact. Its comment records the
versioned replay options and canonical member digest under the archive's payload hash. The
snapshot identity depends on filenames and their contents. An unchanged directory, ZIP, or
rebuilt ZIP under the same configuration and importer digest gives `not_modified` with the same
checkpoint. A rebuilt ZIP may hold the empty folder entries that `zip -r` and
`shutil.make_archive` add. The [importer digest](#importer-digest) covers the reviewed
vocabulary, so a vocabulary change archives a new capture with a new classification.

An applied snapshot writes page-and-span evidence with the raw capture's fetch and record IDs,
the book's recorded capture time, and the citation contract digest. A staged import that has no archive
fetch cites a `stagedfetch` key of the package's snapshot identity instead. The operator queue lists
reported relations as open `relation_candidate` items. The candidates name proposal keys in
`$DATA_DIR/package-reports/<domain>/<source-slug>/<archive-run-id>/reconciliation.json`.
That report also contains the native, unverified scheme, classified rows, their evidence IDs,
rights, and package quality. Use the reconciliation as input to vocabulary review.

Replay reads retained archive bytes with no local package or raw index dependency. A development
rebuild restores retained package snapshots in capture order, before replaying verification.
The same capture reproduces the evidence IDs and proposal keys. A corrupted blob fails with
`E_RAW_ARCHIVE`. An invalid live package returns `E_PACKAGE` with a reason and member. Rerun
the same profile and code to recover a committed capture after an interrupted load.

### Withdraw a book

The [retention sweep](ingestion-engine.md#capture-retention) removes everything that the load of a
withdrawn or purged capture wrote: its evidence, its review items, the decisions applied to them and
the directory of its report. `review_items_deleted` in the result of the sweep counts the items. Another
capture of the same book keeps its own. The decisions stay in their journal, where `kn review list`
shows them as orphans, and no rebuild applies them. A capture that a rule admits later gets new items
and a new report.

An item names the capture that opened it in `review_items.archive_record_id`. The report has one
directory for each capture, so the sweep finds both without the package, also after one that stopped.
A rebuild removes the reports of withdrawn captures too. The staged import below reads no archive, and
no sweep removes its files.

## Stage a package for review

```bash
kn --json book import PACKAGE.zip --source BOOK-SOURCE.yaml [--data-dir DATA_DIR]
```

`PACKAGE` is the package directory or its ZIP. `BOOK-SOURCE.yaml` is an enabled `bulk_file`
source built from the [book source template](../../guide/templates/book-source.yaml), with its
rights review and passing enablement evidence. The staged command accepts a private,
standalone profile as well.

The command writes `$DATA_DIR/book-import/<source-id>/<import-key>/`:

| File | Holds |
| --- | --- |
| `import.json` | Import key, snapshot identity, manifest SHA-256, code digest, source and package summary with publication history counts, rights, scheme row, document and evidence counts, row counts by kind and status, and the quality result |
| `evidence.json` | One `kn.evidence.model.Evidence` row per resolvable span, with its deterministic `evidence_id` |
| `reconciliation.json` | The scheme row and every classified row with its reason, KN term ID, resolved locators, and refused locators |

The import key is the digest of the snapshot identity, the configuration digest, and the
[importer digest](#importer-digest). A repeated import with the same key reports `not_modified`
and writes nothing, and so does a concurrent import that loses the race to publish the same key.
A changed configuration, importer, or reviewed vocabulary imports beside it. The directory is
written under a staging name and renamed, so an interrupted import leaves nothing. Nothing is
written to the database or to reviewed seeds.

The human line shows the first 12 characters of the snapshot identity and the full report path,
such as `Book package 61bd3add7438: success. Report: PATH`. `--json` output and `import.json` keep
the full 64-character identity ([record 0130](../records/0130-data-contracts-package-identity-display.md)).

Errors: `E_SOURCE_CONFIG` for a configuration that is not an enabled book profile (rules
`enabledState`, `unsupportedProfile`, `parserUnavailable`), and `E_PACKAGE` with a `reason` and
`member` for a refused package. Both import paths run the member checks and then
`kn.books.verification.verify_book`, so they refuse a package with the same reason. `kn source run`
refuses before it commits an archive blob.

| Reason | Cause |
| --- | --- |
| `package_location`, `package_link`, `special_file`, `package_changed` | Invalid location, link, special file, or file size changed during reading |
| `unsafe_path`, `duplicate_name`, `path_collision`, `encrypted_member`, `compression_method` | Hostile ZIP entries |
| `directory_entry` | A ZIP folder entry that carries data or another file type; an empty folder entry holds no member |
| `archive_size`, `unpacked_size`, `too_many_files`, `archive_invalid` | Declared limits and broken archives |
| `missing_member`, `unlisted_member`, `member_digest`, `member_role` | The manifest disagrees with the files |
| `package_version`, `contract_drift`, `key_registry`, `unknown_licence`, `source_digest` | A package KN has not reviewed. `key_registry` means its keys were derived under another kind registry |
| `member_licence`, `licence_mismatch`, `rights_exceed_licence` | Class and rights disagree |
| `source_mismatch` | A record, identity, anchors, scan-condition, or document metadata member names another book by its checksum or citation |
| `document_key` | A document file is not named by a `book` key |
| `history_source`, `history_segmentation`, `history_chain`, `history_current` | A publication history or segmentation descriptor that disagrees with the manifest, its digest, or itself |
| `history_key` | A document part, revision or publication key that does not derive from its own fields, including those of superseded publications |
| `history_document` | A document is not a current publication, or its bytes or metadata name another one |
| `missing_citations`, `citation_document`, `citation_page`, `citation_span`, `citation_marker`, `undeclared_marker` | Citation sidecars that cannot back a locator |
| `scan_condition_source`, `scan_condition_counts`, `scan_condition_page`, `scan_condition_duplicate`, `scan_condition_gap` | A scan-condition record that disagrees with the manifest or itself |
| `skos_mismatch`, `member_json`, `member_encoding`, `member_shape` | Members that do not parse or disagree with each other. `member_shape` names the member with a missing field a page, offset, or count that is not an integer, or a capture time outside 1970-01-01 to 2149-06-06 |
| `document_count`, `duplicate_proposal` | The document count is outside `quality.expected_volume`, or two proposals share a kind and book ID |

A repeated `kn book import` reports the result that it stored in `import.json`. A file that no longer
names its import and package is refused with `stored_result` and its path; remove the directory of that
import to run it again.

Replay and rebuild verify the retained package again. A capture whose projection no longer
verifies fails with `E_RAW_ARCHIVE` and reason `package_projection`.

### Importer digest

`kn.books.verification.code_digest` hashes the code of `kn.books`, `kn.engine.packages`, and
`kn.semantic.terms` together with the reviewed concept labels and aliases of every domain. The
labels come from the reviewed seed snapshot that classification reads. The staged import key and
the archive capture's code digest both use it. Evidence rows record it as their `code_digest`.

## Open review work

`kn.books.schemes` marks a concept `needs_mapping` when its normalized label or alias matches a
reviewed KN concept and the row passes the evidence and duplicate checks. Typed terms with valid
labels and evidence also need mapping. The reconciliation report gives the reason. It does not
propose scored matches or merge by label.

In the whole-book trial, 2 of 1,461 concepts and all 584 typed entities needed mapping. The other
1,459 concepts were accepted within the book's unverified scheme. The source run opened 81 relation
reviews and wrote no claims.

The quality result in `import.json` and in the reconciliation reports the review summary's totals
and its `pages` rows. Each row gives a PDF page with its queued entries, open entries, and open
markers by reason. `markers_consistent` is true when the corpus markers on each PDF page match
the summary's markers for that page, and the totals agree. A malformed page row refuses the package.

## Scan condition and evidence

Both import paths read the scan-condition record and report its counts and per-page defects.
The `duplicate_pages` rows name the first PDF page and list its page-and-span evidence
locators. Repeated pages yield no additional evidence records. An ontology citation on a
repeated page can resolve to the same offsets in a uniquely matching first-copy block.
An unavailable or ambiguous first-copy block leaves that citation refused.

The report lists missing printed ranges and the chapters in those gaps. A scan-condition
member is required, even for a clean scan. KN refuses a record for a different source or page
count, an out-of-range page, or a broken first-copy link before staging the package.

## Publication history

A package holds one publication history for its source. KN verifies its chains and segmentation
descriptors, and requires the corpus to be exactly its current documents
([rules](../../design/integrations/book-ocr.md#keys-and-publication-history)). `import.json` and the
archived reconciliation report the history ID, the current segmentation digest, and the number of
publications and current documents. More publications than current documents means that the package
continues an earlier one.

## Export exclusion

A book's evidence keeps its package class, `local-only` or `redistributable`, as its rights
statement, so its evidence IDs survive a later rights review. An export decides from the book
source's current review instead:

| Class and export policy | Export audience | Reaches |
| --- | --- | --- |
| `local-only`, `forbidden` | `none` | No export |
| `local-only` or `redistributable`, `owner_private` without an owner export approval reference | `none` | No export |
| `local-only` or `redistributable`, `owner_private` with `owner_export_approval_reference` | `owner` | The owner's private exports |
| `redistributable`, `permitted` | `shared` | Owner and shared exports |
| `redistributable`, `forbidden` or `restricted` | `none` | No export |

An export calls `kn.books.rights`:

- `current_rights(policy)` reads a book's rights from its enabled profile's `BookPolicy`;
- `reader_audience(reader, books, rights=None)` returns the evidence `Audience` for an `owner` or
  `shared` export. It guards both book classes and releases only the books, given by source ID,
  whose audience reaches the reader. A book the export does not pass is never released;
- `export_evidence(rows, audience)` keeps the permitted evidence rows and counts the withheld
  `evidence` and their book `documents`;
- `export_proposals(rows, licence, source_id, audience)` keeps a book's classified reconciliation
  rows or none of them, and counts the withheld rows by kind (`concept`, `entity`, `proposal`,
  `mapping`, `relation`).

Canonical selection and the lineage view apply the same `Audience`: a claim whose book is not
released is ineligible and left out of explanations, and lineage counts it under `withheld`.
An operator's restricted `kn lineage --permit` audience releases no book. The reviewed SKOS export
reads only reviewed vocabulary, so a staged book scheme never reaches it.

The shared fixture `tests/books/export_rights.py` stages the fixture book through `kn book import`
under five reviews: `local-only` with `forbidden`, `owner_private` without and with owner approval,
and `redistributable` with `forbidden` and `permitted`. Its `book_rights_cases` pytest fixture is
registered for the whole suite. An export suite wraps its export in a function that receives the
reader's audience and the cases, and returns row counts written and excluded per book source.
`check_export` requires each book to reach only its readers, every withheld book to be counted,
and an export that knows no book to release none. Interchange packages pass it in
`tests/interchange/test_package_rights.py`. The Obsidian export and analytics marts do not exist
yet; their plan tasks and audits rerun this fixture.

## Modules

| Module | Role |
| --- | --- |
| `kn.engine.packages.files` | Dataset-neutral directory and ZIP reader with limits, and the snapshot identity; SATCOM uses the same identity |
| `kn.books.contract` | Pinned contract digests, fixed members, classes, the key patterns of the producer's kinds, and the marker token |
| `kn.books.profile` | Book source admission on top of `load_runtime_config`, and the options both paths check |
| `kn.books.package` | Manifest header, class, and book checks, and the order of verification |
| `kn.books.members` | Member path, digest, role, sidecar, and contract checks |
| `kn.books.history` | Publication history and segmentation verification, the derivation of every key in it, and the corpus check against it |
| `kn.books.scan_condition` | Scan-condition verification and first-copy links |
| `kn.books.locators` | Citation index, integer pages and offsets, evidence spans split around every overlapping marker, and first-copy span resolution |
| `kn.books.schemes` | Classification, with each malformed row named by its member |
| `kn.books.skos` | The SKOS copy's scheme, class, and concept IDs |
| `kn.books.verification` | The shared `verify_book` sequence, the importer digest, evidence rows, and the quality result |
| `kn.books.rights` | Class-to-policy binding, the export audience, reader audiences, and export filters |
| `kn.books.importer` | The staged import and `not_modified` |
| `kn.books.archive_load` | Evidence store writes, relation review items, and the content of the archive-keyed reconciliation |
| `kn.engine.packages.reports` | Stores and removes the report of each archived capture |
| `kn.engine.packages.runner` | Shared local acquisition, blob snapshots, checkpoints, and package rebuild |
| `kn.domains.space.books` | The space domain's prefetched package adapter entry point |

## Owner-approved local reference source

The owner enabled one whole-scan package for manual private local use, with a 3,650-day raw
retention period, forbidden raw redistribution, and export audience `none`. The profile,
catalogue decision, and evidence are under `$DATA_DIR/book-import/0079-approval/`. The private
checkout copy uses a dedicated local PostgreSQL database and archive. With the default
`DATA_DIR`, run from the project root:

```bash
bash .data/book-import/0079-approval/kn-local.sh source status local-sources/new-smad.yaml
```

That deployment holds a schema `2.0.0` package and runs its own checkout at `dfa6255`, which reads
it. Moving it to the current reader needs a `3.0.0` package from its recovery run, an updated
profile, and the owner's enabled decision for that profile.

The [approval record](../records/0079-book-sources-approve-book-source.md) records the enabled
whole-scan import, archive verification, and unchanged retry.

## Verification

- `tests/books/` builds the fixture package from the pinned `book_ocr.testing` release on the CPU
  and checks evidence, classification, rights, idempotency in directory and rebuilt-ZIP form, the
  refusals above, the configuration admission, and the command surface.
- `tests/books/test_locator_hazards.py`, `test_package_hazards.py`, `test_quality_report.py`, and
  `test_archive_hazards.py` cover overlapping marker blocks and non-integer offsets. They also cover
  unlocatable documents, other books' metadata, and missing manifest fields. Vocabulary changes,
  concurrent imports, and per-page quality complete the set.
- `tests/books/test_release_pins.py` compares every pin and key format with the installed release and
  plants members of another book. `tests/books/test_publication_history.py` plants unsound histories,
  descriptors, documents, and packages of other releases.
- `tests/books/test_archive_load.py` runs the CLI against disposable PostgreSQL. It compares
  retained members, evidence IDs, review items, and proposal keys after replay and rebuild.
  It also tests invalid packages, blob tampering, configuration changes, and retry.
- `tests/books/test_withdrawal.py` withdraws and purges a book with open and decided items, also when
  a sweep stopped, and compares the items and decisions with those after two rebuilds.
- `tests/engine/test_package_files.py` checks the reader against hostile archives and links.
- `tests/books/test_export_rights.py` runs the shared book-rights fixture through the export
  filters, canonical selection, the lineage view, and the reviewed SKOS export.
- `tests/books/test_scan_condition.py` checks repeated pages and gaps. The
  [key registry](data-contracts/keys.md#key-registry) pins the manifest published by book-ocr 3.1.0
  independently of the package schema version.

## Known limitations

Each entry names the open task that owns it.

- The Obsidian export (`obsidian-export-core`) and the analytics marts (`space-analytics-marts`) do
  not exist yet. Interchange packages pass the shared rights fixture. Each later export has to pass
  it in its own suite.

## Boundaries

KN intends these. It refuses or reports the case, or the entry states a cost or a fact of the
environment.

- Book packages use local locations.
- A capture of another package version stops `kn source replay` and `kn db rebuild` with
  `package_projection`, because no code reads an earlier format. The
  [owner-approved source](#owner-approved-local-reference-source) is such a capture and stays with
  its own checkout.
- A development rebuild reprojects every retained capture with the current code and reviewed
  vocabulary, as for every source. After a vocabulary change, an older capture's rebuilt
  reconciliation can classify a row differently from its live run. Its evidence IDs and proposal
  keys stay the same. This reopens if a review decision comes to depend on a reconciliation status.
- A change to the importer digest archives the same book again as a new capture with its own
  evidence rows. A configuration change does the same.
  The whole recovered book adds 12,932 evidence rows per capture.
- Two asserted graph edges with the same subject, relation, and object refuse the package as
  `duplicate_proposal`. The pinned graph contract does not forbid them, but no fixture or recovered
  book has one.
- The reader holds the package in memory. The whole recovered book (an 80 MiB ZIP with 3,435
  members) peaked at 410 MiB resident during `kn source run` and 415 MiB during a rebuild. A
  staged import of a later `3.0.0` package of the same book peaked at 479 MiB.
- Exports read a book's rights from its enabled profile. A book whose profile an export does not
  load is withheld, not shown.
- Printed cross-references (`references.json`) stay in the package and are not imported.
- Locators are text in the existing `page` locator kind; no locator contract change was needed.
