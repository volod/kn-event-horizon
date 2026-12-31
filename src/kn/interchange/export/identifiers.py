"""Which identifiers the interchange contract can carry."""

from typing import Any

from kn.identity.model import without_kn_ids
from kn.interchange.model import InterchangeContract
from kn.interchange.validate import valid_identifier


def exclusion(item: dict[str, Any], contract: InterchangeContract) -> str | None:
    """Why a stated identifier must stay local. Never include the value in the report."""
    if not valid_identifier(item, contract):
        return "identifier does not match the contract"
    native = item["native_id"]
    if without_kn_ids(native) != native:
        return "identifier contains a KN ID"
    return None
