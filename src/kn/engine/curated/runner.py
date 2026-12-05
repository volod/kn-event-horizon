"""Run, replay and rebuild the curated acquisition method."""

from pathlib import Path

from sqlalchemy.engine import Connection

from kn.archive import Archive
from kn.archive.model import ArchiveError, BatchKey
from kn.contracts.model import Contract
from kn.engine.adapter import load_adapter
from kn.engine.archived import ArchivedPages
from kn.engine.attempts import register, source_lock
from kn.engine.checkpoints import latest_checkpoint
from kn.engine.curated.archive import (
    CURATED_BATCH,
    RECIPE_KEY,
    RECIPE_MIME,
    acquire,
    read_recipe,
    read_snapshot,
)
from kn.engine.curated.profile import CuratedProfile
from kn.engine.outcomes import Metrics, RunFailure
from kn.engine.profile import deployed_contracts
from kn.engine.snapshot import SnapshotRun, run_snapshot
from kn.sources.catalogue import require_source_decision
from kn.sources.config.schema import validate_schema
from kn.sources.config.semantics import validate_semantics


def curated_operation(
    connection: Connection,
    profile: CuratedProfile,
    data_dir: Path,
    archive_run_id: str | None,
    contracts: tuple[Contract, ...],
) -> dict[str, object]:
    stream = profile.stream
    with source_lock(connection, stream):
        with connection.begin():
            approval = profile.config["approval"]
            require_source_decision(
                connection,
                stream.source_id,
                approval["approver"],
                approval["reference"],
                state="enabled",
            )
            profile.check_sources(connection)
            adapter = load_adapter(profile.entry_point)
            archive = Archive.configured()
            attempt = register(connection, profile, adapter.code_digest, archive_run_id)
            checkpoint = latest_checkpoint(connection, stream)
        key = BatchKey(
            domain=stream.source_id.partition(":")[0],
            source_id=stream.source_id,
            run_id=archive_run_id or attempt.run_id,
            batch_id=CURATED_BATCH,
        )
        run = SnapshotRun(connection, data_dir, archive, profile, adapter, attempt)

        def retained(_: Metrics) -> ArchivedPages:
            if archive_run_id is None:
                return acquire(archive, key, profile, adapter)
            try:
                return read_snapshot(archive, key, profile, code_digest=adapter.code_digest)
            except (ArchiveError, OSError):
                raise RunFailure("integrity_lost") from None

        return run_snapshot(run, key, checkpoint, contracts, retained)


def replay_curated(connection: Connection, data_dir: Path) -> None:
    """Restore committed curated batches in observation-file capture order."""
    try:
        archive = Archive.configured(use_index=False)
    except ArchiveError as error:
        if error.code != "archive_root_required":
            raise
        return
    if not archive.root.exists():
        return
    contracts = deployed_contracts()
    for recipe in archive.iter_metadata():
        key = recipe.batch
        if (
            key.batch_id != CURATED_BATCH
            or recipe.key != RECIPE_KEY
            or recipe.mime_type != RECIPE_MIME
        ):
            continue
        config = read_recipe(archive, recipe)
        validate_schema(config)
        validate_semantics(config, offline_catalogue=False)
        profile = CuratedProfile.compile(config, contracts)
        if profile.stream.source_id != key.source_id:
            raise ArchiveError("curated_recipe_scope")
        try:
            _restore(connection, data_dir, archive, key, profile, recipe.code_sha256, contracts)
        except ArchiveError as error:
            if error.code != "capture_tombstoned":
                raise


def _restore(
    connection: Connection,
    data_dir: Path,
    archive: Archive,
    key: BatchKey,
    profile: CuratedProfile,
    code: str,
    contracts: tuple[Contract, ...],
) -> None:
    adapter = load_adapter(profile.entry_point)
    snapshot = read_snapshot(archive, key, profile, code_digest=code, restoring=True)
    attempt = register(connection, profile, code, key.run_id)
    checkpoint = latest_checkpoint(connection, attempt.stream)
    run = SnapshotRun(connection, data_dir, archive, profile, adapter, attempt)
    run_snapshot(run, key, checkpoint, contracts, lambda _: snapshot)
