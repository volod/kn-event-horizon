"""Load one archived import in the caller's transaction, and record its bindings."""

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy.engine import Connection

from kn.archive import Archive
from kn.contracts.model import Contract
from kn.engine.loader import Loaded, load_records
from kn.engine.mapping.model import MappedRecord
from kn.identity.journal import Journal
from kn.identity.profiles import Profile, load_profiles
from kn.identity.state import State
from kn.interchange.inventree.imports import ledger
from kn.interchange.inventree.imports.batch import Collected, Item
from kn.interchange.inventree.imports.claims import ClaimBuilder
from kn.interchange.inventree.imports.classify import classify
from kn.interchange.inventree.imports.echo import Echoes
from kn.interchange.inventree.imports.identify import Resolver
from kn.interchange.inventree.imports.matched import Matched
from kn.interchange.inventree.imports.objects import Matcher
from kn.interchange.inventree.imports.report import (
    INFORMATIONAL,
    ImportReport,
    report_path,
    write_report,
)
from kn.interchange.inventree.imports.scope import SHARED
from kn.interchange.inventree.imports.source import InstanceSource
from kn.interchange.inventree.imports.statements import StatementBuilder
from kn.interchange.inventree.mapping import FieldMapping
from kn.interchange.model import InterchangeContract
from kn.review.model import digest
from kn.supply.contract import policies, supply_contract
from kn.supply.dictionary import load_dictionary


@dataclass(frozen=True, slots=True)
class Outcome:
    loaded: Loaded
    report: ImportReport
    changes: ledger.Changes


def load_import(
    connection: Connection,
    root: Path,
    data_dir: Path,
    archive: Archive,
    source: InstanceSource,
    collected: Collected,
    contract: InterchangeContract,
    contracts: Sequence[Contract],
) -> Outcome:
    """Match, claim and bind. A repeated load of the same archived import changes nothing."""
    journal = Journal(data_dir)
    with journal.locked() as locked:
        before = loaded_until(locked.state, collected)
    path = report_path(data_dir, source.instance_id, collected.key.run_id)
    settled = before is not None and path.is_file()
    current = ledger.view(data_dir, source.instance_id)
    profiles = load_profiles(root)
    resolver = Resolver(connection, journal, profiles, current, before)
    report = ImportReport()
    matcher = Matcher(collected, resolver, report, settled=settled)
    matched = matcher.run()
    echoes = Echoes(current.last_writes(collected.fetched_at), contract, resolver.state())
    builder = StatementBuilder(
        contract=contract,
        policies=policies(supply_contract()),
        echoes=echoes,
        report=report,
        refer=lambda mapping, item: _refer(matcher, mapping, item),
        adapter_digest=digest(collected.adapter.model_dump(mode="json")),
        before=before,
    )
    records = list(ClaimBuilder(collected, matcher, builder, load_dictionary(root)).records())
    loaded = load_records(connection, journal, archive, _groups(profiles, records), contracts)
    classify(
        connection,
        root,
        source,
        collected,
        matched,
        digest(collected.adapter.model_dump(mode="json")),
    )
    if settled:
        return Outcome(loaded, report, ledger.Changes())
    changes = ledger.record(
        data_dir,
        source.instance_id,
        contract,
        source.owners,
        _bound(matched, collected),
        matched.copies,
        collected.missing,
        [key for key, reason in matched.reasons.items() if reason in INFORMATIONAL],
        SHARED,
        collected.fetched_at,
    )
    write_report(path, collected, source.resources, report, changes)
    return Outcome(loaded, report, changes)


def loaded_until(state: State, collected: Collected) -> int | None:
    """The journal position after the last delivery of this import, when it was loaded before.

    An import holds the identity lock while it loads, so its events are one block.
    """
    fetches = {
        item.capture.fetch_id for items in collected.items.values() for item in items.values()
    }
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
