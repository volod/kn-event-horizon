# Approve local book source

## Work contract

```markdown
#### approve-book-source

A real book is the owner's material under the owner's rights. Only the owner can review those
rights and enable its source.

- Serves: `book-sources` -- [Book sources](../design/spec.md#book-sources)
- Lane: HUMAN
- Agent status: HUMAN-GATED
- Dependencies: Agent support: a book source configuration from the
  [template](../guide/templates/book-source.yaml), the staged import report, and its enablement
  evidence. Keep the private files untracked and use a checkout-relative profile for enablement.
  Human step that gates completion:
  the owner records the rights review, the declared class, and the enabled decision.
- User-visible outcome: An enabled book source whose rights review names its class and export
  policy.
- Scope boundary: One decision per book. No book content in the repository.
- Data and artifact paths: The owner's private configuration directory and
  `$DATA_DIR/book-import/`.
- Execution path: The agent prepares the configuration and import report; the owner reviews and
  enables.
- Human step: Review the rights and approve the source.
- Acceptance gates: The enabled configuration validates, its class equals the package's, and a
  `local-only` book has no export audience.
- Documentation target: [Book sources](current/book-sources.md).
```

## Implementation and decisions

On 2026-12-07 the owner confirmed the rights review and approved private local processing and
retention. The approval is recorded as `approve-book-source-0079` under the `source-owner` role.
The profile uses manual runs, the reviewed 3,650-day raw retention period, forbidden raw
redistribution, and package class `local-only` with export policy `forbidden`.

The private deployment is under `$DATA_DIR/book-import/0079-approval/`. Its checkout copy was
exported from `dfa6255` and contains the reviewed `local-sources/new-smad.yaml`, private rights
dossier and passing fixture report. The copied space lifecycle registry records investigating,
approved, and enabled decisions. `kn-local.sh` selects that checkout, the dedicated local
PostgreSQL database, the private raw archive, and the verified full ZIP. This keeps the book
and its approval out of the default catalogue and shared repository.

For full recognition, book-ocr's handbook samples select
`samples/aerospace-engineering/provisional-mineru-standard.yaml` for this scan.

## Acceptance evidence

Status: accepted on 2026-12-07.

- `pdfinfo` reported 1,067 pages. The scan's SHA-256 matches the six-page pilot recorded in
  [release re-pin record 0077](0077-book-sources-book-ocr-release-repin.md#acceptance-evidence).
- The release pilot's staged report is retained locally. Its ZIP was unavailable, so book-ocr
  `1.0.0` regenerated the same six PDF pages (18, 131, 258, 768, 963, and 1006) with its local
  hybrid Tesseract profile. All 30 recovery stages completed. `book-ocr validate-package`
  passed for the new `local-only` ZIP.
- `kn --json source validate .data/book-import/0079-approval/new-smad.yaml` reported a valid
  candidate. KN's pinned package reader verified all 55 files including the manifest. Its rights
  check returned export policy `forbidden` and audience `none`. The candidate preflight found
  12 documents with evidence, 572 evidence spans, and 466 open OCR review entries. The private
  `preflight.json` records the snapshot identity, scan condition, and quality counts.
- `pytest tests/books tests/sources/test_config_enablement.py -m 'not integration and not heavy'`
  passed 85 cases and deselected four PostgreSQL cases. The private `fixtures.xml` records the
  passing cases.
- `make ci` passed 1,703 tests and deselected 234 integration and heavy cases. `make lint-md`
  passed.
- After installing the isolated `book-mineru` 4.2.3 environment and standard weights, the
  selected MinerU profile's preflight passed. It selected all 1,067 image-only pages in 43
  batches on the GeForce RTX 5050 Laptop GPU (8,151 MiB). Full recovery run `c035af4efbe2`
  used the model hub offline. All 6,402 stages completed in 3 h 33 min 30 s, with no failures or
  blocked pages. The private `mineru-recovery.log` and `mineru-stage-check.json` hold the run
  receipt and ledger totals.
- `book-ocr validate-package` passed for `full-knowledge-package.zip`. KN verified the scan hash,
  all 3,435 files including the manifest, the matching class, and export audience `none`.
  Its candidate preflight indexed 857 documents and 12,932 evidence spans on 1,011 PDF pages
  in 2.81 s at about 375 MiB peak RSS. All 42 documents without independent evidence contain
  only repeated-page blocks. Scan condition identifies 56 repeats and a gap in the printed
  folios. The private `full-verification.json` and `full-evidence-counts.json` hold the results.
- `kn --json source validate local-sources/new-smad.yaml` validated the enabled profile. Its
  staged `kn book import` receipt records 857 documents, 12,932 evidence spans, `local-only`,
  and export audience `none`. The identical repeat returned `not_modified`.
- `kn --json db upgrade` deployed the reviewed lifecycle decision. `kn --json source list`
  returned the matching enabled decision, approver, reference, and checkout-relative profile.
  A read-only check found one source entry in the dedicated catalogue and zero in the default
  catalogue. Only the local PostgreSQL administrator had login access to the dedicated database.
- The first `kn --json source run` loaded 857 documents and 12,932 evidence rows and opened
  81 review items, with zero requests, claims, rejects, or quarantines. The reconciliation
  records audience `none`. The retained capture is `urn:uuid:1c0ff060-b995-5fc0-a79b-1e8bbfe51d63`
  under run `12bd1451-4a1c-477b-9a43-6deafbbd1fb8`. `kn --json raw verify` verified the capture,
  whose metadata records `local-only` access and 3,650 days of retention. The repeat returned
  `not_modified` at the same checkpoint and source status reported fresh.
- `pytest tests/books/test_archive_load.py` passed all four PostgreSQL cases. The private
  `archive-fixtures.xml` records the results.

## Handoff

The forward plan moved from 101 tasks (89 agent, 12 human) to 100 tasks (89 agent, 11 human).
`book-sources` remains planned for `book-export-exclusion` and its implementation audit. The
whole-book acceptance evidence is available to that audit.
