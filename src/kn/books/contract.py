"""The book-ocr knowledge package contract that KN pins.

KN reads the package through these names and digests only; it never imports book-ocr at
runtime. A new package schema version or a changed contract digest is refused until KN
reviews it, which reopens the consumer acceptance on both sides.
"""

import re
from types import MappingProxyType

PACKAGE_CONTRACT = "book-ocr.knowledge-package"
PACKAGE_VERSION = "2.0.0"
PACKAGE_KIND = "book-ocr-knowledge-package"
MANIFEST = "manifest.json"

# Published digests from the book-ocr 1.0.0 release notes.
PINNED_CONTRACTS: MappingProxyType[str, tuple[str, str]] = MappingProxyType(
    {
        PACKAGE_CONTRACT: (
            PACKAGE_VERSION,
            "b707afb6c51e4cd6033e44ed0cc0d5533b43dafd97686fa5f681d8a73bb14771",
        ),
        "book-ocr.references": (
            "1.1.0",
            "6bec78fa6632267bc4f25e5ffa17dc40721ebeded812777e8e5b37d68f6dc96a",
        ),
        "book-ocr.review-summary": (
            "1.0.0",
            "43bfdd3dc3bb64b621bc965b666230e2fdb56ac4091da46a27d7a3f17e2a4ae8",
        ),
        "book-ocr.scan-condition": (
            "1.0.0",
            "d2439cfa1a66c88790db29cea218c276d9ce5edd2940068f132d9a689d751abc",
        ),
        "kn-ontology.knowledge-graph": (
            "1.0.0",
            "2eb4db2bd07825c5f0c0fe9bf2886aefbccfa74ef0ffb2cf1dc5a8524f5a5c19",
        ),
        "kn-ontology.ontology": (
            "1.0.0",
            "a02ed94f5c55368e74b818d4e199e34b02951ecb13a687af789e4115999c31ba",
        ),
        "kn-ontology.taxonomy-mappings": (
            "1.0.0",
            "dc08e362744f488f580d433f2b8b056f37ec48c7055a4988ac7b5968fc1f718b",
        ),
        "llb.pdf-citations": (
            "1.0.0",
            "d2fdb746c8c7c7ba090dfa60c4e4074545008190f9e496fd7ccf47adce31e7a0",
        ),
    }
)

# Fixed members by role; corpus members vary with the book and are listed by the manifest.
ONTOLOGY = "ontology/ontology.json"
SKOS = "ontology/book.ttl"
MAPPINGS = "ontology/mappings.json"
GRAPH = "ontology/graph.json"
SUMMARY = "review/summary.json"
FIXED_MEMBERS: MappingProxyType[str, str] = MappingProxyType(
    {
        ONTOLOGY: "ontology",
        SKOS: "skos",
        MAPPINGS: "mappings",
        GRAPH: "graph",
        SUMMARY: "review-summary",
    }
)
CORPUS_DIRECTORY = "corpus/"
CITATIONS_SUFFIX = ".citations.json"
REFERENCES_SUFFIX = ".references.json"
METADATA_SUFFIX = ".metadata.json"
SCAN_CONDITION_ROLE = "scan-condition"
SCAN_CONDITION_CONTRACT = "book-ocr.scan-condition"
DOCUMENT_SUFFIX = ".md"

# The two classes an operator can declare in book-ocr.
LOCAL_ONLY = "local-only"
REDISTRIBUTABLE = "redistributable"
LICENCES = frozenset({LOCAL_ONLY, REDISTRIBUTABLE})

# `{{book-ocr-marker:<reason>:<block-id>:<start>-<end>}}`: an unresolved span, never evidence.
MARKER = re.compile(r"\{\{book-ocr-marker:[a-z-]+:[A-Za-z0-9-]+:\d+-\d+\}\}")
SHA256 = re.compile(r"[0-9a-f]{64}")
