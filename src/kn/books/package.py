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
    CORPUS_DIRECTORY,
    CORPUS_ROLES,
    FIXED_MEMBERS,
    LICENCES,
    MANIFEST,
    PACKAGE_CONTRACT,
    PACKAGE_KIND,
    PACKAGE_VERSION,
    PINNED_CONTRACTS,
    SHA256,
)
from kn.engine.packages.files import (
    PackageError,
    PackageLimits,
    read_package_files,
    snapshot_identity,
)

_RECORD_ROLES = frozenset({"ontology", "mappings", "graph", "review-summary"})


@dataclass(frozen=True, slots=True)
class BookPackage:
    identity: str
    manifest_sha256: str
    manifest: dict[str, Any]
    files: dict[str, bytes]
    roles: dict[str, str]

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
        roles = _check_members(manifest, files)
    except (KeyError, TypeError, AttributeError):
        raise PackageError("member_shape", MANIFEST) from None
    package = BookPackage(
        identity=snapshot_identity(files),
        manifest_sha256=hashlib.sha256(files[MANIFEST]).hexdigest(),
        manifest=manifest,
        files=files,
        roles=roles,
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
    if manifest["licence"] not in LICENCES:
        raise PackageError("unknown_licence", MANIFEST)
    if not SHA256.fullmatch(manifest["source"]["sha256"]):
        raise PackageError("source_digest", MANIFEST)
    declared = {
        item["schema_id"]: (item["schema_version"], item["sha256"])
        for item in manifest["contracts"]
    }
    if declared != dict(PINNED_CONTRACTS):
        raise PackageError("contract_drift", MANIFEST)


def _check_members(manifest: dict[str, Any], files: dict[str, bytes]) -> dict[str, str]:
    roles: dict[str, str] = {}
    for member in manifest["members"]:
        path = member["path"]
        if path in roles or path == MANIFEST:
            raise PackageError("duplicate_name", path)
        roles[path] = _check_member(member, files)
    unlisted = sorted(set(files) - set(roles) - {MANIFEST})
    if unlisted:
        raise PackageError("unlisted_member", unlisted[0])
    missing = sorted(set(FIXED_MEMBERS) - set(roles))
    if missing:
        raise PackageError("missing_member", missing[0])
    return roles


def _check_member(member: dict[str, Any], files: dict[str, bytes]) -> str:
    """The member exists with its listed digest, role, and a contract KN has reviewed."""
    path, role = member["path"], member["role"]
    if path not in files:
        raise PackageError("missing_member", path)
    data = files[path]
    if hashlib.sha256(data).hexdigest() != member["sha256"] or len(data) != member["size_bytes"]:
        raise PackageError("member_digest", path)
    corpus = path.startswith(CORPUS_DIRECTORY) and role in CORPUS_ROLES
    if role != FIXED_MEMBERS.get(path) and not corpus:
        raise PackageError("member_role", path)
    schema = member["schema_id"]
    if schema is not None and schema not in PINNED_CONTRACTS:
        raise PackageError("contract_drift", path)
    return str(role)


def _check_classes(package: BookPackage) -> None:
    """The declared class is on every member that can carry it, with no other value."""
    for path, role in package.roles.items():
        if role in _RECORD_ROLES or role == "metadata":
            record = package.json(path)
            if record.get("licence") != package.licence:
                raise PackageError("member_licence", path)
            if record.get("source_sha256", package.source_sha256) != package.source_sha256:
                raise PackageError("source_mismatch", path)
