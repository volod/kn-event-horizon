"""Stage a reviewed import of a book-ocr knowledge package under DATA_DIR.

The import verifies the package, binds its class to the source's reviewed rights, builds a
page-and-span evidence row for every resolvable span of every document, and classifies every
proposed concept, mapping, and relation. It writes nothing to the database and never edits
reviewed seeds: the staged reconciliation is input to KN review. The same package under the
same configuration, code, and reviewed vocabulary is `not_modified`.
"""

import json
import logging
import re
import shutil
from collections import Counter
from dataclasses import asdict
from pathlib import Path
from typing import Any
from uuid import uuid4

from kn.books.package import BookPackage, read_book_package
from kn.books.profile import book_source_profile, profile_summary
from kn.books.verification import (
    VerifiedBook,
    book_evidence,
    code_digest,
    reviewed_vocabulary,
    verify_book,
)
from kn.engine.packages.files import PackageError
from kn.evidence.model import Evidence
from kn.keys.recipe import STAGED_FETCH
from kn.keys.registry import derive

_LOG = logging.getLogger(__name__)
IMPORT_DIRECTORY = "book-import"
IMPORT_FILE = "import.json"
_UNSAFE = re.compile(r"[^A-Za-z0-9_.-]")


def import_book_package(package_path: Path, config_path: Path, data_dir: Path) -> dict[str, Any]:
    profile = book_source_profile(config_path)
    package = read_book_package(package_path, profile.limits)
    vocabulary = reviewed_vocabulary()
    code = code_digest(vocabulary)
    fields = {
        "snapshot": package.identity,
        "config_sha256": profile.config_digest,
        "code_sha256": code,
    }
    key = derive("bookimport", fields).text
    destination = data_dir / IMPORT_DIRECTORY / _UNSAFE.sub("_", profile.source_id) / key
    if (destination / IMPORT_FILE).is_file():
        return _unchanged(destination, package)
    book = verify_book(package, profile.options, profile.domain, vocabulary)
    evidence = evidence_rows(
        book_evidence(
            book.documents,
            book.rights,
            profile.source_id,
            derive(STAGED_FETCH, {"snapshot": package.identity}).text,
            book.origin_uri,
            book.captured_at,
            code,
        )
    )
    rows = [asdict(row) for row in book.scheme.rows]
    summary = {
        "import_key": key,
        "snapshot_identity": package.identity,
        "manifest_sha256": package.manifest_sha256,
        "code_digest": code,
        "source": profile_summary(profile),
        "package": _package_summary(package),
        "rights": book.rights.row(),
        "scheme": book.scheme.scheme_row(package),
        "documents": len(book.documents),
        "documents_without_evidence": _without_evidence(book),
        "evidence": len(evidence),
        "counts": _counts(rows),
        "quality": book.quality,
        "report": str(destination / "reconciliation.json"),
    }
    reconciliation = {"scheme": book.scheme.scheme_row(package), "rows": rows}
    files = {"evidence.json": evidence, "reconciliation.json": reconciliation, IMPORT_FILE: summary}
    if not _publish(destination, files):
        return _unchanged(destination, package)
    return {**summary, "status": "success"}


def evidence_rows(evidence: tuple[Evidence, ...]) -> list[dict[str, Any]]:
    return [{"evidence_id": item.key, **item.model_dump(mode="json")} for item in evidence]


def _unchanged(destination: Path, package: BookPackage) -> dict[str, Any]:
    _LOG.info("book package %s is unchanged", package.identity)
    return {
        **_stored(destination / IMPORT_FILE, destination.name, package),
        "status": "not_modified",
    }


def _stored(path: Path, key: str, package: BookPackage) -> dict[str, Any]:
    """The result that KN stored for this import. A changed file is refused, never reported."""
    try:
        stored = json.loads(path.read_bytes())
    except ValueError:
        stored = None
    expected = {"import_key": key, "snapshot_identity": package.identity}
    if not isinstance(stored, dict) or not expected.items() <= stored.items():
        raise PackageError("stored_result", str(path))
    return stored


def _without_evidence(book: VerifiedBook) -> list[str]:
    return sorted(
        doc_id for doc_id, document in book.documents.items() if not any(document.evidence_spans())
    )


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
        "publication_history": package.history.summary(),
    }


def _counts(rows: list[dict[str, Any]]) -> dict[str, dict[str, int]]:
    counts: dict[str, Counter[str]] = {}
    for row in rows:
        counts.setdefault(row["kind"], Counter())[row["status"]] += 1
    return {kind: dict(sorted(counter.items())) for kind, counter in sorted(counts.items())}


def _publish(destination: Path, documents: dict[str, Any]) -> bool:
    """Write beside the target and rename, so an interrupted import leaves nothing behind.

    False when a concurrent import with the same key published first: the same key names the
    same package, configuration, code, and vocabulary, so its files are this import's files.
    """
    destination.parent.mkdir(parents=True, exist_ok=True)
    staging = destination.with_name(f".{destination.name}.{uuid4().hex}.staging")
    staging.mkdir()
    try:
        for name, value in documents.items():
            (staging / name).write_text(
                json.dumps(value, ensure_ascii=True, indent=2, sort_keys=True) + "\n",
                encoding="ascii",
            )
        try:
            staging.rename(destination)
        except OSError:
            if not (destination / IMPORT_FILE).is_file():
                raise
            return False
        return True
    finally:
        if staging.exists():
            shutil.rmtree(staging)
