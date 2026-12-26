"""Durable logical withdrawals with optional deletion of isolated objects."""

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from kn.archive.catalog import Catalog, Located, tombstone_path
from kn.archive.files import (
    publish,
    reclaim_staging,
    source_lock,
    source_staging,
    staging,
    sync_publication,
    synced_write,
)
from kn.archive.inputs import valid_key
from kn.archive.model import ArchiveError, BatchKey, Tombstone, encode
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


def withdraw(
    root: Path,
    identifier: str,
    reason: str,
    withdrawn_at: datetime,
    *,
    purge: bool,
    batch: BatchKey | None = None,
) -> tuple[Tombstone, ...]:
    """Withdraw a capture and its revisits; `batch` is an index hint that avoids a full scan."""
    if not valid_key(reason):
        raise ArchiveError("withdrawal_input")
    withdrawn_at = withdrawal_time(withdrawn_at)
    if batch is None:
        batch = Catalog.load(root).lookup(identifier).batch
    domain, source, *_ = batch.parts()
    with source_lock(root, domain, source):
        # Revisits of a capture belong to its source, so other sources are never read.
        catalog = Catalog.load(root, domain=domain, source_id=source)
        reclaim_staging(root, *source_staging(domain, source))
        affected = _affected(catalog, identifier)
        plans = tuple(Withdrawal(located, reason, withdrawn_at, purge) for located in affected)
        return withdraw_locked(root, catalog, plans)


def _affected(catalog: Catalog, identifier: str) -> tuple[Located, ...]:
    target = catalog.lookup(identifier)
    target_id = target.entry.record_id
    dependents = tuple(
        candidate
        for candidate in catalog.records.values()
        if candidate.entry.revisit_of == target_id
    )
    return (target, *dependents)


def withdraw_locked(
    root: Path,
    catalog: Catalog,
    plans: tuple[Withdrawal, ...],
) -> tuple[Tombstone, ...]:
    stones = tuple(_persist(root, catalog, plan.located, plan.reason, plan.at) for plan in plans)
    catalog.tombstones.update((stone.record_id, stone) for stone in stones)
    purges = [(plan, stone) for plan, stone in zip(plans, stones, strict=True) if plan.purge]
    for _, stone in purges:
        persist_purge(root, stone)
    for plan, _ in purges:
        purge_objects(plan.located)
    return stones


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
