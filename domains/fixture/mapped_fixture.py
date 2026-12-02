"""Synthetic JSON pages for the mapping and quality acceptance harness.

Each page is `{"records": [...], "next": ...}`. A record's `_class` and `_language` members are
the native class and text language; every other member is a native field. Numbers stay exact.
"""

import json
from decimal import Decimal

from kn.engine.adapter import NativeRecord, Snapshot
from kn.engine.outcomes import RunFailure
from kn.identity.profiles import Agreement, Attribute, Profile
from kn.review.model import digest

FINGERPRINT = digest({"fixture": "mapped", "version": 1})
_META = {"_class", "_language"}


def _profile(entity_class: str) -> Profile:
    return Profile(
        profile_id=entity_class,
        version="1",
        entity_class=entity_class,
        blocking_keys=(("fixture.record.code",),),
        attributes=(
            Attribute(
                field_id="fixture.record.code",
                normalizer="casefold-v1",
                comparator="exact",
                authority="source_qualified",
                discriminating=True,
                agreements=(
                    Agreement(outcome="agree", m=0.9, u=0.1),
                    Agreement(outcome="disagree", m=0.1, u=0.9),
                ),
            ),
        ),
        prior=0.01,
        review_threshold=0.5,
        link_threshold=0.9,
        minimum_margin=0.05,
    )


IDENTITY = _profile("fixture.record")
OPERATOR = _profile("fixture.operator")


def _unique(pairs: list[tuple[str, object]]) -> dict[str, object]:
    if len(dict(pairs)) != len(pairs):
        raise ValueError("duplicate JSON property")
    return dict(pairs)


def parse(body: bytes) -> Snapshot:
    try:
        page = json.loads(body.decode("utf-8"), object_pairs_hook=_unique, parse_float=Decimal)
    except (ValueError, RecursionError):
        raise RunFailure("payload_invalid") from None
    rows = page.get("records") if isinstance(page, dict) else None
    if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
        raise RunFailure("schema_drift")
    records = tuple(
        NativeRecord(
            f"/records/{index}",
            {name: value for name, value in row.items() if name not in _META},
            str(row.get("_language", "und")),
            row.get("_class"),
        )
        for index, row in enumerate(rows)
    )
    return Snapshot(FINGERPRINT, IDENTITY, records, (OPERATOR,))
