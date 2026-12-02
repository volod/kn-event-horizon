"""Project an archived book to evidence, workflow items, and a staged scheme proposal."""

import json
from collections import defaultdict
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any

from pydantic import JsonValue, ValidationError
from sqlalchemy.engine import Connection

from kn.archive.model import Metadata
from kn.books.contract import MANIFEST, SUMMARY
from kn.books.importer import (
    book_evidence,
    book_origin,
    capture_time,
    code_digest,
    quality_result,
    reviewed_labels,
)
from kn.books.locators import Document, Span, corpus_index, parse_locator
from kn.books.package import BookPackage, verify_book_files
from kn.books.profile import BookOptions, book_replay_options
from kn.books.rights import BookRights, book_rights
from kn.books.schemes import BookScheme, Row, classify
from kn.engine.packages.adapter import PackageAdapter
from kn.engine.packages.files import PackageError
from kn.evidence.model import Evidence
from kn.evidence.reviews import ReviewItem
from kn.evidence.store import record
from kn.review.model import digest
from kn.review.queue_model import domain_name


@dataclass(frozen=True, slots=True)
class BookProjection:
    package: BookPackage
    documents: dict[str, Document]
    rights: BookRights
    scheme: BookScheme
    quality: dict[str, Any]
    captured_at: datetime

    @property
    def origin_uri(self) -> str:
        return book_origin(self.package)

    @property
    def access(self) -> str:
        return self.rights.licence

    @property
    def record_count(self) -> int:
        return len(self.documents)

    def load(self, connection: Connection, data_dir: Path, capture: Metadata) -> dict[str, object]:
        evidence = book_evidence(
            self.documents,
            self.rights,
            capture.batch.source_id,
            capture.fetch_id,
            capture.origin_uri,
            self.captured_at,
            capture.code_sha256,
            capture.record_id,
        )
        rows, items = _proposals(self.scheme.rows, evidence, capture)
        record(connection, (*evidence, *items))
        scheme = {
            **self.scheme.scheme_row(self.package),
            "proposal_key": digest((capture.record_id, "scheme", self.scheme.namespace_id)),
        }
        report = (
            data_dir
            / "book-import"
            / domain_name(capture.batch.domain)
            / capture.batch.source_id.partition(":")[2]
            / capture.batch.run_id
            / "reconciliation.json"
        )
        _publish_report(
            report,
            {
                "archive_record_id": capture.record_id,
                "snapshot_identity": self.package.identity,
                "config_digest": capture.config_sha256,
                "code_digest": capture.code_sha256,
                "rights": self.rights.row(),
                "scheme": scheme,
                "rows": rows,
                "quality": self.quality,
            },
        )
        return {"report": str(report), "evidence_count": len(evidence), "review_count": len(items)}


def prepare_book(
    files: dict[str, bytes], source_id: str, options: dict[str, JsonValue]
) -> BookProjection:
    try:
        profile = BookOptions.model_validate(options)
    except ValidationError:
        raise PackageError("package_options") from None
    package = verify_book_files(files)
    rights = book_rights(profile.policy, package.licence)
    documents = corpus_index(package)
    if not profile.min_documents <= len(documents) <= profile.max_documents:
        raise PackageError("document_count", MANIFEST)
    domain = source_id.partition(":")[0]
    scheme = classify(package, documents, domain, reviewed_labels(domain))
    if len({(row.kind, row.book_id) for row in scheme.rows}) != len(scheme.rows):
        raise PackageError("duplicate_proposal")
    try:
        quality = quality_result(package, documents)
    except (KeyError, TypeError, ValueError):
        raise PackageError("member_shape", SUMMARY) from None
    return BookProjection(package, documents, rights, scheme, quality, capture_time(package))


def _proposals(
    rows: tuple[Row, ...], evidence: tuple[Evidence, ...], capture: Metadata
) -> tuple[list[dict[str, Any]], list[ReviewItem]]:
    spans: dict[tuple[str, int], list[tuple[Span, str]]] = defaultdict(list)
    for item in evidence:
        span = parse_locator(item.locator)
        spans[span.doc_id, span.page].append((span, item.key))
    documents = []
    reviews = []
    for row in rows:
        key = digest((capture.record_id, row.kind, row.book_id))
        ids = {identifier for locator in row.evidence for identifier in _support(locator, spans)}
        documents.append({**asdict(row), "proposal_key": key, "evidence_ids": sorted(ids)})
        if row.kind == "relation":
            reviews.append(
                ReviewItem(
                    kind="relation_candidate",
                    candidates=(key,),
                    reason_code="reported_relation",
                    opened_by="engine:ingestion",
                    opened_at=capture.fetched_at,
                )
            )
    return documents, reviews


def _support(locator: str, spans: dict[tuple[str, int], list[tuple[Span, str]]]) -> tuple[str, ...]:
    span = parse_locator(locator)
    return tuple(
        identifier
        for candidate, identifier in spans[span.doc_id, span.page]
        if candidate.start <= span.start and span.end <= candidate.end
    )


def _publish_report(path: Path, document: dict[str, Any]) -> None:
    payload = json.dumps(document, ensure_ascii=True, indent=2, sort_keys=True) + "\n"
    if path.is_file() and path.read_bytes() == payload.encode("ascii"):
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, delete=False) as staged:
        temporary = Path(staged.name)
        try:
            staged.write(payload.encode("ascii"))
            staged.close()
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)


adapter = PackageAdapter(book_replay_options, prepare_book, code_digest)
