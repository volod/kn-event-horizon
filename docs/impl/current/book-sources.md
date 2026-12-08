# Book Sources

KN verifies an owner-supplied [book-ocr](https://github.com/volod/book-ocr) knowledge package and
stages it for review with page-and-span evidence for every document and a reconciliation report
that classifies every proposed concept, typed term, open proposal, mapping, and relation. The
contract is in the [book-ocr integration design](../../design/integrations/book-ocr.md).

KN reads schema `2.0.0` from book-ocr `v1.0.0`. Use the current
[book source template](../../guide/templates/book-source.yaml) to pin its schema fingerprint.
Re-publish candidate packages from their recovery runs before importing them with the new profile.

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
rebuilt ZIP under the same configuration and code gives `not_modified` with the same checkpoint.

An applied snapshot writes page-and-span evidence with the raw capture's fetch and record IDs,
the book's recorded capture time, and the citation contract digest. The operator queue lists
reported relations as open `relation_candidate` items. The candidates name proposal keys in
`$DATA_DIR/book-import/<domain>/<source-slug>/<archive-run-id>/reconciliation.json`.
That report also contains the native, unverified scheme, classified rows, their evidence IDs,
rights, and package quality. Use the reconciliation as input to vocabulary review.

Replay reads retained archive bytes with no local package or raw index dependency. A development
rebuild restores retained package snapshots in capture order, before replaying verification.
The same capture reproduces the evidence IDs and proposal keys. A corrupted blob fails with
`E_RAW_ARCHIVE`. An invalid live package returns `E_PACKAGE` with a reason and member. Rerun
the same profile and code to recover a committed capture after an interrupted load.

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
| `import.json` | Import key, snapshot identity, manifest SHA-256, code digest, source and package summary, rights, scheme row, document and evidence counts, row counts by kind and status, and the quality result |
| `evidence.json` | One `kn.evidence.model.Evidence` row per resolvable span, with its deterministic `evidence_id` |
| `reconciliation.json` | The scheme row and every classified row with its reason, KN term ID, resolved locators, and refused locators |

The import key is the digest of the snapshot identity, the configuration digest, and the code
digest of `kn.books` and `kn.engine.packages`. A repeated import with the same key reports
`not_modified` and writes nothing; a changed configuration or importer imports beside it. The
directory is written under a staging name and renamed, so an interrupted import leaves nothing.
Nothing is written to the database or to reviewed seeds.

Errors: `E_SOURCE_CONFIG` for a configuration that is not an enabled book profile (rules
`enabledState`, `unsupportedProfile`, `parserUnavailable`), and `E_PACKAGE` with a `reason` and
`member` for a refused package:

| Reason | Cause |
| --- | --- |
| `package_location`, `package_link`, `special_file`, `package_changed` | Invalid location, link, special file, or file size changed during reading |
| `unsafe_path`, `directory_entry`, `duplicate_name`, `encrypted_member` | Hostile ZIP entries |
| `archive_size`, `unpacked_size`, `too_many_files`, `archive_invalid` | Declared limits and broken archives |
| `missing_member`, `unlisted_member`, `member_digest`, `member_role` | The manifest disagrees with the files |
| `package_version`, `contract_drift`, `unknown_licence`, `source_digest` | A package KN has not reviewed |
| `member_licence`, `source_mismatch`, `licence_mismatch`, `rights_exceed_licence` | Class and rights disagree |
| `missing_citations`, `citation_document`, `citation_page`, `citation_span`, `citation_marker`, `undeclared_marker` | Citation sidecars that cannot back a locator |
| `skos_mismatch`, `member_json`, `member_encoding`, `member_shape` | Members that do not parse or disagree with each other |

## Scan condition and evidence

Both import paths read the scan-condition record and report its counts and per-page defects.
The `duplicate_pages` rows name the first PDF page and list its page-and-span evidence
locators. Repeated pages yield no additional evidence records. An ontology citation on a
repeated page can resolve to the same offsets in a uniquely matching first-copy block.
An unavailable or ambiguous first-copy block leaves that citation refused.

The report lists missing printed ranges and the chapters in those gaps. A scan-condition
member is required, even for a clean scan. KN refuses a record for a different source or page
count, an out-of-range page, or a broken first-copy link before staging the package.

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
and an export that knows no book to release none. The Obsidian export, interchange packages, and
analytics marts do not exist yet; their plan tasks and audits rerun this fixture.

## Modules

| Module | Role |
| --- | --- |
| `kn.engine.packages.files` | Dataset-neutral directory and ZIP reader with limits, and the snapshot identity; SATCOM uses the same identity |
| `kn.books.contract` | Pinned contract digests, fixed members, classes, and the marker token |
| `kn.books.profile` | Book source admission on top of `load_runtime_config` |
| `kn.books.package` | Manifest, member, digest, role, contract, and class checks |
| `kn.books.scan_condition` | Scan-condition verification and first-copy links |
| `kn.books.locators` | Citation index, evidence spans split around markers, and first-copy span resolution |
| `kn.books.schemes` | Classification and the SKOS consistency check |
| `kn.books.rights` | Class-to-policy binding, the export audience, reader audiences, and export filters |
| `kn.books.importer` | The staged import and `not_modified` |
| `kn.books.archive_load` | Evidence store writes, relation review items, and archive-keyed reconciliation |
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

The [approval record](../records/0079-book-sources-approve-book-source.md) records the enabled
whole-scan import, archive verification, and unchanged retry.

## Verification

- `tests/books/` builds the fixture package from the pinned `book_ocr.testing` release on the CPU
  and checks evidence, classification, rights, idempotency in directory and rebuilt-ZIP form, the
  refusals above, the configuration admission, and the command surface.
- `tests/books/test_archive_load.py` runs the CLI against disposable PostgreSQL. It compares
  retained members, evidence IDs, review items, and proposal keys after replay and rebuild.
  It also tests invalid packages, blob tampering, configuration changes, and retry.
- `tests/engine/test_package_files.py` checks the reader against hostile archives and links.
- `tests/books/test_export_rights.py` runs the shared book-rights fixture through the export
  filters, canonical selection, the lineage view, and the reviewed SKOS export. The
  [export exclusion record](../records/0080-book-sources-book-export-exclusion.md) holds the
  acceptance evidence.
- The [archive-load record](../records/0067-book-sources-book-package-archive-load.md)
  records the archive and rebuild checks after the shared-engine audit.
- The [release re-pin](../records/0077-book-sources-book-ocr-release-repin.md) records the
  staged fixture and six-page pilot. The [scan-condition record](../records/0078-book-sources-book-package-scan-condition.md)
  records the repeated-page, gap, and replay checks.

## Known limitations

- Book packages use local locations.
- The Obsidian export, interchange packages, and analytics marts do not exist yet. The exclusion
  is proven on today's rights-filtered paths and must pass again in each export's own suite.
- Exports read a book's rights from its enabled profile. A book whose profile an export does not
  load is withheld, not shown.
- Printed cross-references (`references.json`) stay in the package and are not imported.
- Locators are text in the existing `page` locator kind; no locator contract change was needed.
