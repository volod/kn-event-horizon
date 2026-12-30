"""Durable logical withdrawals with optional deletion of isolated objects."""

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from kn.archive.catalog import Catalog, Located, tombstone_path
from kn.archive.files import (
    publish,
    source_staging,
    staging,
    sync_publication,
    synced_write,
)
from kn.archive.model import ArchiveError, Tombstone, encode
from kn.archive.purges import persist_purge, purge_objects
from kn.instants import utc


@dataclass(frozen=True, slots=True)
class Withdrawal:
    located: Located
    reason: str
    at: datetime
    purge: bool


def withdrawal_time(value: datetime) -> datetime:
    try:
        return utc(value)
    except ValueError:
        raise ArchiveError("withdrawal_input") from None


def withdraw_locked(root: Path, catalog: Catalog, plans: tuple[Withdrawal, ...]) -> None:
    stones = tuple(_persist(root, catalog, plan.located, plan.reason, plan.at) for plan in plans)
    catalog.tombstones.update((stone.record_id, stone) for stone in stones)
    purges = [(plan, stone) for plan, stone in zip(plans, stones, strict=True) if plan.purge]
    for _, stone in purges:
        persist_purge(root, stone)
    for plan, _ in purges:
        purge_objects(plan.located)


def _persist(
    root: Path, catalog: Catalog, located: Located, reason: str, withdrawn_at: datetime
) -> Tombstone:
    identifier = located.entry.record_id
    destination = tombstone_path(root, identifier)
    if existing := catalog.tombstones.get(identifier):
        sync_publication(destination, root)
        return existing
    stone = Tombstone(
        version=1,
        record_id=identifier,
        payload_sha256=located.entry.payload_sha256,
        batch=located.batch,
        objects=located.objects(),
        reason=reason,
        withdrawn_at=withdrawn_at,
    )
    with staging(root, *source_staging(*located.batch.parts()[:2])) as staged:
        pending = staged / destination.name
        synced_write(pending, encode(stone))
        publish(pending, destination, root)
    return stone
