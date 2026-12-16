"""Open a package ZIP, upgrade it, and refuse a forbidden licence before any write."""

import hashlib
from collections.abc import Mapping, Sequence
from typing import Any

from kn.contracts.exports import artifact_json
from kn.contracts.model import canonical
from kn.interchange.errors import InterchangeError, problem
from kn.interchange.evolution.model import UpgradeChain, parse_version
from kn.interchange.evolution.package import read_package
from kn.interchange.import_model import FORBIDDEN, PACKAGE_CODE, OpenedPackage
from kn.interchange.model import (
    CONTRACT_VERSION,
    EXCLUSION_REASONS,
    InterchangeContract,
    document_name,
)
from kn.interchange.package_files import (
    LOSS_NAME,
    MANIFEST_NAME,
    parse_object,
    read_frame,
    unique_objects,
    zip_members,
)
from kn.interchange.validate import validate


def open_package(
    payload: bytes, contract: InterchangeContract, chain: UpgradeChain
) -> OpenedPackage:
    """Upgrade an older package, then validate it. A forbidden licence is refused."""
    frame = read_frame(payload)
    manifest = frame.manifest
    records = [parse_object(line) for line in frame.lines()]
    version = str(manifest.get("contract_version"))
    extensions: tuple[str, ...] = ()
    if version == contract.version:
        validate(manifest, "package_manifest", contract)
        validate(frame.loss_report, "loss_report", contract)
    else:
        skipped: tuple[str, ...] = ()
        if parse_version(version) > parse_version(contract.version):
            records, skipped = _known_classes(records, contract)
        records, extensions = _upgrade(records, version, contract, chain)
        extensions = (*skipped, *extensions)
    prepared = tuple(_prepare(record, contract, extensions) for record in records)
    for record in prepared:
        name = document_name(contract, str(record.get("class")))
        if name is None:
            raise InterchangeError([problem(("class",), "reference", "use a known class")])
        validate(record, name, contract)
    unique_objects(prepared)
    _rights(manifest, prepared)
    _lifecycle(prepared)
    return OpenedPackage(manifest, prepared, extensions)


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


def _upgrade(
    records: list[dict[str, Any]],
    version: str,
    contract: InterchangeContract,
    chain: UpgradeChain,
) -> tuple[list[dict[str, Any]], tuple[str, ...]]:
    document = {"contract_version": version, "records": _with_identity(records)}
    read = read_package(
        document,
        reader=contract.version,
        chain=chain,
        known_fields=set(contract.fields_by_id),
    )
    upgraded = read.document.get("records")
    if not isinstance(upgraded, list):
        raise InterchangeError([problem(("records",), "package", "list package records")])
    return [item for item in upgraded if isinstance(item, dict)], read.extensions


def _known_classes(
    records: list[dict[str, Any]], contract: InterchangeContract
) -> tuple[list[dict[str, Any]], tuple[str, ...]]:
    """A newer minor may add a class. Its records are extensions, not a refusal."""
    kept = [record for record in records if record.get("class") in contract.classes_by_id]
    skipped = tuple(
        f"class:{record.get('class')}"
        for record in records
        if record.get("class") not in contract.classes_by_id
    )
    return kept, skipped


def _prepare(
    record: dict[str, Any], contract: InterchangeContract, extensions: tuple[str, ...]
) -> dict[str, Any]:
    cleaned = dict(record)
    cleaned["contract_version"] = contract.version
    skip = set(extensions)
    fields = cleaned.get("fields")
    if isinstance(fields, list):
        cleaned["fields"] = [
            field
            for field in fields
            if not isinstance(field, dict) or field.get("field_id") not in skip
        ]
    spec = contract.classes_by_id.get(str(cleaned.get("class")))
    if spec is not None and spec.kind != "object":
        cleaned.pop("kn_id", None)
    return cleaned


def _rights(manifest: dict[str, Any], records: tuple[dict[str, Any], ...]) -> None:
    rights = manifest.get("rights")
    profile = rights.get("profile") if isinstance(rights, dict) else None
    if profile == FORBIDDEN or any(_forbidden_field(record) for record in records):
        raise InterchangeError(
            [problem(("rights", "profile"), "rights", "refuse a forbidden licence")]
        )


def _forbidden_field(record: dict[str, Any]) -> bool:
    for field in record.get("fields", []):
        provenance = field.get("provenance") if isinstance(field, dict) else None
        if isinstance(provenance, dict) and provenance.get("licence") == FORBIDDEN:
            return True
    return False


def _lifecycle(records: tuple[dict[str, Any], ...]) -> None:
    objects = {
        str(record["kn_id"]): record
        for record in records
        if isinstance(record.get("kn_id"), str) and "lifecycle" in record
    }
    for record in objects.values():
        lifecycle = record.get("lifecycle")
        if not isinstance(lifecycle, dict):
            continue
        state = lifecycle.get("state")
        if state == "split":
            raise InterchangeError(
                [problem(("lifecycle",), "lifecycle", "split import is not supported")]
            )
        if state == "merged" and not _shared(record, objects):
            raise InterchangeError(
                [
                    problem(
                        ("lifecycle",),
                        "lifecycle",
                        "a merge needs a shared authoritative identifier",
                    )
                ]
            )


def _shared(record: dict[str, Any], objects: dict[str, dict[str, Any]]) -> bool:
    lifecycle = record["lifecycle"]
    redirects = lifecycle.get("redirects") if isinstance(lifecycle, dict) else None
    if not isinstance(redirects, list) or len(redirects) != 1 or not isinstance(redirects[0], str):
        return False
    survivor = objects.get(redirects[0])
    if survivor is None:
        return False
    return bool(_authoritative(record) & _authoritative(survivor))


def _authoritative(record: dict[str, Any]) -> set[tuple[str, str]]:
    found: set[tuple[str, str]] = set()
    for item in record.get("identifiers", []):
        if not isinstance(item, dict) or item.get("authority") != "authoritative":
            continue
        namespace, native = item.get("namespace"), item.get("native_id")
        if isinstance(namespace, str) and isinstance(native, str):
            found.add((namespace, native))
    return found


def _with_identity(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The upgrade reader names every record with a kn: id. Observations borrow their subject."""
    adapted: list[dict[str, Any]] = []
    for record in records:
        if isinstance(record.get("kn_id"), str):
            adapted.append(record)
            continue
        copy = dict(record)
        subject = record.get("subject_kn_id") or record.get("source_kn_id")
        if isinstance(subject, str):
            copy["kn_id"] = subject
        adapted.append(copy)
    return adapted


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
        "generator_digest": PACKAGE_CODE,
        "kind": kind,
        "loss_report_sha256": hashlib.sha256(loss).hexdigest(),
        "producer_instance_id": producer,
        "rights": {"basis": "snapshot", "holder": "owner", "profile": rights},
        "scope": {"classes": [str(entry["class"]) for entry in entries], "filters": []},
        "watermark": watermark,
    }
