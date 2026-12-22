"""The book-ocr knowledge package contract that KN pins.

KN reads the package through these names and digests only; it never imports book-ocr at
runtime. A new package schema version or a changed contract digest is refused until KN
reviews it, which reopens the consumer acceptance on both sides.
"""

import re
from types import MappingProxyType

PACKAGE_CONTRACT = "book-ocr.knowledge-package"
PACKAGE_VERSION = "3.0.0"
PACKAGE_KIND = "book-ocr-knowledge-package"
MANIFEST = "manifest.json"

# Published digests from the book-ocr 3.0.0 release notes.
PINNED_CONTRACTS: MappingProxyType[str, tuple[str, str]] = MappingProxyType(
    {
        "book-ocr.content-anchors": (
            "1.0.0",
            "17aff1af85348b8637d88dc65ba91eaf17be2062d03f8ceb0a9070956c6e5b17",
        ),
        "book-ocr.document-identity": (
            "1.0.0",
            "10a357329c8ceee1c9e128177c682b53ee058c78e261a63744671348cc80f582",
        ),
        PACKAGE_CONTRACT: (
            PACKAGE_VERSION,
            "701576427ccd1c9676c6818189206ddd14e693123fc8e749ae432d28ee5aaef4",
        ),
        "book-ocr.publication-history": (
            "1.0.0",
            "696189c32e42cb6ee0a6cec8b484ad8e32241ee4c528667c547884c3375f75a8",
        ),
        "book-ocr.references": (
            "2.0.0",
            "a508bee1ba2c3a46fd4f09be49631a75e9c7fda748854bfb4c367b33e2bb6f27",
        ),
        "book-ocr.review-summary": (
            "1.0.0",
            "43bfdd3dc3bb64b621bc965b666230e2fdb56ac4091da46a27d7a3f17e2a4ae8",
        ),
        "book-ocr.scan-condition": (
            "2.0.0",
            "03044ab327b4b3bb5f4f6a0aeaefcf5c087f0ede7933afa755e04b84748e8de0",
        ),
        "book-ocr.segmentation": (
            "1.0.0",
            "0c6f25c6e27ae1a7d224f475976ef6569081b1ecbd99a07cc9e257435b52ada2",
        ),
        "kn-ontology.knowledge-graph": (
            "2.0.0",
            "2b6997c9da375443c0a88c518d470c6aa3aad01318f628ea96da5ff8ace0aae3",
        ),
        "kn-ontology.ontology": (
            "2.0.0",
            "c7e15d7a392127317de9d26173c8ec0211ea2aaeb87475df760626aef3a293b8",
        ),
        "kn-ontology.taxonomy-mappings": (
            "2.0.0",
            "230184e9980e2f6b5fe980d70f1d3b9887a1b157690385e50e9509f4a85e4768",
        ),
        "llb.pdf-citations": (
            "2.0.0",
            "12fe560719608b208357d60111238f8e8f1639fe46b09b91b4b08347db30cf2b",
        ),
    }
)
# The kind registry snapshot that every key in the package was derived under. The manifest carries
# only its digest, so KN accepts exactly the reviewed snapshot.
KEY_REGISTRY_SHA256 = "3fad7d540511e53da5e533912631588a8e87617163ce9a85843bbefdd0b44745"

# Fixed members by role; corpus members vary with the book and are listed by the manifest.
ONTOLOGY = "ontology/ontology.json"
SKOS = "ontology/book.ttl"
MAPPINGS = "ontology/mappings.json"
GRAPH = "ontology/graph.json"
SUMMARY = "review/summary.json"
IDENTITY = "identity/document_identity.json"
ANCHORS = "identity/content_anchors.json"
FIXED_MEMBERS: MappingProxyType[str, str] = MappingProxyType(
    {
        ONTOLOGY: "ontology",
        SKOS: "skos",
        MAPPINGS: "mappings",
        GRAPH: "graph",
        SUMMARY: "review-summary",
        IDENTITY: "identity",
        ANCHORS: "anchors",
    }
)
CORPUS_DIRECTORY = "corpus/"
CITATIONS_SUFFIX = ".citations.json"
REFERENCES_SUFFIX = ".references.json"
METADATA_SUFFIX = ".metadata.json"
SCAN_CONDITION_ROLE = "scan-condition"
SCAN_CONDITION_CONTRACT = "book-ocr.scan-condition"
HISTORY_ROLE = "publication-history"
HISTORY_CONTRACT = "book-ocr.publication-history"
SEGMENTATION_ROLE = "segmentation"
SEGMENTATION_CONTRACT = "book-ocr.segmentation"
DOCUMENT_SUFFIX = ".md"

# The two classes an operator can declare in book-ocr.
LOCAL_ONLY = "local-only"
REDISTRIBUTABLE = "redistributable"
LICENCES = frozenset({LOCAL_ONLY, REDISTRIBUTABLE})

# `{{book-ocr-marker:<reason>:<block-id>:<start>-<end>}}`: an unresolved span, never evidence.
MARKER = re.compile(r"\{\{book-ocr-marker:[a-z-]+:[A-Za-z0-9-]+:\d+-\d+\}\}")
SHA256 = re.compile(r"[0-9a-f]{64}")
SEGMENTATION_MEMBER = re.compile(r"corpus/segmentation-[0-9a-f]{64}\.json")

# book-ocr's kinds in the pinned registry: a document part, a document revision, a publication.
_KEY_DIGITS = "[0-9a-f]{9}8[0-9a-f]{3}[89ab][0-9a-f]{15}"
PART_KEY = re.compile(f"bdoc-100{_KEY_DIGITS}")
DOCUMENT_KEY = re.compile(f"book-101{_KEY_DIGITS}")
PUBLICATION_KEY = re.compile(f"bpub-102{_KEY_DIGITS}")
