"""Import an interchange package as a blob capture and an engine load."""

import hashlib
import io
import logging
import os
from contextlib import ExitStack
from pathlib import Path

import sqlalchemy as sa
from sqlalchemy.engine import Connection

from kn.archive import Archive
from kn.archive.catalog import batch_directory
from kn.archive.model import BatchKey, Capture, Limits, Metadata, Retention, stable_id
from kn.db.connection import engine_from_env
from kn.engine.identity_reviews import offer
from kn.evidence.store import evidence_tables
from kn.identity import store
from kn.identity.journal import Journal, JournalDraft
from kn.identity.profiles import load_profiles
from kn.interchange.errors import InterchangeError, problem
from kn.interchange.field_values import fetched_at
from kn.interchange.import_execution import (
    IdentityReviewError,
    PackageLoad,
    Preview,
    RecordedReferenceError,
    Writer,
)
from kn.interchange.import_identity import inactive_ids
from kn.interchange.import_issuers import identifier_issuers
from kn.interchange.import_known import at_import, at_replay
from kn.interchange.import_load import plan_import
from kn.interchange.import_merges import for_matching
from kn.interchange.import_model import (
    ACTOR,
    DELETION_SCOPE,
    PACKAGE_BATCH,
    PACKAGE_DOMAIN,
    PACKAGE_KEY,
    PACKAGE_MIME,
    UNCHECKED_CODES,
    OpenedPackage,
    capture_code,
    reads_validity,
)
from kn.interchange.import_producer import own_import
from kn.interchange.import_read import open_capture, open_package
from kn.interchange.import_references import refuse_unknown
from kn.interchange.load import load
from kn.interchange.model import InterchangeContract
from kn.interchange.package_records import PACKAGE_SOURCE_ID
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
    code_sha256: str | None = None,
) -> dict[str, object]:
    """Load package bytes. Replay passes the capture ids and does not write the blob again.

    Replay also passes the import rule that the capture names, and `deferred`, which receives counts
    of records whose predecessor is missing. The first import decides whether the package is one of
    this instance, and `producer` or the environment only when its capture does not tell.
    """
    contract = load(discover_project_root())
    if commit:
        opened = open_package(payload, contract)
    elif record_id is None or fetch_id is None or code_sha256 is None:
        raise InterchangeError([problem((), "package", "name the archived package capture")])
    else:
        opened = open_capture(payload, contract, code_sha256)
    local = producer or os.environ.get("KN_INSTANCE_ID", "local")
    package_producer = str(opened.manifest.get("producer_instance_id"))
    run_id = hashlib.sha256(payload).hexdigest()
    journal = Journal(data_dir)
    with ExitStack() as stack:
        try:
            bound = _locked(stack, connection)
        except (sa.exc.SQLAlchemyError, OSError, ValueError):
            # Even an unavailable database must retain a valid capture for retry.
            if commit:
                _accept(payload, opened, contract, journal, local, run_id)
            raise
        package: PackageLoad | IdentityReviewError | None
        if commit:
            package = _accept_or_offer(bound, payload, opened, contract, journal, local, run_id)
        else:
            assert record_id is not None and fetch_id is not None and code_sha256 is not None
            package = _preview_replay(
                opened, contract, journal, local, record_id, fetch_id, code_sha256
            )
            if package is None:
                return {"status": "refused", "path": record_id}
        if isinstance(package, PackageLoad):
            before = _claim_count(bound)
            package.run(Writer(bound, journal, deferred))
            claims = _claim_count(bound) - before
    if isinstance(package, IdentityReviewError):
        # Raised after the transaction, which keeps the reviews.
        raise package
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
        "path": package.record_id,
        "producer": package_producer,
        "records": len(opened.records),
        "run_id": run_id,
        "same_producer": package.same,
        "status": "imported",
    }


def replay_interchange(
    connection: Connection,
    data_dir: Path,
    archive: Archive,
    capture: Metadata,
) -> int | None:
    """Reload one committed package after the identity journal has been replayed.

    Returns the number of records left out because they supersede a value of a package that is not
    replayed yet. None identifies a capture refused before any write.
    """
    deferred: list[int] = []
    buffer = io.BytesIO()
    archive.replay(capture.record_id, buffer)
    result = import_bytes(
        buffer.getvalue(),
        data_dir,
        connection=connection,
        commit=False,
        record_id=capture.record_id,
        fetch_id=capture.fetch_id,
        deferred=deferred,
        code_sha256=capture.code_sha256,
    )
    return None if result["status"] == "refused" else sum(deferred)


def _locked(stack: ExitStack, connection: Connection | None) -> Connection:
    """Serialize preview, archive commit and load with other writers and rebuilds."""
    if connection is None:
        engine = engine_from_env()
        stack.callback(engine.dispose)
        connection = stack.enter_context(engine.begin())
    elif not connection.in_transaction():
        stack.enter_context(connection.begin())
    # A rebuild takes this lock before waiting for the tables. Take it before the first read.
    store.lock(connection)
    return connection


def _accept_or_offer(
    connection: Connection,
    payload: bytes,
    opened: OpenedPackage,
    contract: InterchangeContract,
    journal: Journal,
    local: str,
    run_id: str,
) -> PackageLoad | IdentityReviewError:
    """The accepted package, or its refusal after its reviews are in the queue."""
    try:
        return _accept(payload, opened, contract, journal, local, run_id)
    except IdentityReviewError as refusal:
        reviews = refusal.reviews
        if not reviews:
            return refusal
        offered = store.apply(
            connection, journal, lambda locked: offer(locked, reviews, actor=ACTOR)
        )
        return IdentityReviewError(reviews, offered=offered > 0)


def _accept(
    payload: bytes,
    opened: OpenedPackage,
    contract: InterchangeContract,
    journal: Journal,
    local: str,
    run_id: str,
) -> PackageLoad:
    """Repeat the capture's original rule even if these bytes were imported long ago."""
    batch = _batch(run_id)
    record_id = stable_id(batch, PACKAGE_KEY, "record")
    fetch_id = stable_id(batch, PACKAGE_KEY, "fetch")
    archive = Archive.configured()
    asked = opened.manifest["producer_instance_id"] == local
    code = capture_code(asked)
    if batch_directory(archive.root, batch).exists():
        known = archive.batch_metadata(batch)
        code = next((item.code_sha256 for item in known if item.key == PACKAGE_KEY), code)
    if not reads_validity(code):
        opened = open_package(payload, contract, validity=False)
    package = _preview(opened, contract, journal, local, record_id, fetch_id, code, replaying=False)
    if package.same != asked:
        _LOG.warning(
            "the first import of interchange package %s decides whether this instance produced it: %s",
            run_id,
            package.same,
        )
    _commit(payload, opened, contract.digest, code)
    return package


def _preview_replay(
    opened: OpenedPackage,
    contract: InterchangeContract,
    journal: Journal,
    local: str,
    record_id: str,
    fetch_id: str,
    code: str,
) -> PackageLoad | None:
    """Only earlier writers could archive a refused load. Preserve any recorded reference."""
    try:
        return _preview(opened, contract, journal, local, record_id, fetch_id, code, replaying=True)
    except InterchangeError as error:
        if code not in UNCHECKED_CODES or isinstance(error, RecordedReferenceError):
            raise
        _LOG.warning("skipping refused interchange package %s: %s", record_id, error.hint)
        return None


def _preview(
    opened: OpenedPackage,
    contract: InterchangeContract,
    journal: Journal,
    local: str,
    record_id: str,
    fetch_id: str,
    code: str,
    *,
    replaying: bool,
) -> PackageLoad:
    state = journal.state()
    producer = str(opened.manifest["producer_instance_id"])
    same = own_import(code, state, opened, record_id, producer == local)
    if replaying:
        sight = at_replay(state, record_id, fetch_id, code)
    else:
        refuse_unknown(opened.records, contract, state, producer, same=same)
        sight = at_import(state)
    inactive = inactive_ids(state, opened.records, producer, same=same)
    issuers = identifier_issuers(state, opened.records, producer, same=same)
    profiles = load_profiles(discover_project_root())
    planned = plan_import(
        for_matching(opened, state, producer, issuers, same=same),
        contract,
        profiles,
        package_producer=producer,
        same_producer=same,
        record_id=record_id,
        fetch_id=fetch_id,
        inactive=inactive,
        replay_state=state if replaying else None,
        known=sight.known,
        waits=sight.waits,
        issuers=issuers,
    )
    package = PackageLoad(
        opened, contract, profiles, planned, producer, same, record_id, inactive, issuers
    )
    package.run(Preview(JournalDraft(state)))
    return package


def _claim_count(connection: Connection) -> int:
    table = evidence_tables()["claims"]
    counted = connection.scalar(sa.select(sa.func.count()).select_from(table))
    return int(counted or 0)


def _batch(digest: str) -> BatchKey:
    return BatchKey(
        domain=PACKAGE_DOMAIN,
        source_id=PACKAGE_SOURCE_ID,
        run_id=digest,
        batch_id=PACKAGE_BATCH,
    )


def _commit(
    payload: bytes, opened: OpenedPackage, contract_digest: str, code: str
) -> tuple[str, str, str]:
    """The capture of the package and the import rule that it names, new or committed before."""
    digest = hashlib.sha256(payload).hexdigest()
    rights = opened.manifest.get("rights")
    profile = "unknown"
    if isinstance(rights, dict) and isinstance(rights.get("profile"), str):
        profile = str(rights["profile"])
    batch = _batch(digest)
    capture = Capture(
        key=PACKAGE_KEY,
        origin_uri=f"urn:sha256:{digest}",
        fetched_at=fetched_at(str(opened.manifest["as_of"])),
        body=io.BytesIO(payload),
        config_sha256=contract_digest,
        code_sha256=code,
        retention=Retention(access=profile, deletion_scope=DELETION_SCOPE),
        backend="blob",
        mime_type=PACKAGE_MIME,
    )
    archive = Archive.configured()
    archive.root.mkdir(parents=True, exist_ok=True)
    manifest = archive.commit(batch, (capture,), limits=Limits(len(payload), len(payload)))
    entry = next(item for item in manifest.captures if item.key == PACKAGE_KEY)
    known = archive.batch_metadata(batch)
    code = next((item.code_sha256 for item in known if item.key == PACKAGE_KEY), code)
    return entry.record_id, entry.fetch_id, code
