"""Select observation and relation records under the object export rules."""

from collections import Counter
from typing import Any

from kn.evidence.ranking import Audience
from kn.interchange.export.model import ObservationSnapshot, RelationSnapshot, Snapshot
from kn.interchange.export.render import observation_document, relation_document
from kn.interchange.export.select import _fields, _lose
from kn.interchange.model import InterchangeContract


def add_linked(
    snapshot: Snapshot,
    contract: InterchangeContract,
    audience: Audience,
    classes: frozenset[str] | None,
    losses: Counter[tuple[str, str, str | None, str | None, str | None]],
    written: Counter[str],
    excluded: Counter[str],
) -> list[tuple[str, dict[str, Any]]]:
    """Observation and relation documents, with the same rights rules as objects."""
    _omissions(snapshot, classes, losses)
    documents: list[tuple[str, dict[str, Any]]] = []
    for observation in snapshot.observations:
        document = _observation(observation, contract, audience, classes, losses, written, excluded)
        if document is not None:
            documents.append((observation.class_id, document))
    for relation in snapshot.relations:
        document = _relation(relation, contract, audience, classes, losses, written, excluded)
        if document is not None:
            documents.append((relation.class_id, document))
    return documents


def _omissions(
    snapshot: Snapshot,
    classes: frozenset[str] | None,
    losses: Counter[tuple[str, str, str | None, str | None, str | None]],
) -> None:
    for item in snapshot.omissions:
        if item.class_id is not None and classes is not None and item.class_id not in classes:
            continue
        _lose(
            losses,
            "unrepresentable",
            item.reason,
            class_id=item.class_id,
            kn_id=item.kn_id,
            field_id=item.field_id,
        )


def _observation(
    item: ObservationSnapshot,
    contract: InterchangeContract,
    audience: Audience,
    classes: frozenset[str] | None,
    losses: Counter[tuple[str, str, str | None, str | None, str | None]],
    written: Counter[str],
    excluded: Counter[str],
) -> dict[str, Any] | None:
    if not _covered(item.class_id, classes):
        return None
    fields = _fields(
        item.class_id,
        item.subject_kn_id,
        item.readings,
        contract,
        audience,
        losses,
        written,
        excluded,
    )
    if not fields:
        return None
    return observation_document(item, fields, contract)


def _relation(
    item: RelationSnapshot,
    contract: InterchangeContract,
    audience: Audience,
    classes: frozenset[str] | None,
    losses: Counter[tuple[str, str, str | None, str | None, str | None]],
    written: Counter[str],
    excluded: Counter[str],
) -> dict[str, Any] | None:
    if not _covered(item.class_id, classes):
        return None
    fields = _fields(
        item.class_id,
        item.source_kn_id,
        item.readings,
        contract,
        audience,
        losses,
        written,
        excluded,
    )
    if not fields:
        return None
    return relation_document(item, fields, contract)


def _covered(class_id: str, classes: frozenset[str] | None) -> bool:
    return classes is None or class_id in classes
