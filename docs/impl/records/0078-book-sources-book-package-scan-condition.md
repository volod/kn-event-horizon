# 0078 -- book-package-scan-condition

## Work contract

````markdown
#### book-package-scan-condition

A scan can hold pages twice and lack others. The target book's scan repeats 56 pages, so one
printed passage would become two evidence rows that count as independent support, and a citation
to a printed page the scan lacks finds nothing with no record of why. book-ocr marks these
defects in its vault and will carry them in the package as one scan-condition record
([book-ocr `book-package-scan-defects`](https://github.com/volod/book-ocr/blob/main/docs/impl/plan.md#book-package-scan-defects)).

- Serves: `book-sources` -- [Book sources](../design/spec.md#book-sources)
- Agent status: CLEAR
- Requires: `book-package-archive-load`
- Dependencies: The book-ocr release whose package schema carries the scan-condition record of
  the book-ocr plan task
  [`book-package-scan-defects`](https://github.com/volod/book-ocr/blob/main/docs/impl/plan.md#book-package-scan-defects).
  Its schema change reopens the consumer acceptance in both repositories.
- User-visible outcome: A page the scan repeats adds no second piece of independent evidence: its
  evidence names the first copy. The import report lists the printed pages and chapters the
  scan lacks and each page's recorded defect.
- Scope boundary: Verifying and reading the record, linking a repeated page's evidence to its
  first copy, the import report, and the integration design's member table. The archive keeps
  the package as published, and book-ocr's detectors stay book-ocr's.
- Data and artifact paths: `src/kn/books/`, `tests/books/`,
  `docs/design/integrations/book-ocr.md`.
- Execution path: Pin the book-ocr fixture that carries the record, then import it with its
  planted repeated run and folio gap.
- Acceptance gates: Each repeated page's evidence names its first copy and is not counted twice;
  the report names the gap's printed range and its contents chapter; a record naming a page
  outside the manifest's page count refuses the package; replay reproduces every evidence ID.
  `make ci` passes.
- Documentation target: [Book sources](current/book-sources.md).
````

## Implementation

Both the staged and archive readers require the package's scan-condition member, verify its
source digest and page count, and refuse out-of-range PDF coordinates and invalid first-copy
links. Independent evidence comes from the first copies. For a repeated-page ontology citation,
KN uses the corresponding span only when the first-page block text matches uniquely. The
quality report carries each repeated page, the first-copy evidence locators, and the missing
printed page and chapter records. The archive preserves the producer's original members.

## Acceptance evidence

On 2026-12-07, `tests/books/test_scan_condition.py` reproduced the missing report and then
passed against the sixteen-page release fixture. PDF pages 7-11 link to first copies 2-6,
with zero additional evidence from the repeats. The report names the missing printed pages
6-8 and chapter 3. The test refuses a missing record and both a primary and a linked PDF page
beyond the manifest page count. A repeat returns `not_modified`.

The PostgreSQL `test_scan_condition_survives_archive_replay` passed. A development rebuild
reproduced the evidence IDs, review rows, and reconciliation bytes. Any independent evidence
on the five repeated pages or a changed ID after rebuild would fail these checks.

## Handoff

The preceding archive acceptance is recorded in [record 0067](0067-book-sources-book-package-archive-load.md).
The re-pin and plan transition are in [record 0077](0077-book-sources-book-ocr-release-repin.md).
