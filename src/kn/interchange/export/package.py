"""Deterministic package bytes, verification, and an atomic publish."""

import hashlib
import io
import logging
import re
from collections.abc import Callable
from pathlib import Path
from zipfile import ZIP_STORED, BadZipFile, ZipFile, ZipInfo

from kn.archive.files import mkdirs, publish, synced_write
from kn.contracts.exports import artifact_json
from kn.contracts.model import canonical
from kn.evidence.ranking import Audience
from kn.interchange.errors import InterchangeError, problem
from kn.interchange.export.model import Snapshot
from kn.interchange.export.select import select
from kn.interchange.model import CONTRACT_VERSION, EXCLUSION_REASONS, InterchangeContract
from kn.interchange.validate import validate

_LOG = logging.getLogger(__name__)
_ZIP_DATE = (1980, 1, 1, 0, 0, 0)
_ENCRYPTED = 0x1
_PRODUCER = re.compile(r"^[a-z0-9][a-z0-9-]{0,62}$")
_GENERATOR = hashlib.sha256(b"kn.interchange.export 0.1.0\n").hexdigest()
MANIFEST_NAME = "manifest.json"
LOSS_NAME = "loss-report.json"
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
    watermark: str | None,
    rights_profile: str = "permitted",
    classes: frozenset[str] | None = None,
) -> bytes:
    """ZIP bytes for one snapshot. The same snapshot and options produce the same bytes."""
    _producer(producer_instance_id)
    chosen = select(snapshot, contract, audience, watermark=watermark, classes=classes)
    members = _class_files(chosen.documents)
    loss = {"contract_version": CONTRACT_VERSION, "items": list(chosen.losses)}
    loss_bytes = artifact_json(loss).encode("ascii")
    manifest = _manifest(
        snapshot,
        contract,
        members,
        loss_bytes,
        producer_instance_id=producer_instance_id,
        watermark=watermark,
        rights_profile=rights_profile,
        excluded=chosen.excluded,
    )
    validate(loss, "loss_report", contract)
    validate(manifest, "package_manifest", contract)
    members[LOSS_NAME] = loss_bytes
    members[MANIFEST_NAME] = artifact_json(manifest).encode("ascii")
    payload = _zip(members)
    verify_bytes(payload, contract)
    return payload


def verify_bytes(payload: bytes, contract: InterchangeContract) -> dict[str, int | str]:
    """Check a package against the contract version it declares."""
    members = _read_zip(payload)
    return _verify_members(members, contract)


def verify_package(path: Path, contract: InterchangeContract) -> dict[str, int | str]:
    """Check a package file. A link or a partial archive is refused."""
    if path.is_symlink() or not path.is_file():
        raise InterchangeError([problem((), "package", "read a package file")])
    return verify_bytes(path.read_bytes(), contract)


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
    chosen = select(snapshot, contract, audience, watermark=None)
    return chosen.written_sources, chosen.excluded_sources


def _class_files(documents: tuple[tuple[str, dict[str, object]], ...]) -> dict[str, bytes]:
    grouped: dict[str, list[dict[str, object]]] = {}
    for class_id, document in documents:
        grouped.setdefault(class_id, []).append(document)
    files: dict[str, bytes] = {}
    for class_id in sorted(grouped):
        lines = sorted(grouped[class_id], key=lambda item: str(item["kn_id"]))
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
    watermark: str | None,
    rights_profile: str,
    excluded: dict[str, int],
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
        "kind": "full" if watermark is None else "delta",
        "loss_report_sha256": hashlib.sha256(loss).hexdigest(),
        "producer_instance_id": producer_instance_id,
        "rights": {"basis": _BASIS, "holder": _HOLDER, "profile": rights_profile},
        "scope": {"classes": [str(entry["class"]) for entry in entries], "filters": []},
        "watermark": watermark,
    }


def _verify_members(
    members: dict[str, bytes], contract: InterchangeContract
) -> dict[str, int | str]:
    if MANIFEST_NAME not in members or LOSS_NAME not in members:
        raise InterchangeError([problem((), "package", "require a manifest and a loss report")])
    manifest = _object(members[MANIFEST_NAME], "package_manifest", contract)
    if manifest.get("contract_version") != contract.version:
        raise InterchangeError(
            [problem(("contract_version",), "version", "use interchange contract 0.1.0")]
        )
    if manifest.get("contract_digest") != contract.digest:
        raise InterchangeError(
            [problem(("contract_digest",), "version", "use the digest of this contract")]
        )
    loss = members[LOSS_NAME]
    if hashlib.sha256(loss).hexdigest() != manifest.get("loss_report_sha256"):
        raise InterchangeError(
            [problem(("loss_report_sha256",), "manifest", "hash the loss report")]
        )
    _object(loss, "loss_report", contract)
    files = manifest.get("files")
    if not isinstance(files, list):
        raise InterchangeError([problem(("files",), "manifest", "list package files")])
    expected = {
        MANIFEST_NAME,
        LOSS_NAME,
        *(item["path"] for item in files if isinstance(item, dict)),
    }
    if set(members) != expected:
        raise InterchangeError([problem(("files",), "manifest", "list each package file once")])
    records = 0
    for item in files:
        records += _file(members, item, contract)
    return {
        "contract_version": contract.version,
        "files": len(files),
        "records": records,
    }


def _file(members: dict[str, bytes], item: object, contract: InterchangeContract) -> int:
    if not isinstance(item, dict) or not isinstance(item.get("path"), str):
        raise InterchangeError([problem(("files",), "manifest", "use a file entry")])
    path = item["path"]
    data = members.get(path)
    if data is None or hashlib.sha256(data).hexdigest() != item.get("sha256"):
        raise InterchangeError([problem(("files",), "manifest", "hash each package file")])
    count = 0
    for line in data.splitlines():
        if not line:
            raise InterchangeError([problem(("files",), "manifest", "omit blank record lines")])
        schema = "object_record"
        _object(line, schema, contract)
        count += 1
    if count != item.get("count"):
        raise InterchangeError([problem(("counts", "records"), "manifest", "count the records")])
    return count


def _object(data: bytes, schema_name: str, contract: InterchangeContract) -> dict[str, object]:
    import json

    try:
        document = json.loads(data)
    except json.JSONDecodeError:
        raise InterchangeError([problem((), "package", "use UTF-8 JSON")]) from None
    if not isinstance(document, dict):
        raise InterchangeError([problem((), "type", "use a JSON object")])
    class_id = document.get("class")
    if schema_name == "object_record" and isinstance(class_id, str):
        name = contract.classes_by_id.get(class_id)
        if name is not None:
            from kn.interchange.model import document_name

            schema_name = document_name(contract, class_id) or schema_name
    validate(document, schema_name, contract)
    return document


def read_members(payload: bytes) -> dict[str, bytes]:
    """Package members, using the same path checks as verification."""
    return _read_zip(payload)


def zip_members(members: dict[str, bytes]) -> bytes:
    """Deterministic stored ZIP. Names are sorted and timestamps are fixed."""
    return _zip(members)


def _read_zip(payload: bytes) -> dict[str, bytes]:
    try:
        archive = ZipFile(io.BytesIO(payload))
    except BadZipFile:
        raise InterchangeError([problem((), "package", "refuse an incomplete package")]) from None
    names = [info.filename for info in archive.infolist()]
    if len(names) != len(set(names)):
        raise InterchangeError([problem(("files",), "manifest", "list each package file once")])
    members: dict[str, bytes] = {}
    for info in archive.infolist():
        if info.is_dir() or info.flag_bits & _ENCRYPTED or not _safe(info.filename):
            raise InterchangeError(
                [problem(("files",), "manifest", "use a relative path without traversal")]
            )
        members[info.filename] = archive.read(info)
    return members


def _zip(members: dict[str, bytes]) -> bytes:
    buffer = io.BytesIO()
    with ZipFile(buffer, "w") as archive:
        for name in sorted(members):
            info = ZipInfo(filename=name, date_time=_ZIP_DATE)
            info.compress_type = ZIP_STORED
            info.external_attr = 0o644 << 16
            archive.writestr(info, members[name])
    return buffer.getvalue()


def _safe(path: str) -> bool:
    return (
        bool(path)
        and not path.startswith("/")
        and "\\" not in path
        and ".." not in path.split("/")
        and "//" not in path
    )


def _producer(value: str) -> None:
    if _PRODUCER.fullmatch(value) is None:
        raise InterchangeError(
            [problem(("producer_instance_id",), "manifest", "use a producer instance id")]
        )


def _remove_empty(path: Path) -> None:
    if path.is_dir() and not any(path.iterdir()):
        path.rmdir()
