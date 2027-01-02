"""CLI operations return stable data; presentation belongs at the interface boundary."""

import hashlib
from pathlib import Path

from sqlalchemy.engine import Engine

from kn.archive import Archive
from kn.archive.model import ArchiveError
from kn.contracts import load_contract
from kn.contracts.compiler import compile_contract, compile_registry
from kn.contracts.diagnostics import ContractError
from kn.contracts.lint import lint_contract
from kn.contracts.loader import canonical
from kn.contracts.model import Contract
from kn.contracts.registry import registered_contracts
from kn.db.bi_metadata import provision_metadata_database
from kn.db.connection import engine_from_env, provision_logins, read_transaction
from kn.db.governance import upgrade, verify
from kn.db.rebuild import rebuild, rebuild_data_dir, require_development
from kn.db.seeds import apply_source_catalogue
from kn.engine.retention import enforce_retention, read_policy
from kn.evidence.lineage import SqlEvidenceRows
from kn.evidence.ranking import Audience
from kn.identity.journal import Journal
from kn.identity.lineage import lineage, members, target
from kn.instants import read
from kn.interchange.sync.receipts import select_receipts, visible_receipts
from kn.review.reports import ReplayReport, write_report
from kn.sources.catalogue import list_sources


def contract_operation(
    action: str,
    output: Path | None,
    check: bool,
    source: Path | None = None,
    references: Path | None = None,
) -> dict[str, object]:
    """One supplied contract, or without a source every registered contract."""
    if source is None:
        if references is not None:
            raise ContractError((), "references", "supply a contract source with --references")
        contracts = registered_contracts()
        if action == "compile":
            compile_registry(contracts, output, check)
        return {"contracts": [_summary(contract) for contract in contracts]}
    if action == "lint":
        data = lint_contract(source)
        return {
            "contract_id": data["id"],
            "version": data["version"],
            "digest": hashlib.sha256(canonical(data).encode()).hexdigest(),
        }
    contract = load_contract(source, references=references)
    if action == "compile":
        compile_contract(contract, output, check)
    return _summary(contract)


def _summary(contract: Contract) -> dict[str, object]:
    return {
        "contract_id": contract.contract_id,
        "version": contract.version,
        "digest": contract.digest,
    }


def database_operation(action: str, engine: Engine | None = None) -> dict[str, object]:
    """Run a governance action on `engine`, by default the configured database; dispose it after."""
    if action == "superset":
        provision_metadata_database()
        return {"status": "verified"}
    if action == "rebuild":
        require_development()
    # An invalid registry, such as a contract outside the KN schemas, fails before any connection.
    contracts = registered_contracts()
    directory = rebuild_data_dir() if action == "rebuild" else None
    if action not in {"upgrade", "rebuild", "verify"}:
        raise ValueError("unknown database action")
    # Only the configured administrator manages cluster secrets. Injected engines and
    # database clones share their server's logins and must leave the passwords alone.
    bootstrap = engine is None and action != "verify"
    engine = engine or engine_from_env("reader" if action == "verify" else "postgres")
    report: ReplayReport = ()
    try:
        # `upgrade` and `rebuild` take the platform lock themselves, before their first read.
        with read_transaction(engine) if action == "verify" else engine.begin() as connection:
            if action == "upgrade":
                upgrade(connection, contracts)
            elif directory is not None:
                report = rebuild(connection, contracts, data_dir=directory)
            verify(connection, contracts)
            if action == "upgrade":
                apply_source_catalogue(connection)
            if bootstrap and engine.url.username == "postgres":
                provision_logins(connection)
        result: dict[str, object] = {"status": "verified"}
        if directory is not None and report:
            result["verification_replay"] = str(write_report(directory, report))
        return result
    finally:
        engine.dispose()


def source_list_operation() -> dict[str, object]:
    engine = engine_from_env()
    try:
        with engine.connect() as connection:
            return {"sources": list_sources(connection)}
    finally:
        engine.dispose()


def raw_verify_operation() -> dict[str, object]:
    try:
        return Archive.configured(use_index=False).verify()
    except OSError:
        raise ArchiveError("archive_io") from None


def raw_retention_operation(path: Path | None, cutoff: str | None) -> dict[str, object]:
    try:
        archive = Archive.configured(use_index=False)
        at, policy = read_policy(path, cutoff)
        # The sweep deletes claims, which no login of an ordinary session can.
        engine = engine_from_env("postgres")
        try:
            with engine.begin() as connection:
                return enforce_retention(connection, archive, rebuild_data_dir(), at, policy)
        finally:
            engine.dispose()
    except OSError:
        raise ArchiveError("archive_io") from None


def raw_reapply_purges_operation() -> dict[str, object]:
    try:
        purged = Archive.configured(use_index=False).reapply_purges()
        return {"status": "purges_reapplied", "purged": purged}
    except OSError:
        raise ArchiveError("archive_io") from None


def raw_reindex_operation(
    domain: str | None, source_id: str | None, since: str | None, before: str | None
) -> dict[str, object]:
    from kn.archive.ledger import FetchLedger
    from kn.archive.ledger_model import CaptureScope

    ledger = FetchLedger.configured()
    try:
        scope = CaptureScope(
            domain=domain,
            source_id=source_id,
            since=None if since is None else read(since),
            before=None if before is None else read(before),
        )
    except ValueError:
        raise ArchiveError("index_scope") from None
    return {"status": "reindexed", **ledger.reindex(scope).model_dump()}


def lineage_operation(
    journal: Journal, reference: str, field_id: str | None, audience: Audience
) -> dict[str, object]:
    """Read the identity journal, then the evidence schema in a read-only transaction.

    The reference resolves first, so an unknown object never opens the database.
    """
    state = journal.state()
    kn_id = target(state, reference)
    shown, withheld = select_receipts(
        visible_receipts(journal.data_dir, members(state, state.resolve(kn_id))),
        field_id,
        audience,
    )
    engine = engine_from_env()
    try:
        with read_transaction(engine, postgresql_readonly=True) as connection:
            return lineage(
                state,
                SqlEvidenceRows(connection),
                reference,
                field_id=field_id,
                audience=audience,
                receipts=shown,
                receipt_withheld=withheld,
            )
    finally:
        engine.dispose()
