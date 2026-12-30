"""Withdraw chosen captures through the retention sweep, whatever their expiry says."""

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import datetime
from typing import Any
from unittest.mock import patch

from kn.archive import Archive, sweep
from kn.archive.rules import RetentionPolicy
from tests.archive.fixtures import AT


@contextmanager
def chosen(*captures: str, purge: bool = False, since: datetime | None = None) -> Iterator[None]:
    """Every sweep inside withdraws these captures and their revisits, `since` this time."""

    def decide(catalog: Any, located: Any, at: datetime, withdrawn_at: datetime, *_: Any) -> Any:
        if located.entry.record_id not in captures:
            return None
        stone = catalog.tombstones.get(located.entry.record_id)
        reason, when = (
            (sweep.EXPIRED, since or withdrawn_at)
            if stone is None
            else (stone.reason, stone.withdrawn_at)
        )
        return reason, when, purge

    with patch.object(sweep, "_own_decision", decide):
        yield


def enforce(
    archive: Archive,
    at: datetime = AT,
    policy: RetentionPolicy | None = None,
    *,
    withdrawn_at: datetime | None = None,
    keep: Callable[[tuple[str, ...]], None] = lambda _: None,
) -> list[str]:
    """The sweep of an archive whose captures made no claims, so nothing has to be kept."""
    return sweep.enforce(archive.root, at, policy, keep, withdrawn_at or at)


def withdraw(archive: Archive, *captures: str, purge: bool = False) -> list[str]:
    with chosen(*captures, purge=purge):
        return enforce(archive)
