"""Synthetic records of every space table, for the writer of the canonical space rows.

Each page is `{"records": [...]}`. The `_class` member of a record is its native class; every other
member is a native field. An object is matched by its authoritative fixture identifier.
"""

import json
from decimal import Decimal

from kn.domains.space.profiles import profile_document
from kn.domains.space.schema import TABLES
from kn.engine.adapter import NativeRecord, Snapshot
from kn.engine.outcomes import RunFailure
from kn.identity.profiles import Profile
from kn.review.model import digest

FINGERPRINT = digest({"fixture": "space", "version": 1})
PROFILES = tuple(
    Profile.model_validate_json(json.dumps(profile_document(table.name)))
    for table in TABLES
    if table.match_profile
)


def parse(body: bytes) -> Snapshot:
    try:
        rows = json.loads(body.decode("utf-8"), parse_float=Decimal)["records"]
    except (ValueError, KeyError, TypeError):
        raise RunFailure("payload_invalid") from None
    records = tuple(
        NativeRecord(
            f"/records/{index}",
            {name: value for name, value in row.items() if name != "_class"},
            "en",
            row["_class"],
        )
        for index, row in enumerate(rows)
    )
    return Snapshot(FINGERPRINT, PROFILES[0], records, PROFILES[1:])
