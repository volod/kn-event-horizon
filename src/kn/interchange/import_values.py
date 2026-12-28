"""The rights and the version of a field that a package import loads."""

from typing import Any

from kn.evidence.values import Missing
from kn.identity.tracking.delivery import Statement
from kn.interchange.claim_reference import reference
from kn.interchange.import_model import OWNER_PRIVATE
from kn.review.model import digest


def applied_rights(same_producer: bool, licence: str) -> str:
    """Other producers stay owner_private until a person reviews the licence."""
    return licence if same_producer else OWNER_PRIVATE


def field_version(statement: Statement, provenance: dict[str, Any]) -> str:
    """A stable version of this field. The same package repeats; a new value is a new version.

    Conditions count only without a value. An earlier package could not state them there, so its
    versions keep their text, and the same claim stated with conditions is a version of its own.
    A validity interval counts when the field has one, for the same reason.
    """
    value = None if statement.value is None else statement.value.model_dump(mode="json")
    content: dict[str, Any] = {
        "claim": reference(provenance),
        "field": statement.field_id,
        "value": value,
    }
    if statement.conditions and (value is None or isinstance(statement.value, Missing)):
        content["conditions"] = statement.conditions
    if statement.valid_from is not None or statement.valid_to is not None:
        content["validity"] = [
            None if end is None else end.model_dump(mode="json")
            for end in (statement.valid_from, statement.valid_to)
        ]
    return digest(content)
