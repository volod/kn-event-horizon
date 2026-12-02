# Book Sources

KN verifies an owner-supplied [book-ocr](https://github.com/volod/book-ocr) knowledge package and
stages its reviewed import: page-and-span evidence for every document and a reconciliation report
that classifies every proposed concept, typed term, open proposal, mapping, and relation. The
contract is in the [book-ocr integration design](../../design/integrations/book-ocr.md).

## Import a book package

```bash
kn --json book import PACKAGE.zip --source BOOK-SOURCE.yaml [--data-dir DATA_DIR]
```

`PACKAGE` is the package directory or its ZIP. `BOOK-SOURCE.yaml` is an enabled `bulk_file`
source built from the [book source template](../../guide/templates/book-source.yaml), with its
rights review and the enablement evidence that `kn source run` requires. Keep a real book's
configuration outside the repository.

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
| `package_location`, `package_link`, `special_file` | Not a directory or ZIP, or a link or special file in it |
| `unsafe_path`, `directory_entry`, `duplicate_name`, `encrypted_member` | Hostile ZIP entries |
| `archive_size`, `unpacked_size`, `too_many_files`, `archive_invalid` | Declared limits and broken archives |
| `missing_member`, `unlisted_member`, `member_digest`, `member_role` | The manifest disagrees with the files |
| `package_version`, `contract_drift`, `unknown_licence`, `source_digest` | A package KN has not reviewed |
| `member_licence`, `source_mismatch`, `licence_mismatch`, `rights_exceed_licence` | Class and rights disagree |
| `missing_citations`, `citation_document`, `citation_page`, `citation_span`, `citation_marker`, `undeclared_marker` | Citation sidecars that cannot back a locator |
| `skos_mismatch`, `member_json`, `member_encoding`, `member_shape` | Members that do not parse or disagree with each other |

## Modules

| Module | Role |
| --- | --- |
| `kn.engine.packages.files` | Dataset-neutral directory and ZIP reader with limits, and the snapshot identity; SATCOM uses the same identity |
| `kn.books.contract` | Pinned contract digests, fixed members, classes, and the marker token |
| `kn.books.profile` | Book source admission on top of `load_runtime_config` |
| `kn.books.package` | Manifest, member, digest, role, contract, and class checks |
| `kn.books.locators` | Citation index, evidence spans split around markers, and span resolution |
| `kn.books.schemes` | Classification and the SKOS consistency check |
| `kn.books.rights` | Class-to-policy binding and the export audience |
| `kn.books.importer` | The staged import and `not_modified` |
| `kn.domains.space.books` | The space domain's parser entry point, the shared reader |

## Verification

- `tests/books/` builds the fixture package from the pinned `book_ocr.testing` release on the CPU
  and checks evidence, classification, rights, idempotency in directory and rebuilt-ZIP form, the
  refusals above, the configuration admission, and the command surface.
- `tests/engine/test_package_files.py` checks the reader against hostile archives and links.

## Known limitations

- The import is staged under `DATA_DIR`. Archiving the package as a blob snapshot, loading the
  evidence and relation candidates into the evidence store, and replay belong to
  `book-package-archive-load`, after `prefetched-dataset-method`.
- KN's export paths do not exist yet, so the `local-only` exclusion is checked at import as the
  export audience; the export-time check is `book-export-exclusion`.
- Printed cross-references (`references.json`) stay in the package and are not imported.
- Locators are text in the existing `page` locator kind; no locator contract change was needed.
