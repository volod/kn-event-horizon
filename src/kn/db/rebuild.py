"""Atomic, explicitly disposable rebuild of all KN schemas through the Alembic baseline."""

import os
from collections.abc import Sequence
from pathlib import Path

import sqlalchemy as sa
from sqlalchemy.engine import Connection

from kn.contracts import Contract
from kn.db.event_lock import EventLockDDL
from kn.db.governance import deployment, upgrade, verify, verify_key_registry
from kn.db.platform import SCHEMAS, apply_platform, lock_platform, lock_tables
from kn.db.seeds import load_reviewed_seeds
from kn.db.verification import register_geometry, verify_compiled_catalog
from kn.domains.space.schema import CONTRACT_ID as SPACE_MODEL
from kn.engine.replay import replay_archive
from kn.engine.retention import restore_claim_status
from kn.engine.state import CONTRACT_ID as INGESTION_CONTRACT
from kn.identity.checkpoint import DropCheckpointInvalidator
from kn.identity.journal import Journal
from kn.identity.lifecycle_reviews import references
from kn.identity.store import lock as identity_lock
from kn.identity.store import replay as replay_identity
from kn.quality.project_root import discover_project_root
from kn.review.facts import refresh
from kn.review.queue_replay import replay_queue
from kn.review.queue_store import journals
from kn.review.reports import ReplayReport
from kn.review.store import DECISION_CONTRACT
from kn.review.store import lock as review_lock
from kn.review.store import replay as replay_verification
from kn.review.targets import ContractResolver


class RebuildRefused(ValueError):
    """The environment is not explicitly marked as a disposable development environment."""


def require_development() -> None:
    """Check before opening a database connection and again at the destructive boundary."""
    if os.environ.get("KN_ENVIRONMENT") != "development":
        raise RebuildRefused(
            "rebuild requires KN_ENVIRONMENT=development; released data cannot be rebuilt"
        )


def rebuild_data_dir(data_dir: Path | None = None) -> Path:
    directory = data_dir or Path(os.environ.get("DATA_DIR", ".data"))
    return directory if directory.is_absolute() else discover_project_root() / directory


def rebuild(
    connection: Connection,
    contracts: Sequence[Contract] | None = None,
    *,
    data_dir: Path | None = None,
) -> ReplayReport:
    """The caller commits; a failure restores the previous schemas even when caught.

    After the drop, the database is empty, and the normal upgrade recreates every registered
    contract: the same SQLAlchemy metadata and Alembic revisions as every deployment, never SQL
    text. Tests supply a fixture deployment set.
    """
    require_development()
    if not connection.in_transaction():
        raise ValueError("rebuild requires a caller-owned transaction")
    deployed = deployment(contracts)
    directory = rebuild_data_dir(data_dir)
    # All schemas form one group: references and the Alembic marker cannot become partial.
    with connection.begin_nested():
        # Every session takes its locks in this order: a source run holds the platform lock when it
        # takes the identity lock, and a writer holds the identity or review lock when it writes.
        lock_platform(connection)
        verify_key_registry(connection)
        identity_lock(connection)
        review_lock(connection)
        lock_tables(connection)
        apply_platform(connection)
        _recreate_schemas(connection, deployed)
        restored_ids: frozenset[str] = frozenset()
        if any(contract.contract_id == "kn.core.identity" for contract in deployed):
            identity = replay_identity(connection, Journal(directory))
            restored_ids = frozenset(key for _, key in references(identity.reviewed))
        load_reviewed_seeds(connection)
        contract_ids = {contract.contract_id for contract in deployed}
        if "kn.core.evidence" in contract_ids:
            restore_claim_status(connection, directory)
        if {INGESTION_CONTRACT, "kn.core.evidence"} <= contract_ids:
            replay_archive(connection, directory, deployed)
        if "kn.core.interchange" in contract_ids:
            _replay_exchange(connection, directory, reviews="kn.core.evidence" in contract_ids)
        report = _replay_reviews(connection, deployed, directory, restored_ids)
        _verify_schemas(connection, deployed)
        return report


def _recreate_schemas(connection: Connection, deployed: Sequence[Contract]) -> None:
    """Tests replace this step and `_verify_schemas` (tests/integration/fast_rebuild.py)."""
    _drop_schemas(connection)
    upgrade(connection, deployed)


def _verify_schemas(connection: Connection, deployed: Sequence[Contract]) -> None:
    verify(connection, deployed)
    verify_compiled_catalog(connection, deployed)


def _replay_reviews(
    connection: Connection,
    deployed: Sequence[Contract],
    directory: Path,
    restored_ids: frozenset[str],
) -> ReplayReport:
    contract_ids = {contract.contract_id for contract in deployed}
    if DECISION_CONTRACT not in contract_ids:
        return ()
    resolver = ContractResolver.registered(deployed)
    evidence = "kn.core.evidence"
    queued = replay_queue(connection, directory, resolver) if evidence in contract_ids else ()
    if any(entry.state == "applied" and entry.contract_id == evidence for entry in queued):
        refresh(connection, Journal(directory), deployed, replace_history=True)
    direct = replay_verification(
        connection,
        journals(directory),
        resolver,
        restored_ids=restored_ids,
        orphan_contracts=frozenset({evidence, SPACE_MODEL}),
    )
    return (*direct, *queued)


def _replay_exchange(connection: Connection, directory: Path, *, reviews: bool) -> None:
    from kn.interchange.inventree.moves import settle_bindings
    from kn.interchange.load import load
    from kn.interchange.sync.replay import replay_exchange
    from kn.interchange.sync.reviews import replay_conflicts

    # The identity journal can hold a change whose transaction stopped before the ledger had it.
    settle_bindings(directory, Journal(directory).state())
    replay_exchange(connection, directory, load(discover_project_root()))
    if reviews:
        replay_conflicts(connection, directory)


def _drop_schemas(connection: Connection) -> None:
    """RESTRICT protects objects outside KN; unsupported non-table objects refuse safely."""
    register_geometry(connection)
    old = sa.MetaData()
    for schema in SCHEMAS:
        old.reflect(connection, schema=schema, resolve_fks=False)
    old.drop_all(connection)
    connection.execute(DropCheckpointInvalidator())
    connection.execute(EventLockDDL("drop"))
    for schema in reversed(SCHEMAS):
        # Without CASCADE, PostgreSQL drops only an empty schema (RESTRICT).
        connection.execute(sa.schema.DropSchema(schema))
