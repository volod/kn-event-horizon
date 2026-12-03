"""Apply reviewed catalogue history and expose the read-only listing."""

import json
from functools import cache
from typing import Final

from sqlalchemy import Table, select
from sqlalchemy.engine import Connection, RowMapping

from kn.contracts import load_contract
from kn.contracts.diagnostics import ContractError
from kn.contracts.schemas import RESOURCES
from kn.contracts.sqlalchemy import metadata
from kn.db.seed_rows import load_seed_rows
from kn.sources.config.schema import CrawlerConfigError
from kn.sources.seeds import CatalogueRow, reviewed_catalogue

CATALOGUE = RESOURCES / "system" / "source-catalogue" / "1.0.0.json"
TABLE_NAME = "system.source_catalogue"
_HISTORY: Final = "lifecycle_decisions_json"
_STATE: Final = "lifecycle_state"
LIST_FIELDS = (
    "source_id",
    "domain",
    "original_id",
    "label",
    "priority",
    "cadence",
    "access_notes_json",
    "access_verification",
    _STATE,
    "registration_json",
    _HISTORY,
)


@cache
def catalogue_table() -> Table:
    return metadata(load_contract(CATALOGUE)).tables[TABLE_NAME]


def _decisions(value: object) -> list[dict[str, str]]:
    assert isinstance(value, str)
    decisions: list[dict[str, str]] = json.loads(value)
    return decisions


def require_source_decision(
    connection: Connection, source_id: str, approver: str, reference: str, *, state: str
) -> None:
    table = catalogue_table()
    row = (
        connection.execute(
            select(table.c.lifecycle_state, table.c.lifecycle_decisions_json).filter_by(
                source_id=source_id
            )
        )
        .mappings()
        .one_or_none()
    )
    if row is None or row[_STATE] != state:
        raise CrawlerConfigError(
            ("identity", "source_id"),
            "catalogueState",
            "match the lifecycle state in the deployed catalogue",
        )
    decisions = _decisions(row[_HISTORY])
    if not decisions or (
        decisions[-1]["state"],
        decisions[-1]["approver"],
        decisions[-1]["reference"],
    ) != (state, approver, reference):
        raise CrawlerConfigError(
            ("approval",),
            "lifecycleApproval",
            "match the approver and reference in the deployed catalogue",
        )


def _check_history(stored: RowMapping, reviewed: CatalogueRow) -> None:
    previous = _decisions(stored[_HISTORY])
    state = previous[-1]["state"] if previous else "candidate"
    if stored[_STATE] != state or previous != _decisions(reviewed[_HISTORY])[: len(previous)]:
        raise ContractError(
            ("decisions",),
            "lifecycleHistory",
            "preserve deployed lifecycle decisions and append new reviews",
        )


def _advance_catalogue(connection: Connection, rows: list[CatalogueRow]) -> None:
    table = catalogue_table()
    stored = {
        row["source_id"]: row
        for row in connection.execute(
            select(table).order_by(table.c.source_id).with_for_update()
        ).mappings()
    }
    for row in rows:
        if (prior := stored.pop(row["source_id"], None)) is None:
            continue
        _check_history(prior, row)
        if prior[_HISTORY] != row[_HISTORY]:
            connection.execute(
                table.update()
                .where(table.c.source_id == row["source_id"])
                .values(lifecycle_state=row[_STATE], lifecycle_decisions_json=row[_HISTORY])
            )
    if stored:
        raise ContractError(
            ("registrations",), "lifecycleHistory", "preserve all deployed catalogue IDs"
        )
    # Also checks immutable columns. Any discrepancy rolls back the complete projection.
    load_seed_rows(connection, table, rows)


def load_reviewed_catalogue(connection: Connection) -> None:
    """Reconcile reviewed content inside the caller's deployment transaction."""
    if not connection.in_transaction():
        raise ValueError("source catalogue loading requires a caller-owned transaction")
    rows = reviewed_catalogue()
    with connection.begin_nested():
        _advance_catalogue(connection, rows)


def list_sources(connection: Connection) -> list[dict[str, object]]:
    """Read only catalogue fields and preserve the original proposal language."""
    table = catalogue_table()
    columns = [table.c[name] for name in LIST_FIELDS]
    query = select(*columns).order_by(table.c.domain, table.c.proposal_row, table.c.source_id)
    sources: list[dict[str, object]] = []
    for stored in connection.execute(query).mappings():
        source = dict(stored)
        decisions = _decisions(stored[_HISTORY])
        source.pop(_HISTORY)
        source["lifecycle_decision"] = decisions[-1] if decisions else None
        registration = source.pop("registration_json")
        source["registration"] = json.loads(registration) if registration is not None else None
        source["access_notes"] = json.loads(source.pop("access_notes_json"))
        sources.append(source)
    return sources
