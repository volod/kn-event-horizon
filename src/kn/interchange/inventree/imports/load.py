"""Load one archived import in the caller's transaction, and record its bindings."""

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy.engine import Connection

from kn.archive import Archive
from kn.contracts.model import Contract
from kn.engine.loader import Loaded, load_records
from kn.engine.mapping.model import MappedRecord
from kn.engine.replay_order import Journaled
from kn.evidence.policy import UpdatePolicy
from kn.identity.journal import Journal
from kn.identity.profiles import Profile, load_profiles
from kn.identity.state import State
from kn.interchange.inventree.imports import ledger
from kn.interchange.inventree.imports.batch import Collected, Item
from kn.interchange.inventree.imports.claims import ClaimBuilder
from kn.interchange.inventree.imports.classify import classify
from kn.interchange.inventree.imports.echo import Echoes
from kn.interchange.inventree.imports.fingerprint import Digests
from kn.interchange.inventree.imports.identify import Resolver
from kn.interchange.inventree.imports.matched import Matched
from kn.interchange.inventree.imports.objects import Matcher
from kn.interchange.inventree.imports.places import Places
from kn.interchange.inventree.imports.report import (
    INFORMATIONAL,
    ImportReport,
    Previous,
    report_path,
    write_report,
)
from kn.interchange.inventree.imports.scope import SHARED
from kn.interchange.inventree.imports.source import InstanceSource
from kn.interchange.inventree.imports.statements import StatementBuilder
from kn.interchange.inventree.imports.unchanged import NewDecision, ReadOnlyResolver, repeats
from kn.interchange.inventree.mapping import FieldMapping
from kn.interchange.model import InterchangeContract
from kn.review.model import digest
from kn.semantic.classification import classification_policy, classified_scheme
from kn.semantic.structure import semantic_contract
from kn.supply.contract import policies, supply_contract
from kn.supply.dictionary import load_dictionary


@dataclass(frozen=True, slots=True)
class Outcome:
    loaded: Loaded
    report: ImportReport
    changes: ledger.Changes


@dataclass(frozen=True, slots=True)
class Mapped:
    """An import as records of KN objects, before anything of them is loaded."""

    matched: Matched
    records: list[MappedRecord]
    report: ImportReport


@dataclass(frozen=True, slots=True)
class Import:
    """One archived import with what decides its records."""

    connection: Connection
    root: Path
    data_dir: Path
    source: InstanceSource
    collected: Collected
    contract: InterchangeContract

    @property
    def adapter_digest(self) -> str:
        return digest(self.collected.adapter.model_dump(mode="json"))

    @property
    def report_path(self) -> Path:
        return report_path(self.data_dir, self.source.instance_id, self.collected.key.run_id)

    def map(self, resolver: Resolver, *, settled: bool) -> Mapped:
        """Match the objects and build their records. Only the resolver can write."""
        report, collected = ImportReport(), self.collected
        matcher = Matcher(collected, resolver, report, settled=settled)
        matched = matcher.run()
        writes = resolver.ledger.last_writes(collected.fetched_at)
        builder = StatementBuilder(
            contract=self.contract,
            policies=_policies(self.contract),
            echoes=Echoes(writes, self.contract, resolver.state(), resolver.before),
            report=report,
            refer=lambda mapping, item: _refer(matcher, mapping, item),
            adapter_digest=self.adapter_digest,
            before=resolver.before,
            zone=self.source.zone,
        )
        placed = resolver.ledger.placed(collected.fetched_at)
        places = Places(placed, resolver.state(), resolver.before)
        dictionary = load_dictionary(self.root)
        records = list(ClaimBuilder(collected, matcher, builder, places, dictionary).records())
        return Mapped(matched, records, report)


def _policies(contract: InterchangeContract) -> dict[str, UpdatePolicy]:
    """The declared policies of the exchanged fields, also of those that state classifications."""
    declared = policies(supply_contract())
    shared = classification_policy([semantic_contract()])
    assert shared is not None
    classified = filter(classified_scheme, contract.fields_by_id)
    return {**declared, **dict.fromkeys(classified, shared)}


def unchanged(item: Import, previous: Previous, again: frozenset[str]) -> ImportReport | None:
    """The report of an import that says nothing new, or None when it has to be loaded."""
    journal = Journal(item.data_dir)
    current = ledger.view(item.data_dir, item.source.instance_id)
    resolver = ReadOnlyResolver(
        item.connection, journal, load_profiles(item.root), current, before=None
    )
    try:
        mapped = item.map(resolver, settled=False)
    except NewDecision:
        return None
    same = repeats(item.collected, mapped.records, mapped.report, resolver.state(), previous, again)
    return mapped.report if same else None


def load_import(
    item: Import,
    archive: Archive,
    contracts: Sequence[Contract],
    records: Digests,
    *,
    restoring: bool = False,
    journaled: Journaled = None,
) -> Outcome:
    """Match, claim and bind. A repeated load of the same archived import changes nothing."""
    connection, data_dir, source, collected = (
        item.connection,
        item.data_dir,
        item.source,
        item.collected,
    )
    journal = Journal(data_dir)
    with journal.locked() as locked:
        before = loaded_until(locked.state, collected)
    settled = before is not None and item.report_path.is_file()
    current = ledger.view(data_dir, source.instance_id)
    profiles = load_profiles(item.root)
    mapped = item.map(Resolver(connection, journal, profiles, current, before), settled=settled)
    matched, report = mapped.matched, mapped.report
    groups = _groups(profiles, mapped.records)
    loaded = load_records(
        connection,
        journal,
        archive,
        groups,
        contracts,
        restoring=restoring,
        journaled=journaled,
    )
    classify(
        connection, item.root, source, collected, matched, item.adapter_digest, journal.state()
    )
    if settled:
        return Outcome(loaded, report, ledger.Changes())
    changes = ledger.record(
        data_dir,
        source.instance_id,
        item.contract,
        source.owners,
        _bound(matched, collected),
        matched.copies,
        collected.missing,
        [key for key, reason in matched.reasons.items() if reason in INFORMATIONAL],
        SHARED,
        collected.fetched_at,
    )
    write_report(item.report_path, collected, source.resources, report, changes, records)
    return Outcome(loaded, report, changes)


def loaded_until(state: State, collected: Collected) -> int | None:
    """The journal position after the last delivery of this import, when it was loaded before.

    An import holds the identity lock while it loads, so its events are one block.
    """
    fetches = collected.fetches()
    positions = [
        state.positions[key]
        for key, version in state.versions.items()
        if version.fetch_id in fetches
    ]
    positions += [at for (_, fetch_id), at in state.sightings.items() if fetch_id in fetches]
    return max(positions, default=-1) + 1 or None


def _refer(matcher: Matcher, mapping: FieldMapping, item: Item) -> str | None:
    if mapping.via is not None:
        variant = matcher.result.variants.get(item.key)
        return None if variant is None else variant.kn_id
    assert mapping.reference is not None
    return matcher.reference(item, mapping.native, mapping.reference)


def _groups(
    profiles: dict[str, Profile], records: Sequence[MappedRecord]
) -> list[tuple[Profile, list[MappedRecord]]]:
    """Consecutive records of one class, so a parent is still tracked before its fragments."""
    groups: list[tuple[Profile, list[MappedRecord]]] = []
    for item in records:
        profile = profiles[str(item.entity_class)]
        if groups and groups[-1][0] is profile:
            groups[-1][1].append(item)
        else:
            groups.append((profile, [item]))
    return groups


def _bound(matched: Matched, collected: Collected) -> list[ledger.Bound]:
    return [
        ledger.Bound(
            resource,
            found.class_id,
            key,
            found.kn_id,
            found.record,
            collected.items[resource][key].capture,
        )
        for (resource, key), found in matched.objects.items()
    ]
