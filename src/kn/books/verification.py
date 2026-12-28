"""The checks and projections that the staged import and the archive load share.

Both paths verify the members against the manifest, then run `verify_book` in one order: rights,
citation index, document count, classification, proposal uniqueness, and the quality result. The
archive path checks the profile's expected files before either step.
"""

import hashlib
from collections import Counter, defaultdict
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter

from kn.books.contract import MANIFEST, PINNED_CONTRACTS, SUMMARY
from kn.books.locators import LOCATOR_KIND, Document, corpus_index
from kn.books.package import BookPackage
from kn.books.profile import BookOptions
from kn.books.rights import BookRights, book_rights
from kn.books.schemes import BookScheme, classify
from kn.engine.packages.files import PackageError
from kn.evidence.model import Evidence
from kn.instants import utc
from kn.keys.registry import in_key_range
from kn.review.model import digest
from kn.semantic.seeds import reviewed_snapshot
from kn.semantic.terms import normalized_label

CITATIONS_CONTRACT = "llb.pdf-citations"
# The importer's code and the label normalization that classification uses.
_CODE_FILES = (("books", "*.py"), ("engine/packages", "*.py"), ("semantic", "terms.py"))
_LABEL_DATASETS = ("labels", "alternative_labels")

type Vocabulary = Mapping[str, Mapping[str, str]]


class ReviewPage(BaseModel):
    """One page of `review/summary.json` with a queued span or an open marker."""

    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    pdf_page: int = Field(ge=1)
    queue_entries: int = Field(ge=0)
    open_entries: int = Field(ge=0)
    markers: dict[str, int] = Field(default_factory=dict)


_REVIEW_PAGES = TypeAdapter(tuple[ReviewPage, ...])


@dataclass(frozen=True, slots=True)
class VerifiedBook:
    package: BookPackage
    rights: BookRights
    documents: dict[str, Document]
    scheme: BookScheme
    quality: dict[str, Any]
    captured_at: datetime

    @property
    def origin_uri(self) -> str:
        return book_origin(self.package)


def verify_book(
    package: BookPackage, options: BookOptions, domain: str, vocabulary: Vocabulary
) -> VerifiedBook:
    rights = book_rights(options.policy, package.licence)
    documents = corpus_index(package)
    if not options.min_documents <= len(documents) <= options.max_documents:
        raise PackageError("document_count", MANIFEST)
    scheme = classify(package, documents, domain, vocabulary.get(domain, {}))
    if len({(row.kind, row.book_id) for row in scheme.rows}) != len(scheme.rows):
        raise PackageError("duplicate_proposal")
    try:
        quality = quality_result(package, documents)
    except (KeyError, TypeError, ValueError, AttributeError):
        raise PackageError("member_shape", SUMMARY) from None
    return VerifiedBook(package, rights, documents, scheme, quality, capture_time(package))


def reviewed_vocabulary() -> dict[str, dict[str, str]]:
    """Reviewed KN concept labels and aliases by domain, normalized label to concept ID."""
    snapshot = reviewed_snapshot()
    concepts = {row["id"] for row in snapshot["concepts"]}
    vocabulary: dict[str, dict[str, str]] = {}
    for dataset in _LABEL_DATASETS:
        for row in snapshot.get(dataset, []):
            term = row["term_id"]
            if term in concepts:
                labels = vocabulary.setdefault(term.partition(".")[0], {})
                labels.setdefault(normalized_label(row["label"]), term)
    return vocabulary


def code_digest(vocabulary: Vocabulary | None = None) -> str:
    """The importer's code and the reviewed vocabulary that it classifies against.

    A change to either imports the same package again, so a reconciliation never reports a
    classification against labels that KN no longer holds.
    """
    root = Path(__file__).parents[1]
    files = sorted(
        path for directory, pattern in _CODE_FILES for path in (root / directory).glob(pattern)
    )
    code = {
        path.relative_to(root).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in files
    }
    labels = reviewed_vocabulary() if vocabulary is None else vocabulary
    return digest({"code": code, "vocabulary": labels})


def book_origin(package: BookPackage) -> str:
    return f"urn:sha256:{package.source_sha256}"


def capture_time(package: BookPackage) -> datetime:
    try:
        captured = utc(package.manifest["captured_at"])
    except (KeyError, TypeError, ValueError, OverflowError):
        raise PackageError("member_shape", MANIFEST) from None
    if not in_key_range(captured):
        raise PackageError("member_shape", MANIFEST)
    return captured


def book_evidence(
    documents: Mapping[str, Document],
    rights: BookRights,
    source_id: str,
    fetch_id: str,
    origin_uri: str,
    captured: datetime,
    code: str,
    archive_record_id: str | None = None,
) -> tuple[Evidence, ...]:
    return tuple(
        Evidence(
            source_id=source_id,
            fetch_id=fetch_id,
            archive_record_id=archive_record_id,
            origin_uri=origin_uri,
            fetched_at=captured,
            locator_kind=LOCATOR_KIND,
            locator=span.locator(),
            rights=rights.licence,
            code_digest=code,
            contract_digest=PINNED_CONTRACTS[CITATIONS_CONTRACT][1],
            recorded_at=captured,
        )
        for document in documents.values()
        for span in document.evidence_spans()
    )


def quality_result(package: BookPackage, documents: Mapping[str, Document]) -> dict[str, Any]:
    """The book's open review work is a quality result of the import, never a silent drop."""
    summary = package.json(SUMMARY)
    pages = _REVIEW_PAGES.validate_python(summary["pages"])
    corpus = _marker_pages(documents)
    reported = Counter({page.pdf_page: sum(page.markers.values()) for page in pages})
    total = sum(int(count) for count in summary["markers"].values())
    return {
        "queue_entries": summary["queue_entries"],
        "open_entries": summary["open_entries"],
        "open_mappings": summary["open_mappings"],
        "open_flags": summary["open_flags"],
        "open_markers": summary["markers"],
        "pages_with_open_work": len(pages),
        "pages": [page.model_dump(mode="json") for page in pages],
        "corpus_markers": corpus.total(),
        "markers_consistent": +corpus == +reported and corpus.total() == total,
        "scan_condition": _condition_report(package, documents),
    }


def _marker_pages(documents: Mapping[str, Document]) -> Counter[int]:
    """Corpus markers by the PDF page of the block that declares them."""
    pages: Counter[int] = Counter()
    for document in documents.values():
        for start, end in document.markers:
            pages[next(b.page for b in document.blocks if b.start <= start and end <= b.end)] += 1
    return pages


def _condition_report(package: BookPackage, documents: Mapping[str, Document]) -> dict[str, Any]:
    condition = package.scan_condition
    copies = condition.first_copies
    first_pages = set(copies.values())
    locators: dict[int, list[str]] = defaultdict(list)
    if first_pages:
        for document in documents.values():
            for span in document.evidence_spans():
                if span.page in first_pages:
                    locators[span.page].append(span.locator())
    return {
        "counts": condition.counts,
        "defects": [
            defect.model_dump(mode="json", exclude_none=True) for defect in condition.defects
        ],
        "duplicate_pages": [
            {"pdf_page": page, "first_pdf_page": first, "evidence": locators[first]}
            for page, first in sorted(copies.items())
        ],
    }
