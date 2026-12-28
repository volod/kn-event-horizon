"""Import an interchange package as a blob capture and an engine load."""

import hashlib
import io
import logging
import os
from collections.abc import Callable, Sequence
from pathlib import Path

import sqlalchemy as sa
from sqlalchemy.engine import Connection

from kn.archive import Archive
from kn.archive.model import BatchKey, Capture, Limits, Metadata, Retention
from kn.db.connection import engine_from_env
from kn.engine.identities import Request
from kn.engine.loader import load_records
from kn.engine.outcomes import RunFailure
from kn.engine.profile import deployed_contracts
from kn.engine.references import UnknownObject
from kn.evidence.store import evidence_tables
from kn.identity import store
from kn.identity.journal import Journal
from kn.interchange.errors import InterchangeError, problem
from kn.interchange.import_identity import (
    finish_lifecycle,
    inactive_ids,
    link_records,
    load_profiles,
    mint_same,
)
from kn.interchange.import_known import at_import, at_replay
from kn.interchange.import_load import Groups, plan_import
from kn.interchange.import_model import (
    CAPTURE_CODE,
    DELETION_SCOPE,
    PACKAGE_BATCH,
    PACKAGE_DOMAIN,
    PACKAGE_KEY,
    PACKAGE_MIME,
    PACKAGE_SOURCE_ID,
    OpenedPackage,
    reads_validity,
)
from kn.interchange.import_read import open_package
from kn.interchange.import_references import refuse_unknown, unknown_object
from kn.interchange.import_values import fetched_at
from kn.interchange.import_waiting import due
from kn.interchange.load import load
from kn.interchange.model import InterchangeContract
from kn.quality.project_root import discover_project_root

_LOG = logging.getLogger(__name__)


def import_package(
    path: Path,
    data_dir: Path,
    *,
    connection: Connection | None = None,
    producer: str | None = None,
) -> dict[str, object]:
    """Commit the original ZIP and load it. A second call of the same bytes adds no claims."""
    if path.is_symlink() or not path.is_file():
        raise InterchangeError([problem((), "package", "read a package file")])
    return import_bytes(
        path.read_bytes(),
        data_dir,
        connection=connection,
        producer=producer,
    )


def import_bytes(
    payload: bytes,
    data_dir: Path,
    *,
    connection: Connection | None = None,
    producer: str | None = None,
    commit: bool = True,
    record_id: str | None = None,
    fetch_id: str | None = None,
    deferred: list[int] | None = None,
    code_sha256: str = CAPTURE_CODE,
) -> dict[str, object]:
    """Load package bytes. Replay passes the capture ids and does not write the blob again.

    Replay also passes the import rule that the capture names, and `deferred`, which receives counts
    of records whose predecessor is missing.
    """
    contract = load(discover_project_root())
    opened = open_package(payload, contract, validity=reads_validity(code_sha256))
    local = producer or os.environ.get("KN_INSTANCE_ID", "local")
    package_producer = str(opened.manifest.get("producer_instance_id"))
    if commit:
        same = package_producer == local
        refuse_unknown(opened.records, contract, Journal(data_dir), package_producer, same=same)
        record_id, fetch_id, code_sha256 = _commit(payload, opened, contract.digest)
        if not reads_validity(code_sha256):
            # An earlier import of these bytes. A rebuild repeats that rule, so this import does too.
            opened = open_package(payload, contract, validity=False)
    if record_id is None or fetch_id is None:
        raise InterchangeError([problem((), "package", "name the archived package capture")])
    claims = _load(
        opened,
        data_dir,
        connection,
        contract,
        local=local,
        package_producer=package_producer,
        record_id=record_id,
        fetch_id=fetch_id,
        deferred=deferred,
        code_sha256=code_sha256,
    )
    run_id = hashlib.sha256(payload).hexdigest()
    _LOG.info(
        "imported interchange package %s records=%s claims=%s",
        run_id,
        len(opened.records),
        claims,
    )
    return {
        "claims": claims,
        "extensions": len(opened.extensions),
        "kind": opened.manifest.get("kind"),
        "path": record_id,
        "producer": package_producer,
        "records": len(opened.records),
        "run_id": run_id,
        "same_producer": package_producer == local,
        "status": "imported",
    }


def replay_interchange(
    connection: Connection,
    data_dir: Path,
    archive: Archive,
    capture: Metadata,
) -> int:
    """Reload one committed package after the identity journal has been replayed.

    Returns the number of records left out because they supersede a value of a package that is not
    replayed yet; replay the package again after the others.
    """
    deferred: list[int] = []
    buffer = io.BytesIO()
    archive.replay(capture.record_id, buffer)
    import_bytes(
        buffer.getvalue(),
        data_dir,
        connection=connection,
        commit=False,
        record_id=capture.record_id,
        fetch_id=capture.fetch_id,
        deferred=deferred,
        code_sha256=capture.code_sha256,
    )
    return sum(deferred)


def _load(
    opened: OpenedPackage,
    data_dir: Path,
    connection: Connection | None,
    contract: InterchangeContract,
    *,
    local: str,
    package_producer: str,
    record_id: str,
    fetch_id: str,
    deferred: list[int] | None,
    code_sha256: str,
) -> int:
    journal = Journal(data_dir)
    same = package_producer == local

    def apply(bound: Connection) -> int:
        return _apply(
            bound,
            journal,
            opened,
            contract,
            package_producer=package_producer,
            same=same,
            record_id=record_id,
            fetch_id=fetch_id,
            deferred=deferred,
            code_sha256=code_sha256,
        )

    if connection is not None:
        return _transaction(connection, apply)
    engine = engine_from_env()
    try:
        with engine.begin() as bound:
            return apply(bound)
    finally:
        engine.dispose()


def _apply(
    connection: Connection,
    journal: Journal,
    opened: OpenedPackage,
    contract: InterchangeContract,
    *,
    package_producer: str,
    same: bool,
    record_id: str,
    fetch_id: str,
    deferred: list[int] | None,
    code_sha256: str,
) -> int:
    # Taken before the first read: a rebuild holds this lock while it waits for the tables, so an
    # import that had read a table and then asked for the lock would deadlock with it.
    store.lock(connection)
    before = _claim_count(connection)
    at = fetched_at(str(opened.manifest["as_of"]))
    state = journal.state()
    inactive = inactive_ids(state, opened.records, package_producer, same=same)
    profiles = load_profiles()
    sight = (
        at_import(state) if deferred is None else at_replay(state, record_id, fetch_id, code_sha256)
    )
    planned = plan_import(
        opened,
        contract,
        profiles,
        package_producer=package_producer,
        same_producer=same,
        record_id=record_id,
        fetch_id=fetch_id,
        inactive=inactive,
        replay_state=state if deferred is not None else None,
        known=sight.known,
        waits=sight.waits,
    )
    try:
        if same:
            store.apply(
                connection,
                journal,
                lambda locked: mint_same(
                    locked, opened.records, package_producer, record_id, inactive
                ),
            )
        identities = [(*item, record_id) for item in planned.identities]
        _load_groups(connection, journal, planned.objects, deferred, identities)
        if planned.links:
            store.apply(
                connection,
                journal,
                lambda locked: link_records(
                    locked, planned.links, package_producer, at, record_id, same=same
                ),
            )
        _load_groups(connection, journal, planned.others, deferred)
        waiting = due(
            journal.state(),
            planned,
            contract,
            profiles,
            package_producer=package_producer,
            same=same,
        )
        _load_groups(connection, journal, waiting, deferred)
        store.apply(
            connection,
            journal,
            lambda locked: finish_lifecycle(
                locked, opened.records, package_producer, at, record_id, same=same
            ),
        )
    except RunFailure:
        raise InterchangeError(
            [problem((), "identity", "the package identity needs review")]
        ) from None
    except UnknownObject:
        raise InterchangeError([unknown_object()]) from None
    return _claim_count(connection) - before


def _load_groups(
    connection: Connection,
    journal: Journal,
    groups: Groups,
    deferred: list[int] | None,
    identities: Sequence[Request] = (),
) -> None:
    if groups or identities:
        defer = deferred is not None
        loaded = load_records(
            connection, journal, groups, deployed_contracts(), identities=identities, defer=defer
        )
        if deferred is not None:
            deferred.append(loaded.deferred)


def _claim_count(connection: Connection) -> int:
    table = evidence_tables()["claims"]
    counted = connection.scalar(sa.select(sa.func.count()).select_from(table))
    return int(counted or 0)


def _transaction(connection: Connection, apply: Callable[[Connection], int]) -> int:
    if connection.in_transaction():
        return apply(connection)
    with connection.begin():
        return apply(connection)


def _commit(payload: bytes, opened: OpenedPackage, contract_digest: str) -> tuple[str, str, str]:
    """The capture of the package and the import rule that it names, new or committed before."""
    digest = hashlib.sha256(payload).hexdigest()
    rights = opened.manifest.get("rights")
    profile = "unknown"
    if isinstance(rights, dict) and isinstance(rights.get("profile"), str):
        profile = str(rights["profile"])
    batch = BatchKey(
        domain=PACKAGE_DOMAIN,
        source_id=PACKAGE_SOURCE_ID,
        run_id=digest,
        batch_id=PACKAGE_BATCH,
    )
    capture = Capture(
        key=PACKAGE_KEY,
        origin_uri=f"urn:sha256:{digest}",
        fetched_at=fetched_at(str(opened.manifest["as_of"])),
        body=io.BytesIO(payload),
        config_sha256=contract_digest,
        code_sha256=CAPTURE_CODE,
        retention=Retention(access=profile, deletion_scope=DELETION_SCOPE),
        backend="blob",
        mime_type=PACKAGE_MIME,
    )
    archive = Archive.configured()
    archive.root.mkdir(parents=True, exist_ok=True)
    manifest = archive.commit(batch, (capture,), limits=Limits(len(payload), len(payload)))
    entry = next(item for item in manifest.captures if item.key == PACKAGE_KEY)
    known = archive.batch_metadata(batch)
    code = next((item.code_sha256 for item in known if item.key == PACKAGE_KEY), CAPTURE_CODE)
    return entry.record_id, entry.fetch_id, code
