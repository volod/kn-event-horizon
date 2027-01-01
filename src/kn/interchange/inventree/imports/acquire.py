"""Read the allowlisted resources of one instance, and nothing else.

A full listing is accepted only when every page reports the same count and the pages hold that many
different objects, because the server pages by offset and most lists have no stable order. An
object that KN bound earlier and that a full listing lacks is asked for by its key, so a listing
error can never mark a binding as missing.
"""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from datetime import datetime
from zoneinfo import ZoneInfo

from kn.interchange.inventree.imports.digests import has_changed
from kn.interchange.inventree.imports.pages import Native, ObjectKey, item_key, parse
from kn.interchange.inventree.imports.rotation import Rotation, Turn
from kn.interchange.inventree.imports.scope import PARAMETER, TEMPLATE, Listed, in_scope
from kn.interchange.inventree.imports.times import Clock
from kn.interchange.inventree.mapping import ResourceMapping
from kn.interchange.inventree.profile_checks import ORDERING
from kn.interchange.inventree.profiles import InventreeProfile
from kn.interchange.inventree.session import Connection, InstanceError, Reply

METADATA_PATH = "/api/metadata/{model}/{key}/"
# A list that keeps changing while it is read ends the run.
LIST_ATTEMPTS = 3
_ABSENT = 404


@dataclass(frozen=True, slots=True)
class Listing:
    """The pages of one resource. Only a complete listing shows which objects are gone."""

    resource: str
    replies: tuple[Reply, ...]
    items: Mapping[str, Native]
    complete: bool
    since: datetime | None = None


@dataclass(slots=True)
class Acquired:
    listings: list[Listing] = field(default_factory=list)
    # Answers about single objects: the metadata of an unbound one, and a bound one that a full
    # listing lacks.
    metadata: dict[ObjectKey, Reply] = field(default_factory=dict)
    lookups: dict[ObjectKey, Reply] = field(default_factory=dict)
    # The metadata of the bound objects whose turn it was.
    turned: dict[ObjectKey, Reply] = field(default_factory=dict)
    turn: Turn = field(default_factory=lambda: Turn(0, 0))


@dataclass(frozen=True, slots=True)
class Request:
    """What one run reads."""

    adapter: InventreeProfile
    resources: tuple[str, ...]
    page_size: int
    # The active bindings of the ledger: counterpart keys by resource.
    bound: Mapping[str, frozenset[str]]
    # Where each update cursor starts. A resource without an entry is listed in full.
    since: Mapping[str, datetime]
    # The time zone of the server, which its times do not state.
    zone: ZoneInfo
    rotation: Rotation
    # The bound observations with a field that KN wrote into their metadata, by resource.
    detailed: Mapping[str, frozenset[str]] = field(default_factory=dict)
    # The digests of the templates that the last loaded import read, if anybody knows them.
    templates: Mapping[str, str] | None = None


def acquire(connection: Connection, request: Request) -> Acquired:
    """Every listing first, then the single objects that the listings leave open."""
    result = Acquired()
    for mapping in read_resources(request.adapter, request.resources):
        since = request.since.get(mapping.resource)
        if mapping.resource == PARAMETER and _renamed(request, result.listings):
            # A new name or unit changes what each parameter says, but not when it changed.
            since = None
        result.listings.append(_list(connection, mapping, request, since))
    listed = {listing.resource: listing.items for listing in result.listings}
    for listing in result.listings:
        mapping = _mapping(request.adapter, listing.resource)
        bound = request.bound.get(listing.resource, frozenset())
        for key in _unbound(mapping, listing, bound, listed):
            result.metadata[listing.resource, key] = _metadata(connection, mapping, key)
        for key in _sorted(bound - listing.items.keys()) if listing.complete else ():
            result.lookups[listing.resource, key] = _lookup(connection, mapping, key)
    _turn(connection, request, result)
    return result


def _renamed(request: Request, listings: Iterable[Listing]) -> bool:
    """Whether a template changed since the last loaded import. Its list comes before the parameters."""
    mapping = _mapping(request.adapter, TEMPLATE)
    return any(
        has_changed(mapping, listing.items, request.templates)
        for listing in listings
        if listing.resource == TEMPLATE
    )


def _turn(connection: Connection, request: Request, result: Acquired) -> None:
    """The metadata of the next bound objects that can hold a field there.

    Only an observation says what it describes. One that an update cursor left out is read as well.
    """
    bound: list[ObjectKey] = []
    unlisted: set[ObjectKey] = set()
    for listing in result.listings:
        mapping = _mapping(request.adapter, listing.resource)
        keys = [(listing.resource, key) for key in _with_fields(mapping, listing, request)]
        bound += keys
        if not is_bindable(mapping):
            unlisted |= {found for found in keys if found[1] not in listing.items}
    for resource, key in request.rotation.due(request.adapter, bound, unlisted):
        mapping = _mapping(request.adapter, resource)
        reply = result.turned[resource, key] = _metadata(connection, mapping, key)
        if (resource, key) in unlisted and reply.exchange.status != _ABSENT:
            result.lookups[resource, key] = _lookup(connection, mapping, key)
    result.turn = Turn(
        len(bound), len(result.turned), len(unlisted), len(unlisted & {*result.turned})
    )


def _with_fields(mapping: ResourceMapping, listing: Listing, request: Request) -> list[str]:
    """The keys of the bound objects of a listing that can hold a field in their metadata."""
    if not keeps_fields(mapping):
        return []
    kept = request.bound if is_bindable(mapping) else request.detailed
    # A complete listing lacks a key only when the lookup says whether the object is gone.
    return [
        key
        for key in kept.get(listing.resource, frozenset())
        if key in listing.items or not listing.complete
    ]


def _lookup(connection: Connection, mapping: ResourceMapping, key: str) -> Reply:
    return connection.get(f"{mapping.endpoint}{key}/", dict(mapping.query) or None, absent=True)


def _metadata(connection: Connection, mapping: ResourceMapping, key: str) -> Reply:
    return connection.get(METADATA_PATH.format(model=mapping.model, key=key), absent=True)


def _unbound(
    mapping: ResourceMapping, listing: Listing, bound: frozenset[str], listed: Listed
) -> list[str]:
    """The listed objects whose metadata can claim a binding that the ledger does not have."""
    if mapping.model is None or not is_bindable(mapping):
        return []
    return [
        key
        for key in _sorted(listing.items.keys() - bound)
        if in_scope(listing.resource, listing.items[key], listed)
    ]


def read_resources(
    adapter: InventreeProfile, allowed: Iterable[str]
) -> tuple[ResourceMapping, ...]:
    """The mapped resources that the instance's owner allows, in the adapter's order."""
    names = frozenset(allowed)
    return tuple(item for item in adapter.resources if item.resource in names)


def is_bindable(mapping: ResourceMapping) -> bool:
    """Objects, not the observations about them: a KN ID has one binding for each resource."""
    return mapping.binding != "none" and not any(
        name.endswith("_observation") for name in mapping.classes
    )


def keeps_fields(mapping: ResourceMapping) -> bool:
    """Whether KN writes fields into the metadata of this resource."""
    return bool(mapping.metadata)


def _mapping(adapter: InventreeProfile, resource: str) -> ResourceMapping:
    found = adapter.resource(resource)
    assert found is not None
    return found


def _sorted(keys: Iterable[str]) -> list[str]:
    return sorted(keys, key=int)


def _list(
    connection: Connection, mapping: ResourceMapping, request: Request, since: datetime | None
) -> Listing:
    for _ in range(LIST_ATTEMPTS):
        listing = _pages(connection, mapping, request, since)
        if listing is not None:
            return listing
    raise InstanceError("integrity_lost", f"the {mapping.resource} list changed while it was read")


def _pages(
    connection: Connection, mapping: ResourceMapping, request: Request, since: datetime | None
) -> Listing | None:
    """One pass over the pages, or None when they do not fit together."""
    cursor = None if since is None else mapping.cursor.field
    replies: list[Reply] = []
    items: dict[str, Native] = {}
    read, counts = 0, set[int]()
    ended = stopped = False
    while not ended and not stopped:
        query: dict[str, str | int] = {"limit": request.page_size, "offset": read, **mapping.query}
        if cursor is not None:
            query[ORDERING] = f"-{cursor}"
        reply = connection.get(mapping.endpoint, query)
        page = parse(reply.body)
        replies.append(reply)
        counts.add(page.count)
        read += len(page.items)
        for item in page.items:
            # A change during an incremental listing moves an object to a later page. The newest
            # reading comes first.
            items.setdefault(item_key(item), item)
        ended = page.last or not page.items
        stopped = not ended and _older(
            page.items[-1], cursor, since, Clock(request.zone, reply.fetched_at)
        )
    whole = ended and counts == {read} and len(items) == read
    if not whole and cursor is None:
        return None
    return Listing(mapping.resource, tuple(replies), items, whole, since)


def _older(item: Native, cursor: str | None, since: datetime | None, clock: Clock) -> bool:
    """Newest first: after this item no later change follows. A missing time sorts first, and an
    unclear one can be later than it looks, so neither ends the listing."""
    if cursor is None or since is None:
        return False
    stated = clock.time(item.get(cursor))
    return stated is not None and stated < since
