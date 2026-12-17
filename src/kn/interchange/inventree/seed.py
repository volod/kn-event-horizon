"""Load the synthetic seed catalogue into an InvenTree test stack and check it.

Each object is found by its natural key before it is created, so a rerun creates nothing new.
After loading, every catalogue entry must match exactly one object in the API.
"""

import json
from collections.abc import Callable
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import Any

from kn.interchange.inventree.client import Client, ClientError

Item = dict[str, Any]
Refs = dict[tuple[str, str], int]
PART_MODEL = "part.part"
ATTACHMENT_PART_MODEL = "part"


class SeedError(RuntimeError):
    """The catalogue is invalid, or the API does not hold it as expected."""


@dataclass(frozen=True)
class Kind:
    """One catalogue section: its endpoint, natural key, and the body that creates an entry."""

    section: str
    path: str
    lookup: Callable[[Item, Refs], dict[str, str | int]]
    matches: Callable[[Item, Item, Refs], bool]
    body: Callable[[Item, Refs], Item]
    referenced_as: str | None = None


def _ref(refs: Refs, kind: str, key: str | None) -> int | None:
    if key is None:
        return None
    try:
        return refs[(kind, key)]
    except KeyError as error:
        raise SeedError(f"unknown {kind} {key!r}") from error


def _same(value: Any, expected: Any) -> bool:
    return Decimal(str(value)) == Decimal(str(expected))


KINDS = (
    Kind(
        "categories",
        "/api/part/category/",
        lambda i, r: {"name": i["name"]},
        lambda i, o, r: o.get("parent") == _ref(r, "categories", i["parent"]),
        lambda i, r: {
            "name": i["name"],
            "description": i["description"],
            "parent": _ref(r, "categories", i["parent"]),
        },
        "categories",
    ),
    Kind(
        "companies",
        "/api/company/",
        lambda i, r: {"name": i["name"]},
        lambda i, o, r: o["name"] == i["name"],
        lambda i, r: {k: v for k, v in i.items() if k != "key"},
        "companies",
    ),
    Kind(
        "parts",
        "/api/part/",
        lambda i, r: {"IPN": i["IPN"]},
        lambda i, o, r: o["IPN"] == i["IPN"],
        lambda i, r: {
            "name": i["name"],
            "IPN": i["IPN"],
            "description": i["description"],
            "category": _ref(r, "categories", i["category"]),
            "purchaseable": True,
            "component": True,
        },
        "parts",
    ),
    Kind(
        "parameter_templates",
        "/api/parameter/template/",
        lambda i, r: {"name": i["name"]},
        lambda i, o, r: o["name"] == i["name"],
        lambda i, r: {k: v for k, v in i.items() if k != "key"} | {"model_type": PART_MODEL},
        "parameter_templates",
    ),
    Kind(
        "manufacturer_parts",
        "/api/company/part/manufacturer/",
        lambda i, r: {
            "MPN": i["MPN"],
            "manufacturer": _ref(r, "companies", i["manufacturer"]) or 0,
        },
        lambda i, o, r: o["MPN"] == i["MPN"],
        lambda i, r: {
            "part": _ref(r, "parts", i["part"]),
            "manufacturer": _ref(r, "companies", i["manufacturer"]),
            "MPN": i["MPN"],
            "description": i["description"],
        },
        "manufacturer_parts",
    ),
    Kind(
        "supplier_parts",
        "/api/company/part/",
        lambda i, r: {"SKU": i["SKU"], "supplier": _ref(r, "companies", i["supplier"]) or 0},
        lambda i, o, r: o["SKU"] == i["SKU"],
        lambda i, r: {
            "part": _ref(r, "parts", i["part"]),
            "supplier": _ref(r, "companies", i["supplier"]),
            "manufacturer_part": _ref(r, "manufacturer_parts", i["manufacturer_part"]),
            "SKU": i["SKU"],
            "packaging": i["packaging"],
        },
        "supplier_parts",
    ),
    Kind(
        "price_breaks",
        "/api/company/price-break/",
        lambda i, r: {"part": _ref(r, "supplier_parts", i["supplier_part"]) or 0},
        lambda i, o, r: _same(o["quantity"], i["quantity"]),
        lambda i, r: {
            "part": _ref(r, "supplier_parts", i["supplier_part"]),
            "quantity": i["quantity"],
            "price": i["price"],
            "price_currency": i["currency"],
        },
    ),
    Kind(
        "parameters",
        "/api/parameter/",
        lambda i, r: {
            "model_type": PART_MODEL,
            "model_id": _ref(r, "parts", i["part"]) or 0,
            "template": _ref(r, "parameter_templates", i["template"]) or 0,
        },
        lambda i, o, r: o["data"] == i["data"],
        lambda i, r: {
            "model_type": PART_MODEL,
            "model_id": _ref(r, "parts", i["part"]),
            "template": _ref(r, "parameter_templates", i["template"]),
            "data": i["data"],
        },
    ),
    Kind(
        "attachments",
        "/api/attachment/",
        lambda i, r: {
            "model_type": ATTACHMENT_PART_MODEL,
            "model_id": _ref(r, "parts", i["part"]) or 0,
        },
        lambda i, o, r: o.get("link") == i["link"],
        lambda i, r: {
            "model_type": ATTACHMENT_PART_MODEL,
            "model_id": _ref(r, "parts", i["part"]),
            "link": i["link"],
            "comment": i["comment"],
        },
    ),
)


def load_catalogue(path: Path) -> dict[str, list[Item]]:
    """The catalogue sections, each a list of entries."""
    data = json.loads(path.read_text(encoding="utf-8"))
    missing = [kind.section for kind in KINDS if not isinstance(data.get(kind.section), list)]
    if missing:
        raise SeedError(f"{path}: missing sections {', '.join(missing)}")
    return {kind.section: data[kind.section] for kind in KINDS}


def _found(client: Client, kind: Kind, item: Item, refs: Refs) -> list[Item]:
    candidates = client.items(kind.path, **kind.lookup(item, refs))
    return [found for found in candidates if kind.matches(item, found, refs)]


def seed(client: Client, catalogue: dict[str, list[Item]]) -> dict[str, tuple[int, int]]:
    """Create what is missing; return (created, present) per section."""
    refs: Refs = {}
    summary: dict[str, tuple[int, int]] = {}
    for kind in KINDS:
        created = 0
        for item in catalogue[kind.section]:
            found = _found(client, kind, item, refs)
            if len(found) > 1:
                raise SeedError(f"{kind.section}: {len(found)} objects match {item}")
            obj = found[0] if found else client.create(kind.path, kind.body(item, refs))
            created += not found
            if kind.referenced_as:
                refs[(kind.referenced_as, item["key"])] = int(obj["pk"])
        summary[kind.section] = (created, len(catalogue[kind.section]))
    return summary


def verify(client: Client, catalogue: dict[str, list[Item]]) -> dict[str, int]:
    """Count the catalogue entries that match exactly one API object; fail on any other count."""
    refs: Refs = {}
    counts: dict[str, int] = {}
    problems: list[str] = []
    for kind in KINDS:
        matched = 0
        for item in catalogue[kind.section]:
            found = _found(client, kind, item, refs)
            if len(found) != 1:
                problems.append(f"{kind.section}: {len(found)} objects match {item}")
                continue
            matched += 1
            if kind.referenced_as:
                refs[(kind.referenced_as, item["key"])] = int(found[0]["pk"])
        counts[kind.section] = matched
    if problems:
        raise SeedError("the API does not hold the catalogue: " + "; ".join(problems))
    return counts


__all__ = ["KINDS", "ClientError", "SeedError", "load_catalogue", "seed", "verify"]
