"""Synthetic identity samples for calibration tests."""

from datetime import UTC, datetime

from kn.identity.calibration.model import Sample
from kn.identity.matching.observe import Key
from kn.identity.model import SourceKey
from tests.identity.fixtures import fixture_lei

NOW = datetime(2026, 1, 1, tzinfo=UTC)


def sample(
    entity_class: str,
    source: str,
    key: str,
    attributes: dict[str, str],
    *,
    authoritative: tuple[Key, ...] = (),
    same_as: str | None = None,
    distinct_from: str | None = None,
) -> Sample:
    return Sample(
        entity_class=entity_class,
        record=SourceKey(source=source, key=key),
        version="1",
        observed_at=NOW,
        attributes=attributes,
        authoritative=authoritative,
        same_as=same_as,
        distinct_from=distinct_from,
    )


def lei(value: str) -> Key:
    return Key(namespace="lei", issuer="fixture:lei", value=value)


def organization_pair(index: int, *, domain: str | None = None) -> tuple[Sample, Sample]:
    token = f"{index:04d}"
    host = domain or f"org{token}.com"
    attributes = {
        "organization.lei": fixture_lei(index),
        "organization.name": f"Maker {token} Ltd",
        "organization.domain": host,
        "organization.country": "GB",
    }
    key = lei(attributes["organization.lei"])
    left = sample("core.organization", "fixture:left", token, attributes, authoritative=(key,))
    right = sample("core.organization", "fixture:right", token, attributes, authoritative=(key,))
    return left, right


def organization_samples(count: int) -> tuple[Sample, ...]:
    rows: list[Sample] = []
    for index in range(count):
        rows.extend(organization_pair(index))
    return tuple(rows)
