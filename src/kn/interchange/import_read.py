"""Open a package ZIP, check its version, and refuse a forbidden licence before any write."""

import hashlib
from collections.abc import Mapping, Sequence
from datetime import datetime
from typing import Any

from kn.contracts.exports import artifact_json
from kn.contracts.model import canonical
from kn.engine.identities import named_first
from kn.interchange.errors import InterchangeError, problem
from kn.interchange.evolution.model import parse_version
from kn.interchange.import_model import (
    CHECKED_CODE,
    FORBIDDEN,
    PACKAGE_CODE,
    UNCHECKED_CODES,
    IdentifierKey,
    OpenedPackage,
    PackageMerge,
    reads_validity,
)
from kn.interchange.import_order import refuse_ties
from kn.interchange.import_values import fetched_at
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


def open_capture(payload: bytes, contract: InterchangeContract, code: str) -> OpenedPackage:
    """Reopen an archived ZIP with the validation rules that admitted it."""
    return open_package(
        payload,
        contract,
        validity=reads_validity(code),
        earlier=code == CHECKED_CODE or code in UNCHECKED_CODES,
    )


def open_package(
    payload: bytes, contract: InterchangeContract, *, validity: bool = True, earlier: bool = False
) -> OpenedPackage:
    """Validate a package of the current version or a newer minor. A forbidden licence is refused.

    Without `validity` the fields lose their intervals, as in an import of an earlier rule.
    """
    frame = read_frame(payload)
    manifest = frame.manifest
    records = [parse_object(line) for line in frame.lines()]
    version = str(manifest.get("contract_version"))
    extensions: tuple[str, ...] = ()
    if version == contract.version:
        validate(manifest, "package_manifest", contract)
        validate(frame.loss_report, "loss_report", contract)
    else:
        _newer_minor(version, contract)
        records, skipped = _known_classes(records, contract)
        extensions = (*skipped, *_unknown_fields(records, contract))
    prepared = tuple(_prepare(record, contract, extensions, validity) for record in records)
    for record in prepared:
        name = document_name(contract, str(record.get("class")))
        if name is None:
            raise InterchangeError([problem(("class",), "reference", "use a known class")])
        validate(record, name, contract)
    unique_objects(prepared)
    refuse_ties(prepared, contract)
    _rights(manifest, prepared)
    merges = _lifecycle(prepared, fetched_at(str(manifest["as_of"])), earlier=earlier)
    return OpenedPackage(manifest, prepared, extensions, merges)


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


def _newer_minor(version: str, contract: InterchangeContract) -> None:
    """Refuse an older version and a newer major. The hint never repeats the version."""
    found, current = parse_version(version), parse_version(contract.version)
    if found.major > current.major:
        raise InterchangeError(
            [problem(("contract_version",), "version", "refuse a newer major version")]
        )
    if found < current:
        raise InterchangeError(
            [problem(("contract_version",), "version", "refuse an older version")]
        )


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


def _unknown_fields(
    records: list[dict[str, Any]], contract: InterchangeContract
) -> tuple[str, ...]:
    """Field IDs a newer minor added. Validation refuses a malformed field later."""
    found = []
    for record in records:
        fields = record.get("fields")
        for field in fields if isinstance(fields, list) else ():
            field_id = field.get("field_id") if isinstance(field, dict) else None
            if isinstance(field_id, str) and field_id not in contract.fields_by_id:
                found.append(field_id)
    return tuple(found)


def _prepare(
    record: dict[str, Any],
    contract: InterchangeContract,
    extensions: tuple[str, ...],
    validity: bool,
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
        if not validity:
            cleaned["fields"] = [_unlimited(field) for field in cleaned["fields"]]
    return cleaned


def _unlimited(field: object) -> object:
    if not isinstance(field, dict):
        return field
    return {name: value for name, value in field.items() if name != "validity"}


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


def _lifecycle(
    records: tuple[dict[str, Any], ...], at: datetime, *, earlier: bool
) -> dict[str, PackageMerge]:
    objects = {item["kn_id"]: item for item in records if "lifecycle" in item}
    if any(item["lifecycle"]["state"] == "split" for item in objects.values()):
        raise InterchangeError(
            [problem(("lifecycle",), "lifecycle", "split import is not supported")]
        )
    redirects = {
        key: item["lifecycle"]["redirects"][0]
        for key, item in objects.items()
        if item["lifecycle"]["state"] == "merged"
    }
    if not redirects:
        return {}
    try:
        return _merges(objects, redirects, at)
    except InterchangeError:
        if not earlier:
            raise
        # The previous reader could link both records to one owner, but could never merge
        # distinct objects. Restore its claims without using stale evidence for a new merge.
        keys = {key: _authoritative(item, None) for key, item in objects.items()}
        for source, target in redirects.items():
            _shared(keys, source, target)
        return {}


def _merges(
    objects: dict[str, dict[str, Any]], redirects: dict[str, str], at: datetime
) -> dict[str, PackageMerge]:
    order, cyclic = named_first({key: [target] for key, target in redirects.items()})
    if cyclic:
        hint = "name a survivor without a redirect cycle"
        raise InterchangeError([problem(("lifecycle",), "lifecycle", hint)])
    keys = {key: _authoritative(item, at) for key, item in objects.items()}
    merges = {}
    for source in order:
        target = redirects[source]
        shared = _shared(keys, source, target)
        if objects[source]["class"] != objects[target]["class"]:
            hint = "name a survivor of the same class"
            raise InterchangeError([problem(("lifecycle",), "lifecycle", hint)])
        merges[source] = PackageMerge(target, tuple(sorted(shared)))
    return merges


def _shared(keys: dict[str, set[IdentifierKey]], source: str, target: str) -> set[IdentifierKey]:
    shared = keys[source].intersection(keys.get(target, set()))
    if not shared:
        hint = "a merge needs a shared authoritative identifier"
        raise InterchangeError([problem(("lifecycle",), "lifecycle", hint)])
    return shared


def _authoritative(record: dict[str, Any], at: datetime | None) -> set[IdentifierKey]:
    return {
        (item["namespace"], item["native_id"])
        for item in record["identifiers"]
        if item["authority"] == "authoritative"
        and (at is None or not item.get("valid_from") or fetched_at(item["valid_from"]) <= at)
        and (at is None or not item.get("valid_to") or at < fetched_at(item["valid_to"]))
    }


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
