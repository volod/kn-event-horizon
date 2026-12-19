"""Read the allowlisted resources of one instance, and nothing else.

A full listing is accepted only when every page reports the same count and the pages hold that many
different objects, because the server pages by offset and most lists have no stable order. An
object that KN bound earlier and that a full listing lacks is asked for by its key, so a listing
error can never mark a binding as missing.
"""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from datetime import datetime

from kn.interchange.inventree.imports.pages import Native, item_key, parse, updated_at
from kn.interchange.inventree.imports.scope import Listed, in_scope
from kn.interchange.inventree.mapping import ResourceMapping
from kn.interchange.inventree.profile_checks import ORDERING
from kn.interchange.inventree.profiles import InventreeProfile
from kn.interchange.inventree.session import Connection, InstanceError, Reply

METADATA_PATH = "/api/metadata/{model}/{key}/"
# A list that keeps changing while it is read ends the run.
LIST_ATTEMPTS = 3

type ObjectKey = tuple[str, str]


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


def acquire(connection: Connection, request: Request) -> Acquired:
    """Every listing first, then the single objects that the listings leave open."""
    result = Acquired()
    for mapping in read_resources(request.adapter, request.resources):
        since = request.since.get(mapping.resource)
        result.listings.append(_list(connection, mapping, request.page_size, since))
    listed = {listing.resource: listing.items for listing in result.listings}
    for listing in result.listings:
        mapping = _mapping(request.adapter, listing.resource)
        bound = request.bound.get(listing.resource, frozenset())
        for key in _unbound(mapping, listing, bound, listed):
            path = METADATA_PATH.format(model=mapping.model, key=key)
            result.metadata[listing.resource, key] = connection.get(path, absent=True)
        for key in _sorted(bound - listing.items.keys()) if listing.complete else ():
            path = f"{mapping.endpoint}{key}/"
            params = dict(mapping.query) or None
            reply = connection.get(path, params, absent=True)
            result.lookups[listing.resource, key] = reply
    return result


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


def _mapping(adapter: InventreeProfile, resource: str) -> ResourceMapping:
    found = adapter.resource(resource)
    assert found is not None
    return found


def _sorted(keys: Iterable[str]) -> list[str]:
    return sorted(keys, key=int)


def _list(
    connection: Connection, mapping: ResourceMapping, size: int, since: datetime | None
) -> Listing:
    for _ in range(LIST_ATTEMPTS):
        listing = _pages(connection, mapping, size, since)
        if listing is not None:
            return listing
    raise InstanceError("integrity_lost", f"the {mapping.resource} list changed while it was read")


def _pages(
    connection: Connection, mapping: ResourceMapping, size: int, since: datetime | None
) -> Listing | None:
    """One pass over the pages, or None when they do not fit together."""
    cursor = None if since is None else mapping.cursor.field
    replies: list[Reply] = []
    items: dict[str, Native] = {}
    read, counts = 0, set[int]()
    ended = stopped = False
    while not ended and not stopped:
        query: dict[str, str | int] = {"limit": size, "offset": read, **mapping.query}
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
        stopped = not ended and _older(page.items[-1], cursor, since)
    whole = ended and counts == {read} and len(items) == read
    if not whole and cursor is None:
        return None
    return Listing(mapping.resource, tuple(replies), items, whole, since)


def _older(item: Native, cursor: str | None, since: datetime | None) -> bool:
    """Newest first: after this item no later change follows. A missing time sorts first."""
    if cursor is None or since is None:
        return False
    stated = updated_at(item.get(cursor))
    return stated is not None and stated < since
