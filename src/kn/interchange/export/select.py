"""Full and delta selection, rights filtering, and loss counts."""

from collections import Counter
from collections.abc import Sequence
from datetime import datetime
from typing import Any

from kn.evidence.ranking import Audience
from kn.interchange.errors import InterchangeError, problem
from kn.interchange.export.model import ObjectSnapshot, Reading, Selection, Snapshot
from kn.interchange.export.render import (
    RIGHTS_REASON,
    UNKNOWN_CLASS,
    UNKNOWN_FIELD,
    VERIFICATION_REASON,
    WRONG_CLASS,
    field_document,
    object_document,
    stamp,
)
from kn.interchange.export.ties import CONDITION_SETS, one_per_field
from kn.interchange.model import EXCLUSION_REASONS, LOSS_KINDS, InterchangeContract
from kn.review.model import utc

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
    watermark: str | None,
    classes: frozenset[str] | None = None,
) -> Selection:
    """Choose the records one package carries. Restricted values stay out of the result."""
    since = None if watermark is None else _watermark(watermark)
    losses: Counter[tuple[str, str, str | None, str | None, str | None]] = Counter()
    written: Counter[str] = Counter()
    excluded: Counter[str] = Counter()
    documents: list[tuple[str, dict[str, Any]]] = []
    for item in snapshot.objects:
        if classes is not None and item.class_id not in classes:
            continue
        if item.class_id not in contract.classes_by_id:
            _lose(losses, "unrepresentable", UNKNOWN_CLASS, kn_id=item.kn_id)
            continue
        if since is not None and not _in_delta(item, since):
            continue
        fields = _fields(
            item.class_id,
            item.kn_id,
            item.readings,
            contract,
            audience,
            since,
            losses,
            written,
            excluded,
        )
        verification, unsupported = stamp(item.verification, scope="record")
        if unsupported:
            _lose(
                losses,
                "verification_unsupported",
                VERIFICATION_REASON,
                class_id=item.class_id,
                kn_id=item.kn_id,
            )
        documents.append((item.class_id, object_document(item, fields, verification, contract)))
    # choose imports these selectors, so the import stays inside the call.
    from kn.interchange.export.choose import add_linked

    documents.extend(
        add_linked(snapshot, contract, audience, since, classes, losses, written, excluded)
    )
    return Selection(
        tuple(documents),
        tuple(_items(losses)),
        _excluded(losses),
        dict(written),
        dict(excluded),
    )


def _fields(
    class_id: str,
    kn_id: str,
    readings: Sequence[Reading],
    contract: InterchangeContract,
    audience: Audience,
    since: datetime | None,
    losses: Counter[tuple[str, str, str | None, str | None, str | None]],
    written: Counter[str],
    excluded: Counter[str],
    *,
    complete: bool = False,
) -> list[dict[str, Any]]:
    fields = []
    kept, left = one_per_field(readings)
    if complete:
        since = None
    for reading in _since(left, since):
        _leave(class_id, kn_id, reading.field_id, contract, losses)
    for reading in _since(sorted(kept, key=lambda entry: entry.field_id), since):
        if not _permitted(reading, audience):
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
            continue
        body = _one_field(class_id, kn_id, reading, contract, losses)
        if body is None:
            continue
        fields.append(body)
        if reading.source_id is not None:
            written[reading.source_id] += 1
    return fields


def _since(readings: Sequence[Reading], since: datetime | None) -> Sequence[Reading]:
    """Readings that changed after the watermark, or all of them without one."""
    if since is None:
        return readings
    return [reading for reading in readings if _after(reading.changed_at, since)]


def _leave(
    class_id: str,
    kn_id: str,
    field_id: str,
    contract: InterchangeContract,
    losses: Counter[tuple[str, str, str | None, str | None, str | None]],
) -> None:
    """Count a reading that the record has no place for, because it holds one per field."""
    if field_id not in contract.fields_by_id:
        _lose(losses, "unrepresentable", UNKNOWN_FIELD, class_id=class_id, kn_id=kn_id)
        return
    _lose(
        losses, "unrepresentable", CONDITION_SETS, class_id=class_id, kn_id=kn_id, field_id=field_id
    )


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


def _permitted(reading: Reading, audience: Audience) -> bool:
    if reading.rights is None:
        return audience.rights is None
    return audience.permits(reading.rights, reading.source_id)


def _in_delta(item: ObjectSnapshot, since: datetime) -> bool:
    if _after(item.revised_at, since):
        return True
    return any(_after(reading.changed_at, since) for reading in item.readings)


def _after(value: str | None, since: datetime) -> bool:
    if value is None:
        return False
    try:
        instant = utc(datetime.fromisoformat(value))
    except ValueError:
        return False
    return instant > since


def _watermark(value: str) -> datetime:
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        parsed = None
    if parsed is None or parsed.tzinfo is None or parsed.utcoffset() is None:
        raise InterchangeError(
            [problem(("watermark",), "manifest", "use a UTC timestamp with an explicit offset")]
        )
    return utc(parsed)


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
