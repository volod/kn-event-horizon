"""The declared tie-break between claims that rank, review and data time leave equal.

It reads what the claims state, then the journal order of their record versions, then the place
within one version. Claim keys, KN IDs, version IDs, record keys, digests and archive IDs take no
part: some sources, such as interchange packages, build even their record keys and locators from KN
keys. A locator is therefore compared only between claims of one journaled version. Recording times
take no part either. Claims that are equal here state the same content, except that two object
values compare equal, because only KN IDs tell them apart.
"""

from datetime import UTC, datetime, timedelta
from decimal import Decimal

from kn.contracts.model import canonical
from kn.evidence.model import Claim
from kn.evidence.ranking import Assessed
from kn.evidence.values import NumberValue, ObjectValue, TextValue, Value

EPOCH = datetime(1970, 1, 1, tzinfo=UTC)
# What a claim states besides its value, its source and its observed time.
STATED = {
    "change_kind",
    "revision_kind",
    "original_value",
    "original_unit",
    "assertion_type",
    "evidence_class",
    "extraction_confidence",
    "source_verification_label",
    "event",
    "published",
    "valid_from",
    "valid_to",
}
STATED_EVIDENCE = {
    "origin_uri",
    "excerpt",
    "rights",
    "excerpt_rights",
    "curator",
}
type ValueOrder = tuple[str, str, Decimal, str]


def newest(time: datetime | None) -> tuple[bool, timedelta]:
    """Newer first; an unknown time sorts last."""
    return (time is None, timedelta(0) if time is None else EPOCH - time)


def value_order(value: Value) -> ValueOrder:
    """Lower numbers first within a unit, then text order; two objects are equal here."""
    zero = Decimal(0)
    if isinstance(value, NumberValue):
        return value.kind, value.normalized_unit or "", value.number, value.conversion_rule or ""
    if isinstance(value, TextValue):
        return value.kind, value.language, zero, value.text
    if isinstance(value, ObjectValue):
        return value.kind, "", zero, ""
    return value.kind, "", zero, canonical(value.model_dump(mode="json"))


def statement(claim: Claim) -> str:
    return canonical(
        [
            claim.model_dump(mode="json", include=STATED),
            claim.evidence.model_dump(mode="json", include=STATED_EVIDENCE),
        ]
    )


def declared_order(item: Assessed) -> tuple[object, ...]:
    """Value, source, newest observation, the rest of the statement, journal order, place."""
    place = (True, 0, "")
    if item.position is not None:
        place = (False, item.position, item.claim.evidence.locator)
    return (
        value_order(item.value),
        item.criteria.source_id,
        newest(item.claim.observed_at),
        statement(item.claim),
        place,
    )
