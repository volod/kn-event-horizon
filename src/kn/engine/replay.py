"""Restore supported acquisition batches in the order of their loads without opening the fetch ledger."""

from collections.abc import Iterable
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
from kn.engine.replay_order import as_loaded, recorded_positions
from kn.engine.snapshot import restore_snapshot
from kn.identity.journal import Journal

# The batch that held an imported interchange package. KN has no such import.
INTERCHANGE_BATCH = "interchange"


def replay_archive(connection: Connection, data_dir: Path, contracts: tuple[Contract, ...]) -> None:
    """Restore supported batches. An archived interchange package stops the replay before any of them."""
    try:
        archive = Archive.configured(use_index=False)
    except ArchiveError as error:
        if error.code != "archive_root_required":
            raise
        return
    if not archive.root.exists():
        return
    captures = list(archive.iter_metadata())
    _refuse_packages(captures)
    recorded = recorded_positions(Journal(data_dir))
    journaled = {item.batch for item in captures if item.record_id in recorded}
    seen: set[BatchKey] = set()
    for capture in as_loaded(captures, recorded):
        key = capture.batch
        if key.batch_id == PACKAGE_BATCH and capture.mime_type == PACKAGE_MIME:
            replay_package(connection, data_dir, archive, capture)
        elif key.batch_id == "inventree-import":
            from kn.interchange.inventree.imports.runner import replay_instance

            replay_instance(connection, data_dir, contracts, archive, capture)
        elif key.batch_id == CURATED_BATCH and (capture.key, capture.mime_type) == (
            RECIPE_KEY,
            RECIPE_MIME,
        ):
            replay_curated(connection, data_dir, archive, capture, journaled=key in journaled)
        elif _http_response(capture) and key not in seen:
            seen.add(key)
            _replay_http(
                connection, data_dir, contracts, archive, capture, journaled=key in journaled
            )


def _refuse_packages(captures: Iterable[Metadata]) -> None:
    """KN imports no interchange package, so its rows could not be restored from this archive."""
    for capture in captures:
        if capture.batch.batch_id == INTERCHANGE_BATCH:
            raise ArchiveError("interchange_package", capture=capture.record_id)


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
    *,
    journaled: bool,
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
        journaled=journaled,
    )
