"""The KN commands that read several tables in one transaction, run as an operator runs them."""

import json
import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import pytest
import sqlalchemy as sa
from sqlalchemy.engine import Connection, Engine

from kn import cli, operations
from kn.contracts.registry import registered_contracts
from kn.db.platform import SCHEMAS
from kn.evidence.store import record
from kn.identity.journal import Journal
from kn.interchange.export import command as export_command
from kn.interchange.export.model import Snapshot
from kn.interchange.inventree.export import prepare
from kn.interchange.inventree.export.current import read_known
from kn.review import operator as review_operator
from kn.review.authorization import AuthorizationError
from kn.review.targets import ContractResolver
from kn.sources import status
from tests.evidence.fixtures import one_of_each
from tests.integration.ingestion_fixtures import SATCOM_PROFILE

type Command = Callable[[Engine, Path], None]


@contextmanager
def configured(engine: Engine, data: Path) -> Iterator[pytest.MonkeyPatch]:
    """Every command opens the database of the test."""
    with pytest.MonkeyPatch.context() as patched:
        patched.setenv("DATA_DIR", str(data))
        for module in (operations, export_command, prepare, review_operator, status):
            patched.setattr(module, "engine_from_env", lambda role="reader": engine)
        yield patched


@contextmanager
def after_first_read(engine: Engine, act: Callable[[], None]) -> Iterator[None]:
    """Call `act` once, after the first statement of this thread that reads a KN table."""
    thread = threading.get_ident()
    calls: list[None] = []

    def read(_connection: Any, _cursor: Any, statement: str, *_: Any) -> None:
        named = any(f"FROM {schema}." in statement for schema in SCHEMAS)
        if named and not calls and threading.get_ident() == thread:
            calls.append(None)
            act()

    sa.event.listen(engine, "after_cursor_execute", read)
    try:
        yield
    finally:
        sa.event.remove(engine, "after_cursor_execute", read)
    assert calls, "the command read no KN table"


def _run(data: Path, *arguments: str, code: int = 0) -> None:
    assert cli.main(["--json", *arguments]) == code


def export(_engine: Engine, data: Path) -> None:
    """The export reads one repeatable snapshot and cannot write."""
    read = export_command.read_snapshot
    modes: list[tuple[str, str]] = []

    def recorded(connection: Connection, audience: str) -> Snapshot:
        isolation, read_only = (
            str(connection.exec_driver_sql(f"SHOW transaction_{name}").scalar_one())
            for name in ("isolation", "read_only")
        )
        modes.append((isolation, read_only))
        return read(connection, audience)

    with pytest.MonkeyPatch.context() as patched:
        patched.setattr(export_command, "read_snapshot", recorded)
        _run(data, "interchange", "export", "--data-dir", str(data))
    assert modes == [("repeatable read", "on")]


def inventree_plan(engine: Engine, data: Path) -> None:
    """The database part of `kn inventree plan`; the rest reads the instance."""
    read_known(engine, data, "fixture", "internal", "microelectronics:fixture")


def lineage(_engine: Engine, data: Path) -> None:
    kn_id = next(iter(Journal(data).state().objects))
    _run(data, "lineage", kn_id, "--data-dir", str(data))


def review_list(_engine: Engine, data: Path) -> None:
    _run(data, "review", "list", "--overrides", "--data-dir", str(data))


def _label_query(engine: Engine, data: Path) -> Path:
    dataset = ContractResolver.registered(registered_contracts()).dataset(
        "kn.core.semantic", "namespace_labels"
    )
    with engine.connect() as connection:
        row = connection.execute(sa.select(dataset.table).limit(1)).mappings().one()
    path = data / "query.json"
    document = {
        "contract_id": "kn.core.semantic",
        "dataset": "namespace_labels",
        "key": [part.model_dump(mode="json") for part in dataset.key(dict(row))],
        "purpose": "terminology",
    }
    path.write_text(json.dumps(document), encoding="ascii")
    return path


def review_target(_engine: Engine, data: Path) -> None:
    _run(data, "review", "list", "--target", str(data / "query.json"), "--data-dir", str(data))


def review_decide(_engine: Engine, data: Path, prompted: Callable[[], None] = lambda: None) -> None:
    """The operator reads the item and declines, so only the reading transaction runs."""
    item = (data / "item").read_text(encoding="ascii")
    details = {
        "--item": item,
        "--outcome": "reject",
        "--request-id": "declined",
        "--performed-at": "2026-03-01T12:00:00Z",
        "--reason": "Compared the values",
        "--evidence": "review:fixture",
        "--data-dir": str(data),
    }

    asked: list[None] = []

    def decline(*_: object) -> None:
        asked.append(None)
        prompted()
        raise AuthorizationError("declined")

    with pytest.MonkeyPatch.context() as patched:
        patched.setattr(review_operator, "authorize", decline)
        _run(data, "review", "decide", *(part for pair in details.items() for part in pair), code=1)
    assert asked, "the command failed before it asked the operator"


def verify(_engine: Engine, data: Path) -> None:
    _run(data, "db", "verify")


def source_status(_engine: Engine, data: Path) -> None:
    _run(data, "source", "status", str(SATCOM_PROFILE))


# Each of these reads one table and then others, in another order than a rebuild locks them.
READERS: tuple[Command, ...] = (
    export,
    inventree_plan,
    lineage,
    review_list,
    review_target,
    review_decide,
    verify,
)


def prepare_rows(engine: Engine, data: Path) -> None:
    """Rows that the commands name: a review item with its claims, and a labelled namespace."""
    records = one_of_each()
    with engine.begin() as connection:
        record(connection, records)
    item = next(row for row in records if row.TABLE == "review_items")
    (data / "item").write_text(str(item.row()["item_id"]), encoding="ascii")
    _label_query(engine, data)
