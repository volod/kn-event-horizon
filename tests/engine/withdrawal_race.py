"""A withdrawal that ends after a run has read its captures and before the run loads them."""

from collections.abc import Callable
from datetime import UTC, datetime
from types import ModuleType

import pytest
from sqlalchemy.engine import Connection

from kn.archive import Archive
from kn.archive.sweep import RetentionPolicy, SourceRetention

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
    return archive.enforce_retention(FAR, None, withdrawn_at=datetime.now(UTC))


def lift_rules(archive: Archive) -> None:
    archive.enforce_retention(datetime.now(UTC), RetentionPolicy())


def end_source(source: str) -> Withdraw:
    ended = RetentionPolicy(sources={source: SourceRetention(withdraw=True)})
    return lambda archive: archive.enforce_retention(datetime.now(UTC), ended)
