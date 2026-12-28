"""Classify every proposed concept, mapping, and relation of a book for KN review.

A book's ontology enters as a `native`, `unverified` scheme proposal. Each row is `accepted`,
`duplicate`, `needs_mapping`, or `rejected` with a reason, as the seed reconciliation
classifies workbook rows. A mapping is never accepted on import, a relation is a reported
assertion awaiting review, and a label equal to a reviewed KN concept is a mapping question,
never a merge.
"""

from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Any, Literal

from kn.books.contract import GRAPH, MAPPINGS, MARKER, ONTOLOGY
from kn.books.contract import SKOS as SKOS_MEMBER
from kn.books.locators import Document, cited_span
from kn.books.package import BookPackage
from kn.books.skos import skos_concept_ids
from kn.engine.packages.files import PackageError
from kn.keys.registry import derive, fits_key
from kn.semantic.terms import normalized_label

type Status = Literal["accepted", "duplicate", "needs_mapping", "rejected"]
ASSERTED = "asserted"
ENTITY = "entity"
ORIGIN = "native"
VERIFICATION = "unverified"
_UNRESOLVED_REASON = "unresolved-text"


@dataclass(slots=True)
class Row:
    kind: str
    book_id: str
    status: Status
    reason: str
    label: str
    term_id: str | None = None
    evidence: list[str] = field(default_factory=list)
    refused: list[dict[str, str]] = field(default_factory=list)


@dataclass(frozen=True, slots=True)
class BookScheme:
    namespace_id: str
    rows: tuple[Row, ...]

    def scheme_row(self, package: BookPackage) -> dict[str, str]:
        return {
            "scheme_id": self.namespace_id,
            "origin": ORIGIN,
            "verification": VERIFICATION,
            "reason": "book-ocr source ontology; no publication review",
            "source": f"urn:sha256:{package.source_sha256}",
            "language": str(package.manifest["language"]),
        }


def classify(
    package: BookPackage,
    documents: Mapping[str, Document],
    domain: str,
    reviewed_labels: Mapping[str, str],
) -> BookScheme:
    book = derive("booksource", {"source_sha256": package.source_sha256}).text
    namespace = f"{domain}.{book}"
    ontology, graph = package.json(ONTOLOGY), package.json(GRAPH)
    with _shape(ONTOLOGY):
        concepts = _concepts(ontology["concepts"], namespace, documents, reviewed_labels, package)
        proposals = [_proposal(item, package) for item in ontology["proposals"]]
    with _shape(GRAPH):
        entities = [
            _entity(node, documents, package) for node in graph["nodes"] if node["kind"] == ENTITY
        ]
    _check_skos(package, {row.book_id for row in (*concepts, *entities)})
    status = {row.book_id: row for row in concepts}
    with _shape(MAPPINGS):
        mappings = _mappings(package.json(MAPPINGS)["mappings"], status, documents, package)
    with _shape(GRAPH):
        relations = _relations(graph["edges"], status, documents, package)
    return BookScheme(namespace, (*concepts, *entities, *proposals, *mappings, *relations))


@contextmanager
def _shape(member: str) -> Iterator[None]:
    """A row that lacks a field or holds another type is a malformed `member`."""
    try:
        yield
    except (KeyError, TypeError, ValueError) as error:
        if isinstance(error, PackageError):
            raise
        raise PackageError("member_shape", member) from None


def _qualified(package: BookPackage, book_id: str) -> str:
    if not fits_key(book_id):
        raise ValueError("the book ID has no proposal key")
    return f"book-ocr:{package.source_sha256}:{book_id}"


def _resolve(row: Row, evidence: list[dict[str, Any]], documents: Mapping[str, Document]) -> Row:
    for item in evidence:
        _resolve_item(row, item, documents)
    return row


def _resolve_item(row: Row, item: dict[str, Any], documents: Mapping[str, Document]) -> None:
    locator = next((value for value in item["locators"] if value["kind"] == "page"), None)
    if locator is None:
        row.refused.append({"document": item["doc_id"], "reason": "missing_page_locator"})
        return
    span = cited_span(item["doc_id"], locator["page"], item["char_start"], item["char_end"])
    document = documents.get(span.doc_id)
    reason = "unknown_document" if document is None else document.refusal(span, locator["block_id"])
    if reason is not None:
        row.refused.append({"locator": span.locator(), "reason": reason})
        return
    assert document is not None
    canonical = document.first_copy(span, locator["block_id"])
    if canonical is None:
        row.refused.append(
            {"locator": span.locator(), "reason": "duplicate_without_first_copy_span"}
        )
    elif canonical.locator() not in row.evidence:
        row.evidence.append(canonical.locator())


def _concepts(
    concepts: list[dict[str, Any]],
    namespace: str,
    documents: Mapping[str, Document],
    reviewed: Mapping[str, str],
    package: BookPackage,
) -> list[Row]:
    rows: list[Row] = []
    labels: dict[str, str] = {}
    for concept in concepts:
        book_id, label = concept["concept_id"], concept["label"]
        row = _resolve(
            Row("concept", _qualified(package, book_id), "accepted", "", label),
            concept["evidence"],
            documents,
        )
        row.term_id = f"{namespace}.{book_id}"
        key = normalized_label(label)
        names = [key, *(normalized_label(alias["label"]) for alias in concept["aliases"])]
        match = next((reviewed[name] for name in names if name in reviewed), None)
        if not key or MARKER.search(label):
            row.status, row.reason = "rejected", "label holds an unresolved span"
        elif not row.evidence:
            row.status, row.reason = "rejected", "no evidence span resolves outside a marker"
        elif key in labels:
            row.status = "duplicate"
            row.reason = f"preferred label repeats {labels[key]} in the book scheme"
        elif match is not None:
            row.status = "needs_mapping"
            row.reason = f"label equals reviewed KN concept {match}; matching is a KN review"
        else:
            row.reason = "native unverified book concept with page-and-span evidence"
        if row.status != "rejected":
            labels.setdefault(key, row.term_id)
        rows.append(row)
    return rows


def _entity(node: dict[str, Any], documents: Mapping[str, Document], package: BookPackage) -> Row:
    """A typed term (an acronym, a named organisation or system) is an identity question."""
    label = node["label"]
    row = _resolve(
        Row(ENTITY, _qualified(package, node["node_id"]), "needs_mapping", "", label),
        node["evidence"],
        documents,
    )
    if not label.strip() or MARKER.search(label):
        row.status, row.reason = "rejected", "label holds an unresolved span"
    elif not row.evidence:
        row.status, row.reason = "rejected", "no evidence span resolves outside a marker"
    else:
        row.reason = (
            f"{node['term_type']} term proposal; KN identity matching decides, never a label merge"
        )
    return row


def _proposal(item: dict[str, Any], package: BookPackage) -> Row:
    label = item["label"]
    reason = f"book-ocr {item['kind']} proposal left open: {item['reason']}"
    if item["reason"] == _UNRESOLVED_REASON or MARKER.search(label):
        return Row(
            "proposal",
            _qualified(package, item["proposal_id"]),
            "rejected",
            f"{reason}; markers are never evidence",
            label,
        )
    return Row("proposal", _qualified(package, item["proposal_id"]), "needs_mapping", reason, label)


def _mappings(
    mappings: list[dict[str, Any]],
    concepts: Mapping[str, Row],
    documents: Mapping[str, Document],
    package: BookPackage,
) -> list[Row]:
    schemes = {scheme["scheme_id"] for scheme in package.json(MAPPINGS)["schemes"]}
    seen: set[tuple[str, str, str, str]] = set()
    rows: list[Row] = []
    for item in mappings:
        target = f"{item['scheme_id']}:{item['reference_id']}"
        row = _resolve(
            Row(
                "mapping",
                _qualified(package, item["mapping_id"]),
                "needs_mapping",
                "",
                f"{item['book_label']} {item['kind']} {target}",
            ),
            item["evidence"],
            documents,
        )
        concept = concepts.get(_qualified(package, item["concept_id"]))
        identity = (item["concept_id"], item["scheme_id"], item["reference_id"], item["kind"])
        if concept is None or concept.status == "rejected":
            row.status, row.reason = "rejected", "the book concept is not importable"
        elif item["scheme_id"] not in schemes:
            row.status, row.reason = "rejected", "the reference scheme is not in the package"
        elif identity in seen:
            row.status, row.reason = "duplicate", "repeats a mapping of the same concept"
        else:
            row.reason = (
                f"{item['kind']} candidate by {item['method']} with score {item['score']}; "
                "mapping candidates are never accepted on import"
            )
        seen.add(identity)
        rows.append(row)
    return rows


def _relations(
    edges: list[dict[str, Any]],
    concepts: Mapping[str, Row],
    documents: Mapping[str, Document],
    package: BookPackage,
) -> list[Row]:
    rows: list[Row] = []
    for edge in edges:
        if edge["kind"] != ASSERTED:
            continue
        subject = concepts.get(_qualified(package, edge["subject"]))
        target = concepts.get(_qualified(package, edge["object"]))
        label = f"{edge['subject']} {edge['relation']} {edge['object']}"
        row = _resolve(
            Row(
                "relation", _qualified(package, label.replace(" ", ":")), "needs_mapping", "", label
            ),
            edge["evidence"],
            documents,
        )
        if subject is None or target is None or "rejected" in {subject.status, target.status}:
            row.status, row.reason = "rejected", "an endpoint concept is not importable"
        elif not row.evidence:
            row.status, row.reason = "rejected", "no evidence span resolves outside a marker"
        else:
            row.reason = "reported relation assertion awaiting KN review, never a fact"
        rows.append(row)
    return rows


def _check_skos(package: BookPackage, book_ids: set[str]) -> None:
    """The SKOS copy carries the same concepts and typed terms as the package records."""
    with _shape(SKOS_MEMBER):
        stated = {_qualified(package, item) for item in skos_concept_ids(package)}
    if stated != book_ids:
        raise PackageError("skos_mismatch", SKOS_MEMBER)
