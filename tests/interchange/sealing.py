"""Package bytes from hand-written records, and the records that a verified package holds."""

import hashlib
from collections.abc import Mapping, Sequence
from typing import Any

from kn.contracts.exports import artifact_json
from kn.contracts.model import canonical
from kn.interchange.export.package import verify_bytes
from kn.interchange.model import CONTRACT_VERSION, EXCLUSION_REASONS, InterchangeContract
from kn.interchange.package_files import (
    LOSS_NAME,
    MANIFEST_NAME,
    parse_object,
    read_frame,
    zip_members,
)
from kn.interchange.validate import validate

_GENERATOR = "e" * 64


def seal_package(
    records: Sequence[Mapping[str, Any]],
    contract: InterchangeContract,
    *,
    producer: str,
    as_of: str,
    rights: str = "permitted",
    kind: str = "full",
    watermark: str | None = None,
) -> bytes:
    """ZIP bytes for records already at the loaded contract version."""
    grouped: dict[str, list[Mapping[str, Any]]] = {}
    for record in records:
        grouped.setdefault(str(record["class"]), []).append(record)
    files = {f"classes/{class_id}.jsonl": _jsonl(grouped[class_id]) for class_id in sorted(grouped)}
    loss = artifact_json({"contract_version": CONTRACT_VERSION, "items": []}).encode("ascii")
    manifest = _seal_manifest(
        contract,
        files,
        loss,
        producer=producer,
        as_of=as_of,
        rights=rights,
        kind=kind,
        watermark=watermark,
    )
    validate(manifest, "package_manifest", contract)
    validate(parse_object(loss), "loss_report", contract)
    members = {
        **files,
        LOSS_NAME: loss,
        MANIFEST_NAME: artifact_json(manifest).encode("ascii"),
    }
    return zip_members(members)


def read_records(payload: bytes, contract: InterchangeContract) -> tuple[dict[str, Any], ...]:
    """The records of a package that `kn interchange validate` accepts."""
    verify_bytes(payload, contract)
    return tuple(parse_object(line) for line in read_frame(payload).lines())


def _jsonl(records: Sequence[Mapping[str, Any]]) -> bytes:
    lines = sorted(records, key=lambda item: canonical(dict(item)))
    return "".join(canonical(dict(line)) + "\n" for line in lines).encode("ascii")


def _seal_manifest(
    contract: InterchangeContract,
    files: dict[str, bytes],
    loss: bytes,
    *,
    producer: str,
    as_of: str,
    rights: str,
    kind: str,
    watermark: str | None,
) -> dict[str, Any]:
    entries: list[dict[str, Any]] = []
    total = 0
    for path in sorted(files):
        count = files[path].count(b"\n")
        total += count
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
        "as_of": as_of,
        "contract_digest": contract.digest,
        "contract_version": contract.version,
        "counts": {"files": len(entries), "records": total},
        "excluded_counts": [{"count": 0, "reason": reason} for reason in EXCLUSION_REASONS],
        "files": entries,
        "generator_digest": _GENERATOR,
        "kind": kind,
        "loss_report_sha256": hashlib.sha256(loss).hexdigest(),
        "producer_instance_id": producer,
        "rights": {"basis": "snapshot", "holder": "owner", "profile": rights},
        "scope": {"classes": [str(entry["class"]) for entry in entries], "filters": []},
        "watermark": watermark,
    }
