"""Selection of the records of a package, rights filtering, and loss counts."""

from collections import Counter
from collections.abc import Sequence
from typing import Any

from kn.evidence.ranking import Audience
from kn.interchange.errors import InterchangeError, problem
from kn.interchange.export.evidenced import permitted, readable_identifiers
from kn.interchange.export.identifiers import exclusion
from kn.interchange.export.model import ObjectSnapshot, Reading, Selection, Snapshot
from kn.interchange.export.naming import named_objects
from kn.interchange.export.render import (
    NO_KEY,
    RIGHTS_REASON,
    UNKNOWN_CLASS,
    UNKNOWN_FIELD,
    VERIFICATION_REASON,
    WRONG_CLASS,
    field_document,
    object_document,
    stamp,
)
from kn.interchange.export.ties import CONDITION_SETS, SET_MEMBERS, general_readings
from kn.interchange.model import EXCLUSION_REASONS, LOSS_KINDS, InterchangeContract

_LOSS_KIND = {
    RIGHTS_REASON: "rights_excluded",
    VERIFICATION_REASON: "verification_unsupported",
}
_COUNT_REASON = {
    "rights_excluded": "rights",
    "unrepresentable": "unrepresentable",
    "verification_unsupported": "verification",
}


def select(
    snapshot: Snapshot,
    contract: InterchangeContract,
    audience: Audience,
    *,
    classes: frozenset[str] | None = None,
) -> Selection:
    """Choose the records one package carries. Restricted values stay out of the result."""
    losses: Counter[tuple[str, str, str | None, str | None, str | None]] = Counter()
    written: Counter[str] = Counter()
    excluded: Counter[str] = Counter()
    documents: list[tuple[str, dict[str, Any]]] = []
    # Whether an object is left out does not depend on the classes that the package carries.
    named = named_objects(snapshot, contract, audience)
    for item in snapshot.objects:
        if classes is not None and item.class_id not in classes:
            continue
        if item.class_id not in contract.classes_by_id:
            _lose(losses, "unrepresentable", UNKNOWN_CLASS, kn_id=item.kn_id)
            continue
        attributes = named.get((item.class_id, item.kn_id))
        stated: Counter[str] = Counter()
        fields = _fields(
            item.class_id,
            item.kn_id,
            item.readings,
            contract,
            audience,
            losses,
            stated,
            excluded,
        )
        if attributes is None:
            # A review can also add a class before any record states the attributes of it.
            _lose(losses, "unrepresentable", NO_KEY, class_id=item.class_id, kn_id=item.kn_id)
            continue
        written.update(stated)
        verification, unsupported = stamp(item.verification, scope="record")
        if unsupported:
            _lose(
                losses,
                "verification_unsupported",
                VERIFICATION_REASON,
                class_id=item.class_id,
                kn_id=item.kn_id,
            )
        document = object_document(
            item,
            [attributes[field_id].value for field_id in sorted(attributes)],
            _identifiers(item, contract, audience, losses),
            fields,
            verification,
            contract,
        )
        documents.append((item.class_id, document))
    # choose imports these selectors, so the import stays inside the call.
    from kn.interchange.export.choose import add_linked

    documents.extend(
        add_linked(snapshot, contract, audience, classes, named, losses, written, excluded)
    )
    return Selection(
        tuple(documents),
        tuple(_items(losses)),
        _excluded(losses),
        dict(written),
        dict(excluded),
    )


def _identifiers(
    item: ObjectSnapshot,
    contract: InterchangeContract,
    audience: Audience,
    losses: Counter[tuple[str, str, str | None, str | None, str | None]],
) -> list[dict[str, Any]]:
    """The readable identifiers that the contract can carry. Each other one is a loss."""
    for stated in item.identifiers:
        if stated.claim(audience) is None:
            _lose(
                losses, "rights_excluded", RIGHTS_REASON, class_id=item.class_id, kn_id=item.kn_id
            )
    found = []
    for identifier in readable_identifiers(item.identifiers, audience):
        reason = exclusion(identifier, contract)
        if reason is None:
            found.append(identifier)
        else:
            _lose(losses, "unrepresentable", reason, class_id=item.class_id, kn_id=item.kn_id)
    return found


def _fields(
    class_id: str,
    kn_id: str,
    readings: Sequence[Reading],
    contract: InterchangeContract,
    audience: Audience,
    losses: Counter[tuple[str, str, str | None, str | None, str | None]],
    written: Counter[str],
    excluded: Counter[str],
) -> list[dict[str, Any]]:
    fields = []
    held, left = general_readings(readings)
    for reading in left:
        if permitted(reading, audience):
            _leave(class_id, kn_id, reading.field_id, CONDITION_SETS, contract, losses)
        else:
            _withhold(class_id, kn_id, reading, contract, losses, excluded)
    for field_id in sorted(held):
        readable = [item for item in held[field_id] if permitted(item, audience)]
        for reading in held[field_id]:
            if not permitted(reading, audience):
                _withhold(class_id, kn_id, reading, contract, losses, excluded)
        body = _one_value(class_id, kn_id, readable, contract, losses, written)
        if body is not None:
            fields.append(body)
    return fields


def _one_value(
    class_id: str,
    kn_id: str,
    readings: Sequence[Reading],
    contract: InterchangeContract,
    losses: Counter[tuple[str, str, str | None, str | None, str | None]],
    written: Counter[str],
) -> dict[str, Any] | None:
    """The first of these readings that the contract can carry. Each other value is a loss."""
    body: dict[str, Any] | None = None
    seen: list[object] = []
    for reading in readings:
        if body is None:
            body = _one_field(class_id, kn_id, reading, contract, losses)
            if body is None:
                continue
            if reading.source_id is not None:
                written[reading.source_id] += 1
        elif reading.value not in seen:
            _leave(class_id, kn_id, reading.field_id, SET_MEMBERS, contract, losses)
        seen.append(reading.value)
    return body


def _withhold(
    class_id: str,
    kn_id: str,
    reading: Reading,
    contract: InterchangeContract,
    losses: Counter[tuple[str, str, str | None, str | None, str | None]],
    excluded: Counter[str],
) -> None:
    """Count a reading that the audience may not read."""
    _lose(
        losses,
        "rights_excluded",
        RIGHTS_REASON,
        class_id=class_id,
        kn_id=kn_id,
        field_id=reading.field_id if reading.field_id in contract.fields_by_id else None,
    )
    if reading.source_id is not None:
        excluded[reading.source_id] += 1


def _leave(
    class_id: str,
    kn_id: str,
    field_id: str,
    reason: str,
    contract: InterchangeContract,
    losses: Counter[tuple[str, str, str | None, str | None, str | None]],
) -> None:
    """Count a reading that the record has no place for, because it holds one per field."""
    if field_id not in contract.fields_by_id:
        _lose(losses, "unrepresentable", UNKNOWN_FIELD, class_id=class_id, kn_id=kn_id)
        return
    _lose(losses, "unrepresentable", reason, class_id=class_id, kn_id=kn_id, field_id=field_id)


def _one_field(
    class_id: str,
    kn_id: str,
    reading: Reading,
    contract: InterchangeContract,
    losses: Counter[tuple[str, str, str | None, str | None, str | None]],
) -> dict[str, Any] | None:
    spec = contract.fields_by_id.get(reading.field_id)
    if spec is None:
        _lose(losses, "unrepresentable", UNKNOWN_FIELD, class_id=class_id, kn_id=kn_id)
        return None
    if class_id not in spec.classes:
        _lose(
            losses,
            "unrepresentable",
            WRONG_CLASS,
            class_id=class_id,
            kn_id=kn_id,
            field_id=reading.field_id,
        )
        return None
    body, reason = field_document(reading, spec)
    if reason is None:
        return body
    kind = _LOSS_KIND.get(reason, "unrepresentable")
    _lose(
        losses,
        kind,
        reason,
        class_id=class_id,
        kn_id=kn_id,
        field_id=reading.field_id,
    )
    if reason == VERIFICATION_REASON:
        return body
    return None


def _lose(
    losses: Counter[tuple[str, str, str | None, str | None, str | None]],
    kind: str,
    reason: str,
    *,
    class_id: str | None = None,
    kn_id: str | None = None,
    field_id: str | None = None,
) -> None:
    if kind not in LOSS_KINDS:
        raise InterchangeError([problem(("items",), "loss", "use a loss kind")])
    losses[(kind, reason, class_id, kn_id, field_id)] += 1


def _items(
    losses: Counter[tuple[str, str, str | None, str | None, str | None]],
) -> list[dict[str, Any]]:
    items = []
    for (kind, reason, class_id, kn_id, field_id), count in sorted(losses.items()):
        item: dict[str, Any] = {"count": count, "kind": kind, "reason": reason}
        if class_id is not None:
            item["class"] = class_id
        if field_id is not None:
            item["field_id"] = field_id
        if kn_id is not None:
            item["kn_id"] = kn_id
        items.append(item)
    return items


def _excluded(
    losses: Counter[tuple[str, str, str | None, str | None, str | None]],
) -> dict[str, int]:
    counts = dict.fromkeys(EXCLUSION_REASONS, 0)
    for (kind, _reason, _class_id, _kn_id, _field_id), count in losses.items():
        counts[_COUNT_REASON[kind]] += count
    return counts
