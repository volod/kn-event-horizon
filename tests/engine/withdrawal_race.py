"""A withdrawal that ends after a run has read its captures and before the run loads them.

The journal does not name the captures yet, so the sweep has no claims to keep.
"""

from collections.abc import Callable
from datetime import UTC, datetime
from types import ModuleType

import pytest
from sqlalchemy.engine import Connection

from kn.archive import Archive
from kn.archive.rules import RetentionPolicy, SourceRetention
from tests.archive.withdrawals import enforce

FAR = datetime(2100, 1, 1, tzinfo=UTC)
type Withdraw = Callable[[Archive], object]


def withdraw_before_load(
    monkeypatch: pytest.MonkeyPatch, module: ModuleType, withdraw: Withdraw
) -> None:
    """A sweep holds the identity lock, so a load that waits for it starts after the sweep."""
    lock = module.identity_lock  # type: ignore[attr-defined]

    def swept(connection: Connection) -> None:
        monkeypatch.setattr(module, "identity_lock", lock)
        assert withdraw(Archive.configured())
        lock(connection)

    monkeypatch.setattr(module, "identity_lock", swept)


def expire_all(archive: Archive) -> object:
    """The present sweep of a far day, at which every capture has expired."""
    return enforce(archive, FAR, withdrawn_at=datetime.now(UTC))


def lift_rules(archive: Archive) -> None:
    enforce(archive, datetime.now(UTC), RetentionPolicy())


def end_source(source: str) -> Withdraw:
    ended = RetentionPolicy(sources={source: SourceRetention(withdraw=True)})
    return lambda archive: enforce(archive, datetime.now(UTC), ended)
