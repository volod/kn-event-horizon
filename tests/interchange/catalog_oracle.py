"""Derive the interchange field and class catalogs from the supply matrix and identity profiles.

The committed catalogs are this snapshot. A supply change fails the equality test until the
snapshot is updated on purpose. Runtime interchange code does not import the supply model.
"""

from pathlib import Path
from typing import Any

from kn.identity.profiles import Profile
from kn.interchange.model import LOGICAL_FOR_KIND
from kn.supply.coverage import check

_PROFILES = Path("contracts/core/identity/match-profiles")
_KIND = {
    "relation": "kn_id",
    "json": "json",
    "enum": "enum",
    "decimal": "decimal",
    "quantity": "decimal",
    "integer": "integer",
    "boolean": "boolean",
    "datetime": "timestamp",
    "date": "date",
    "classification": "concept",
}
# The entity tags of the semantic contract store every classification.
TAGGED = "semantic.entity_tags.concept_id"
_KIND_ORDER = {"object": 0, "observation": 1, "relation": 2}
_PARAMETER_SUBJECTS = (
    "core.organization",
    "core.product_family",
    "core.product_model",
    "core.manufacturer_part",
    "core.orderable_variant",
    "core.supplier_offer",
)
_OFFER_SUBJECTS = ("core.supplier_offer",)


def field_catalog(root: Path) -> dict[str, Any]:
    """Every matrix field, exposed at the same ID with stable compatibility."""
    coverage = check(root)
    fields = [_field(item) for group in coverage.groups for item in group.fields]
    return {"fields": sorted(fields, key=lambda item: item["field_id"])}


def class_catalog(root: Path) -> dict[str, Any]:
    """Object classes from match profiles, plus the observation and relation classes."""
    classes = [*_objects(root), *_observations(), _substitute()]
    return {"classes": sorted(classes, key=lambda item: (_KIND_ORDER[item["kind"]], item["id"]))}


def _field(item: Any) -> dict[str, Any]:
    kind = _KIND.get(item.type, "text")
    row: dict[str, Any] = {
        "classes": [f"core.{item.owner_class}"],
        "compatibility": "stable",
        "field_id": item.id,
        "logical_type": LOGICAL_FOR_KIND[kind],
        "storage_field_id": TAGGED if item.type == "classification" else item.id,
        "value_kind": kind,
    }
    if item.enum:
        row["enum"] = list(item.enum)
    if item.type == "date":
        row["partial_date"] = True
    if item.type == "quantity":
        row["unit"] = item.unit
    return row


def _objects(root: Path) -> list[dict[str, Any]]:
    found = []
    for path in sorted((root / _PROFILES).glob("*.json")):
        profile = Profile.model_validate_json(path.read_text(encoding="utf-8"))
        found.append(
            {
                "attributes": [
                    {"field_id": item.field_id, "normalizer": item.normalizer}
                    for item in profile.attributes
                ],
                "blocking_keys": [list(key) for key in profile.blocking_keys],
                "id": profile.entity_class,
                "kind": "object",
            }
        )
    return found


def _observations() -> list[dict[str, Any]]:
    subjects = {
        "core.leadtime_observation": _OFFER_SUBJECTS,
        "core.parameter_observation": _PARAMETER_SUBJECTS,
        "core.price_observation": _OFFER_SUBJECTS,
        "core.stock_observation": _OFFER_SUBJECTS,
    }
    return [
        {"id": class_id, "kind": "observation", "subject_classes": list(subjects[class_id])}
        for class_id in sorted(subjects)
    ]


def _substitute() -> dict[str, Any]:
    return {
        "id": "core.substitute_relation",
        "kind": "relation",
        "relation_type": "core.substitute",
        "source_class": "core.manufacturer_part",
        "target_class": "core.manufacturer_part",
    }
