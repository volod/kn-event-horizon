"""Stage a reviewed import of a book-ocr knowledge package under DATA_DIR.

The import verifies the package, binds its class to the source's reviewed rights, builds a
page-and-span evidence row for every resolvable span of every document, and classifies every
proposed concept, mapping, and relation. It writes nothing to the database and never edits
reviewed seeds: the staged reconciliation is input to KN review. The same package under the
same configuration and code is `not_modified`.
"""

import hashlib
import json
import logging
import re
import shutil
from collections import Counter, defaultdict
from collections.abc import Mapping
from dataclasses import asdict
from datetime import datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

from kn.books.contract import PINNED_CONTRACTS, SUMMARY
from kn.books.locators import LOCATOR_KIND, Document, corpus_index
from kn.books.package import BookPackage, read_book_package
from kn.books.profile import book_source_profile, profile_summary
from kn.books.rights import BookRights, book_rights
from kn.books.schemes import classify
from kn.engine.packages.files import PackageError
from kn.evidence.model import Evidence
from kn.review.model import digest, utc
from kn.semantic.seeds import reviewed_snapshot
from kn.semantic.terms import normalized_label

_LOG = logging.getLogger(__name__)
IMPORT_DIRECTORY = "book-import"
IMPORT_FILE = "import.json"
CITATIONS_CONTRACT = "llb.pdf-citations"
_CODE_ROOTS = ("books", "engine/packages")
_UNSAFE = re.compile(r"[^A-Za-z0-9_.-]")


def import_book_package(package_path: Path, config_path: Path, data_dir: Path) -> dict[str, Any]:
    profile = book_source_profile(config_path)
    package = read_book_package(package_path, profile.limits)
    rights = book_rights(profile.policy, package.licence)
    code = code_digest()
    key = digest({"snapshot": package.identity, "config": profile.config_digest, "code": code})
    destination = data_dir / IMPORT_DIRECTORY / _UNSAFE.sub("_", profile.source_id) / key
    if (destination / IMPORT_FILE).is_file():
        _LOG.info("book package %s is unchanged", package.identity)
        return {**json.loads((destination / IMPORT_FILE).read_bytes()), "status": "not_modified"}
    documents = corpus_index(package)
    evidence = evidence_rows(
        book_evidence(
            documents,
            rights,
            profile.source_id,
            f"book-package:{package.identity}",
            book_origin(package),
            capture_time(package),
            code,
        )
    )
    scheme = classify(package, documents, profile.domain, reviewed_labels(profile.domain))
    rows = [asdict(row) for row in scheme.rows]
    summary = {
        "import_key": key,
        "snapshot_identity": package.identity,
        "manifest_sha256": package.manifest_sha256,
        "code_digest": code,
        "source": profile_summary(profile),
        "package": _package_summary(package),
        "rights": rights.row(),
        "scheme": scheme.scheme_row(package),
        "documents": len(documents),
        "documents_without_evidence": sorted(
            doc_id for doc_id, document in documents.items() if not any(document.evidence_spans())
        ),
        "evidence": len(evidence),
        "counts": _counts(rows),
        "quality": quality_result(package, documents),
        "report": str(destination / "reconciliation.json"),
    }
    _publish(
        destination,
        {
            "evidence.json": evidence,
            "reconciliation.json": {"scheme": scheme.scheme_row(package), "rows": rows},
            IMPORT_FILE: summary,
        },
    )
    return {**summary, "status": "success"}


def code_digest() -> str:
    """The importer's own code, so a code change imports the same package again."""
    root = Path(__file__).parents[1]
    files = sorted(path for name in _CODE_ROOTS for path in (root / name).glob("*.py"))
    return digest(
        {
            path.relative_to(root).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in files
        }
    )


def book_origin(package: BookPackage) -> str:
    return f"urn:sha256:{package.source_sha256}"


def capture_time(package: BookPackage) -> datetime:
    try:
        return utc(package.manifest["captured_at"])
    except (KeyError, ValueError, OverflowError):
        raise PackageError("member_shape", "manifest.json") from None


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


def evidence_rows(evidence: tuple[Evidence, ...]) -> list[dict[str, Any]]:
    return [{"evidence_id": item.key, **item.model_dump(mode="json")} for item in evidence]


def reviewed_labels(domain: str) -> dict[str, str]:
    snapshot = reviewed_snapshot()
    concepts = {row["id"] for row in snapshot["concepts"]}
    labels: dict[str, str] = {}
    for dataset in ("labels", "alternative_labels"):
        for row in snapshot.get(dataset, []):
            term = row["term_id"]
            if term in concepts and term.startswith(f"{domain}."):
                labels.setdefault(normalized_label(row["label"]), term)
    return labels


def _package_summary(package: BookPackage) -> dict[str, Any]:
    manifest = package.manifest
    return {
        "book_ocr_version": manifest["book_ocr_version"],
        "kn_ontology_version": manifest["kn_ontology_version"],
        "run_id": manifest["run_id"],
        "captured_at": manifest["captured_at"],
        "licence": manifest["licence"],
        "language": manifest["language"],
        "source": manifest["source"],
        "members": len(package.roles) + 1,
    }


def _counts(rows: list[dict[str, Any]]) -> dict[str, dict[str, int]]:
    counts: dict[str, Counter[str]] = {}
    for row in rows:
        counts.setdefault(row["kind"], Counter())[row["status"]] += 1
    return {kind: dict(sorted(counter.items())) for kind, counter in sorted(counts.items())}


def quality_result(package: BookPackage, documents: Mapping[str, Document]) -> dict[str, Any]:
    """The book's open review work is a quality result of the import, never a silent drop."""
    summary = package.json(SUMMARY)
    corpus_markers = sum(len(document.markers) for document in documents.values())
    summary_markers = sum(int(count) for count in summary["markers"].values())
    return {
        "queue_entries": summary["queue_entries"],
        "open_entries": summary["open_entries"],
        "open_mappings": summary["open_mappings"],
        "open_flags": summary["open_flags"],
        "open_markers": summary["markers"],
        "pages_with_open_work": len(summary["pages"]),
        "corpus_markers": corpus_markers,
        "markers_consistent": corpus_markers == summary_markers,
        "scan_condition": _condition_report(package, documents),
    }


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


def _publish(destination: Path, documents: dict[str, Any]) -> None:
    """Write beside the target and rename, so an interrupted import leaves nothing behind."""
    destination.parent.mkdir(parents=True, exist_ok=True)
    staging = destination.with_name(f".{destination.name}.{uuid4().hex}.staging")
    staging.mkdir()
    try:
        for name, value in documents.items():
            (staging / name).write_text(
                json.dumps(value, ensure_ascii=True, indent=2, sort_keys=True) + "\n",
                encoding="ascii",
            )
        staging.rename(destination)
    finally:
        if staging.exists():
            shutil.rmtree(staging)
