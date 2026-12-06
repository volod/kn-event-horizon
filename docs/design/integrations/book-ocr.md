# book-ocr Integration Design

This page details the [book sources](../spec.md#book-sources) capability. It builds on the
[ingestion engine](../spec.md#ingestion-engine) prefetched datasets, the
[ontology and taxonomy](../spec.md#ontology-and-taxonomy) reviewed import, the
[evidence model](../spec.md#evidence-model), and [source safety and data
rights](../spec.md#source-safety-and-data-rights). The producer side is book-ocr's
[KN Event Horizon integration design](https://github.com/volod/book-ocr/blob/main/docs/design/kn-event-horizon.md).

## Boundary between the projects

book-ocr owns recovery, the package format, its JSON Schemas, and the synthetic fixture package in
`book_ocr.testing.knowledge_package`. KN owns the source configuration, the package profile, the
import, reconciliation, rights, and acceptance. KN pins a tagged book-ocr release in its `dev`
extra only for the fixture; the `kn` runtime never imports `book_ocr`. Neither CI reads the other's
checkout, and no book content is committed to either repository.

| Release | Pinned by | Package contract | Schema digest |
| --- | --- | --- | --- |
| `v1.0.0rc1` | `pyproject.toml` (`[tool.uv.sources]` git tag) | `book-ocr.knowledge-package` `1.0.0` | `68d450461a469517eaa329cd85e53360f70bd2c7d93ce916a9c7050398954f9b` |

`kn.books.contract.PINNED_CONTRACTS` holds every member contract digest of that release. A new
package version or a changed digest is refused until KN reviews it, which reopens the consumer
acceptance on both sides.

## Package members and KN targets

| Member | KN target | Rule |
| --- | --- | --- |
| `manifest.json` | Snapshot identity and package profile | Kind, schema, version, and pinned digests checked; every other member listed with SHA-256 and size; the class is one of `local-only`, `redistributable` |
| `corpus/<doc>.md` with `.citations.json` | Evidence rows | `locator_kind: page`, locator `page=<n>;chars=<start>-<end>;doc=<doc-id>`, origin `urn:sha256:<book>`, fetch and record time = capture time, contract digest = `llb.pdf-citations`; spans split around markers, and an undeclared marker refuses the package |
| `corpus/<doc>.md.metadata.json` | Rights check | Records the manifest's class |
| `corpus/<doc>.md.references.json` | Kept in the archived package | Printed cross-references; not imported yet |
| `ontology/ontology.json` | Concept scheme proposal | Namespace `<domain>.book_<first 16 hex of the book digest>`, origin `native`, `unverified`; concepts and open proposals classified |
| `ontology/book.ttl` | Consistency check | One scheme with the class as `dcterms:accessRights`; its concepts equal the record's concepts and typed terms |
| `ontology/mappings.json` | Mapping candidates | Never accepted on import |
| `ontology/graph.json` | Typed terms and relation candidates | `entity` nodes are identity questions; only `asserted` edges become reported relation candidates |
| `review/summary.json` | Import quality result | Queue entries and open markers per page, checked against the corpus markers |
| Scan-condition record (planned in book-ocr's `book-package-scan-defects`) | Evidence links and import quality result | A repeated page's evidence names its first copy and is not counted twice; missing printed pages and chapters are reported; owned by `book-package-scan-condition` |

## Classification

| Row | `accepted` | `duplicate` | `needs_mapping` | `rejected` |
| --- | --- | --- | --- | --- |
| Concept | Resolvable evidence, new label | Label repeats a concept of the book scheme | Label or alias equals a reviewed KN concept in the source's domain | Label holds a marker, or no evidence resolves |
| Typed term | - | - | Always: KN identity matching decides | Marker label or no evidence |
| Open proposal | - | - | The book left it open (ambiguous or ungrounded) | Its text holds an unresolved span |
| Mapping | Never | Same concept, scheme, reference, and kind | Candidate awaiting review | Its concept is rejected or its scheme is absent |
| Relation | Never | - | Reported assertion awaiting review | An endpoint is rejected or no evidence resolves |

## Rights

| Declared class | Allowed export policy | Raw redistribution | Export audience |
| --- | --- | --- | --- |
| `local-only` | `forbidden`, or `owner_private` with the owner's approval reference | `forbidden` | none, or the owner only |
| `redistributable` | KN's reviewed policy | Within that policy | Shared only when the policy is `permitted` |

`rights.licence` in the configuration must equal the declared class. A package that records
another class on any member is refused.

## Archive and replay

The [book source runner](../../impl/current/book-sources.md#run-and-replay-an-enabled-book-source)
uses a local prefetched package adapter. The raw archive stores a ZIP of the verified members,
with the replay options in its comment. KN links each evidence row to the blob's capture.
Proposal keys identify rows within that capture. Each reported relation opens a workflow item
whose candidate points to its proposal key. The reconciliation remains input to vocabulary
review.

## Dependency order

```text
book-ocr v1.0.0rc1 (fixture, schema)  -> KN dev pin and staged import (available)
KN shared package runner (available)  -> book-package-archive-load
                                      -> book-export-exclusion
book-ocr v1.0.0 (final)               -> book-ocr-release-repin
book-ocr book-package-scan-defects    -> book-package-scan-condition (package schema change)
approve-book-source (owner)           -> a real book enabled
book-ocr book-kn-consumer-acceptance  <- a committed KN revision with the staged import and the pin
```

book-ocr's Stage 3 evaluation counts the staged import as its consumer check. The engine path
and the export-time checks are KN's own work and do not gate a book-ocr release.

## What would change this design

A KN decision to run recovery in-process would replace the package with book-ocr's mounted
command. A package schema change reopens the consumer acceptance on both sides. A KN evidence
contract that could not hold a page-and-span locator would block evidence import.
