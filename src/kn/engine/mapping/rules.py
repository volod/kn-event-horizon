"""Compile a reviewed crawler mapping into rules the engine applies to every record.

Admission refuses a mapping the engine cannot apply exactly: an unknown unit, a code mapping
without a mapped field, an identity attribute without one, conflicting time semantics, or a field whose declared type or unit
disagrees with a registered contract. Nothing here branches on a source ID.
"""

from collections.abc import Collection, Iterable, Mapping
from dataclasses import dataclass
from typing import Any, Never, cast
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from kn.contracts.diagnostics import Location
from kn.contracts.model import Contract, Field
from kn.contracts.physical import extensions
from kn.engine.mapping.contract_fields import declared_fields, observed_fields, own_fields
from kn.engine.mapping.units import Unit, unit
from kn.engine.mapping.values import ValueKind
from kn.evidence.vocabulary import RevisionKind
from kn.semantic.classification import DECLARED_BY, classified_scheme, qualifies
from kn.sources.config.schema import CrawlerConfigError

# Claim time slots of each declared semantics; `updated_at` orders record versions instead.
TIME_SLOTS = {
    "observed_at": "event",
    "source_timestamp": "event",
    "published_at": "published",
    "valid_from": "valid_from",
    "effective_at": "valid_from",
    "valid_to": "valid_to",
}
# Contract logical types that each mapped value kind can fill.
_LOGICAL = {
    "text": {"string"},
    "concept": {"string"},
    "number": {"number", "integer"},
    "boolean": {"boolean"},
    "date": {"date", "string"},
    "timestamp": {"timestamp"},
}
# Columns with these roles hold what KN derives or assigns, so no source states their text.
_OWN_ROLES = frozenset({"opaque_id", "content_key", "operation_key", "version_digest"})


@dataclass(frozen=True, slots=True)
class FieldRule:
    native: str
    field_id: str
    kind: ValueKind
    unit: Unit | None
    many: bool
    revision_kind: RevisionKind | None = None


@dataclass(frozen=True, slots=True)
class RelationRule:
    """`many` relations are sets. A registered field with one value has one target.

    An `observed` one is a field of a table whose rows each cite the evidence of one record version.
    """

    native: str
    field_id: str
    many: bool
    observed: bool = False


@dataclass(frozen=True, slots=True)
class AttributeRule:
    native: str
    field_id: str
    normalizer: str
    comparator: str
    authority: str


@dataclass(frozen=True, slots=True)
class MappingRules:
    """`source` is the crawler mapping block, read by the shared tracking helpers."""

    source: Mapping[str, Any]
    fields: tuple[FieldRule, ...]
    codes: Mapping[str, dict[str, str]]
    mapping_types: Mapping[tuple[str, str], str]
    classes: Mapping[str, str]
    relations: tuple[RelationRule, ...]
    # Authoritative identifiers: native field, namespace and issuing authority.
    identifiers: tuple[tuple[str, str, str], ...]
    attributes: tuple[AttributeRule, ...]
    # Native field, claim time slot and the declared time field entry.
    times: tuple[tuple[str, str, Mapping[str, Any]], ...]

    def number_fields(self) -> frozenset[str]:
        return frozenset(rule.native for rule in self.fields if rule.kind == "number")


_OPTIONAL = ("codes", "classes", "relations", "identifiers", "identity_attributes", "time_fields")


def compile_mapping(block: Mapping[str, Any], contracts: Iterable[Contract]) -> MappingRules:
    mapping = {**{name: [] for name in _OPTIONAL}, **block}
    registered = tuple(contracts)
    declared = declared_fields(registered)
    _check_own(mapping["fields"], own_fields(registered))
    codes, mapping_types = _codes(mapping)
    fields = tuple(
        _field(entry, index, codes, declared) for index, entry in enumerate(mapping["fields"])
    )
    observed = observed_fields(registered)
    relations = tuple(
        _relation(item, index, declared, observed)
        for index, item in enumerate(mapping["relations"])
    )
    mapped_ids = [rule.field_id for rule in fields] + [rule.field_id for rule in relations]
    _unique(mapped_ids, ("mapping",))
    if not fields and not relations:
        _refuse(("mapping", "fields"), "declare at least one mapped field or relation")
    mapped = {rule.native for rule in fields if rule.kind == "concept"}
    for index, native in enumerate(item["native"] for item in mapping["codes"]):
        if native not in mapped:
            _refuse(("mapping", "codes", index), "map the coded native field as a concept field")
    # A claim of the field is the evidence with which an attribute may leave KN.
    stated = set(mapped_ids)
    for index, item in enumerate(mapping["identity_attributes"]):
        if item["field_id"] not in stated:
            _refuse(("mapping", "identity_attributes", index), "map the field of the attribute too")
    return MappingRules(
        source=block,
        fields=fields,
        codes=codes,
        mapping_types=mapping_types,
        classes={item["native"]: item["class_id"] for item in mapping["classes"]},
        relations=relations,
        identifiers=tuple(_identifier(item, n) for n, item in enumerate(mapping["identifiers"])),
        attributes=tuple(
            AttributeRule(
                item["native"],
                item["field_id"],
                item["normalizer"],
                item["comparator"],
                item["authority_level"],
            )
            for item in mapping["identity_attributes"]
        ),
        times=_times(mapping["time_fields"]),
    )


def _field(
    entry: Mapping[str, Any],
    index: int,
    codes: Mapping[str, dict[str, str]],
    declared: Mapping[str, Field],
) -> FieldRule:
    location: Location = ("mapping", "fields", index)
    symbol = entry.get("unit")
    converter = None if symbol is None else unit(symbol)
    if symbol is not None and converter is None:
        _refuse((*location, "unit"), "use a unit from the engine units table")
    inferred = "number" if symbol else "concept" if entry["native"] in codes else "text"
    kind = cast(ValueKind, entry.get("type", inferred))
    if (converter is not None and kind != "number") or (
        entry["native"] in codes and kind != "concept"
    ):
        _refuse((*location, "type"), "use number for a unit and concept for coded fields")
    if entry["field_id"] in declared:
        _contract_bound(location, kind, converter, declared[entry["field_id"]])
    revision = entry.get("revision_kind")
    if revision is not None and revision not in {"correction", "scheduled"}:
        _refuse((*location, "revision_kind"), "use correction or scheduled")
    _classification(location, entry, kind, codes.get(entry["native"], {}))
    declared_kind = cast(RevisionKind | None, revision)
    return FieldRule(
        entry["native"],
        entry["field_id"],
        kind,
        converter,
        entry.get("cardinality") == "many",
        declared_kind,
    )


def _classification(
    location: Location, entry: Mapping[str, Any], kind: ValueKind, codes: Mapping[str, str]
) -> None:
    """A record states its complete list of classifications of one scheme, as concepts of it."""
    if entry["field_id"] == DECLARED_BY:
        _refuse((*location, "field_id"), "name the scheme: classification.<scheme id>")
    scheme = classified_scheme(entry["field_id"])
    if scheme is None:
        return
    if kind != "concept" or entry.get("cardinality") != "many":
        _refuse((*location, "type"), "map a classification as many concepts")
    if not all(qualifies(scheme, concept) for concept in codes.values()):
        _refuse((*location, "field_id"), "map each code to a concept of the scheme")


def _relation(
    item: Mapping[str, Any], index: int, declared: Mapping[str, Field], observed: Collection[str]
) -> RelationRule:
    """A registered field takes a relation when it holds a KN ID, one unless it accumulates.

    The object of a row is the linked object of the record, so no source states it as a relation.
    """
    field = declared.get(item["relation_id"])
    many = True
    if field is not None:
        traits = extensions(field)
        own = field.primary_key and not traits.get("updatePolicy")
        if own or (traits.get("key") or {}).get("role") != "opaque_id":
            location: Location = ("mapping", "relations", index, "relation_id")
            _refuse(location, "map a relation to a field that holds another KN ID")
        many = (traits.get("updatePolicy") or {}).get("mode") == "accumulate"
    return RelationRule(
        item["native"], item["relation_id"], many, not many and item["relation_id"] in observed
    )


def _contract_bound(
    location: Location, kind: ValueKind, converter: Unit | None, field: Field
) -> None:
    """A registered field fixes the value type and, with `kn.units`, the quantity type."""
    traits = extensions(field)
    units = traits.get("units") or {}
    if field.logical_type not in _LOGICAL[kind]:
        _refuse((*location, "type"), "use the value type the contract declares")
    if (traits.get("key") or {}).get("role") in _OWN_ROLES:
        _refuse(
            (*location, "field_id"), "map a field that a source states; map a KN ID as a relation"
        )
    if units and (
        converter is None
        or (converter.quantity, converter.normalized)
        != (units["quantityType"], units["normalizedUnit"])
    ):
        _refuse((*location, "unit"), "use a unit of the contract's quantity type")


def _codes(
    mapping: Mapping[str, Any],
) -> tuple[dict[str, dict[str, str]], dict[tuple[str, str], str]]:
    codes: dict[str, dict[str, str]] = {}
    kinds: dict[tuple[str, str], str] = {}
    for index, item in enumerate(mapping["codes"]):
        native, code = item["native"], item["code"]
        if code in codes.setdefault(native, {}):
            _refuse(("mapping", "codes", index), "map each native code once")
        codes[native][code] = item["concept"]
        kinds[native, code] = item["mapping_type"]
    return codes, kinds


def _identifier(item: Mapping[str, Any], index: int) -> tuple[str, str, str]:
    location: Location = ("mapping", "identifiers", index)
    if item["authority_level"] != "authoritative":
        _refuse((*location, "authority_level"), "map weaker identifiers as identity_attributes")
    if "issuing_authority" not in item:
        _refuse((*location, "issuing_authority"), "name the issuing authority")
    return item["native"], item["namespace"], item["issuing_authority"]


def _times(entries: list[dict[str, Any]]) -> tuple[tuple[str, str, Mapping[str, Any]], ...]:
    slots: set[str] = set()
    times = []
    for index, item in enumerate(entries):
        location: Location = ("mapping", "time_fields", index)
        try:
            if "timezone" in item:
                ZoneInfo(item["timezone"])
        except (ValueError, ZoneInfoNotFoundError):
            _refuse((*location, "timezone"), "use an IANA time zone")
        slot = TIME_SLOTS.get(item["semantics"], item["semantics"])
        if slot in slots:
            _refuse((*location, "semantics"), "declare each claim time once")
        slots.add(slot)
        times.append((item["native"], slot, item))
    return tuple(times)


def _check_own(entries: Iterable[Mapping[str, Any]], own: Collection[str]) -> None:
    """Refuse a mapping of a field that KN fills from the claim."""
    for index, entry in enumerate(entries):
        if entry["field_id"] in own:
            location: Location = ("mapping", "fields", index, "field_id")
            _refuse(location, "map a claim time as a time field; KN records the rest itself")


def _unique(values: list[str], location: Location) -> None:
    if len(set(values)) != len(values):
        _refuse(location, "map each contract field ID once")


def _refuse(location: Location, hint: str) -> Never:
    raise CrawlerConfigError(location, "mappingRule", hint)
