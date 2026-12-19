"""Apply stops unless the owner approved writes and the schema is the reviewed one."""

from typing import Any

from kn.interchange.inventree.export.errors import ExportError
from kn.interchange.inventree.policy import authorize
from kn.interchange.inventree.profiles import InventreeProfile
from kn.interchange.inventree.session import InstanceError
from kn.interchange.inventree.snapshots import Comparison

_APPROVAL = "write_approval_reference"
_PROFILE = "export_profile"


def approval_reference(config: dict[str, Any]) -> str:
    """The owner's write approval. A profile without one cannot apply."""
    exchange = config.get("exchange")
    reference = "" if not isinstance(exchange, dict) else exchange.get(_APPROVAL, "")
    if not isinstance(reference, str) or not reference:
        raise ExportError("configuration", "apply needs a write approval reference")
    return reference


def approved_export_profile(config: dict[str, Any]) -> str:
    """The export profile named by a write-approved instance, or empty."""
    exchange = config.get("exchange")
    if not isinstance(exchange, dict):
        return ""
    reference = exchange.get(_APPROVAL, "")
    profile = exchange.get(_PROFILE, "")
    if not isinstance(reference, str) or not reference:
        return ""
    return profile if isinstance(profile, str) else ""


def require_plan_profile(config: dict[str, Any], profile_id: str) -> None:
    """A stored plan has to use the export profile the owner approved."""
    approved = approved_export_profile(config)
    if approved and approved != profile_id:
        raise ExportError("configuration", "the plan uses a different export profile")


def require_readable(comparison: Comparison | None) -> InventreeProfile:
    """A plan reads the instance only where the drift policy allows reading."""
    try:
        return authorize(comparison, "read")
    except InstanceError as error:
        raise ExportError(error.code, error.hint) from error


def require_reviewed(comparison: Comparison | None, schema_digest: str) -> InventreeProfile:
    """Writes need the profile that was reviewed for this exact schema."""
    try:
        profile = authorize(comparison, "write")
    except InstanceError as error:
        raise ExportError(error.code, error.hint) from error
    if comparison is None or comparison.nearest.schema_digest != schema_digest:
        raise ExportError("schema_drift", "the plan was built for a different schema")
    return profile


def require_budget(estimate: int, max_requests: int) -> None:
    """The plan's request estimate has to fit the instance profile's budget."""
    if estimate > max_requests:
        raise ExportError("budget_exhausted", "the plan asks for more requests than the budget")
