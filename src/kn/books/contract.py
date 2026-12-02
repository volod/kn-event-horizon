"""The book-ocr knowledge package contract that KN pins.

KN reads the package through these names and digests only; it never imports book-ocr at
runtime. A new package schema version or a changed contract digest is refused until KN
reviews it, which reopens the consumer acceptance on both sides.
"""

import re
from types import MappingProxyType

PACKAGE_CONTRACT = "book-ocr.knowledge-package"
PACKAGE_VERSION = "1.0.0"
PACKAGE_KIND = "book-ocr-knowledge-package"
MANIFEST = "manifest.json"

# Published JSON Schema digests of book-ocr 1.0.0rc1, as its release notes list them.
PINNED_CONTRACTS: MappingProxyType[str, tuple[str, str]] = MappingProxyType(
    {
        "llb.pdf-citations": (
            "1.0.0",
            "d2fdb746c8c7c7ba090dfa60c4e4074545008190f9e496fd7ccf47adce31e7a0",
        ),
        "book-ocr.references": (
            "1.0.0",
            "817fb64a0b355c604a7e3f196731f1640b7e7d7fdda6bf9e3dcb05a785ab8867",
        ),
        "book-ocr.ontology": (
            "1.0.0",
            "e78ddf15ee382b8210ff9c4ea2029250fad55d11826e86b70b2abe42f2eb71a0",
        ),
        "book-ocr.taxonomy-mappings": (
            "1.0.0",
            "16680091305699e95dfa8c7816adbe98e0f97833b84898f1972b6edff92e122d",
        ),
        "book-ocr.knowledge-graph": (
            "1.0.0",
            "2b3c967e77862420ca23704e2473fda44898973cd5cb84bf3f93ca849ca8c610",
        ),
        "book-ocr.review-summary": (
            "1.0.0",
            "43bfdd3dc3bb64b621bc965b666230e2fdb56ac4091da46a27d7a3f17e2a4ae8",
        ),
        PACKAGE_CONTRACT: (
            PACKAGE_VERSION,
            "68d450461a469517eaa329cd85e53360f70bd2c7d93ce916a9c7050398954f9b",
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
CORPUS_ROLES = frozenset({"document", "citations", "references", "metadata"})
CORPUS_DIRECTORY = "corpus/"
CITATIONS_SUFFIX = ".citations.json"
DOCUMENT_SUFFIX = ".md"

# The two classes an operator can declare in book-ocr.
LOCAL_ONLY = "local-only"
REDISTRIBUTABLE = "redistributable"
LICENCES = frozenset({LOCAL_ONLY, REDISTRIBUTABLE})

# `{{book-ocr-marker:<reason>:<block-id>:<start>-<end>}}`: an unresolved span, never evidence.
MARKER = re.compile(r"\{\{book-ocr-marker:[a-z-]+:[A-Za-z0-9-]+:\d+-\d+\}\}")
SHA256 = re.compile(r"[0-9a-f]{64}")
