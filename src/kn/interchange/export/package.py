"""Deterministic package bytes, verification, and an atomic publish."""

import hashlib
import logging
from collections.abc import Callable
from pathlib import Path

from kn.archive.files import mkdirs, publish, synced_write
from kn.contracts.exports import artifact_json
from kn.contracts.model import canonical
from kn.evidence.ranking import Audience
from kn.interchange.claim_reference import PRODUCER_ID
from kn.interchange.errors import InterchangeError, problem
from kn.interchange.export.model import Snapshot, attributed
from kn.interchange.export.select import select
from kn.interchange.model import (
    CONTRACT_VERSION,
    EXCLUSION_REASONS,
    InterchangeContract,
    document_name,
)
from kn.interchange.newer_minor import is_newer_minor, present_form
from kn.interchange.package_files import (
    LOSS_NAME,
    MANIFEST_NAME,
    PackageFrame,
    parse_object,
    read_file,
    read_frame,
    unique_objects,
    zip_members,
)
from kn.interchange.package_ties import refuse_ties
from kn.interchange.validate import validate

_LOG = logging.getLogger(__name__)
_GENERATOR = hashlib.sha256(b"kn.interchange.export 0.1.0\n").hexdigest()
PACKAGE_NAME = "package.zip"
PARTIAL_NAME = ".package.zip.partial"
_HOLDER = "owner"
_BASIS = "snapshot"


def build_package(
    snapshot: Snapshot,
    contract: InterchangeContract,
    audience: Audience,
    *,
    producer_instance_id: str,
    rights_profile: str = "permitted",
    classes: frozenset[str] | None = None,
) -> bytes:
    """ZIP bytes for one snapshot. The same snapshot and options produce the same bytes."""
    _producer(producer_instance_id)
    stated = attributed(snapshot, producer_instance_id)
    chosen = select(stated, contract, audience, classes=classes)
    members = _class_files(chosen.documents)
    loss = {"contract_version": CONTRACT_VERSION, "items": list(chosen.losses)}
    loss_bytes = artifact_json(loss).encode("ascii")
    manifest = _manifest(
        snapshot,
        contract,
        members,
        loss_bytes,
        producer_instance_id=producer_instance_id,
        rights_profile=rights_profile,
        excluded=chosen.excluded,
        scope=_scope(contract, classes),
    )
    validate(loss, "loss_report", contract)
    validate(manifest, "package_manifest", contract)
    members[LOSS_NAME] = loss_bytes
    members[MANIFEST_NAME] = artifact_json(manifest).encode("ascii")
    payload = zip_members(members)
    verify_bytes(payload, contract)
    return payload


def verify_bytes(payload: bytes, contract: InterchangeContract) -> dict[str, object]:
    """Check a package of this version or a newer minor, and name what the newer minor added."""
    return _verify_members(read_frame(payload), contract)


def verify_package(path: Path, contract: InterchangeContract) -> dict[str, object]:
    """Check a package file. A link or a partial archive is refused."""
    return verify_bytes(read_file(path), contract)


def publish_package(data_dir: Path, payload: bytes, check: Callable[[bytes], None]) -> Path:
    """Verify, write a hidden partial, verify the bytes on disk, then publish the name."""
    check(payload)
    digest = hashlib.sha256(payload).hexdigest()
    run = data_dir / "interchange" / digest
    final = run / PACKAGE_NAME
    partial = run / PARTIAL_NAME
    if final.is_file() and final.read_bytes() == payload:
        return final
    mkdirs(run)
    if partial.exists():
        partial.unlink()
    try:
        synced_write(partial, payload)
        check(partial.read_bytes())
        publish(partial, final, data_dir)
    except Exception:
        if partial.exists():
            partial.unlink()
        _remove_empty(run)
        raise
    _LOG.info("exported interchange package %s", digest)
    return final


def source_counts(
    snapshot: Snapshot, contract: InterchangeContract, audience: Audience
) -> tuple[dict[str, int], dict[str, int]]:
    """Written and rights-excluded field counts by source, for one audience."""
    chosen = select(snapshot, contract, audience)
    return chosen.written_sources, chosen.excluded_sources


def _class_files(documents: tuple[tuple[str, dict[str, object]], ...]) -> dict[str, bytes]:
    grouped: dict[str, list[dict[str, object]]] = {}
    for class_id, document in documents:
        grouped.setdefault(class_id, []).append(document)
    files: dict[str, bytes] = {}
    for class_id in sorted(grouped):
        lines = sorted(grouped[class_id], key=_record_key)
        files[f"classes/{class_id}.jsonl"] = "".join(
            canonical(line) + "\n" for line in lines
        ).encode("ascii")
    return files


def _manifest(
    snapshot: Snapshot,
    contract: InterchangeContract,
    files: dict[str, bytes],
    loss: bytes,
    *,
    producer_instance_id: str,
    rights_profile: str,
    excluded: dict[str, int],
    scope: list[str],
) -> dict[str, object]:
    entries: list[dict[str, object]] = []
    records = 0
    for path in sorted(files):
        count = files[path].count(b"\n")
        records += count
        entries.append(
            {
                "class": path.removeprefix("classes/").removesuffix(".jsonl"),
                "count": count,
                "media_type": "application/x-ndjson",
                "path": path,
                "sha256": hashlib.sha256(files[path]).hexdigest(),
            }
        )
    return {
        "as_of": snapshot.as_of,
        "contract_digest": contract.digest,
        "contract_version": contract.version,
        "counts": {"files": len(entries), "records": records},
        "excluded_counts": [
            {"count": excluded.get(reason, 0), "reason": reason} for reason in EXCLUSION_REASONS
        ],
        "files": entries,
        "generator_digest": _GENERATOR,
        "kind": "full",
        "loss_report_sha256": hashlib.sha256(loss).hexdigest(),
        "producer_instance_id": producer_instance_id,
        "rights": {"basis": _BASIS, "holder": _HOLDER, "profile": rights_profile},
        "scope": {"classes": scope, "filters": []},
        "watermark": None,
    }


def _record_key(item: dict[str, object]) -> tuple[str, str]:
    """Object id, or subject plus fields, so repeated observations sort stably."""
    fields = canonical(item.get("fields", []))
    if "lifecycle" in item and "kn_id" in item:
        return (str(item["kn_id"]), "")
    if "subject_kn_id" in item:
        return (str(item["subject_kn_id"]), fields)
    return (f"{item.get('source_kn_id')}\n{item.get('target_kn_id')}", fields)


def _scope(contract: InterchangeContract, classes: frozenset[str] | None) -> list[str]:
    """Every class this export covered, with or without records."""
    covered = set(contract.classes_by_id)
    return sorted(covered if classes is None else covered & classes)


def _verify_members(frame: PackageFrame, contract: InterchangeContract) -> dict[str, object]:
    manifest, loss = frame.manifest, frame.loss_report
    extensions: tuple[str, ...] = ()
    records = tuple(parse_object(line) for line in frame.lines())
    unique_objects(records)
    version = manifest.get("contract_version")
    if is_newer_minor(version, contract):
        present = present_form(manifest, loss, records, contract)
        manifest, loss, records = present.manifest, present.loss_report, present.records
        extensions = present.extensions
    elif manifest.get("contract_digest") != contract.digest:
        raise InterchangeError(
            [problem(("contract_digest",), "version", "use the digest of this contract")]
        )
    validate(manifest, "package_manifest", contract)
    validate(loss, "loss_report", contract)
    for record in records:
        name = document_name(contract, str(record.get("class")))
        validate(record, name or "object_record", contract)
    refuse_ties(records, contract)
    return {
        "contract_version": version,
        "extensions": list(extensions),
        "files": len(frame.files),
        "records": len(frame.lines()),
    }


def _producer(value: str) -> None:
    if PRODUCER_ID.fullmatch(value) is None:
        raise InterchangeError(
            [problem(("producer_instance_id",), "manifest", "use a producer instance id")]
        )


def _remove_empty(path: Path) -> None:
    if path.is_dir() and not any(path.iterdir()):
        path.rmdir()
