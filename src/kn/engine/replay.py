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
from kn.engine.packages.reports import remove_withdrawn_reports
from kn.engine.packages.runner import replay_package
from kn.engine.profile import http_profile
from kn.engine.replay_order import (
    Journaled,
    as_loaded,
    journaled_batches,
    recorded_positions,
    repeating_captures,
    unstated_positions,
)
from kn.engine.snapshot import restore_snapshot
from kn.engine.whole_archive import named_until_loaded, whole_batches, without_passed
from kn.identity.journal import Journal

# The batch that held an imported interchange package. KN has no such import.
INTERCHANGE_BATCH = "interchange"
# The batch that holds the manifest of an InvenTree import.
INSTANCE_BATCH = "inventree-import"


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
    # A sweep that stopped after its tombstones left them, and the next one finds no item to end.
    remove_withdrawn_reports(data_dir, archive)
    journal = Journal(data_dir)
    journaled = journaled_batches(captures, journal)
    seen: set[BatchKey] = set()
    whole = whole_batches(captures, journaled, data_dir)
    recorded = recorded_positions(journal)
    order = as_loaded(
        captures,
        recorded,
        repeating_captures(journal),
        unstated_positions(captures, journal),
        whole,
    )
    journaled = without_passed(order, recorded, journaled, whole)
    with named_until_loaded(data_dir, whole):
        for capture in order:
            if capture.batch not in seen and restore_batch(
                connection, data_dir, contracts, archive, capture, journaled.get(capture.batch)
            ):
                seen.add(capture.batch)


def restore_batch(
    connection: Connection,
    data_dir: Path,
    contracts: tuple[Contract, ...],
    archive: Archive,
    capture: Metadata,
    journaled: Journaled,
) -> bool:
    """Load the archived batch of a capture again. False when another capture of it stands for it."""
    key = capture.batch
    if key.batch_id == PACKAGE_BATCH and capture.mime_type == PACKAGE_MIME:
        replay_package(connection, data_dir, archive, capture)
    elif key.batch_id == INSTANCE_BATCH:
        from kn.interchange.inventree.imports.runner import replay_instance

        replay_instance(connection, data_dir, contracts, archive, capture, journaled=journaled)
    elif key.batch_id == CURATED_BATCH and (capture.key, capture.mime_type) == (
        RECIPE_KEY,
        RECIPE_MIME,
    ):
        replay_curated(connection, data_dir, archive, capture, journaled=journaled)
    elif _http_response(capture):
        _replay_http(connection, data_dir, contracts, archive, capture, journaled=journaled)
    else:
        return False
    return True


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
    journaled: Journaled,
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
