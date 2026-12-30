"""A withdrawal that ends after a run has read its captures and before the run loads them."""

from collections.abc import Callable
from datetime import UTC, datetime
from types import ModuleType

import pytest
from sqlalchemy.engine import Connection

from kn.archive import Archive
from kn.archive.sweep import RetentionPolicy, SourceRetention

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


def end_source(source: str) -> Withdraw:
    ended = RetentionPolicy(sources={source: SourceRetention(withdraw=True)})
    return lambda archive: archive.enforce_retention(datetime.now(UTC), ended)
