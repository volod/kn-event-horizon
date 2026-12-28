"""Project an archived book to evidence, workflow items, and a staged scheme proposal."""

import json
from collections import defaultdict
from dataclasses import asdict, dataclass
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any

from pydantic import JsonValue, ValidationError
from sqlalchemy.engine import Connection

from kn.archive.model import Metadata
from kn.books.locators import Span, parse_locator
from kn.books.package import verify_book_files
from kn.books.profile import BookOptions, book_replay_options
from kn.books.schemes import Row
from kn.books.verification import (
    VerifiedBook,
    book_evidence,
    code_digest,
    reviewed_vocabulary,
    verify_book,
)
from kn.engine.packages.adapter import PackageAdapter
from kn.engine.packages.files import PackageError
from kn.evidence.model import Evidence
from kn.evidence.reviews import ReviewItem
from kn.evidence.store import record
from kn.keys.registry import derive
from kn.review.queue_model import domain_name


@dataclass(frozen=True, slots=True)
class BookProjection:
    book: VerifiedBook

    @property
    def origin_uri(self) -> str:
        return self.book.origin_uri

    @property
    def access(self) -> str:
        return self.book.rights.licence

    @property
    def record_count(self) -> int:
        return len(self.book.documents)

    def load(self, connection: Connection, data_dir: Path, capture: Metadata) -> dict[str, object]:
        book = self.book
        evidence = book_evidence(
            book.documents,
            book.rights,
            capture.batch.source_id,
            capture.fetch_id,
            capture.origin_uri,
            book.captured_at,
            capture.code_sha256,
            capture.record_id,
        )
        rows, items = _proposals(book.scheme.rows, evidence, capture)
        record(connection, (*evidence, *items))
        scheme = {
            **book.scheme.scheme_row(book.package),
            "proposal_key": _proposal(capture, "scheme", book.scheme.namespace_id),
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
                "snapshot_identity": book.package.identity,
                "config_digest": capture.config_sha256,
                "code_digest": capture.code_sha256,
                "rights": book.rights.row(),
                "scheme": scheme,
                "rows": rows,
                "quality": book.quality,
                "publication_history": book.package.history.summary(),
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
    domain = source_id.partition(":")[0]
    return BookProjection(verify_book(package, profile, domain, reviewed_vocabulary()))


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
        key = _proposal(capture, row.kind, row.book_id)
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


def _proposal(capture: Metadata, kind: str, native_id: str) -> str:
    """The key of one row that the archived package proposes."""
    fields = {"archive_record": capture.record_id, "row_kind": kind, "native_id": native_id}
    return derive("bookproposal", fields).text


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
