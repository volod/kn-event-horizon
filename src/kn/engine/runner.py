"""Run or replay a single archived snapshot through the registered loader."""

from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from pydantic import TypeAdapter
from sqlalchemy.engine import Connection, RowMapping

from kn.archive import Archive
from kn.archive.model import ArchiveError, BatchKey, Segment
from kn.db.connection import engine_from_env
from kn.engine.adapter import engine_code_digests, load_adapter
from kn.engine.archived import ArchivedPages
from kn.engine.attempts import finish, register, source_lock
from kn.engine.captures import SNAPSHOT_BATCH, archived_snapshot
from kn.engine.checkpoints import INITIAL_REVISION, latest_checkpoint
from kn.engine.curated.profile import CURATED_FILE, CuratedProfile
from kn.engine.curated.runner import curated_operation
from kn.engine.first_runs import name_first_run, require_loaded_archive
from kn.engine.http.profiles import retain_profile
from kn.engine.http.usage import RequestUsage
from kn.engine.outcomes import Metrics, RunFailure
from kn.engine.packages.profile import BULK_FILE
from kn.engine.packages.runner import package_operation
from kn.engine.profile import SnapshotProfile, deployed_contracts, http_profile
from kn.engine.retained import require_retained_source
from kn.engine.sampling import SamplingLedger
from kn.engine.snapshot import run_snapshot
from kn.engine.snapshot_skip import SnapshotRun, holds_reopened, lost_content
from kn.engine.snapshot_state import batch_key, checkpoint_batch, left_records_out
from kn.identity.journal import Journal
from kn.review.model import digest
from kn.sources.catalogue import require_source_decision
from kn.sources.config import load_runtime_config
from kn.sources.config.schema import CrawlerConfigError

_RUN_ID = TypeAdapter(Segment)
ADAPTER_API = "adapter_api"


def source_operation(
    path: Path, data_dir: Path, *, archive_run_id: str | None = None
) -> dict[str, object]:
    config = load_runtime_config(path, allow_sampling=archive_run_id is None)
    if archive_run_id is not None:
        _RUN_ID.validate_python(archive_run_id)
    method = config["access"]["method"]
    if method == ADAPTER_API:
        return _adapter_operation(config, data_dir, archive_run_id)
    contracts = deployed_contracts()
    profile: SnapshotProfile | CuratedProfile | None
    if method == CURATED_FILE:
        profile = CuratedProfile.compile(config, contracts)
    else:
        profile = None if method == BULK_FILE else http_profile(config)
    engine = engine_from_env("loader")
    try:
        with engine.connect() as connection:
            if profile is None:
                return package_operation(connection, config, data_dir, archive_run_id)
            if isinstance(profile, CuratedProfile):
                return curated_operation(connection, profile, data_dir, archive_run_id, contracts)
            return _http_operation(connection, profile, data_dir, archive_run_id)
    finally:
        engine.dispose()


def _adapter_operation(
    config: dict[str, Any], data_dir: Path, archive_run_id: str | None
) -> dict[str, object]:
    """A counterpart instance. The crawler schema admits only the reviewed `inventree` adapter."""
    from kn.interchange.inventree.imports.runner import instance_operation

    engine = engine_from_env("loader")
    try:
        with engine.connect() as connection:
            return instance_operation(connection, config, data_dir, archive_run_id)
    finally:
        engine.dispose()


def _http_operation(
    connection: Connection, profile: SnapshotProfile, data_dir: Path, archive_run_id: str | None
) -> dict[str, object]:
    with source_lock(connection, profile.stream):
        if profile.sampling is not None:
            return _run_sample(connection, profile)
        with connection.begin():
            require_source_decision(
                connection,
                profile.stream.source_id,
                profile.approver,
                profile.approval_reference,
                state="enabled",
            )
            adapter = load_adapter(profile.entry_point)
            archive = Archive.configured()
            require_retained_source(archive, profile.stream.source_id)
            require_loaded_archive(data_dir, profile.stream.source_id)
            retain_profile(archive.root, profile.config)
            attempt = register(connection, profile, adapter.code_digest, archive_run_id)
            checkpoint = latest_checkpoint(connection, profile.stream)
        key = _archive_key(profile, archive_run_id or attempt.run_id)
        run = SnapshotRun(connection, data_dir, archive, profile, adapter, attempt)

        def acquire(metrics: Metrics) -> ArchivedPages:
            name_first_run(connection, data_dir, attempt)
            usage = RequestUsage(connection, attempt, profile.http, metrics)
            prior = _conditional_batch(run, profile, checkpoint)
            return archived_snapshot(
                archive,
                profile,
                key,
                adapter.code_digest,
                usage if attempt.mode == "fetch" else None,
                prior,
                adapter.count,
            )

        return run_snapshot(run, key, checkpoint, deployed_contracts(), acquire)


def _run_sample(connection: Connection, profile: SnapshotProfile) -> dict[str, object]:
    decision = profile.sampling
    assert decision is not None
    code_digest = digest({"mode": "sample", "engine": engine_code_digests()})
    with connection.begin():
        require_source_decision(
            connection,
            profile.stream.source_id,
            profile.approver,
            profile.approval_reference,
            state="sampling_authorized",
        )
        decision.check_expiry()
        archive = Archive.configured()
        require_retained_source(archive, profile.stream.source_id)
        retain_profile(archive.root, profile.config)
        attempt = register(connection, profile, code_digest, None)
    key = _archive_key(profile, attempt.run_id)
    metrics = Metrics()
    ledger = SamplingLedger(archive.root / "sampling-budget.sqlite3", decision)
    usage = RequestUsage(connection, attempt, profile.http, metrics, ledger)
    try:
        capture = archived_snapshot(archive, profile, key, code_digest, usage).first
    except RunFailure as error:
        with connection.begin():
            return finish(connection, attempt, metrics, error.status, INITIAL_REVISION, error.code)
    except CrawlerConfigError:
        with connection.begin():
            finish(connection, attempt, metrics, "blocked", INITIAL_REVISION, "permission_denied")
        raise
    with connection.begin():
        result = finish(connection, attempt, metrics, "success", INITIAL_REVISION)
    return {
        **result,
        "archive_run_id": key.run_id,
        "archive_batch_id": key.batch_id,
        "archive_record_id": capture.record_id,
    }


def _archive_key(profile: SnapshotProfile, run_id: str) -> BatchKey:
    source = profile.stream.source_id
    return BatchKey(
        domain=source.partition(":")[0], source_id=source, run_id=run_id, batch_id=SNAPSHOT_BATCH
    )


def _conditional_batch(
    run: SnapshotRun, profile: SnapshotProfile, checkpoint: RowMapping | None
) -> BatchKey | None:
    """The batch whose validators a fetch sends. A restored object needs its page itself again."""
    connection, attempt = run.connection, run.attempt
    if (
        attempt.mode != "fetch"
        or checkpoint is None
        or not (profile.http.etag or profile.http.last_modified)
    ):
        return None
    with connection.begin():
        previous = checkpoint_batch(connection, attempt, checkpoint)
        if lost_content(run, previous, datetime.now(UTC)):
            return None
        partial = left_records_out(connection, attempt, checkpoint)
    key = batch_key(profile.stream.source_id, previous)
    return None if partial and _is_needed_again(run, profile, key) else key


def _is_needed_again(run: SnapshotRun, profile: SnapshotProfile, key: BatchKey) -> bool:
    """Whether the last page has a record to load now. A page that cannot be read is fetched."""
    code_digest, count = run.adapter.code_digest, run.adapter.count
    try:
        pages = archived_snapshot(run.archive, profile, key, code_digest, None, None, count)
        return holds_reopened(run, pages, Journal(run.data_dir).state())
    except (ArchiveError, RunFailure):
        return True
