"""What each package member is: its path, role, digest, sidecars, and reviewed contract."""

import hashlib
import json
from collections.abc import Mapping
from typing import Any

from kn.books.contract import (
    CITATIONS_SUFFIX,
    CORPUS_DIRECTORY,
    DOCUMENT_KEY,
    DOCUMENT_SUFFIX,
    FIXED_MEMBERS,
    HISTORY_CONTRACT,
    HISTORY_ROLE,
    MANIFEST,
    METADATA_SUFFIX,
    PINNED_CONTRACTS,
    REFERENCES_SUFFIX,
    SCAN_CONDITION_CONTRACT,
    SCAN_CONDITION_ROLE,
    SEGMENTATION_CONTRACT,
    SEGMENTATION_PREFIX,
    SEGMENTATION_ROLE,
    SEGMENTATION_SUFFIX,
    SHA256,
)
from kn.books.history import history_path
from kn.books.scan_condition import member_path
from kn.engine.packages.files import PackageError

_ROLE_CONTRACTS = {
    "citations": "llb.pdf-citations",
    "references": "book-ocr.references",
    "ontology": "kn-ontology.ontology",
    "mappings": "kn-ontology.taxonomy-mappings",
    "graph": "kn-ontology.knowledge-graph",
    "review-summary": "book-ocr.review-summary",
    "identity": "book-ocr.document-identity",
    "anchors": "book-ocr.content-anchors",
    SCAN_CONDITION_ROLE: SCAN_CONDITION_CONTRACT,
    HISTORY_ROLE: HISTORY_CONTRACT,
    SEGMENTATION_ROLE: SEGMENTATION_CONTRACT,
}
_SIDECAR_ROLES = frozenset({"citations", "references", "metadata"})
_CORPUS_SUFFIXES = (
    (CITATIONS_SUFFIX, "citations"),
    (REFERENCES_SUFFIX, "references"),
    (METADATA_SUFFIX, "metadata"),
    (DOCUMENT_SUFFIX, "document"),
)


def json_object(data: bytes, path: str) -> dict[str, Any]:
    try:
        value = json.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        raise PackageError("member_json", path) from None
    if not isinstance(value, dict):
        raise PackageError("member_shape", path)
    return value


def document_id(path: str) -> str:
    """The `book` key that a document member's file name carries."""
    return path.removeprefix(CORPUS_DIRECTORY).removesuffix(DOCUMENT_SUFFIX)


def check_members(manifest: dict[str, Any], files: dict[str, bytes]) -> dict[str, str]:
    """The role of every listed member, once the manifest and the files agree."""
    source = manifest["source"]["sha256"]
    required = {
        **FIXED_MEMBERS,
        member_path(source): SCAN_CONDITION_ROLE,
        history_path(source): HISTORY_ROLE,
    }
    roles: dict[str, str] = {}
    for member in manifest["members"]:
        path = member["path"]
        if path in roles or path == MANIFEST:
            raise PackageError("duplicate_name", path)
        roles[path] = _check_member(member, files, required)
    unlisted = sorted(set(files) - set(roles) - {MANIFEST})
    if unlisted:
        raise PackageError("unlisted_member", unlisted[0])
    missing = sorted(set(required) - set(roles))
    if missing:
        raise PackageError("missing_member", missing[0])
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
    sidecars = {path for path, role in roles.items() if role in _SIDECAR_ROLES}
    orphaned = sorted(sidecars - expected)
    if orphaned:
        raise PackageError("member_role", orphaned[0])


def _check_member(
    member: dict[str, Any], files: dict[str, bytes], required: Mapping[str, str]
) -> str:
    """The member exists with its listed digest, role, and a contract KN has reviewed."""
    path, role = member["path"], member["role"]
    if path not in files:
        raise PackageError("missing_member", path)
    data = files[path]
    if hashlib.sha256(data).hexdigest() != member["sha256"] or len(data) != member["size_bytes"]:
        raise PackageError("member_digest", path)
    if role != (required.get(path) or _corpus_role(path)):
        raise PackageError("member_role", path)
    if role == "document" and not DOCUMENT_KEY.fullmatch(document_id(path)):
        raise PackageError("document_key", path)
    schema = member["schema_id"]
    if schema != _ROLE_CONTRACTS.get(role):
        raise PackageError("contract_drift", path)
    if schema is not None:
        record = json_object(data, path)
        if (record.get("schema_id"), record.get("schema_version")) != (
            schema,
            PINNED_CONTRACTS[schema][0],
        ):
            raise PackageError("contract_drift", path)
    return str(role)


def _corpus_role(path: str) -> str | None:
    name = path.removeprefix(SEGMENTATION_PREFIX).removesuffix(SEGMENTATION_SUFFIX)
    if SHA256.fullmatch(name) and path == f"{SEGMENTATION_PREFIX}{name}{SEGMENTATION_SUFFIX}":
        return SEGMENTATION_ROLE
    filename = path.removeprefix(CORPUS_DIRECTORY)
    if filename == path or "/" in filename:
        return None
    return next((role for suffix, role in _CORPUS_SUFFIXES if filename.endswith(suffix)), None)
