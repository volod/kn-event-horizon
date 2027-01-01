"""Select expired captures under source locks using recorded and reviewed policy."""

from collections import defaultdict
from collections.abc import Callable
from datetime import datetime, timedelta
from pathlib import Path

from kn.archive.catalog import Catalog, Located
from kn.archive.files import checked_path, reclaim_staging, source_lock, source_staging
from kn.archive.reader import read_descriptor
from kn.archive.retention import Withdrawal, withdraw_locked, withdrawal_time
from kn.archive.rules import RetentionPolicy, SourceRetention, record_rules

EXPIRED = "retention_expired"

# Takes the archive record IDs of the captures that a sweep withdraws or finds withdrawn.
type BeforeWithdrawal = Callable[[tuple[str, ...]], None]
type Decision = tuple[str, datetime, bool]


def enforce(
    root: Path,
    at: datetime,
    policy: RetentionPolicy | None,
    before_withdrawal: BeforeWithdrawal,
    withdrawn_at: datetime,
) -> list[str]:
    """Withdraw what expired or what the policy ends. Without a policy its recorded rules stay.

    This is the only way to withdraw a capture. `before_withdrawal` keeps what the database derives
    from the captures (`kn.engine.retention`).
    """
    at, withdrawn_at = withdrawal_time(at), withdrawal_time(withdrawn_at)
    catalog = Catalog.load(root)
    if policy is not None:
        record_rules(root, policy)
    policy = policy or RetentionPolicy()
    sources = {item.batch.parts()[:2] for item in catalog.records.values()}
    sources.update(stone.batch.parts()[:2] for stone in catalog.tombstones.values())
    changed: list[str] = []
    for domain, source in sorted(sources):
        with source_lock(root, domain, source):
            current = Catalog.load(root, domain=domain, source_id=source)
            reclaim_staging(root, *source_staging(domain, source))
            decisions = _decide(current, at, withdrawn_at, policy)
            changed.extend(_sweep(root, current, decisions, before_withdrawal))
    return sorted(changed)


def selected(root: Path, at: datetime, policy: RetentionPolicy | None) -> set[str]:
    """The captures that a sweep would withdraw, or purge. It changes nothing."""
    at = withdrawal_time(at)
    return set(_decide(Catalog.load(root), at, at, policy or RetentionPolicy()))


def _sweep(
    root: Path,
    catalog: Catalog,
    decisions: dict[str, Decision],
    before_withdrawal: BeforeWithdrawal,
) -> set[str]:
    affected = catalog.tombstones.keys() - catalog.records.keys()
    affected |= {
        located.entry.record_id
        for located in catalog.records.values()
        if located.entry.record_id in decisions or catalog.withdrawn(located.entry)
    }
    if affected:
        before_withdrawal(tuple(sorted(affected)))
    changed = decisions.keys() - catalog.tombstones.keys()
    plans = tuple(
        Withdrawal(catalog.records[identifier], reason, when, purge)
        for identifier, (reason, when, purge) in decisions.items()
    )
    withdraw_locked(root, catalog, plans)
    return changed


def _decide(
    catalog: Catalog, at: datetime, withdrawn_at: datetime, policy: RetentionPolicy
) -> dict[str, Decision]:
    purge_scopes = frozenset(policy.purge_scopes)
    decisions: dict[str, Decision] = {}
    revisits: dict[str, list[Located]] = defaultdict(list)
    for located in catalog.records.values():
        entry = located.entry
        if entry.revisit_of is not None:
            catalog.target(located)
            revisits[entry.revisit_of].append(located)
        source = policy.sources.get(located.batch.source_id)
        decision = _own_decision(catalog, located, at, withdrawn_at, source, purge_scopes)
        if decision is not None:
            decisions[entry.record_id] = decision
    _include_revisits(catalog, decisions, revisits, purge_scopes)
    return decisions


def _include_revisits(
    catalog: Catalog,
    decisions: dict[str, Decision],
    revisits: dict[str, list[Located]],
    purge_scopes: frozenset[str],
) -> None:
    for target_id, dependents in revisits.items():
        target = decisions.get(target_id)
        if target is None:
            stone = catalog.tombstones.get(target_id)
            if stone is None:
                continue
            target = stone.reason, stone.withdrawn_at, False
        reason, when, purge_target = target
        for dependent in dependents:
            record_id = dependent.entry.record_id
            if record_id in catalog.tombstones and not purge_target:
                continue
            purge = purge_target or _in_purge_scope(dependent, purge_scopes)
            decisions[record_id] = reason, when, purge


def _in_purge_scope(located: Located, scopes: frozenset[str]) -> bool:
    if not scopes or not checked_path(located.directory, located.entry.metadata_path).exists():
        return False
    return read_descriptor(located).retention.deletion_scope in scopes


def _own_decision(
    catalog: Catalog,
    located: Located,
    at: datetime,
    withdrawn_at: datetime,
    source: SourceRetention | None,
    purge_scopes: frozenset[str],
) -> Decision | None:
    entry = located.entry
    if entry.fetched_at > at:
        return None
    stone = catalog.tombstones.get(entry.record_id)
    # A purged descriptor may be absent. Existing purge receipts are reapplied separately.
    if stone is not None and (
        not purge_scopes or not checked_path(located.directory, entry.metadata_path).exists()
    ):
        return None
    retention = read_descriptor(located).retention
    purge = retention.deletion_scope in purge_scopes
    if stone is not None:
        return (stone.reason, stone.withdrawn_at, True) if purge else None
    if retention.expires_at is not None and retention.expires_at <= at:
        return EXPIRED, withdrawn_at, purge
    if source is not None and _policy_ended(source, at - entry.fetched_at):
        return source.reason, withdrawn_at, purge
    return None


def _policy_ended(source: SourceRetention, age: timedelta) -> bool:
    return source.withdraw or (
        source.retention_days is not None and age >= timedelta(days=source.retention_days)
    )
