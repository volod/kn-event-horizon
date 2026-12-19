"""Write native categories, entity tags and reviewed crosswalk classification of one import."""

from pathlib import Path

from sqlalchemy.engine import Connection

from kn.evidence.store import record
from kn.interchange.inventree.crosswalks import load_crosswalks
from kn.interchange.inventree.imports.batch import Collected
from kn.interchange.inventree.imports.classify_rows import ASSIGN, CLASSIFY, MAP, assignments
from kn.interchange.inventree.imports.matched import Matched
from kn.interchange.inventree.imports.native import (
    CATEGORIES,
    TAGS,
    namespace_id,
    native_snapshot,
)
from kn.interchange.inventree.imports.semantic_store import (
    delete_terms,
    entity_ids,
    evidence_ids,
    merge,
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
) -> None:
    """Native schemes, tags and reviewed classification. A settled replay writes them again."""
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
    record(connection, evidence)
    merged = _prune(merge(merge(previous, native), extra), collected.key.source_id, extra)
    validate_model(
        merged,
        ExternalReferences(entity_ids(connection), evidence_ids(connection) | _cited(previous)),
    )
    write_rows(connection, native)
    write_rows(connection, extra)
    delete_terms(connection, _stale(previous, collected.key.source_id, extra))


def _cited(snapshot: Snapshot) -> frozenset[str]:
    """Reviewed seed mappings cite publication evidence that is not an evidence-table row."""
    return frozenset(
        row["evidence_id"]
        for dataset in ("concept_mappings", "entity_tags")
        for row in snapshot.get(dataset, [])
    )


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
    pruned["entity_tags"] = [row for row in pruned.get("entity_tags", []) if row["id"] not in stale]
    return pruned


def _stale(previous: Snapshot, source_id: str, extra: Snapshot) -> frozenset[str]:
    keep = {row["id"] for row in extra.get("terms", [])}
    prefixes = (
        namespace_id(source_id, CATEGORIES) + f".{MAP}.",
        namespace_id(source_id, TAGS) + f".{ASSIGN}.",
        namespace_id(source_id, TAGS) + f".{CLASSIFY}.",
    )
    return frozenset(
        row["id"]
        for row in previous.get("terms", [])
        if row["id"] not in keep and str(row["id"]).startswith(prefixes)
    )
