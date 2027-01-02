"""Run, replay and rebuild the curated acquisition method."""

from pathlib import Path

from sqlalchemy.engine import Connection

from kn.archive import Archive
from kn.archive.model import ArchiveError, BatchKey, Metadata
from kn.contracts.model import Contract
from kn.engine.adapter import load_adapter
from kn.engine.archived import ArchivedPages
from kn.engine.attempts import register, source_lock
from kn.engine.checkpoints import latest_checkpoint
from kn.engine.curated.archive import CURATED_BATCH, acquire, read_recipe, read_snapshot
from kn.engine.curated.profile import CuratedProfile
from kn.engine.first_runs import name_first_run, require_loaded_archive
from kn.engine.outcomes import Metrics, RunFailure
from kn.engine.profile import deployed_contracts
from kn.engine.replay_order import Journaled
from kn.engine.retained import require_retained_source
from kn.engine.snapshot import restore_snapshot, run_snapshot
from kn.engine.snapshot_skip import SnapshotRun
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
            require_retained_source(archive, stream.source_id)
            require_loaded_archive(data_dir, stream.source_id)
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
                name_first_run(connection, data_dir, attempt)
                return acquire(archive, key, profile, adapter)
            try:
                return read_snapshot(archive, key, profile, code_digest=adapter.code_digest)
            except (ArchiveError, OSError):
                raise RunFailure("integrity_lost") from None

        return run_snapshot(run, key, checkpoint, contracts, retained)


def replay_curated(
    connection: Connection,
    data_dir: Path,
    archive: Archive,
    recipe: Metadata,
    *,
    journaled: Journaled,
) -> None:
    """Restore one curated batch using its recipe and retained observation files."""
    contracts = deployed_contracts()
    config = read_recipe(archive, recipe)
    validate_schema(config)
    validate_semantics(config, offline_catalogue=False)
    profile = CuratedProfile.compile(config, contracts)
    if profile.stream.source_id != recipe.batch.source_id:
        raise ArchiveError("curated_recipe_scope")
    restore_snapshot(
        connection,
        data_dir,
        archive,
        recipe,
        profile,
        contracts,
        lambda _: read_snapshot(
            archive, recipe.batch, profile, code_digest=recipe.code_sha256, restoring=True
        ),
        journaled=journaled,
    )
