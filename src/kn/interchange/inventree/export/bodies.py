"""The JSON body that creates an InvenTree object, and the parents that body names.

A reference is a KN ID. Apply turns it into the counterpart key after the parent exists.
"""

from kn.interchange.inventree.export.model import (
    CREATE_OFF,
    MISSING,
    NO_CATEGORY,
    NO_PART,
    ObjectChange,
)
from kn.interchange.inventree.export.profile import ExportProfile
from kn.interchange.inventree.export.shapes import Group, rights
from kn.interchange.inventree.mapping import ResourceMapping
from kn.interchange.inventree.profiles import InventreeProfile
from kn.interchange.ledger.model import Binding

_PART_MODEL = {
    "company": "company.company",
    "manufacturer_part": "company.manufacturerpart",
    "supplier_part": "company.supplierpart",
    "part": "part.part",
}
_ATTACHMENT_MODEL = {
    "company": "company",
    "manufacturer_part": "manufacturerpart",
    "supplier_part": "supplierpart",
    "part": "part",
}
_CURRENCY = "USD"
# The fields without which an object is not created. InvenTree requires the quantity and the price.
# It takes a missing currency from its own settings, which would change what the price says.
REQUIRED = {"supplier_price_break": ("price.currency", "price.quantity", "price.unit_price")}
Identities = dict[tuple[str, str], dict[str, str]]
Bound = dict[tuple[str, str, str], Binding]
Ready = set[tuple[str, str, str]]


def parents(
    group: Group,
    export_profile: ExportProfile,
    adapter: InventreeProfile,
    identities: Identities,
    bound: Bound,
    ready: Ready,
    objects: list[ObjectChange],
) -> bool:
    """A manufacturer or supplier part needs an internal part. The flag creates that part."""
    if group.resource == "manufacturer_part":
        return _ensure_part(group.kn_id, group, export_profile, identities, bound, ready, objects)
    if group.resource == "supplier_part":
        return _supplier_ready(group.kn_id, identities, bound, ready, group.class_id)
    if group.resource != "supplier_price_break":
        return True
    return _ensure_supplier(group.kn_id, adapter, identities, bound, ready, objects)


def incomplete(group: Group) -> str | None:
    """Why a create of this object would lack a required field, or none when it has them all."""
    present = {item.field_id for item in group.fields}
    absent = [name for name in REQUIRED.get(group.resource, ()) if name not in present]
    return MISSING + ", ".join(absent) if absent else None


def unavailable(
    group: Group,
    export_profile: ExportProfile,
    mapping: ResourceMapping,
    bound: Bound,
) -> str | None:
    """Why this object cannot be written, or none when it can."""
    if group.resource == "part" and not export_profile.create_parts:
        return NO_PART
    if group.resource == "part_category" and not export_profile.create_categories:
        return NO_CATEGORY
    if group.resource in {"part", "part_category"}:
        return None
    if not mapping.capabilities.create and (group.resource, group.kn_id, group.series) not in bound:
        return CREATE_OFF
    return None


def wire(group: Group, identities: Identities) -> dict[str, object]:
    """Fields a create call needs that are not interchange field updates."""
    identity = identities.get((group.class_id, group.kn_id), {})
    if group.resource == "company":
        return {"currency": _CURRENCY}
    if group.resource == "part":
        name = identity.get("part.mpn", group.kn_id)
        return {"IPN": name, "component": True, "name": name, "purchaseable": True}
    if group.resource == "manufacturer_part":
        return _manufacturer(group, identity)
    if group.resource == "supplier_part":
        return _supplier(group, identity)
    if group.resource == "parameter_template":
        return {"model_type": _PART_MODEL.get(group.subject_resource), "name": group.series}
    if group.resource == "parameter":
        return _parameter(group)
    if group.resource == "supplier_price_break":
        return {"part": _ref("supplier_part", group.kn_id, "")}
    if group.resource == "attachment":
        return _attachment(group)
    return {}


def _ensure_part(
    kn_id: str,
    group: Group,
    export_profile: ExportProfile,
    identities: Identities,
    bound: Bound,
    ready: Ready,
    objects: list[ObjectChange],
) -> bool:
    key = ("part", kn_id, "")
    if key in bound or key in ready:
        return True
    if not export_profile.create_parts:
        return False
    identity = identities.get((group.class_id, kn_id), {})
    name = identity.get("part.mpn", kn_id)
    objects.append(
        ObjectChange(
            "part",
            group.class_id,
            kn_id,
            "",
            "create",
            None,
            (),
            {"IPN": name, "component": True, "name": name, "purchaseable": True},
            rights(group),
        )
    )
    ready.add(key)
    return True


def _ensure_supplier(
    kn_id: str,
    adapter: InventreeProfile,
    identities: Identities,
    bound: Bound,
    ready: Ready,
    objects: list[ObjectChange],
) -> bool:
    """A price break belongs to a supplier part. Create that part from its identity when needed."""
    key = ("supplier_part", kn_id, "")
    if key in bound or key in ready:
        return True
    mapping = adapter.resource("supplier_part")
    if mapping is None or mapping.class_id is None:
        return False
    if not _supplier_ready(kn_id, identities, bound, ready, mapping.class_id):
        return False
    group = Group("supplier_part", mapping.class_id, kn_id, "", (), "")
    objects.append(
        ObjectChange(
            "supplier_part",
            mapping.class_id,
            kn_id,
            "",
            "create",
            None,
            (),
            wire(group, identities),
            "owner_private",
        )
    )
    ready.add(key)
    return True


def _supplier_ready(
    kn_id: str, identities: Identities, bound: Bound, ready: Ready, class_id: str
) -> bool:
    identity = identities.get((class_id, kn_id), {})
    variant = identity.get("offer.variant", "")
    supplier = identity.get("offer.supplier", "")
    if not identity.get("offer.sku"):
        return False
    parents = (("manufacturer_part", variant, ""), ("company", supplier, ""), ("part", variant, ""))
    return all(item in bound or item in ready for item in parents)


def _manufacturer(group: Group, identity: dict[str, str]) -> dict[str, object]:
    return {
        "MPN": identity.get("part.mpn", ""),
        "manufacturer": _ref("company", identity.get("part.manufacturer", ""), ""),
        "part": _ref("part", group.kn_id, ""),
    }


def _supplier(group: Group, identity: dict[str, str]) -> dict[str, object]:
    return {
        "SKU": identity.get("offer.sku", ""),
        "manufacturer_part": _ref("manufacturer_part", identity.get("offer.variant", ""), ""),
        "part": _ref("part", identity.get("offer.variant", group.kn_id), ""),
        "supplier": _ref("company", identity.get("offer.supplier", ""), ""),
    }


def _parameter(group: Group) -> dict[str, object]:
    value = next(
        (item.value for item in group.fields if item.field_id == "parameter.raw_value"), None
    )
    return {
        "data": value,
        "model_id": _ref(group.subject_resource, group.kn_id, ""),
        "model_type": _PART_MODEL.get(group.subject_resource),
        "template": _ref("parameter_template", "", group.series),
    }


def _attachment(group: Group) -> dict[str, object]:
    link = next((item.value for item in group.fields if item.field_id == "document.uri"), None)
    return {
        "link": link,
        "model_id": _ref(group.subject_resource, group.kn_id, ""),
        "model_type": _ATTACHMENT_MODEL.get(group.subject_resource, ""),
    }


def _ref(resource: str, kn_id: str, series: str) -> dict[str, str]:
    return {"kn_id": kn_id, "resource": resource, "series": series}
