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
| `v3.1.0` (`9778c6b`) | `pyproject.toml`, `uv.lock` | `book-ocr.knowledge-package` `3.0.0` | `701576427ccd1c9676c6818189206ddd14e693123fc8e749ae432d28ee5aaef4` |

`kn.books.contract.PINNED_CONTRACTS` holds every member contract digest of that release, and
`KEY_REGISTRY_SHA256` the digest of the kind registry its keys were derived under, which is the
SHA-256 of the release's
[key registry manifest](https://github.com/volod/book-ocr/blob/v3.1.0/registry/key-registry.json).
Release `3.1.0` changed none of these digests, so KN reads packages of `3.0.0` and `3.1.0` alike.

A new package version or a changed digest is refused until KN reviews it, which reopens the consumer
acceptance on both sides. KN reads that one version: book-ocr ships no migration tool and no reader
of an earlier package, so the owner writes an earlier package again from its recovery run. The
runtime reads the `kn-ontology.*` members by schema identity and resolves their tagged page locators
against the package citation sidecars. Update the source profile to the current contract and
fingerprint with the package.
[Published contract digests](https://github.com/volod/book-ocr/blob/v3.1.0/docs/releases/3.0.0.md#contracts-a-consumer-pins)

## Keys and publication history

Every identifier in a package is a key of the [shared scheme](../identifiers.md). KN keeps the keys
as source-native values, qualified by the book's checksum, and derives none of them:

| Key | Names | Read from |
| --- | --- | --- |
| `book` | One exact text of a document part | Document file names, citation sidecars, evidence spans |
| `bdoc` | A document part under one segmentation | Metadata sidecars, publication history |
| `bpub` | One publication of a text in a named history | Metadata sidecars, publication history |
| `c`, `entity`, `q`, `m` | Concept, typed term, open proposal, and mapping | Ontology, graph, and mapping records |

The publication history lists every part, every publication with its predecessor, and the current
publications. KN refuses a package unless:

- every part has one first publication, no predecessor has two successors, and each predecessor is
  an earlier publication of the same part;
- every segmentation descriptor the history names is present, matches its digest, describes the
  same source, and holds the part, and no other descriptor is present;
- a current publication is its part's latest and belongs to the current segmentation;
- the documents are exactly the current publications, and each one's bytes and metadata sidecar
  give the text digest and keys of its publication.

A corrected text is a new `book` key, so its evidence locators and evidence IDs are new. The history
in the later package names the text it replaced. KN derives every part, revision and publication key
of the history from its fields and refuses the package when one differs.

## Package members and KN targets

| Member | KN target | Rule |
| --- | --- | --- |
| `manifest.json` | Snapshot identity and package profile | Kind, schema, version, and pinned digests checked; every other member listed with SHA-256 and size; the class is one of `local-only`, `redistributable`; the key registry digest is the pinned one |
| `corpus/<doc>.md` with `.citations.json` | Evidence rows | `locator_kind: page`, locator `page=<n>;chars=<start>-<end>;doc=<book-key>`, with the document key and no `.md`, origin `urn:sha256:<book>`, fetch and record time = capture time, contract digest = `llb.pdf-citations`; spans split around markers, and an undeclared marker refuses the package |
| `corpus/<doc>.md.metadata.json` | Rights and history check | Records the manifest's class, names the manifest's book and citation, and names the document's current publication |
| `corpus/publication-history-<source-sha256>.json`, `corpus/segmentation-<sha256>.json` | Verification, and counts in the import report | The rules in [keys and publication history](#keys-and-publication-history) |
| `identity/document_identity.json`, `identity/content_anchors.json` | Book check; kept in the archived package | Name the manifest's source; the identity record's citation equals the manifest's |
| `corpus/<doc>.md.references.json` | Kept in the archived package | Printed cross-references; not imported yet |
| `ontology/ontology.json` | Concept scheme proposal | Namespace `<domain>.book_<first 16 hex of the book digest>`, origin `native`, `unverified`; concepts and open proposals classified |
| `ontology/book.ttl` | Consistency check | One scheme with the class as `dcterms:accessRights`; its concepts, named `urn:book-ocr:ontology:<key>`, equal the record's concepts and typed terms |
| `ontology/mappings.json` | Mapping candidates | Never accepted on import |
| `ontology/graph.json` | Typed terms and relation candidates | `entity` nodes are identity questions; only `asserted` edges become reported relation candidates |
| `review/summary.json` | Import quality result | Queue entries and open markers per page, checked against the corpus markers |
| `corpus/scan-condition-<source-sha256>.json` | First-copy links and import quality | One record matching the manifest source, citation, and page count. The report lists repeated pages, first-copy locators, missing printed pages and chapters, and other defects. |

The scheme namespace keeps the 16-digit checksum prefix until `compact-key-adoption` replaces it
with the key of a KN kind.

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

The published `v3.1.0` fixture package feeds staged import and the shared prefetched archive path.
[Release 3.1.0 re-pin](../../impl/records/0126-adhoc-book-ocr-v3-1-repin.md)
[Release 3.0.0 re-pin](../../impl/records/0125-adhoc-book-ocr-v3-repin.md)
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
