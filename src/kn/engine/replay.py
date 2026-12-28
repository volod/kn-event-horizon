"""Restore supported acquisition batches in the order of their loads without opening the fetch ledger."""

from pathlib import Path

from sqlalchemy.engine import Connection

from kn.archive import Archive
from kn.archive.model import ArchiveError, BatchKey, Metadata
from kn.contracts.model import Contract
from kn.engine.archived import CAPTURE_KEY, PAGE_PREFIX, read_pages
from kn.engine.captures import SNAPSHOT_BATCH
from kn.engine.curated.archive import CURATED_BATCH, RECIPE_KEY, RECIPE_MIME
from kn.engine.curated.runner import replay_curated
from kn.engine.http.profiles import read_profile
from kn.engine.packages.bundle import PACKAGE_BATCH, PACKAGE_MIME
from kn.engine.packages.runner import replay_package
from kn.engine.profile import http_profile
from kn.engine.replay_order import as_loaded, is_interchange, recorded_positions
from kn.engine.snapshot import restore_snapshot
from kn.identity.journal import Journal


def replay_archive(
    connection: Connection, data_dir: Path, contracts: tuple[Contract, ...]
) -> list[str]:
    """Restore supported batches and report any refused interchange captures."""
    try:
        archive = Archive.configured(use_index=False)
    except ArchiveError as error:
        if error.code != "archive_root_required":
            raise
        return []
    if not archive.root.exists():
        return []
    recorded = recorded_positions(Journal(data_dir))
    seen: set[BatchKey] = set()
    packages: list[Metadata] = []
    refused: list[str] = []
    for capture in as_loaded(archive.iter_metadata(), recorded):
        key = capture.batch
        if key.batch_id == PACKAGE_BATCH and capture.mime_type == PACKAGE_MIME:
            replay_package(connection, data_dir, archive, capture)
        elif is_interchange(capture):
            packages.extend(_replay_packages(connection, data_dir, archive, [capture], refused)[0])
        elif key.batch_id == "inventree-import":
            from kn.interchange.inventree.imports.runner import replay_instance

            replay_instance(connection, data_dir, contracts, archive, capture)
        elif key.batch_id == CURATED_BATCH and (capture.key, capture.mime_type) == (
            RECIPE_KEY,
            RECIPE_MIME,
        ):
            replay_curated(connection, data_dir, archive, capture)
        elif _http_response(capture) and key not in seen:
            seen.add(key)
            _replay_http(connection, data_dir, contracts, archive, capture)
    _replay_deferred(connection, data_dir, archive, packages)
    return refused


def _replay_packages(
    connection: Connection,
    data_dir: Path,
    archive: Archive,
    packages: list[Metadata],
    refused: list[str] | None = None,
) -> tuple[list[Metadata], int]:
    """Return packages with deferred records and the total number of such records."""
    from kn.interchange.importer import replay_interchange

    waiting = []
    left = 0
    for item in packages:
        count = replay_interchange(connection, data_dir, archive, item)
        if count is None:
            # Only the first pass can skip a package. A deferred load already wrote rows.
            if refused is None:
                raise ArchiveError("replay_predecessor")
            refused.append(item.record_id)
        elif count:
            waiting.append(item)
            left += count
    return waiting, left


def _replay_deferred(
    connection: Connection, data_dir: Path, archive: Archive, packages: list[Metadata]
) -> None:
    """Replay packages again until no record waits for its predecessor.

    An interrupted import that was repeated after another package has records on both sides of it.
    Each round restores at least the next record in journal order. A round that restores none means
    that a predecessor is not in the archive, and the rebuild is refused.
    """
    waiting: int | None = None
    while packages:
        packages, left = _replay_packages(connection, data_dir, archive, packages)
        if waiting is not None and left >= waiting:
            raise ArchiveError("replay_predecessor")
        waiting = left


def _http_response(capture: Metadata) -> bool:
    return (
        capture.batch.batch_id == SNAPSHOT_BATCH
        and capture.kind == "response"
        and (capture.key == CAPTURE_KEY or capture.key.startswith(PAGE_PREFIX))
    )


def _replay_http(
    connection: Connection,
    data_dir: Path,
    contracts: tuple[Contract, ...],
    archive: Archive,
    capture: Metadata,
) -> None:
    config = read_profile(archive.root, capture.config_sha256)
    if config["identity"]["source_id"] != capture.batch.source_id:
        raise ArchiveError("http_replay_profile_scope")
    if config["approval"]["state"] == "sampling_authorized":
        return
    if config["approval"]["state"] != "enabled":
        raise ArchiveError("http_replay_profile_state")
    profile = http_profile(config, contracts)
    restore_snapshot(
        connection,
        data_dir,
        archive,
        capture,
        profile,
        contracts,
        lambda adapter: read_pages(
            archive,
            profile,
            capture.batch,
            capture.code_sha256,
            adapter.count,
            restoring=True,
        ),
    )
