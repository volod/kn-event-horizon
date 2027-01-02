"""An ordinary source that states records in wire form, loaded without a package.

Its deliveries reach the journal and the claims as those of any source do. No archive holds them, so
a rebuild takes them from the source at the point where it replays the archive.
"""

from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
import sqlalchemy as sa
from sqlalchemy.engine import Connection

from kn.archive import Archive
from kn.contracts.model import canonical
from kn.contracts.registry import registered_contracts
from kn.db import rebuild as module
from kn.db.statements import SetConstraints
from kn.engine.claim_withdrawals import Withdrawn
from kn.evidence import ranking
from kn.evidence.model import Claim
from kn.evidence.ranking import Audience
from kn.evidence.store import evidence_tables
from kn.identity import store
from kn.identity.events import event
from kn.identity.journal import Journal, LockedJournal
from kn.identity.model import Attribute, Link, Mint, Payload, SourceKey
from kn.identity.tracking.delivery import Delivery
from kn.identity.tracking.writer import track
from kn.interchange.export.package import build_package
from kn.interchange.export.query import read_snapshot
from kn.interchange.field_values import fetched_at, field_statement
from kn.interchange.load import load
from kn.interchange.package_records import owner_id
from kn.quality.project_root import discover_project_root
from kn.review.facts import Arrived, refresh
from kn.semantic.classification import tag_table
from kn.sources.ranks import Override
from tests.interchange.sealing import read_records
from tests.interchange.supply_package import PRODUCER
from tests.sample_keys import archive_id

CONTRACT = load(discover_project_root())
SOURCE = "microelectronics:stated-fixture"
RANKS = ranking.RankTable((Override(source_id=SOURCE, rank="first_party"),))
_FETCH = ("fetched_at", "origin_uri", "licence")
MINTED = datetime(2026, 1, 1, tzinfo=UTC)

type Rows = dict[str, list[dict[str, object]]]
type Record = dict[str, Any]


class StatedSource:
    """With `complete`, an object record states each identity attribute as a field too.

    Only then does the attribute have a claim behind it, which an export asks for. Without it, the
    fields of an object come from records of their own below the record that names the object.
    """

    def __init__(self, connection: Connection, data: Path, *, complete: bool = True) -> None:
        self.complete = complete
        self.connection = connection
        self.data = data
        self.deliveries: list[Delivery] = []

    def load(self, *records: Record, key: str = "", capture: str | None = None) -> int:
        """Load the records as one fetch and return the number of new claims.

        `key` tells apart two source records of one object. `capture` is the archive record that
        holds the fetch, when a test withdraws it.
        """
        number = len(self.deliveries)
        own = self.complete
        fetch = capture or archive_id(f"stated-{number}")
        store.apply(
            self.connection,
            Journal(self.data),
            lambda locked: _identify(locked, records, key if own else "", fetch),
        )
        stated = map(complete_record, records) if own else records
        found = [delivery(record, key, fetch, own=own) for record in stated if record["fields"]]
        return self.deliver(*found)

    def deliver(self, *deliveries: Delivery) -> int:
        self.deliveries.extend(deliveries)
        return self._track(deliveries)

    def rebuild(self) -> None:
        settle(self.connection)
        with self.replayed():
            module.rebuild(self.connection, data_dir=self.data)
        settle(self.connection, deferred=True)

    @contextmanager
    def replayed(self) -> Iterator[None]:
        """Every rebuild delivers the records after the archived ones and before the reviews."""
        replay_archive = module.replay_archive

        def replay(connection: Connection, *given: Any) -> None:
            replay_archive(connection, *given)
            self._track(self.deliveries, connection)

        with pytest.MonkeyPatch.context() as patched:
            patched.setattr(module, "replay_archive", replay)
            yield

    def rebuilds_give(self, stored: Rows, times: int = 1) -> None:
        journal = Journal(self.data).path.read_bytes()
        for _ in range(times):
            self.rebuild()
            assert evidence_rows(self.connection) == stored
            assert Journal(self.data).path.read_bytes() == journal

    def _track(self, deliveries: Sequence[Delivery], connection: Connection | None = None) -> int:
        connection = connection or self.connection
        journal = Journal(self.data)
        written: list[Claim] = []
        confirmed: set[str] = set()
        for item in deliveries:
            receipt = track(
                connection,
                journal,
                item,
                actor="fixture",
                clock=lambda at=item: at.fetched_at,
                withdrawals=Withdrawn(Archive.configured()),
            )
            written += [row for row in receipt.rows if isinstance(row, Claim) and receipt.written]
            confirmed |= receipt.confirmed
        refresh(
            connection,
            journal,
            registered_contracts(),
            touched={(row.kn_id, row.field_id) for row in written},
            arrived=Arrived(frozenset(row.key for row in written), frozenset(confirmed)),
        )
        return len(written)


def ready_source(
    connection: Connection,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    *,
    complete: bool = True,
) -> StatedSource:
    """The source with its reviewed rank, on an instance of its own. An unlisted source fills no fact."""
    monkeypatch.setattr(ranking.RankTable, "read", classmethod(lambda _cls: RANKS))
    return StatedSource(connection, instance_paths(monkeypatch, tmp_path), complete=complete)


def object_record(kn_id: str, key: str = "") -> SourceKey:
    return SourceKey(source=SOURCE, key=f"{kn_id}/{key}" if key else kn_id)


def complete_record(record: Record) -> Record:
    """The record with a field for each identity attribute that it does not state."""
    if not record["fields"]:
        return record
    stated = {field["field_id"] for field in record["fields"]}
    context = {"change": "added", "provenance": record["fields"][0]["provenance"]}
    missing = [
        {**context, "field_id": item["field_id"], "value": item["original"]}
        for item in record.get("identity_attributes", ())
        if item["field_id"] not in stated
    ]
    return {**record, "fields": [*record["fields"], *missing]}


def _identify(locked: LockedJournal, records: tuple[Record, ...], key: str, fetch: str) -> None:
    """The objects of the records under the KN IDs that they state, with the capture as evidence."""

    def append(payload: Payload) -> None:
        value = event(
            payload,
            previous=locked.head,
            occurred_at=MINTED,
            actor="fixture",
            reason="Fixture identity",
            evidence=fetch,
        )
        locked.append(value)

    for record in records:
        if "lifecycle" not in record:
            continue
        kn_id, source = record["kn_id"], object_record(record["kn_id"], key)
        if kn_id not in locked.state.objects:
            append(Mint(kn_id=kn_id, entity_class=record["class"], anchor=source))
            append(Link(record=source, kn_id=kn_id, method="minted"))
        if locked.state.objects[kn_id].state != "active":
            continue
        if locked.state.link_owner(source) is None:
            append(Link(record=source, kn_id=kn_id, method="existing_link"))
        for item in record["identity_attributes"]:
            append(Attribute(kn_id=kn_id, profile_digest="b" * 64, record=source, **item))


def delivery(record: Record, key: str, fetch: str, *, own: bool = True) -> Delivery:
    """One source record per object, or per observation of one subject, target and condition set.

    With `own`, the record that names an object also states its fields.
    """
    fields = record["fields"]
    stated = [field_statement(field, CONTRACT.fields_by_id[field["field_id"]]) for field in fields]
    provenance = fields[0]["provenance"]
    # A record has one fetch, one origin and one licence.
    assert all(field["provenance"][name] == provenance[name] for field in fields for name in _FETCH)
    owner = owner_id(record)
    conditions = sorted({canonical(field.get("conditions") or {}) for field in fields} - {"{}"})
    name = [record["class"], owner, record.get("target_kn_id"), conditions, key]
    own = own and "lifecycle" in record
    return Delivery(
        record=object_record(owner, key) if own else SourceKey(source=SOURCE, key=canonical(name)),
        parent=None if own else object_record(owner),
        ordering="fetch",
        fetch_id=fetch,
        archive_record_id=fetch,
        fetched_at=fetched_at(provenance["fetched_at"]),
        origin_uri=provenance["origin_uri"],
        locator_kind="json_pointer",
        rights=provenance["licence"],
        code_digest="c" * 64,
        contract_digest="d" * 64,
        assertion_type="declared",
        evidence_class="primary",
        statements=tuple(
            item.model_copy(update={"locator": f"/{item.field_id}"})
            for item in stated
            if item is not None
        ),
    )


def exported(connection: Connection, audience: Audience | None = None) -> bytes:
    return build_package(
        read_snapshot(connection, "internal"),
        CONTRACT,
        audience or Audience(),
        producer_instance_id=PRODUCER,
    )


def exported_records(connection: Connection) -> list[Record]:
    """The records of the next export, after its verification."""
    return list(read_records(exported(connection), CONTRACT))


def instance_paths(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    data = tmp_path / "data"
    monkeypatch.setenv("DATA_DIR", str(data))
    monkeypatch.setenv("KN_RAW_ARCHIVE_DIR", str(tmp_path / "archive"))
    monkeypatch.setenv("KN_RAW_INDEX_DIR", str(tmp_path / "index"))
    monkeypatch.setenv("KN_INSTANCE_ID", PRODUCER)
    return data


def settle(connection: Connection, *, deferred: bool = False) -> None:
    """Fire deferred checks of evidence and tags so a later rebuild can drop the tables.

    With `deferred`, later changes are checked at the end again, as in a transaction of their own.
    """
    for schema, tables in (("evidence", evidence_tables().values()), ("semantic", [tag_table()])):
        names = tuple(
            sorted(
                str(key.name)
                for table in tables
                for key in table.foreign_key_constraints
                if key.name
            )
        )
        connection.execute(SetConstraints(schema, names, deferred=deferred))


def evidence_rows(connection: Connection) -> Rows:
    result: Rows = {}
    for name in ("claims", "canonical_facts", "selection_outcomes", "review_items"):
        table = evidence_tables()[name]
        query = sa.select(table).order_by(*table.primary_key.columns)
        result[name] = [dict(row) for row in connection.execute(query).mappings()]
    return result
