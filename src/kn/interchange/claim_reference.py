"""The reference to a claim in a package: its producer instance, its key and its record version.

An import keeps the reference in the locator of the evidence that it writes. A later export of that
evidence states the same reference, so a claim of another instance never gets a key of this one.
"""

import re
from collections.abc import Mapping
from typing import Any

from kn.evidence.records import CLAIM_REFERENCE
from kn.keys.typed import CLAIM_FORM

PRODUCER = "producer_instance_id"
PRODUCER_ID = re.compile(r"^[a-z0-9][a-z0-9-]{0,62}$")
_PARTS = re.compile(rf"^{CLAIM_REFERENCE}(?P<producer>[^/]+)/(?P<key>[^/]+)/(?P<version>[^/]+)/")


def reference(provenance: Mapping[str, Any]) -> tuple[str, str, str]:
    return provenance[PRODUCER], provenance["claim_key"], provenance["record_version"]


def locator(provenance: Mapping[str, Any]) -> str:
    """Where the evidence of an imported claim points."""
    return CLAIM_REFERENCE + "/".join((*reference(provenance), provenance["licence"]))


def cited(text: str) -> dict[str, str] | None:
    """The reference that an imported claim keeps, or None for evidence of this instance."""
    found = _PARTS.match(text)
    if found is None or PRODUCER_ID.fullmatch(found["producer"]) is None:
        return None
    if not CLAIM_FORM.accepts(found["key"]):
        return None
    return {
        PRODUCER: found["producer"],
        "claim_key": found["key"],
        "record_version": found["version"],
    }
