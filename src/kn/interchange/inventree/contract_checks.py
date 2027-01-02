"""Check an adapter profile against the interchange field and class catalogs."""

from collections import Counter
from collections.abc import Iterator

from kn.contracts.diagnostics import ContractError, Location
from kn.interchange.errors import problem
from kn.interchange.inventree.losses import carried, known_values
from kn.interchange.inventree.mapping import FieldMapping, ResourceMapping, Subject
from kn.interchange.inventree.profiles import InventreeProfile
from kn.interchange.model import FieldSpec, InterchangeContract

NUMBERS = frozenset({"decimal", "integer"})
# The resource that holds parameters. Its subject names what can have one.
PARAMETER_RESOURCE = "parameter"


def contract_problems(
    profile: InventreeProfile, contract: InterchangeContract
) -> Iterator[ContractError]:
    """Where a mapping names something that the contract does not have, or leaves a field out."""
    for resource in profile.resources:
        yield from _resource(profile, resource, contract)
    yield from _losses(profile, contract)


def _resource(
    profile: InventreeProfile, resource: ResourceMapping, contract: InterchangeContract
) -> Iterator[ContractError]:
    path: Location = ("resources", resource.resource)
    for class_id in (*resource.classes, *(item.class_id for item in resource.derived)):
        if class_id not in contract.classes_by_id:
            yield problem((*path, "classes"), "reference", "name an interchange class")
    yield from _record(resource.class_id, resource.fields, resource.constants, contract, path)
    for record in resource.derived:
        yield from _record(record.class_id, record.fields, record.constants, contract, path)
        if any(item.owner == "kn" for item in record.fields):
            hint = "leave a derived record to the counterpart; the ledger has no binding for it"
            yield problem((*path, "derived"), "ownership", hint)
    yield from _kept(profile, resource, contract, path)
    yield from _owners(resource, path)
    for item in resource.mappings:
        yield from _reference(profile, item, contract, (*path, item.native))
    for name in () if resource.subject is None else resource.subject.resources:
        if profile.resource(name) is None:
            yield problem((*path, "subject"), "reference", "name a mapped resource")


def _record(
    class_id: str | None,
    fields: tuple[FieldMapping, ...],
    constants: dict[str, str],
    contract: InterchangeContract,
    path: Location,
) -> Iterator[ContractError]:
    """Each field belongs to the record's class and can take the mapped values."""
    for item in fields:
        place = (*path, item.native)
        spec = _field_of(class_id, item.field_id, contract)
        if spec is None:
            yield problem(place, "reference", "name a field of this class")
            continue
        if not set(item.values) <= set(known_values(spec)):
            yield problem(place, "enum", "use values of the interchange enum or the scheme")
        if item.scale is not None and spec.value_kind not in NUMBERS:
            yield problem(place, "scale", "declare a scale only for a number")
    mapped = {item.field_id for item in fields}
    for field_id, value in constants.items():
        spec = _field_of(class_id, field_id, contract)
        if spec is None or field_id in mapped or (spec.enum and value not in spec.enum):
            hint = "give a constant to an unmapped field of this class"
            yield problem((*path, "constants", field_id), "constant", hint)


def _kept(
    profile: InventreeProfile,
    resource: ResourceMapping,
    contract: InterchangeContract,
    path: Location,
) -> Iterator[ContractError]:
    """Fields kept in parameters or metadata are fields of the bound object."""
    for field_id in (*resource.parameters, *resource.metadata):
        if _field_of(resource.class_id, field_id, contract) is None:
            yield problem((*path, field_id), "reference", "name a field of this class")
    names = [
        *{item.field_id for item in resource.fields},
        *resource.parameters,
        *resource.metadata,
    ]
    for field_id, count in Counter(names).items():
        if count > 1:
            yield problem((*path, field_id), "duplicate", "keep a field in one place")
    holder = profile.resource(PARAMETER_RESOURCE)
    subject: Subject | None = None if holder is None else holder.subject
    if resource.parameters and (subject is None or resource.resource not in subject.resources):
        yield problem((*path, "parameters"), "reference", "use a resource that has parameters")


def _owners(resource: ResourceMapping, path: Location) -> Iterator[ContractError]:
    """The ledger keeps one owner for a field of a resource."""
    owners: dict[str, str] = {}
    for item in resource.fields:
        if owners.setdefault(item.field_id, item.owner) != item.owner:
            yield problem((*path, item.native), "ownership", "keep one owner for this field")


def _reference(
    profile: InventreeProfile, item: FieldMapping, contract: InterchangeContract, path: Location
) -> Iterator[ContractError]:
    """A KN ID comes from the binding of a mapped resource."""
    if item.reference is None:
        if _holds_kn_id(item.field_id, contract):
            yield problem(path, "reference", "name the resource of the referenced object")
        return
    target = profile.resource(item.reference)
    if target is None or not target.classes:
        yield problem(path, "reference", "refer to a resource that has bindings")
    if item.via is not None and not _holds_kn_id(item.via, contract):
        yield problem(path, "reference", "go through a field that holds a KN ID")


def _holds_kn_id(field_id: str, contract: InterchangeContract) -> bool:
    spec = contract.fields_by_id.get(field_id)
    return spec is not None and spec.value_kind == "kn_id"


def _losses(profile: InventreeProfile, contract: InterchangeContract) -> Iterator[ContractError]:
    """Each supply field has a carrier or a stated loss. Only a partial loss has both."""
    held = {field_id for field_id, *_ in carried(profile)}
    lost = Counter(field_id for item in profile.losses for field_id in item.fields)
    partial = {field_id for item in profile.losses if item.partial for field_id in item.fields}
    for field_id in sorted(set(contract.fields_by_id) - held - set(lost)):
        yield problem(("losses", field_id), "coverage", "map the field or state why it is lost")
    for field_id, count in sorted(lost.items()):
        known = field_id in contract.fields_by_id
        if count > 1 or not known or (field_id in held) != (field_id in partial):
            hint = "state the loss of an unmapped field once, and a partial loss of a mapped one"
            yield problem(("losses", field_id), "loss", hint)


def _field_of(
    class_id: str | None, field_id: str, contract: InterchangeContract
) -> FieldSpec | None:
    spec = contract.fields_by_id.get(field_id)
    return spec if spec is not None and class_id in spec.classes else None
