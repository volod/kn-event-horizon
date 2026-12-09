"""Verify a book-ocr knowledge package against its own manifest and KN's pinned contract.

Package text is data. Members are parsed as JSON or Turtle and never executed. A missing,
changed, or unlisted member, a contract KN has not reviewed, and a member that records another
class than the manifest are refused before anything is staged.
"""

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from kn.books.contract import (
    CITATIONS_SUFFIX,
    CORPUS_DIRECTORY,
    DOCUMENT_SUFFIX,
    FIXED_MEMBERS,
    LICENCES,
    MANIFEST,
    METADATA_SUFFIX,
    PACKAGE_CONTRACT,
    PACKAGE_KIND,
    PACKAGE_VERSION,
    PINNED_CONTRACTS,
    REFERENCES_SUFFIX,
    SCAN_CONDITION_CONTRACT,
    SCAN_CONDITION_ROLE,
    SHA256,
)
from kn.books.scan_condition import ScanCondition, member_path, read_scan_condition
from kn.engine.packages.files import (
    PackageError,
    PackageLimits,
    read_package_files,
    snapshot_identity,
)

_RECORD_ROLES = frozenset({"ontology", "mappings", "graph", "review-summary"})
# Manifest text that the reports and evidence read; checked before anything is staged.
_HEADER_TEXT = ("book_ocr_version", "kn_ontology_version", "run_id", "captured_at", "language")
_ROLE_CONTRACTS = {
    "citations": "llb.pdf-citations",
    "references": "book-ocr.references",
    "ontology": "kn-ontology.ontology",
    "mappings": "kn-ontology.taxonomy-mappings",
    "graph": "kn-ontology.knowledge-graph",
    "review-summary": "book-ocr.review-summary",
    SCAN_CONDITION_ROLE: SCAN_CONDITION_CONTRACT,
}
_CORPUS_SUFFIXES = (
    (CITATIONS_SUFFIX, "citations"),
    (REFERENCES_SUFFIX, "references"),
    (METADATA_SUFFIX, "metadata"),
    (DOCUMENT_SUFFIX, "document"),
)


@dataclass(frozen=True, slots=True)
class BookPackage:
    identity: str
    manifest_sha256: str
    manifest: dict[str, Any]
    files: dict[str, bytes]
    roles: dict[str, str]
    scan_condition: ScanCondition

    @property
    def licence(self) -> str:
        return str(self.manifest["licence"])

    @property
    def source_sha256(self) -> str:
        return str(self.manifest["source"]["sha256"])

    def json(self, path: str) -> dict[str, Any]:
        return _json(self.files[path], path)

    def decoded(self, path: str) -> str:
        try:
            return self.files[path].decode("utf-8")
        except UnicodeDecodeError:
            raise PackageError("member_encoding", path) from None

    def members(self, role: str) -> list[str]:
        return sorted(path for path, member_role in self.roles.items() if member_role == role)


def read_book_package(path: Path, limits: PackageLimits) -> BookPackage:
    return verify_book_files(read_package_files(path, limits))


def verify_book_files(files: dict[str, bytes]) -> BookPackage:
    if MANIFEST not in files:
        raise PackageError("missing_member", MANIFEST)
    manifest = _json(files[MANIFEST], MANIFEST)
    try:
        _check_header(manifest)
        source = manifest["source"]
        scan_path = member_path(source["sha256"])
        roles = _check_members(manifest, files, scan_path)
        condition = read_scan_condition(
            files[scan_path], source["sha256"], source["page_count"], manifest["licence"]
        )
    except (KeyError, TypeError, AttributeError):
        raise PackageError("member_shape", MANIFEST) from None
    package = BookPackage(
        identity=snapshot_identity(files),
        manifest_sha256=hashlib.sha256(files[MANIFEST]).hexdigest(),
        manifest=manifest,
        files=files,
        roles=roles,
        scan_condition=condition,
    )
    _check_classes(package)
    return package


def _json(data: bytes, path: str) -> dict[str, Any]:
    try:
        value = json.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        raise PackageError("member_json", path) from None
    if not isinstance(value, dict):
        raise PackageError("member_shape", path)
    return value


def _check_header(manifest: dict[str, Any]) -> None:
    if (manifest["kind"], manifest["schema_id"], manifest["schema_version"]) != (
        PACKAGE_KIND,
        PACKAGE_CONTRACT,
        PACKAGE_VERSION,
    ):
        raise PackageError("package_version", MANIFEST)
    if not all(isinstance(manifest[field], str) for field in _HEADER_TEXT):
        raise PackageError("member_shape", MANIFEST)
    if manifest["licence"] not in LICENCES:
        raise PackageError("unknown_licence", MANIFEST)
    if not SHA256.fullmatch(manifest["source"]["sha256"]):
        raise PackageError("source_digest", MANIFEST)
    declared = {
        item["schema_id"]: (item["schema_version"], item["sha256"])
        for item in manifest["contracts"]
    }
    if declared != dict(PINNED_CONTRACTS) or len(declared) != len(manifest["contracts"]):
        raise PackageError("contract_drift", MANIFEST)


def _check_members(
    manifest: dict[str, Any], files: dict[str, bytes], scan_path: str
) -> dict[str, str]:
    roles: dict[str, str] = {}
    for member in manifest["members"]:
        path = member["path"]
        if path in roles or path == MANIFEST:
            raise PackageError("duplicate_name", path)
        roles[path] = _check_member(member, files, scan_path)
    unlisted = sorted(set(files) - set(roles) - {MANIFEST})
    if unlisted:
        raise PackageError("unlisted_member", unlisted[0])
    missing = sorted(set(FIXED_MEMBERS) - set(roles))
    if missing:
        raise PackageError("missing_member", missing[0])
    if scan_path not in roles:
        raise PackageError("missing_member", scan_path)
    _check_sidecars(roles)
    return roles


def _check_sidecars(roles: dict[str, str]) -> None:
    documents = {path for path, role in roles.items() if role == "document"}
    expected = {
        sidecar
        for path in documents
        for sidecar in (
            path.removesuffix(DOCUMENT_SUFFIX) + CITATIONS_SUFFIX,
            path + REFERENCES_SUFFIX,
            path + METADATA_SUFFIX,
        )
    }
    missing = sorted(expected - roles.keys())
    if missing:
        raise PackageError("missing_member", missing[0])
    sidecars = {
        path for path, role in roles.items() if role in {"citations", "references", "metadata"}
    }
    orphaned = sorted(sidecars - expected)
    if orphaned:
        raise PackageError("member_role", orphaned[0])


def _check_member(member: dict[str, Any], files: dict[str, bytes], scan_path: str) -> str:
    """The member exists with its listed digest, role, and a contract KN has reviewed."""
    path, role = member["path"], member["role"]
    if path not in files:
        raise PackageError("missing_member", path)
    data = files[path]
    if hashlib.sha256(data).hexdigest() != member["sha256"] or len(data) != member["size_bytes"]:
        raise PackageError("member_digest", path)
    if not _member_role_matches(path, role, scan_path):
        raise PackageError("member_role", path)
    schema = member["schema_id"]
    if schema != _ROLE_CONTRACTS.get(role):
        raise PackageError("contract_drift", path)
    if schema is not None:
        record = _json(data, path)
        if (record.get("schema_id"), record.get("schema_version")) != (
            schema,
            PINNED_CONTRACTS[schema][0],
        ):
            raise PackageError("contract_drift", path)
    return str(role)


def _member_role_matches(path: str, role: str, scan_path: str) -> bool:
    if path == scan_path:
        return role == SCAN_CONDITION_ROLE
    if path in FIXED_MEMBERS:
        return role == FIXED_MEMBERS[path]
    filename = path.removeprefix(CORPUS_DIRECTORY)
    if filename == path or "/" in filename:
        return False
    return any(
        filename.endswith(suffix) and role == expected for suffix, expected in _CORPUS_SUFFIXES
    )


def _check_classes(package: BookPackage) -> None:
    """The declared class and book are on every member that can carry them, with no other value."""
    book = package.source_sha256
    sources = {"source_sha256": book, "payload_digest": book, "source_uri": f"urn:sha256:{book}"}
    for path, role in package.roles.items():
        if role in _RECORD_ROLES or role == "metadata":
            record = package.json(path)
            if record.get("licence") != package.licence:
                raise PackageError("member_licence", path)
            if any(record.get(key, value) != value for key, value in sources.items()):
                raise PackageError("source_mismatch", path)
