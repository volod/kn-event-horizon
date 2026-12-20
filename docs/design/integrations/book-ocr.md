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
| `v1.0.0` (`a245dc9`) | `pyproject.toml`, `uv.lock` | `book-ocr.knowledge-package` `2.0.0` | `b707afb6c51e4cd6033e44ed0cc0d5533b43dafd97686fa5f681d8a73bb14771` |

`kn.books.contract.PINNED_CONTRACTS` holds every member contract digest of that release. A new
package version or a changed digest is refused until KN reviews it, which reopens the consumer
acceptance on both sides. The runtime reads the `kn-ontology.*` members by schema identity
and resolves their tagged page locators against the package citation sidecars. Re-publish
earlier packages and update the source profile to the current contract and fingerprint.
[Published contract digests](https://github.com/volod/book-ocr/blob/v1.0.0/docs/releases/1.0.0.md#contracts-a-consumer-pins)

## Package members and KN targets

| Member | KN target | Rule |
| --- | --- | --- |
| `manifest.json` | Snapshot identity and package profile | Kind, schema, version, and pinned digests checked; every other member listed with SHA-256 and size; the class is one of `local-only`, `redistributable` |
| `corpus/<doc>.md` with `.citations.json` | Evidence rows | `locator_kind: page`, locator `page=<n>;chars=<start>-<end>;doc=<doc-id>`, origin `urn:sha256:<book>`, fetch and record time = capture time, contract digest = `llb.pdf-citations`; spans split around markers, and an undeclared marker refuses the package |
| `corpus/<doc>.md.metadata.json` | Rights check | Records the manifest's class and names the manifest's book |
| `corpus/<doc>.md.references.json` | Kept in the archived package | Printed cross-references; not imported yet |
| `ontology/ontology.json` | Concept scheme proposal | Namespace `<domain>.book_<first 16 hex of the book digest>`, origin `native`, `unverified`; concepts and open proposals classified |
| `ontology/book.ttl` | Consistency check | One scheme with the class as `dcterms:accessRights`; its concepts equal the record's concepts and typed terms |
| `ontology/mappings.json` | Mapping candidates | Never accepted on import |
| `ontology/graph.json` | Typed terms and relation candidates | `entity` nodes are identity questions; only `asserted` edges become reported relation candidates |
| `review/summary.json` | Import quality result | Queue entries and open markers per page, checked against the corpus markers |
| `corpus/scan-condition-<source-sha256>.json` | First-copy links and import quality | One record matching the manifest source and page count. The report lists repeated pages, first-copy locators, missing printed pages and chapters, and other defects. |

This table describes package schema `2.0.0`. With book-ocr `3.0.0`, the
[identifier design](../identifiers.md) changes three things:

- the `doc=` locator carries the `book` document key, without the `.md` suffix;
- the scheme namespace uses a registered key of the source in place of the 16-digit checksum
  prefix;
- `ontology/book.ttl` names concepts by key.

`compact-key-adoption` migrates stored book identifiers through the kn-ontology and book-ocr
migration tools.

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

The published `v1.0.0` package feeds staged import and the shared prefetched archive path.
[Release re-pin](../../impl/records/0077-book-sources-book-ocr-release-repin.md)
[Scan-condition acceptance](../../impl/records/0078-book-sources-book-package-scan-condition.md)

The owner enabled a real book in
[record 0079](../../impl/records/0079-book-sources-approve-book-source.md), and the
[export exclusion](../../impl/current/book-sources.md#export-exclusion) holds every KN export to
the book's current export audience. The
[implementation audit](../../impl/records/0081-book-sources-book-sources-implementation-audit.md)
closed the group without a package contract change. The staged import supplies book-ocr's Stage 3
consumer evidence. The optional book extensions remain in the [plan](../../impl/plan.md).

## What would change this design

A KN decision to run recovery in-process would replace the package with book-ocr's mounted
command. A package schema change reopens the consumer acceptance on both sides. A KN evidence
contract that could not hold a page-and-span locator would block evidence import.
