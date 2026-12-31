"""The JSON body that creates an InvenTree object, and the parents that body names.

A reference is a KN ID. Apply turns it into the counterpart key after the parent exists.
"""

from kn.interchange.inventree.export.model import (
    CREATE_OFF,
    MISSING,
    NO_CATEGORY,
    NO_OBJECT,
    NO_OWNER,
    NO_PART,
    ObjectChange,
)
from kn.interchange.inventree.export.profile import ExportProfile
from kn.interchange.inventree.export.roles import Roles
from kn.interchange.inventree.export.shapes import Group, rights
from kn.interchange.inventree.mapping import ResourceMapping
from kn.interchange.inventree.profiles import InventreeProfile
from kn.interchange.ledger.model import Binding

_CURRENCY = "USD"
# The fields without which an object is not created. InvenTree requires the quantity and the price.
# It takes a missing currency from its own settings, which would change what the price says.
REQUIRED = {
    "company": ("organization.name",),
    "parameter": ("parameter.raw_value",),
    "supplier_price_break": ("price.currency", "price.quantity", "price.unit_price"),
}
Identities = dict[tuple[str, str], dict[str, str]]
Bound = dict[tuple[str, str, str], Binding]
Ready = set[tuple[str, str, str]]


def parents(
    group: Group,
    export_profile: ExportProfile,
    adapter: InventreeProfile,
    identities: Identities,
    ready: Ready,
    objects: list[ObjectChange],
    roles: Roles | None,
    bound: Bound,
) -> str | None:
    """Why a parent of an object is missing, or none. It creates the parents that it may.

    A manufacturer or supplier part needs an internal part. The flag creates that part. The role of
    the company is asked for last, so that only a part to write asks for it. `roles` is None for an
    object that InvenTree already has: its company is no longer checked. A parent that is `bound` and
    not ready is gone from InvenTree, and no other one is created until an import ends its binding.
    """
    if group.resource == "manufacturer_part":
        return _ensure_part(group, export_profile, identities, ready, objects, roles, bound)
    if group.resource == "supplier_part":
        return _supplier_lacks(
            group.kn_id, identities, ready, group.class_id, export_profile, roles
        )
    if group.resource == "parameter" and group.subject_resource != "supplier_part":
        return None if (group.subject_resource, group.kn_id, "") in ready else NO_OWNER
    if group.resource in {"supplier_price_break", "parameter"}:
        return _ensure_supplier(
            group.kn_id, adapter, identities, ready, objects, export_profile, roles, bound
        )
    return None


def incomplete(group: Group, identities: Identities, ready: Ready) -> str | None:
    """Why a create of this object would lack a required field, or none when it has them all."""
    if group.resource == "attachment":
        return NO_OWNER
    if group.resource == "manufacturer_part":
        maker = identities.get((group.class_id, group.kn_id), {}).get("part.manufacturer", "")
        if ("company", maker, "") not in ready:
            return MISSING + "part.manufacturer"
    present = {
        item.field_id
        for item in group.fields
        if item.value is not None and (not isinstance(item.value, str) or item.value.strip())
    }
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


def wire(group: Group, identities: Identities, adapter: InventreeProfile) -> dict[str, object]:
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
    if group.resource in {"parameter", "parameter_template"}:
        mapping = adapter.resource("parameter")
        assert mapping is not None and mapping.subject is not None
        model = mapping.subject.types[group.subject_resource]
        if group.resource == "parameter_template":
            return {"model_type": model, "name": group.series}
        return _parameter(group, model)
    if group.resource == "supplier_price_break":
        return {"part": _ref("supplier_part", group.kn_id, "")}
    return {}


def _ensure_part(
    group: Group,
    export_profile: ExportProfile,
    identities: Identities,
    ready: Ready,
    objects: list[ObjectChange],
    roles: Roles | None,
    bound: Bound,
) -> str | None:
    kn_id = group.kn_id
    key = ("part", kn_id, "")
    if key not in ready and not export_profile.create_parts:
        return NO_PART
    if key not in ready and key in bound:
        return NO_OWNER
    identity = identities.get((group.class_id, kn_id), {})
    reason = _unflagged(roles, "part.manufacturer", identity)
    if reason is not None or key in ready:
        return reason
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
    return None


def _ensure_supplier(
    kn_id: str,
    adapter: InventreeProfile,
    identities: Identities,
    ready: Ready,
    objects: list[ObjectChange],
    export_profile: ExportProfile,
    roles: Roles | None,
    bound: Bound,
) -> str | None:
    """A price break belongs to a supplier part. Create that part from its identity when needed."""
    key = ("supplier_part", kn_id, "")
    if key in ready:
        return None
    mapping = adapter.resource("supplier_part")
    if mapping is None or mapping.class_id is None:
        return CREATE_OFF
    reason = _supplier_lacks(kn_id, identities, ready, mapping.class_id, export_profile, roles)
    if reason is not None:
        return reason
    if key in bound:
        return NO_OWNER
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
            wire(group, identities, adapter),
            "owner_private",
        )
    )
    ready.add(key)
    return None


def _supplier_lacks(
    kn_id: str,
    identities: Identities,
    ready: Ready,
    class_id: str,
    export_profile: ExportProfile,
    roles: Roles | None,
) -> str | None:
    identity = identities.get((class_id, kn_id), {})
    variant = identity.get("offer.variant", "")
    supplier = identity.get("offer.supplier", "")
    if not identity.get("offer.sku"):
        return MISSING + "offer.sku"
    if not {("manufacturer_part", variant, ""), ("part", variant, "")} <= ready:
        return NO_OBJECT + "offer.variant" if export_profile.create_parts else NO_PART
    if ("company", supplier, "") not in ready:
        return NO_OBJECT + "offer.supplier"
    return _unflagged(roles, "offer.supplier", identity)


def _unflagged(roles: Roles | None, reference: str, identity: dict[str, str]) -> str | None:
    return None if roles is None else roles.refused(reference, identity.get(reference, ""))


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


def _parameter(group: Group, model: str) -> dict[str, object]:
    value = next(
        (item.value for item in group.fields if item.field_id == "parameter.raw_value"), None
    )
    return {
        "data": value,
        "model_id": _ref(group.subject_resource, group.kn_id, ""),
        "model_type": model,
        "template": _ref("parameter_template", "", group.template),
    }


def _ref(resource: str, kn_id: str, series: str) -> dict[str, str]:
    return {"kn_id": kn_id, "resource": resource, "series": series}
