"""Which listed objects KN exchanges. The owner's customers stay with the owner."""

from collections.abc import Mapping

from kn.interchange.inventree.imports.pages import Native

COMPANY = "company"
MANUFACTURER_PART = "manufacturer_part"
SUPPLIER_PART = "supplier_part"
PRICE_BREAK = "supplier_price_break"
TEMPLATE = "parameter_template"
PARAMETER = "parameter"
ATTACHMENT = "attachment"
PART = "part"
CATEGORY = "part_category"
TAG = "tag"
# Two attachments can link one document, so only the first one is its binding.
SHARED = frozenset({ATTACHMENT})
_EXCHANGED_ROLES = ("is_manufacturer", "is_supplier")
_COMPANY_REFERENCES = ((MANUFACTURER_PART, "manufacturer"), (SUPPLIER_PART, "supplier"))

type Listed = Mapping[str, Mapping[str, Native]]


def in_scope(resource: str, item: Native, listed: Listed) -> bool:
    """A company counts when it makes or sells parts. A pure customer is never imported."""
    if resource != COMPANY:
        return True
    if any(item.get(role) is True for role in _EXCHANGED_ROLES):
        return True
    return any(
        other.get(native) == item["pk"]
        for name, native in _COMPANY_REFERENCES
        for other in listed.get(name, {}).values()
    )
