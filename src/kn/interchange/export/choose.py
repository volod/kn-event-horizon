"""Select observation and relation records under the object export rules."""

from collections import Counter
from collections.abc import Sequence
from datetime import datetime
from typing import Any

from kn.evidence.ranking import Audience
from kn.interchange.export.model import ObservationSnapshot, Reading, RelationSnapshot, Snapshot
from kn.interchange.export.render import observation_document, relation_document
from kn.interchange.export.select import _after, _fields, _lose
from kn.interchange.export.ties import UNADDRESSED
from kn.interchange.model import InterchangeContract


def add_linked(
    snapshot: Snapshot,
    contract: InterchangeContract,
    audience: Audience,
    since: datetime | None,
    classes: frozenset[str] | None,
    losses: Counter[tuple[str, str, str | None, str | None, str | None]],
    written: Counter[str],
    excluded: Counter[str],
) -> list[tuple[str, dict[str, Any]]]:
    """Observation and relation documents, with the same rights and delta rules as objects."""
    _omissions(snapshot, classes, losses)
    documents: list[tuple[str, dict[str, Any]]] = []
    for observation in snapshot.observations:
        document = _observation(
            observation, contract, audience, since, classes, losses, written, excluded
        )
        if document is not None:
            documents.append((observation.class_id, document))
    for relation in snapshot.relations:
        document = _relation(
            relation, contract, audience, since, classes, losses, written, excluded
        )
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
    since: datetime | None,
    classes: frozenset[str] | None,
    losses: Counter[tuple[str, str, str | None, str | None, str | None]],
    written: Counter[str],
    excluded: Counter[str],
) -> dict[str, Any] | None:
    if not _covered(item.class_id, classes) or _before(item.revised_at, since):
        return None
    fields = _record_fields(
        item.class_id,
        item.subject_kn_id,
        item.readings,
        contract,
        audience,
        since,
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
    since: datetime | None,
    classes: frozenset[str] | None,
    losses: Counter[tuple[str, str, str | None, str | None, str | None]],
    written: Counter[str],
    excluded: Counter[str],
) -> dict[str, Any] | None:
    if not _covered(item.class_id, classes) or _before(item.revised_at, since):
        return None
    fields = _record_fields(
        item.class_id,
        item.source_kn_id,
        item.readings,
        contract,
        audience,
        since,
        losses,
        written,
        excluded,
    )
    if not fields:
        return None
    return relation_document(item, fields, contract)


def _record_fields(
    class_id: str,
    kn_id: str,
    readings: Sequence[Reading],
    contract: InterchangeContract,
    audience: Audience,
    since: datetime | None,
    losses: Counter[tuple[str, str, str | None, str | None, str | None]],
    written: Counter[str],
    excluded: Counter[str],
) -> list[dict[str, Any]]:
    """Every field of one record, or none when the record would lose its conditions.

    The conditions tell the records of one subject apart. Without a value to carry them, the record
    would state its missing reasons for the readings that have no conditions.
    """
    held: Counter[str] = Counter()
    fields = _fields(
        class_id,
        kn_id,
        readings,
        contract,
        audience,
        since,
        losses,
        held,
        excluded,
        complete=True,
    )
    conditioned = any(reading.conditions for reading in readings)
    if fields and conditioned and not any("conditions" in field for field in fields):
        _lose(losses, "unrepresentable", UNADDRESSED, class_id=class_id, kn_id=kn_id)
        return []
    written.update(held)
    return fields


def _covered(class_id: str, classes: frozenset[str] | None) -> bool:
    return classes is None or class_id in classes


def _before(revised_at: str | None, since: datetime | None) -> bool:
    return since is not None and not _after(revised_at, since)
