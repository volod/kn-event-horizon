"""Pages of a stated source with captures of their own, which a test can withdraw one by one."""

import json
from datetime import UTC, datetime
from io import BytesIO
from typing import Any
from unittest.mock import patch

import pytest
import sqlalchemy as sa
from sqlalchemy.engine import Connection

from kn.archive import Archive
from kn.archive.model import BatchKey, Capture, Limits, Retention, stable_id
from kn.archive.rules import RetentionPolicy
from kn.contracts.registry import registered_contracts
from kn.engine import retention
from kn.evidence.lineage import SqlEvidenceRows
from kn.evidence.records import Time
from kn.evidence.store import evidence_tables
from kn.identity.journal import Journal
from kn.identity.lineage import lineage
from kn.identity.tracking.delivery import Delivery
from kn.interchange.export.query import read_snapshot
from kn.review.operator import listing
from kn.review.store import decision_table
from kn.review.targets import ContractResolver
from tests.archive.withdrawals import chosen
from tests.integration.stated_records import observation, organization, part, stated
from tests.integration.stated_records import offer as offered
from tests.integration.stated_source import (
    CONTRACT,
    SOURCE,
    Record,
    StatedSource,
    delivery,
    exported_records,
)
from tests.interchange.builders import OFFER, PART

FIELD = "stock.quantity"
WITHDRAWN_AT = datetime(2026, 5, 1, tzinfo=UTC)
type State = dict[str, Any]


def day(number: int) -> str:
    return f"2026-02-{number:02d}T00:00:00Z"


def quantity(value: int | None, number: int, conditions: Record | None = None) -> Record:
    """One observation of the offer. No value is an emptied field."""
    field = stated(FIELD, value, conditions=conditions, at=day(number))
    if value is None:
        del field["value"]
        field |= {"change": "emptied", "missing_reason": "source_empty"}
    return observation("core.stock_observation", OFFER, "core.supplier_offer", [field])


class Pages:
    """Each page is one capture, named by its day and the source record that it states."""

    def __init__(self, source: StatedSource) -> None:
        self.source = source
        self.archive = Archive.configured()
        self.captures: dict[tuple[int, str], str] = {}
        source.load(organization(CONTRACT), part(CONTRACT, PART, "LM358DR"), offered(CONTRACT))

    @property
    def connection(self) -> Connection:
        return self.source.connection

    def capture(self, number: int, key: str = "") -> str:
        """The archive record of a page."""
        body = json.dumps([number, key]).encode()
        batch = BatchKey(
            domain="microelectronics", source_id=SOURCE, run_id=f"run{key}", batch_id=f"day{number}"
        )
        capture = Capture(
            key="data",
            origin_uri="https://example.invalid/supply/1",
            fetched_at=datetime(2026, 2, number, tzinfo=UTC),
            body=BytesIO(body),
            config_sha256="a" * 64,
            code_sha256="c" * 64,
            retention=Retention(access="internal", deletion_scope="fixture"),
        )
        self.archive.commit(batch, (capture,), limits=Limits(len(body), len(body)))
        self.captures[number, key] = stable_id(batch, capture.key, "record")
        return self.captures[number, key]

    def load(
        self,
        number: int,
        value: int | None,
        key: str = "",
        *,
        conditions: Record | None = None,
        starts: datetime | None = None,
        bare: bool = False,
    ) -> None:
        """A page that states the quantity. One that `starts` later is a scheduled change.

        A `bare` statement leaves out the conditions of its record.
        """
        found = delivery(quantity(value, number, conditions), key, self.capture(number, key))
        change: Record = {"conditions": {}} if bare else {}
        if starts is not None:
            change |= {
                "revision_kind": "scheduled",
                "valid_from": Time(at=starts, precision="second"),
            }
        if change:
            (statement,) = found.statements
            found = found.model_copy(update={"statements": (statement.model_copy(update=change),)})
        self.source.deliver(found)

    def deliver(self, found: Delivery) -> None:
        self.source.deliver(found)

    def withdraw(self, *pages: tuple[int, str], purge: bool = False) -> None:
        gone = {self.captures[page] for page in pages}
        with chosen(*gone, since=WITHDRAWN_AT, purge=purge):
            self.sweep()
        self._end(gone)

    def interrupt(self, *pages: tuple[int, str]) -> None:
        """Withdraw the pages with a sweep that stops before it changes the database."""
        gone = {self.captures[page] for page in pages}
        with (
            chosen(*gone, since=WITHDRAWN_AT),
            patch.object(retention, "withdraw", side_effect=KeyboardInterrupt),
            pytest.raises(KeyboardInterrupt),
        ):
            self.sweep()
        self._end(gone)

    def _end(self, gone: set[str]) -> None:
        """A rebuild cannot deliver a withdrawn page again."""
        self.source.deliveries = [
            item for item in self.source.deliveries if item.archive_record_id not in gone
        ]

    def sweep(self) -> dict[str, object]:
        return retention.enforce_retention(
            self.connection, self.archive, self.source.data, WITHDRAWN_AT, RetentionPolicy()
        )

    def quantities(self) -> list[str | None]:
        """The current facts about the quantity, by the original value of their claims."""
        tables = evidence_tables()
        facts, claims = tables["canonical_facts"], tables["claims"]
        query = (
            sa.select(claims.c.value_number)
            .select_from(facts.outerjoin(claims, claims.c.claim_key == facts.c.claim_key))
            .where(facts.c.field_id == FIELD, facts.c.knowledge_to.is_(None))
            .order_by(facts.c.fact_key)
        )
        found = self.connection.scalars(query)
        return [None if value is None else f"{value:f}".split(".")[0] for value in found]

    def exported(self) -> list[object]:
        """The quantities that the next export states."""
        return [
            field.get("value", field.get("missing_reason"))
            for item in exported_records(self.connection)
            for field in item.get("fields", ())
            if field["field_id"] == FIELD
        ]

    def lineage(self, kn_id: str = OFFER) -> dict[str, Any]:
        state = Journal(self.source.data).state()
        return lineage(state, SqlEvidenceRows(self.connection), kn_id)

    def reviews(self) -> dict[str, Any]:
        resolver = ContractResolver.registered(registered_contracts())
        return listing(self.connection, self.source.data, resolver)

    def state(self) -> State:
        """Everything that a reader of claims can show."""
        found: State = {}
        for name, table in evidence_tables().items():
            query = sa.select(table).order_by(*table.primary_key.columns)
            found[name] = [dict(row) for row in self.connection.execute(query).mappings()]
        found["export"] = exported_records(self.connection)
        found["omitted"] = read_snapshot(self.connection, "internal").omissions
        found["lineage"] = [self.lineage(kn_id) for kn_id in (OFFER, PART)]
        found["reviews"] = self.reviews()
        decided = decision_table()
        query = sa.select(decided).order_by(*decided.primary_key.columns)
        found["decisions"] = [dict(row) for row in self.connection.execute(query).mappings()]
        return found

    def rebuilds_agree(self) -> None:
        """Two rebuilds give what the live database shows."""
        live, journal = self.state(), Journal(self.source.data).path.read_bytes()
        for _ in range(2):
            self.source.rebuild()
            rebuilt = self.state()
            assert {name: rebuilt[name] for name in live} == live
            assert Journal(self.source.data).path.read_bytes() == journal
