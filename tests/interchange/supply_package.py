"""One interchange package covering every mapped column of the supply fixtures."""

import json
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any

from kn.interchange.model import CONTRACT_VERSION, FieldSpec, InterchangeContract
from kn.supply.contract import STRUCTURAL_PREFIX, columns, supply_contract
from kn.supply.store import SupplyRow
from tests.interchange.builders import held
from tests.sample_keys import sample_key
from tests.supply.fixtures import PART, one_of_each

FETCHED = "2026-12-01T09:30:00Z"
LATER = "2026-12-02T09:30:00Z"
LICENCE = "permitted"
RECORD_VERSION = "fixture-1"
PRODUCER = "local"


class SupplyPackage:
    """Records plus the count of fixture cells those records carry."""

    def __init__(
        self, records: tuple[dict[str, Any], ...], tables: frozenset[str], accepted: int, cells: int
    ) -> None:
        self.records = records
        self.tables = tables
        self.accepted = accepted
        self.cells = cells


class _Bucket:
    """Object rows first, then fields that belong to another object or record kind."""

    def __init__(self) -> None:
        self.objects: dict[tuple[str, str], dict[str, dict[str, Any]]] = {}
        self.observations: dict[tuple[str, str], dict[str, dict[str, Any]]] = {}
        self.relations: dict[tuple[str, str, str], dict[str, dict[str, Any]]] = {}
        self.class_of: dict[str, str] = {}
        self.first: dict[str, str] = {}
        self.table_class: dict[str, str] = {}
        self.accepted = 0

    def remember(self, class_id: str, kn_id: str) -> None:
        known = self.class_of.get(kn_id)
        if known is not None and known != class_id:
            raise ValueError(f"{kn_id} belongs to {known}")
        self.class_of[kn_id] = class_id
        self.first.setdefault(class_id, kn_id)

    def put(self, bucket: dict[str, dict[str, Any]], field: dict[str, Any]) -> None:
        current = bucket.get(str(field["field_id"]))
        if current is not None and current.get("value") != field.get("value"):
            raise ValueError(f"conflicting field {field['field_id']}")
        if current is None:
            bucket[str(field["field_id"])] = field
        self.accepted += 1

    def place(
        self,
        data: dict[str, Any],
        spec: FieldSpec,
        value: object,
        table: str,
        contract: InterchangeContract,
    ) -> None:
        subject = _named(data, ("subject_kn_id", "offer_kn_id", "kn_id"))
        known = self.class_of.get(subject) if subject is not None else None
        class_id = known if known in spec.classes else spec.classes[0]
        kind = contract.classes_by_id[class_id].kind
        if kind == "object":
            self._object_field(data, class_id, spec, value, table)
        elif kind == "observation":
            self._observation_field(data, class_id, spec, value, table)
        else:
            self._relation_field(data, class_id, spec, value, table)

    def _object_field(
        self, data: dict[str, Any], class_id: str, spec: FieldSpec, value: object, table: str
    ) -> None:
        subject = _named(data, ("subject_kn_id", "offer_kn_id", "kn_id"))
        owner = subject if subject is not None and self.class_of.get(subject) == class_id else None
        if owner is None:
            owner = self.first[class_id]
        field = _stated(spec, value, table, owner)
        self.put(self.objects.setdefault((class_id, owner), {}), field)

    def _observation_field(
        self, data: dict[str, Any], class_id: str, spec: FieldSpec, value: object, table: str
    ) -> None:
        owner = _named(data, ("subject_kn_id", "offer_kn_id"))
        if owner is None:
            raise ValueError(spec.field_id)
        field = _stated(spec, value, table, owner)
        self.put(self.observations.setdefault((class_id, owner), {}), field)

    def _relation_field(
        self, data: dict[str, Any], class_id: str, spec: FieldSpec, value: object, table: str
    ) -> None:
        source = data.get("source_part_kn_id")
        target = data.get("target_part_kn_id")
        if not isinstance(source, str) or not isinstance(target, str):
            raise ValueError(spec.field_id)
        field = _stated(spec, value, table, source)
        self.put(self.relations.setdefault((class_id, source, target), {}), field)


def supply_package(contract: InterchangeContract) -> SupplyPackage:
    """Map one_of_each() onto interchange records. Null columns stay omitted."""
    mapping = _columns(contract)
    bucket = _Bucket()
    deferred: list[tuple[str, dict[str, Any], list[tuple[FieldSpec, object]]]] = []
    tables: set[str] = set()
    cells = 0
    for row in one_of_each():
        tables.add(row.TABLE)
        data = _values(row)
        paired = _paired(data, row.TABLE, mapping)
        cells += len(paired)
        class_id = _object_class(data, [spec for spec, _value in paired], contract)
        if class_id is None:
            deferred.append((row.TABLE, data, paired))
            continue
        kn_id = str(data["kn_id"])
        bucket.remember(class_id, kn_id)
        bucket.table_class.setdefault(row.TABLE, class_id)
        for spec, value in paired:
            field = _stated(spec, value, row.TABLE, kn_id)
            bucket.put(bucket.objects.setdefault((class_id, kn_id), {}), field)
    for table, data, paired in deferred:
        for spec, value in paired:
            bucket.place(data, spec, value, table, contract)
    _plant(bucket.objects[("core.manufacturer_part", PART)], contract)
    _reference_stubs(bucket, contract)
    return SupplyPackage(
        tuple(_records(bucket, contract)), frozenset(tables), bucket.accepted, cells
    )


def part_delta(
    records: tuple[dict[str, Any], ...] | list[dict[str, Any]], fetched_at: str
) -> dict[str, Any]:
    """A later package that restates only the part's short description."""
    part = next(
        record
        for record in records
        if record.get("class") == "core.manufacturer_part" and record.get("kn_id") == PART
    )
    field = next(item for item in part["fields"] if item["field_id"] == "part.description_short")
    provenance = dict(field["provenance"])
    provenance["fetched_at"] = fetched_at
    provenance["claim_key"] = sample_key("claim", "delta")
    updated = {
        "change": "emptied",
        "field_id": field["field_id"],
        "missing_reason": "source_empty",
        "provenance": provenance,
    }
    return {**part, "fields": [updated]}


def _columns(contract: InterchangeContract) -> dict[tuple[str, str], FieldSpec]:
    found: dict[tuple[str, str], FieldSpec] = {}
    missing: list[str] = []
    for field_id, (table, column) in columns(supply_contract()).items():
        if field_id.startswith(STRUCTURAL_PREFIX):
            continue
        spec = contract.fields_by_id.get(field_id)
        if spec is None:
            missing.append(field_id)
            continue
        found[(table, column.name)] = spec
    if missing:
        raise ValueError("unmapped supply fields: " + ", ".join(sorted(missing)))
    return found


def _values(row: SupplyRow) -> dict[str, Any]:
    data = dict(row.model_dump())
    content = getattr(row, "content", None)
    if callable(content):
        data.update(content())
    extra = getattr(row, "row", None)
    if callable(extra):
        for key, value in extra().items():
            data.setdefault(key, value)
    return data


def _paired(
    data: dict[str, Any], table: str, mapping: dict[tuple[str, str], FieldSpec]
) -> list[tuple[FieldSpec, object]]:
    found: list[tuple[FieldSpec, object]] = []
    for column, raw in data.items():
        spec = mapping.get((table, column))
        if raw is None or spec is None:
            continue
        found.append((spec, _convert(raw, spec, table)))
    return found


def _object_class(
    data: dict[str, Any], specs: list[FieldSpec], contract: InterchangeContract
) -> str | None:
    if not isinstance(data.get("kn_id"), str) or not specs:
        return None
    classes = {class_id for spec in specs for class_id in spec.classes}
    if len(classes) != 1:
        return None
    class_id = next(iter(classes))
    if contract.classes_by_id[class_id].kind != "object":
        return None
    return class_id


def _stated(spec: FieldSpec, value: object, table: str, owner: str) -> dict[str, Any]:
    item: dict[str, Any] = {
        "change": "added",
        "field_id": spec.field_id,
        "provenance": _provenance(spec, table, owner, value),
        "value": value,
    }
    if spec.unit is not None:
        item["unit"] = spec.unit
    return item


def _absent(spec: FieldSpec, change: str, reason: str, table: str, owner: str) -> dict[str, Any]:
    return {
        "change": change,
        "field_id": spec.field_id,
        "missing_reason": reason,
        "provenance": _provenance(spec, table, owner, reason),
    }


def _provenance(spec: FieldSpec, table: str, owner: str, marker: object) -> dict[str, str]:
    return {
        "claim_key": sample_key("claim", (spec.field_id, marker, owner, table)),
        "producer_instance_id": PRODUCER,
        "fetched_at": FETCHED,
        "licence": LICENCE,
        "origin_uri": f"urn:kn:supply:{table}",
        "record_version": RECORD_VERSION,
    }


def _convert(raw: object, spec: FieldSpec, table: str) -> object:
    kind = spec.value_kind
    if kind == "boolean":
        if not isinstance(raw, bool):
            raise ValueError(f"{table}.{spec.field_id} boolean")
        return raw
    if kind == "integer":
        return _integer(raw, spec, table)
    if kind == "decimal":
        return _decimal(raw, spec, table)
    if kind == "json":
        return _json(raw, spec, table)
    if kind == "kn_id":
        return str(raw)
    if kind == "timestamp" and isinstance(raw, datetime):
        return _stamp(raw)
    if kind == "date" and isinstance(raw, datetime):
        return raw.date().isoformat()
    if kind == "date" and isinstance(raw, date):
        return raw.isoformat()
    if not isinstance(raw, str):
        raise ValueError(f"{table}.{spec.field_id} {kind}")
    return raw


def _integer(raw: object, spec: FieldSpec, table: str) -> int:
    if isinstance(raw, bool) or (isinstance(raw, Decimal) and raw != int(raw)):
        raise ValueError(f"{table}.{spec.field_id} integer")
    if isinstance(raw, Decimal):
        return int(raw)
    if not isinstance(raw, int):
        raise ValueError(f"{table}.{spec.field_id} integer")
    return raw


def _decimal(raw: object, spec: FieldSpec, table: str) -> str:
    if isinstance(raw, bool) or not isinstance(raw, (int, Decimal)):
        raise ValueError(f"{table}.{spec.field_id} decimal")
    return format(Decimal(raw), "f")


def _json(raw: object, spec: FieldSpec, table: str) -> dict[str, Any]:
    parsed = json.loads(raw) if isinstance(raw, str) else raw
    if not isinstance(parsed, dict):
        raise ValueError(f"{table}.{spec.field_id} json")
    return parsed


def _stamp(value: datetime) -> str:
    utc = value.astimezone(UTC)
    text = utc.strftime("%Y-%m-%dT%H:%M:%S")
    if utc.microsecond:
        text += f".{utc.microsecond:06d}".rstrip("0")
    return text + "Z"


def _reference_stubs(bucket: _Bucket, contract: InterchangeContract) -> None:
    """Mint a target the fixture names but does not store, so an object value can resolve."""
    missing: dict[str, str] = {}
    groups = (*bucket.objects.values(), *bucket.observations.values(), *bucket.relations.values())
    for fields in groups:
        for field in fields.values():
            spec = contract.fields_by_id[str(field["field_id"])]
            value = field.get("value")
            if spec.value_kind != "kn_id" or not isinstance(value, str) or value in bucket.class_of:
                continue
            missing[value] = _target_class(spec, bucket.table_class, contract)
    for kn_id, class_id in sorted(missing.items()):
        spec = _stub_field(contract, class_id)
        field = _stated(spec, f"Referenced {kn_id[-4:]}", "referenced", kn_id)
        bucket.remember(class_id, kn_id)
        bucket.objects.setdefault((class_id, kn_id), {})[spec.field_id] = field


def _target_class(
    spec: FieldSpec, table_class: dict[str, str], contract: InterchangeContract
) -> str:
    _table, column = columns(supply_contract())[spec.field_id]
    reference = column.reference
    if reference is not None and reference.table in table_class:
        return table_class[reference.table]
    classes = [
        class_id for class_id in spec.classes if contract.classes_by_id[class_id].kind == "object"
    ]
    if len(classes) == 1:
        return classes[0]
    raise ValueError(spec.field_id)


def _stub_field(contract: InterchangeContract, class_id: str) -> FieldSpec:
    spec = contract.classes_by_id[class_id]
    for key in spec.blocking_keys:
        if len(key) != 1:
            continue
        field = contract.fields_by_id[key[0]]
        if field.value_kind == "text":
            return field
    raise ValueError(class_id)


def _plant(fields: dict[str, dict[str, Any]], contract: InterchangeContract) -> None:
    unused = [
        spec
        for spec in contract.fields
        if spec.value_kind == "text"
        and "core.manufacturer_part" in spec.classes
        and spec.field_id not in fields
    ]
    chosen = sorted(unused, key=lambda spec: spec.field_id)
    if not chosen:
        raise ValueError("manufacturer part needs an unused text field")
    # A first empty is not a claim. A stated absence is, and stays out of canonical facts.
    fields[chosen[0].field_id] = _absent(
        chosen[0], "unchanged", "not_disclosed", "manufacturer_parts", PART
    )


def _records(bucket: _Bucket, contract: InterchangeContract) -> list[dict[str, Any]]:
    records = [
        _object(class_id, kn_id, fields, contract)
        for (class_id, kn_id), fields in sorted(bucket.objects.items())
    ]
    for (class_id, subject), fields in sorted(bucket.observations.items()):
        records.append(_observation(class_id, subject, bucket, fields, contract))
    for (class_id, source, target), fields in sorted(bucket.relations.items()):
        records.append(_relation(class_id, source, target, bucket, fields, contract))
    return records


def _object(
    class_id: str, kn_id: str, fields: dict[str, dict[str, Any]], contract: InterchangeContract
) -> dict[str, Any]:
    spec = contract.classes_by_id[class_id]
    declared = {item.field_id: item.normalizer for item in spec.attributes}
    attributes = [
        {
            "field_id": field_id,
            "normalizer": declared[field_id],
            "normalized": item["value"],
            "original": item["value"],
        }
        for field_id, item in sorted(fields.items())
        if field_id in declared and isinstance(item.get("value"), str)
    ]
    return {
        "class": class_id,
        "classes": [held(class_id)],
        "contract_version": CONTRACT_VERSION,
        "fields": [fields[key] for key in sorted(fields)],
        "identifiers": [],
        "identity_attributes": attributes,
        "kn_id": kn_id,
        "lifecycle": {"redirects": [], "state": "active"},
    }


def _observation(
    class_id: str,
    subject: str,
    bucket: _Bucket,
    fields: dict[str, dict[str, Any]],
    contract: InterchangeContract,
) -> dict[str, Any]:
    spec = contract.classes_by_id[class_id]
    subject_class_id = bucket.class_of[subject]
    if subject_class_id not in spec.subject_classes:
        raise ValueError(class_id)
    return {
        "class": class_id,
        "contract_version": CONTRACT_VERSION,
        "fields": [fields[key] for key in sorted(fields)],
        "subject_class": subject_class_id,
        "subject_kn_id": subject,
    }


def _relation(
    class_id: str,
    source: str,
    target: str,
    bucket: _Bucket,
    fields: dict[str, dict[str, Any]],
    contract: InterchangeContract,
) -> dict[str, Any]:
    spec = contract.classes_by_id[class_id]
    if (
        bucket.class_of.get(source) != spec.source_class
        or bucket.class_of.get(target) != spec.target_class
    ):
        raise ValueError(class_id)
    return {
        "class": class_id,
        "contract_version": CONTRACT_VERSION,
        "fields": [fields[key] for key in sorted(fields)],
        "relation_type": spec.relation_type,
        "source_class": spec.source_class,
        "source_kn_id": source,
        "target_class": spec.target_class,
        "target_kn_id": target,
    }


def _named(data: dict[str, Any], keys: tuple[str, ...]) -> str | None:
    for key in keys:
        if isinstance(data.get(key), str):
            return str(data[key])
    return None
