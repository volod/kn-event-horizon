"""Verify a book-ocr knowledge package against its own manifest and KN's pinned contract.

Package text is data. Members are parsed as JSON or Turtle and never executed. A missing,
changed, or unlisted member, a contract KN has not reviewed, a member that records another class
than the manifest, and a corpus that differs from its publication history are refused before
anything is staged.
"""

import hashlib
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from kn.books.contract import (
    LICENCES,
    MANIFEST,
    METADATA_SUFFIX,
    PACKAGE_CONTRACT,
    PACKAGE_KIND,
    PACKAGE_VERSION,
    PINNED_CONTRACTS,
    SHA256,
)
from kn.books.history import PublicationHistory, check_documents, read_history
from kn.books.members import check_members, json_object
from kn.books.scan_condition import ScanCondition, member_path, read_scan_condition
from kn.engine.packages.files import (
    PackageError,
    PackageLimits,
    read_package_files,
    snapshot_identity,
)
from kn.keys.registry import KEY_REGISTRY_SHA256

# Members that name the book they describe, and those of them that also carry its class.
_CLASSED_ROLES = frozenset({"ontology", "mappings", "graph", "review-summary", "metadata"})
_SOURCE_ROLES = _CLASSED_ROLES | {"identity", "anchors"}
# Manifest text that the reports and evidence read; checked before anything is staged.
_HEADER_TEXT = ("book_ocr_version", "kn_ontology_version", "run_id", "captured_at", "language")


@dataclass(frozen=True, slots=True)
class BookPackage:
    identity: str
    manifest_sha256: str
    manifest: dict[str, Any]
    files: dict[str, bytes]
    roles: dict[str, str]
    scan_condition: ScanCondition
    history: PublicationHistory

    @property
    def licence(self) -> str:
        return str(self.manifest["licence"])

    @property
    def source_sha256(self) -> str:
        return str(self.manifest["source"]["sha256"])

    @property
    def citation(self) -> str:
        return str(self.manifest["identity"]["citation"])

    def json(self, path: str) -> dict[str, Any]:
        return json_object(self.files[path], path)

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
    manifest = json_object(files[MANIFEST], MANIFEST)
    try:
        _check_header(manifest)
        source = manifest["source"]
        roles = check_members(manifest, files)
        condition = read_scan_condition(
            files[member_path(source["sha256"])],
            source["sha256"],
            source["page_count"],
            manifest["licence"],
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
        history=read_history(files, roles, source["sha256"]),
    )
    _check_book(package)
    check_documents(
        package.history,
        {
            path: (files[path], package.json(path + METADATA_SUFFIX))
            for path in package.members("document")
        },
    )
    return package


def _check_header(manifest: dict[str, Any]) -> None:
    if (manifest["kind"], manifest["schema_id"], manifest["schema_version"]) != (
        PACKAGE_KIND,
        PACKAGE_CONTRACT,
        PACKAGE_VERSION,
    ):
        raise PackageError("package_version", MANIFEST)
    texts = [manifest[field] for field in _HEADER_TEXT] + [manifest["identity"]["citation"]]
    if not all(isinstance(value, str) for value in texts):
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
    if manifest["key_registry_sha256"] != KEY_REGISTRY_SHA256:
        raise PackageError("key_registry", MANIFEST)


def _check_book(package: BookPackage) -> None:
    """The declared class and book are on every member that can carry them, with no other value."""
    book = package.source_sha256
    named = {
        "source_sha256": book,
        "payload_digest": book,
        "source_uri": f"urn:sha256:{book}",
        "document_citation": package.citation,
        "citation": package.citation,
    }
    for path, role in package.roles.items():
        if role not in _SOURCE_ROLES:
            continue
        record = package.json(path)
        if role in _CLASSED_ROLES and record.get("licence") != package.licence:
            raise PackageError("member_licence", path)
        if any(record.get(key, value) != value for key, value in named.items()):
            raise PackageError("source_mismatch", path)
    if package.scan_condition.document_citation != package.citation:
        raise PackageError("source_mismatch", member_path(book))
