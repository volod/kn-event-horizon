# Book package archive load

## Work contract

```markdown
#### book-package-archive-load

A book package is verified and staged for review under `DATA_DIR`, but it never enters the raw
archive or the evidence store, so a rebuild cannot reproduce it and no claim can cite its spans.

- Serves: `book-sources` -- [Book sources](../design/spec.md#book-sources)
- Agent status: CLEAR
- Requires: `ingestion-engine-implementation-audit`
- Dependencies: The [staged book import](current/book-sources.md) and the
  `prefetched-dataset-method` package path and location variable; the pinned book-ocr fixture
  package in the `dev` extra.
- User-visible outcome: `kn source run` of an enabled book source reads the package from its
  location variable, archives it as one blob snapshot, writes the page-and-span evidence rows
  through the evidence store, opens each reported relation as an unreviewed review item, and
  stages the scheme proposals for the reviewed vocabulary import. Replay from the archive gives
  the same evidence IDs and proposal keys.
- Scope boundary: The book source through the shared prefetched path, its archive placement, the
  evidence writes, the relation review items, and replay. No canonical fact, no reviewed seed
  write, no claim extraction from book text, and no book-specific branch in engine code.
- Data and artifact paths: `src/kn/books/`, `src/kn/engine/`, `tests/books/`, `tests/engine/`.
- Execution path: Fixture-first with the pinned `book_ocr.testing` package: run, repeat, replay
  from the archive, and rebuild.
- Acceptance gates: The fixture run commits one blob snapshot and its evidence rows; a repeat is
  `not_modified`; replay and rebuild reproduce every evidence ID and proposal key; a tampered
  archive and a package with a missing or unlisted member are refused. `make ci` passes.
- Documentation target: [Book sources](current/book-sources.md).
```

## Implementation and decisions

- The shared local-package runner resolves the configured directory or ZIP, verifies the
  projection before archive commit, and uses the ingestion engine's attempt, lock, loaded batch,
  and checkpoint interfaces. The canonical member digest makes rebuilt ZIPs equivalent to directories.
- The blob preserves every member byte. Its versioned ZIP comment carries the installed adapter
  entry point, member limits and digest, and the minimal reviewed projection options. A rebuild
  reads retained packages directly from the archive before verification replay. The local package
  path, ledger, and acquisition environment variables are unnecessary during replay.
- The book adapter writes archive-linked evidence and workflow review items through the evidence
  store. The reconciliation stages a native, unverified scheme and capture-scoped proposal keys
  linked to the evidence. The evidence and workflow projections commit with the checkpoint.
- The existing staged import uses the same member checks, rights rules, citation locators, and
  classification. Its report format and `kn book import` command are preserved.

| Finding | Severity | Evidence, consumer, owner, and disposition |
| --- | --- | --- |
| BPA-01 | Major | The first `source replay` failed with `package_capture` because the reader expected the WARC resource kind for a blob. Fixed in the package reader. The source CLI fixture exercises both replay and rebuild. |
| BPA-02 | Major | A reconciliation write error after archive commit could leave the next run to archive the same input again. Fixed in the package runner by leaving the rolled-back load attempt resumable. The fixture removes access to the original input and verifies the retry loads the original capture. |
| BPA-03 | Minor | Retaining the fixture under the checkout made the test profile's relative verification paths resolve from the actual checkout. Fixed in the book fixture harness by using a synthetic checkout root consistently. |

## Acceptance evidence

Accepted after the [shared-engine audit](0076-ingestion-engine-ingestion-engine-implementation-audit.md).
The book archive suite passed on PostgreSQL with the released package, including retained
member bytes, replay, rebuild, package refusals, and report retry.

| Check | Result |
| --- | --- |
| `pytest tests/books/test_archive_load.py` with local PostgreSQL | 3 passed. One blob with every original member, 5 documents, 53 evidence rows, 7 open relation items, 56 classified proposal keys, and zero claims, canonical facts, or relation assertions. Directory and rebuilt ZIP repeats are `not_modified`. |
| Offline source replay and development rebuild | Exact evidence and review rows, plus a byte-identical reconciliation, with the package location unavailable and the index disabled. Tampering fails and the rebuild preserves the prior database. |
| Rejections and recovery | Missing and unlisted members leave no blobs or projected rows. An interrupted report write resumes from one committed blob. A reviewed configuration change advances to a second capture; the rebuild restores both. |
| `pytest tests/books tests/engine/test_package_files.py tests/engine/test_snapshot.py tests/integration/test_rebuild_cli.py` with local PostgreSQL | 50 passed in the broader regression run. |
| `pytest tests/engine/test_package_files.py` | 12 passed, including a file that grows between the size check and the read. |
| `make ci` | Passed with 1,620 tests and 205 local-only tests deselected. The package reader test added after CI collection passed in its targeted suite above. |
| `make lint-md`, `make lint-doc-links`, `make lint-spec-plan` | Passed. |

Fixture evidence is under `$DATA_DIR/book-import/0067-acceptance/`, including JUnit XML.
The PostgreSQL service became healthy. The default database upgrade in `make db-up` returned
`E_INPUT`. The acceptance tests rebuilt their own disposable databases successfully.

## Handoff

The plan stays at 113 tasks, with 100 agent tasks and 13 human tasks. The `book-sources` capability
has a local archive load. Its status remains planned while export exclusion, the final book-ocr pin,
and the group audit are open. Rerun the book fixture after `ingestion-engine-implementation-audit`
to verify that the local package runner and rebuild hook converge with the shared dataset path.

On 2026-12-07 the release re-pin reran `tests/books/test_archive_load.py` with PostgreSQL.
The four cases passed, including the scan-condition fixture's archive and rebuild. The book
adapter used the shared package location, batch, checkpoint, and rebuild paths. The archive
task can leave the plan. Export exclusion and the book-sources audit remain open.
[Release re-pin](0077-book-sources-book-ocr-release-repin.md)
