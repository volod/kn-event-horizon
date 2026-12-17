"""Archive what an instance says about its API, and keep one snapshot of each API version."""

from dataclasses import dataclass
from datetime import timedelta
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from uuid import uuid4

from kn.archive import Archive
from kn.archive.model import BatchKey, Capture, Limits, Retention
from kn.interchange.evolution.facts_model import SchemaSnapshot
from kn.interchange.inventree.instance import Instance
from kn.interchange.inventree.session import Probe, Reply, probe
from kn.interchange.inventree.snapshots import (
    DRIFTED,
    SNAPSHOT_NAME,
    Comparison,
    compare,
    load_stored,
    snapshot_path,
    write_snapshot,
)
from kn.review.model import digest

SCHEMA_BATCH = "inventree-schema"
ROOT_KEY = "root"
OPENAPI_KEY = "openapi"
RUNS = "inventree-schema"


@dataclass(frozen=True)
class Captured:
    """One archived capture and where its snapshot is."""

    run_id: str
    probe: Probe
    snapshot: SchemaSnapshot
    path: Path
    status: str
    comparison: Comparison | None


def capture(
    root: Path, data_dir: Path, archive: Archive, instance: Instance, target_api: str
) -> Captured:
    """Archive both responses, then store the normalized snapshot.

    The first snapshot of an API version goes to the tracked directory, where a profile reviews
    it. A later capture never replaces it: another digest is written below the data directory.
    """
    run_id = str(uuid4())
    found = probe(instance)
    _archive(archive, instance, run_id, found)
    snapshot = found.snapshot()
    path = root / snapshot_path(snapshot.api_version)
    stored = load_stored(root, snapshot.api_version)
    if stored is not None and stored.digest == snapshot.digest:
        return Captured(run_id, found, snapshot, path, "unchanged", None)
    if stored is not None:
        path = data_dir / RUNS / run_id / SNAPSHOT_NAME
    write_snapshot(path, snapshot)
    comparison = compare(root, snapshot, target_api)
    status = "captured"
    if stored is not None:
        # Without a profile nothing says that the difference is harmless.
        status = DRIFTED if comparison is None else comparison.status
    return Captured(run_id, found, snapshot, path, status, comparison)


def _archive(archive: Archive, instance: Instance, run_id: str, found: Probe) -> None:
    """Commit both responses in one batch. The archive drops the Authorization header."""
    key = BatchKey(
        domain=instance.source_id.partition(":")[0],
        source_id=instance.source_id,
        run_id=run_id,
        batch_id=SCHEMA_BATCH,
    )
    code = _code_sha256()
    captures = (
        _response(instance, name, reply, code)
        for name, reply in ((ROOT_KEY, found.root), (OPENAPI_KEY, found.openapi))
    )
    size = instance.max_response_bytes
    archive.commit(key, captures, limits=Limits(size, size))


def _response(instance: Instance, key: str, reply: Reply, code: str) -> Capture:
    return Capture(
        key=key,
        origin_uri=reply.url,
        fetched_at=reply.fetched_at,
        body=BytesIO(reply.body),
        config_sha256=instance.config_sha256,
        code_sha256=code,
        retention=Retention(
            access="internal",
            deletion_scope=instance.source_id.replace(":", "."),
            expires_at=reply.fetched_at + timedelta(days=instance.retention_days),
        ),
        http=reply.exchange,
    )


def _code_sha256() -> str:
    package = Path(__file__).parent
    return digest(
        {file.name: sha256(file.read_bytes()).hexdigest() for file in sorted(package.glob("*.py"))}
    )
