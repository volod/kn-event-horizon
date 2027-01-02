"""Write native categories, entity tags and reviewed crosswalk classification of one import."""

from pathlib import Path

from sqlalchemy.engine import Connection

from kn.domains.space.store import replace_rows
from kn.evidence.store import record
from kn.identity.claim_placement import record_owner
from kn.identity.state import State
from kn.interchange.inventree.crosswalks import load_crosswalks
from kn.interchange.inventree.imports.batch import Collected
from kn.interchange.inventree.imports.classify_rows import MAP, METHODS, assignments
from kn.interchange.inventree.imports.matched import Matched, source_key
from kn.interchange.inventree.imports.native import (
    CATEGORIES,
    namespace_id,
    native_snapshot,
)
from kn.interchange.inventree.imports.semantic_store import (
    delete_terms,
    entity_ids,
    evidence_ids,
    merge,
    own_tags,
    read_snapshot,
    write_rows,
)
from kn.interchange.inventree.imports.source import InstanceSource
from kn.semantic import ExternalReferences, validate_model
from kn.semantic.structure import Snapshot


def classify(
    connection: Connection,
    root: Path,
    source: InstanceSource,
    collected: Collected,
    matched: Matched,
    adapter_digest: str,
    state: State,
) -> None:
    """Native schemes, tags and reviewed classification. A settled replay writes them again.

    A tag names the object that now holds its record, also when the import is older than a merge.
    """
    previous = read_snapshot(connection)
    native = native_snapshot(collected, previous)
    extra, evidence = assignments(
        collected,
        matched,
        load_crosswalks(root, source.instance_id),
        adapter_digest,
        native,
        previous,
    )
    for row in extra["entity_tags"]:
        row["entity_id"] = record_owner(state, row["entity_id"], row["record_id"])
    record(connection, evidence)
    merged = _prune(merge(merge(previous, native), extra), collected.key.source_id, extra)
    validate_model(
        merged,
        ExternalReferences(entity_ids(connection), evidence_ids(connection) | _cited(previous)),
    )
    write_rows(connection, native)
    write_rows(connection, extra)
    table, stored = own_tags(connection, collected.key.source_id, METHODS)
    waiting = _waiting(collected, matched)
    kept = [dict(row) for row in stored if row["record_id"] in waiting]
    replace_rows(connection, table, stored, [*kept, *extra["entity_tags"]])
    delete_terms(connection, _stale(previous, collected.key.source_id, extra))


def _waiting(collected: Collected, matched: Matched) -> set[str]:
    """The records that this import read and could not give to an object. They keep their tags."""
    return {
        source_key(collected.key.source_id, resource, key).record_id
        for resource, items in collected.items.items()
        for key in items
        if (resource, key) not in matched.objects
    }


def _cited(snapshot: Snapshot) -> frozenset[str]:
    """Reviewed seed mappings cite publication evidence that is not an evidence-table row."""
    return frozenset(row["evidence_id"] for row in snapshot.get("concept_mappings", []))


def _prune(snapshot: Snapshot, source_id: str, extra: Snapshot) -> Snapshot:
    stale = _stale(snapshot, source_id, extra)
    if not stale:
        return snapshot
    pruned = {name: list(rows) for name, rows in snapshot.items()}
    pruned["terms"] = [row for row in pruned.get("terms", []) if row["id"] not in stale]
    pruned["labels"] = [row for row in pruned.get("labels", []) if row["term_id"] not in stale]
    pruned["concept_mappings"] = [
        row for row in pruned.get("concept_mappings", []) if row["id"] not in stale
    ]
    return pruned


def _stale(previous: Snapshot, source_id: str, extra: Snapshot) -> frozenset[str]:
    keep = {row["id"] for row in extra.get("terms", [])}
    prefix = namespace_id(source_id, CATEGORIES) + f".{MAP}."
    return frozenset(
        row["id"]
        for row in previous.get("terms", [])
        if row["id"] not in keep and str(row["id"]).startswith(prefix)
    )
