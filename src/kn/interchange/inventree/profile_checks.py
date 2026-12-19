"""Check that an adapter profile agrees with its schema snapshot and the interchange contract.

Every name is resolved, so a typing error, a renamed counterpart field and a new interchange field
all fail here instead of being ignored during an import. All problems are reported together.
"""

from collections import Counter
from collections.abc import Iterable, Iterator

from kn.contracts.diagnostics import ContractError, Location
from kn.interchange.errors import InterchangeError, problem
from kn.interchange.evolution.facts_model import ApiField, ApiOperation, SchemaSnapshot
from kn.interchange.inventree.contract_checks import contract_problems
from kn.interchange.inventree.mapping import ResourceMapping
from kn.interchange.inventree.openapi import METADATA
from kn.interchange.inventree.profiles import InventreeProfile
from kn.interchange.model import InterchangeContract

LIST = "list"
CREATE = "create"
UPDATE = "update"
ORDERING = "ordering"

type Operations = dict[tuple[str, str], ApiOperation]


def check_profile(
    profile: InventreeProfile, snapshot: SchemaSnapshot, contract: InterchangeContract
) -> None:
    """Raise every disagreement between the profile, the snapshot and the contract."""
    if found := [*schema_problems(profile, snapshot), *contract_problems(profile, contract)]:
        raise InterchangeError(found)


def schema_problems(profile: InventreeProfile, snapshot: SchemaSnapshot) -> Iterator[ContractError]:
    """Where the profile does not fit the snapshot it names."""
    if not profile.covers(snapshot):
        yield problem(("schema_digest",), "digest", "name the API version and digest reviewed")
    operations = {
        (resource.resource, operation.operation): operation
        for resource in snapshot.resources
        for operation in resource.operations
    }
    yield from _operation_problems(profile, operations)
    yield from _coverage_problems(profile, {item.resource for item in snapshot.resources})
    for resource in profile.resources:
        yield from _resource_problems(profile, resource, operations)


def _operation_problems(
    profile: InventreeProfile, operations: Operations
) -> Iterator[ContractError]:
    """Every operation, field and filter that limits a comparison is in the snapshot."""
    keys = [(item.resource, item.operation) for item in profile.operations]
    yield from _repeated(keys, ("operations",), "map each operation once")
    for mapped in profile.operations:
        path: Location = ("operations", mapped.resource, mapped.operation)
        known = operations.get((mapped.resource, mapped.operation))
        if known is None:
            yield problem(path, "reference", "name an operation of the snapshot")
            continue
        yield from _unknown(mapped.fields, _names(known.fields), (*path, "fields"))
        yield from _unknown(
            mapped.filters, {item.name for item in known.filters}, (*path, "filters")
        )


def _coverage_problems(profile: InventreeProfile, known: set[str]) -> Iterator[ContractError]:
    """Every resource of the snapshot is mapped or excluded, and nothing else is."""
    mapped = [item.resource for item in profile.resources]
    excluded = [item.resource for item in profile.excluded]
    yield from _repeated([*mapped, *excluded], ("resources",), "map or exclude a resource once")
    for name in sorted((known - {METADATA}) ^ {*mapped, *excluded}):
        yield problem(("resources", name), "coverage", "map or exclude each snapshot resource")
    called = {item.resource for item in profile.operations} - {METADATA}
    for name in sorted(called ^ set(mapped)):
        yield problem(("operations", name), "coverage", "map the resource of each operation")


def _resource_problems(
    profile: InventreeProfile, resource: ResourceMapping, operations: Operations
) -> Iterator[ContractError]:
    path: Location = ("resources", resource.resource)
    listing = operations.get((resource.resource, LIST))
    mapped = profile.operation(resource.resource, LIST)
    if listing is None or mapped is None:
        yield problem(path, "operation", "map the list operation")
        return
    if resource.endpoint != listing.path:
        yield problem((*path, "endpoint"), "endpoint", "use the list path of the snapshot")
    yield from _explained(resource, set(mapped.fields), path)
    declared = _names(listing.fields)
    for item in resource.mappings:
        if item.declared != (item.native in declared):
            hint = "mark exactly the fields that the list schema does not declare"
            yield problem((*path, item.native), "declared", hint)
    yield from _cursor_problems(resource, listing, set(mapped.filters), path)
    yield from _subject_problems(resource, listing, path)
    yield from _write_problems(profile, resource, operations, path)
    if resource.binding == "metadata" and profile.operation(METADATA, UPDATE) is None:
        yield problem((*path, "binding"), "operation", "map the metadata operations")


def _explained(
    resource: ResourceMapping, listed: set[str], path: Location
) -> Iterator[ContractError]:
    """Every listed field has a mapping or a reason, and never both."""
    mapped = {item.native for item in resource.mappings if item.declared}
    unmapped = [name for item in resource.unmapped for name in item.native]
    subject = () if resource.subject is None else resource.subject.natives
    explained = [resource.key, *subject, *unmapped, *mapped, *resource.semantic]
    yield from _repeated(explained, path, "explain a field once")
    known = set(explained)
    # A semantic field that the list schema does not declare, such as supplier-part tags, is read
    # without being a listed field.
    extra = known - listed - set(resource.semantic)
    for name in sorted((listed - known) | extra):
        yield problem((*path, name), "coverage", "map each listed field or give a reason")


def _cursor_problems(
    resource: ResourceMapping, listing: ApiOperation, filters: set[str], path: Location
) -> Iterator[ContractError]:
    """A cursor field can be read, and the server can sort by it, newest first."""
    field = resource.cursor.field
    if field is None:
        return
    orders = {value for item in listing.filters if item.name == ORDERING for value in item.enum}
    if field not in _names(listing.fields) or f"-{field}" not in orders or ORDERING not in filters:
        yield problem((*path, "cursor"), "cursor", "use a listed field that the server orders by")


def _subject_problems(
    resource: ResourceMapping, listing: ApiOperation, path: Location
) -> Iterator[ContractError]:
    if resource.subject is None or resource.subject.type_native is None:
        return
    field = next((i for i in listing.fields if i.name == resource.subject.type_native), None)
    if field is None or not set(resource.subject.types.values()) <= set(field.enum):
        yield problem((*path, "subject"), "enum", "use the type values of the snapshot")


def _write_problems(
    profile: InventreeProfile, resource: ResourceMapping, operations: Operations, path: Location
) -> Iterator[ContractError]:
    """The write calls carry the fields that KN owns, and no field of the counterpart."""
    owned = {item.native for item in resource.fields if item.owner == "kn"}
    watched = {item.native for item in resource.mappings if not item.declared}
    once = {name for item in resource.unmapped if item.on_create for name in item.native}
    if resource.subject is not None:
        once |= set(resource.subject.natives)
    for name, capable, sent in (
        (CREATE, resource.capabilities.create, owned | once),
        (UPDATE, resource.capabilities.update, owned),
    ):
        mapped = profile.operation(resource.resource, name)
        place = (*path, "capabilities", name)
        if capable != (mapped is not None):
            yield problem(place, "operation", "map the operation of each capability, and no other")
        if mapped is None:
            continue
        for field in sorted(set(mapped.fields) - {resource.key} - watched ^ sent):
            yield problem((*place, field), "ownership", "write exactly the fields that KN owns")
        known = operations.get((resource.resource, name))
        yield from _refused_fields(() if known is None else known.fields, sent, place)


def _refused_fields(
    fields: Iterable[ApiField], sent: set[str], path: Location
) -> Iterator[ContractError]:
    """The server accepts each field, and a create call leaves out no required one."""
    for field in fields:
        if field.read_only and field.name in sent:
            yield problem((*path, field.name), "read_only", "do not write a read-only field")
        if field.required_on_create and field.name not in sent:
            yield problem((*path, field.name), "required", "send each field that a create needs")


def _names(fields: Iterable[ApiField]) -> set[str]:
    return {field.name for field in fields}


def _unknown(names: Iterable[str], known: set[str], path: Location) -> Iterator[ContractError]:
    for name in names:
        if name not in known:
            yield problem((*path, name), "reference", "use a name of the snapshot operation")


def _repeated(names: Iterable[object], path: Location, hint: str) -> Iterator[ContractError]:
    for name, count in Counter(names).items():
        if count > 1:
            parts = name if isinstance(name, tuple) else (name,)
            yield problem((*path, *map(str, parts)), "duplicate", hint)
