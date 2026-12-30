"""`kn source run` and `kn source replay` for an InvenTree instance, and its rebuild.

A run captures the schema, lets the drift policy decide, reads, archives, and loads. The load
reads only the archive, so a replay and a rebuild take the same path without a network.
"""

from datetime import datetime
from pathlib import Path
from typing import Any

from sqlalchemy.engine import Connection, RowMapping

from kn.archive import Archive
from kn.archive.model import ArchiveError, BatchKey, Metadata
from kn.contracts.model import Contract
from kn.engine.attempts import Attempt, finish, register, source_lock
from kn.engine.checkpoints import INITIAL_REVISION, latest_checkpoint
from kn.engine.http.usage import RequestUsage
from kn.engine.outcomes import Metrics, RunFailure
from kn.engine.profile import deployed_contracts
from kn.engine.replay_order import Journaled
from kn.engine.retained import require_retained_source
from kn.engine.snapshot_state import checkpoint_batch
from kn.identity.journal import Journal
from kn.interchange.inventree.access import AccessError
from kn.interchange.inventree.capture import capture, code_sha256
from kn.interchange.inventree.imports import ledger
from kn.interchange.inventree.imports.acquire import Request, acquire
from kn.interchange.inventree.imports.apply import ImportRun
from kn.interchange.inventree.imports.batch import (
    IMPORT_BATCH,
    commit,
    committed,
    read,
)
from kn.interchange.inventree.imports.fingerprint import last_changes
from kn.interchange.inventree.imports.recapture import recapture
from kn.interchange.inventree.imports.report import read_previous, report_path
from kn.interchange.inventree.imports.rotation import Rotation, keep_position, last_read, share
from kn.interchange.inventree.imports.source import (
    InstanceSource,
    admit,
    require_owner_rank,
    reviewed_adapter,
)
from kn.interchange.inventree.instance import Instance, describe_instance
from kn.interchange.inventree.policy import authorize
from kn.interchange.inventree.release import ReleaseError, load_release
from kn.interchange.inventree.session import Connection as InstanceConnection
from kn.interchange.inventree.session import InstanceError
from kn.interchange.inventree.snapshots import compare
from kn.interchange.ledger.errors import LedgerError
from kn.interchange.load import load
from kn.quality.project_root import discover_project_root
from kn.sources.catalogue import require_source_decision
from kn.sources.config.schema import CrawlerConfigError, validate_schema
from kn.sources.config.semantics import validate_semantics

# The import was read to its end, whether or not it had to be loaded.
_ENDED = frozenset({"success", "partial", "not_modified"})


def instance_operation(
    connection: Connection, config: dict[str, Any], data_dir: Path, archive_run_id: str | None
) -> dict[str, object]:
    """Read or replay one instance. `archive_run_id` names the archived import to replay."""
    root = discover_project_root()
    source = admit(config, reviewed_adapter(root, config, load(root)))
    stream = source.stream
    with source_lock(connection, stream):
        with connection.begin():
            require_source_decision(
                connection,
                stream.source_id,
                source.approver,
                source.approval_reference,
                state="enabled",
            )
            _check_ledger(data_dir, source)
            archive = Archive.configured()
            require_retained_source(archive, stream.source_id)
            instance = None if archive_run_id is not None else _instance(root, data_dir, source)
            code = code_sha256()
            attempt = register(connection, source, code, archive_run_id)
            checkpoint = latest_checkpoint(connection, stream)
            unsettled = _unsettled(connection, data_dir, source, attempt, checkpoint)
        key = BatchKey(
            domain=stream.source_id.partition(":")[0],
            source_id=stream.source_id,
            run_id=archive_run_id or attempt.run_id,
            batch_id=IMPORT_BATCH,
        )
        metrics = Metrics()
        try:
            if instance is not None and not committed(archive, key):
                usage = RequestUsage(connection, attempt, source.http, metrics)
                with connection.begin():
                    since = _since(connection, data_dir, archive, source, unsettled)
                _fetch(root, data_dir, archive, key, attempt, source, instance, usage, since, code)
            collected = read(archive, key)
            expected = (source.config_digest, code)
            found = (collected.manifest.config_sha256, collected.manifest.code_sha256)
            if found != expected:
                hint = "replay an import with the profile and the code that archived it"
                raise InstanceError("integrity_lost", hint)
        except RunFailure as error:
            return _failed(connection, attempt, metrics, checkpoint, error)
        except (ArchiveError, OSError):
            failure = InstanceError("integrity_lost", "the raw archive refused the import")
            return _failed(connection, attempt, metrics, checkpoint, failure)
        run = ImportRun(connection, root, data_dir, archive, source, attempt, checkpoint, metrics)
        result = run.load(collected, deployed_contracts())
        if archive_run_id is not None:
            return result
        if collected.turned and result["status"] in _ENDED:
            keep_position(data_dir, source.instance_id, collected.turned[-1])
        return {**result, "metadata_reads": collected.metadata_reads}


def replay_instance(
    connection: Connection,
    data_dir: Path,
    contracts: tuple[Contract, ...],
    archive: Archive,
    manifest: Metadata,
    *,
    journaled: Journaled,
) -> None:
    """Restore one archived import during a rebuild, with the profiles in its manifest."""
    try:
        collected = read(archive, manifest.batch)
    except ArchiveError as error:
        if error.code != "capture_tombstoned":
            raise
        return
    config = collected.config
    validate_schema(config)
    validate_semantics(config, offline_catalogue=False)
    source = admit(config, collected.adapter)
    if source.stream.source_id != manifest.batch.source_id:
        raise ArchiveError("inventree_import_scope")
    attempt = register(
        connection,
        source,
        manifest.code_sha256,
        manifest.batch.run_id,
        restored_at=manifest.fetched_at,
    )
    checkpoint = latest_checkpoint(connection, source.stream)
    root = discover_project_root()
    run = ImportRun(
        connection, root, data_dir, archive, source, attempt, checkpoint, Metrics(), journaled
    )
    run.load(collected, contracts)


def _check_ledger(data_dir: Path, source: InstanceSource) -> None:
    require_owner_rank(source.stream.source_id)
    try:
        ledger.check_owners(ledger.view(data_dir, source.instance_id), source.owners)
    except LedgerError:
        raise CrawlerConfigError(
            ("exchange", "field_ownership"), "ownership", "keep the recorded owner of each field"
        ) from None


def _instance(root: Path, data_dir: Path, source: InstanceSource) -> Instance:
    try:
        load_release(root)
        return describe_instance(root, data_dir, source.instance_id, source.config)
    except (AccessError, ReleaseError) as error:
        raise CrawlerConfigError(("access",), "instanceAccess", str(error)) from None


def _fetch(
    root: Path,
    data_dir: Path,
    archive: Archive,
    key: BatchKey,
    attempt: Attempt,
    source: InstanceSource,
    instance: Instance,
    usage: RequestUsage,
    since: dict[str, datetime],
    code: str,
) -> None:
    """Capture the schema, read what the drift policy allows, and archive it."""
    archive.root.mkdir(parents=True, exist_ok=True)
    target = str(load_release(root).api_version)
    taken = capture(root, data_dir, archive, instance, target, usage)
    comparison = compare(root, taken.snapshot, target)
    adapter = authorize(comparison, "read")
    if adapter.profile_id != source.adapter.profile_id:
        hint = f"the schema fits the adapter profile {adapter.profile_id}; name its digest"
        raise InstanceError("schema_drift", hint)
    request = Request(
        adapter=source.adapter,
        resources=source.resources,
        page_size=source.page_size,
        bound=ledger.view(data_dir, source.instance_id).bound_keys(),
        since=since,
        zone=source.zone,
        rotation=Rotation(
            after=last_read(data_dir, source.instance_id),
            limit=share(source.request_budget),
            remaining=usage.remaining,
        ),
    )
    with InstanceConnection(instance, usage) as connection:
        acquired = acquire(connection, request)
    server = {
        "version": taken.probe.version,
        "api_version": taken.probe.api_version,
        "schema_digest": taken.snapshot.digest,
        "schema_run_id": taken.run_id,
        "schema_status": None if comparison is None else comparison.status,
    }
    commit(archive, key, attempt.number, source, instance, acquired, server, code)


def _since(
    connection: Connection,
    data_dir: Path,
    archive: Archive,
    source: InstanceSource,
    unsettled: frozenset[str],
) -> dict[str, datetime]:
    """Where the update cursors start. A resource with an object that waits is listed in full,
    because the object can load without a change that a cursor would show. So is one with an object
    whose captures were withdrawn."""
    if source.overlap is None:
        return {}
    state = Journal(data_dir).state()
    source_id = source.stream.source_id
    found = last_changes(state, source_id, source.adapter.resources, source.overlap)
    again = recapture(connection, archive, state, source_id).resources()
    return {resource: at for resource, at in found.items() if resource not in unsettled | again}


def _unsettled(
    connection: Connection,
    data_dir: Path,
    source: InstanceSource,
    attempt: Attempt,
    checkpoint: RowMapping | None,
) -> frozenset[str]:
    if checkpoint is None:
        return frozenset()
    run_id = checkpoint_batch(connection, attempt, checkpoint)["archive_run_id"]
    previous = read_previous(report_path(data_dir, source.instance_id, run_id))
    # Without its report nobody knows what the last import left out.
    everything = frozenset(item.resource for item in source.adapter.resources)
    return everything if previous is None else previous.unsettled


def _failed(
    connection: Connection,
    attempt: Attempt,
    metrics: Metrics,
    checkpoint: RowMapping | None,
    error: RunFailure,
) -> dict[str, object]:
    revision = INITIAL_REVISION if checkpoint is None else int(checkpoint["revision"])
    with connection.begin():
        result = finish(connection, attempt, metrics, error.status, revision, error.code)
    return {**result, "hint": error.hint} if isinstance(error, InstanceError) else result
