"""What the load of an archived book wrote is gone when its capture is withdrawn or purged."""

import json
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
import sqlalchemy as sa
import yaml
from sqlalchemy.engine import Connection

from kn.archive.model import deletion_scope
from kn.contracts.registry import registered_contracts
from kn.engine import retention
from kn.evidence.contract import evidence_contract
from kn.evidence.store import evidence_tables
from kn.identity.journal import Journal as IdentityJournal
from kn.review.model import Decision, Request, Target
from kn.review.protocol import Reviewer
from kn.review.queue import items
from kn.review.queue_store import submit
from kn.review.store import DECISION_CONTRACT, DECISION_DATASET, decision_table
from kn.review.targets import ContractResolver
from tests.archive.withdrawals import chosen
from tests.books.conftest import PACKAGE_ENV, SOURCE, invoke

SCOPE = deletion_scope(SOURCE)
ENDED = {"sources": {SOURCE: {"withdraw": True}}}
AT = datetime(2026, 12, 1, tzinfo=UTC)
ACTOR = Reviewer("person:reviewer", "human", True, frozenset({"workflow", "integrity"}))
RELATIONS = 7


@dataclass
class Book:
    """One book source with a loaded capture, driven through the operator commands."""

    engine: sa.Engine
    source: Path
    root: Path
    caplog: pytest.LogCaptureFixture

    def run(self) -> dict[str, Any]:
        return invoke(self.caplog, "source", "run", str(self.source))

    def sweep(self, policy: dict[str, Any], code: int = 0) -> dict[str, Any]:
        path = self.root / "retention.json"
        path.write_text(json.dumps(policy), encoding="ascii")
        command = ("raw", "enforce-retention", "--policy", str(path))
        return invoke(self.caplog, *command, code=code)

    def expire(self, record_id: str) -> dict[str, Any]:
        with chosen(record_id):
            return invoke(self.caplog, "raw", "enforce-retention")

    def another_configuration(self) -> None:
        config = yaml.safe_load(self.source.read_text(encoding="ascii"))
        config["quality"]["expected_volume"]["max"] -= 1
        self.source.write_text(yaml.safe_dump(config), encoding="ascii")

    def queue(self) -> dict[str, str]:
        """The state of each item that the operator queue lists."""
        listed = invoke(self.caplog, "review", "list", "--domain", "space")["items"]
        return {item["item_id"]: item["state"] for item in listed}

    def stored(self) -> tuple[list[tuple[Any, ...]], list[tuple[Any, ...]]]:
        """Every review item and every applied decision."""
        tables = (evidence_tables()["review_items"], decision_table())
        with self.engine.connect() as connection:
            found = [
                [tuple(row) for row in connection.execute(sa.select(t).order_by(*t.primary_key))]
                for t in tables
            ]
        return found[0], found[1]

    def rebuilds_give_the_same(self) -> None:
        live = self.stored()
        for _ in range(2):
            invoke(self.caplog, "db", "rebuild")
            assert self.stored() == live

    def journal(self) -> bytes:
        return (self.root / "decisions/space/human-verification-v1.jsonl").read_bytes()

    def reports(self) -> list[Path]:
        """Every file under the data directory that a load wrote about the content of a book."""
        kept = {"archive", "decisions", "identity", "source", "package", "ingestion"}
        return sorted(
            path
            for path in self.root.rglob("*")
            if path.is_file()
            and len(parts := path.relative_to(self.root).parts) > 1
            and parts[0] not in kept
            and b"proposal_key" in path.read_bytes()
        )

    def decide(self, item_id: str) -> Decision:
        """Accept an item, and review that decision and one passage of the same capture."""
        resolver = ContractResolver.registered(registered_contracts())
        with self.engine.begin() as connection:
            item = items(connection, resolver, IdentityJournal(self.root))[item_id]
            choice = item.choice(item.candidates[0])
            decision = self._submit(connection, resolver, item.target, f"d-{item_id}", queue=choice)
            table = decision_table()
            query = sa.select(table).where(table.c.decision_id == decision.decision_id)
            row = dict(connection.execute(query).mappings().one())
            audit = resolver.dataset(DECISION_CONTRACT, DECISION_DATASET).target(row, "integrity")
            self._submit(connection, resolver, audit, f"a-{item_id}")
            cited = evidence_tables()["evidence_records"]
            passage = connection.execute(
                sa.select(cited)
                .where(cited.c.archive_record_id == self._opened_by(connection, item_id))
                .order_by(cited.c.evidence_id)
                .limit(1)
            )
            evidence = resolver.dataset(evidence_contract().contract_id, "evidence_records")
            about = evidence.target(dict(passage.mappings().one()), "integrity")
            self._submit(connection, resolver, about, f"e-{item_id}")
        return decision

    def _opened_by(self, connection: Connection, item_id: str) -> str:
        table = evidence_tables()["review_items"]
        query = sa.select(table.c.archive_record_id).where(table.c.item_id == item_id)
        return str(connection.scalar(query))

    def _submit(
        self,
        connection: Connection,
        resolver: ContractResolver,
        target: Target,
        name: str,
        **values: Any,
    ) -> Decision:
        request = Request(
            request_id=name,
            target=target,
            outcome="accept",
            performed_at=AT,
            reason="Compared the page",
            evidence="review:fixture",
            **values,
        )
        return submit(connection, self.root, "space", resolver, request, lambda: ACTOR, lambda: AT)


@pytest.fixture
def book(
    database: tuple[sa.Engine, Path],
    fixture_zip: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> Book:
    engine, source = database
    monkeypatch.setenv(PACKAGE_ENV, str(fixture_zip))
    return Book(engine, source, tmp_path, caplog)


def test_only_what_a_withdrawn_capture_wrote_goes(book: Book) -> None:
    first = book.run()
    old = book.queue()
    book.decide(min(old))
    book.another_configuration()
    second = book.run()
    new = {item: state for item, state in book.queue().items() if item not in old}
    assert len(old) == len(new) == RELATIONS
    book.decide(min(new))
    journal = book.journal()
    # The report alone does not tell the sweep which items to delete.
    Path(first["report"]).unlink()
    partial = Path(first["report"]).with_name("tmp-of-a-stopped-load")
    partial.write_text('{"proposal_key": ', encoding="ascii")

    swept = book.expire(first["archive_record_id"])
    assert swept["review_items_deleted"] == RELATIONS
    assert book.queue() == {**new, min(new): "accepted"}
    assert len(book.stored()[1]) == 3
    assert book.reports() == [Path(second["report"])]
    book.rebuilds_give_the_same()

    assert book.sweep(ENDED)["review_items_deleted"] == RELATIONS
    assert (book.stored(), book.reports()) == (([], []), [])
    assert book.sweep(ENDED)["review_items_deleted"] == 0
    book.rebuilds_give_the_same()
    assert book.journal() == journal


def test_a_purged_book_leaves_no_text_until_a_rule_admits_it(
    book: Book, monkeypatch: pytest.MonkeyPatch
) -> None:
    first = book.run()
    old = book.queue()
    book.decide(min(old))
    journal = book.journal()

    def stop(*_: object) -> None:
        raise OSError("fixture stop")

    with monkeypatch.context() as patch:
        patch.setattr(retention, "load_kept_copies", stop)
        book.sweep({**ENDED, "purge_scopes": [SCOPE]}, code=1)
    assert book.queue().keys() == old.keys()
    book.sweep({**ENDED, "purge_scopes": [SCOPE]})
    assert (book.stored(), book.reports()) == (([], []), [])
    book.rebuilds_give_the_same()

    book.sweep({"readmit": {SCOPE: (datetime.now(UTC) - timedelta(days=1)).isoformat()}})
    again = book.run()
    assert again["status"] == "success"
    assert again["report"] != first["report"]
    assert book.reports() == [Path(again["report"])]
    fresh = book.queue()
    assert len(fresh) == RELATIONS and set(fresh.values()) == {"open"}
    assert fresh.keys().isdisjoint(old)
    book.rebuilds_give_the_same()
    assert book.journal() == journal


def test_a_rebuild_after_a_stopped_sweep_leaves_no_report(
    book: Book, monkeypatch: pytest.MonkeyPatch
) -> None:
    book.run()

    def stop(*_: object) -> None:
        raise OSError("fixture stop")

    with monkeypatch.context() as patch:
        # The tombstones are written, and nothing of the database has changed.
        patch.setattr(retention, "withdraw", stop)
        book.sweep(ENDED, code=1)
    assert len(book.reports()) == 1
    invoke(book.caplog, "db", "rebuild")
    assert (book.stored(), book.reports()) == (([], []), [])
    assert book.sweep(ENDED)["review_items_deleted"] == 0
    book.rebuilds_give_the_same()
