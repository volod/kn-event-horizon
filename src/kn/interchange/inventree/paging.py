"""Read one list of InvenTree so that no change between two pages hides an object.

The server pages by offset. An object that is deleted from the pages already read moves every later
one forward, so the next page skips one. A create beside it keeps the count, so a list that is read to
its end starts each page with the last object of the page before it. Another object in that place means
that the list has moved, and it is read again.

A list that starts with the newest change puts a new object first, where it makes up for the deleted
one. There only a lower count hides an object. Objects with equal times can change places, so their
place says nothing.
"""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass

from kn.interchange.inventree.imports.pages import ListPage, Native, item_key, parse
from kn.interchange.inventree.session import Connection, InstanceError, Reply

# A list that keeps changing while it is read ends the run.
LIST_ATTEMPTS = 3

# Whether the listing can end after an answer, which ends with this object.
type Enough = Callable[[Native, Reply], bool]


@dataclass(frozen=True, slots=True)
class Pages:
    """The pages of one pass, and the first reading of each object."""

    replies: tuple[Reply, ...]
    items: Mapping[str, Native]
    # Every page counted as many objects as the pages hold.
    whole: bool


def read_list(
    connection: Connection,
    name: str,
    endpoint: str,
    size: int,
    query: Mapping[str, str | int] | None = None,
    enough: Enough | None = None,
) -> Pages:
    """The pages of a list. Without `enough` it is read to its end, and only a whole one counts.

    With it the query puts the newest change first.
    """
    for _ in range(LIST_ATTEMPTS):
        found = _pass(connection, endpoint, size, query or {}, enough)
        if found is not None and (found.whole or enough is not None):
            return found
    raise InstanceError("integrity_lost", f"the {name} list changed while it was read")


def _pass(
    connection: Connection,
    endpoint: str,
    size: int,
    query: Mapping[str, str | int],
    enough: Enough | None,
) -> Pages | None:
    """One pass over the pages, or none when a later page skipped an object."""
    replies: list[Reply] = []
    items: dict[str, Native] = {}
    counts: list[int] = []
    read = repeated = 0
    ended = stopped = False
    while not ended and not stopped:
        asked = {"limit": size + repeated, "offset": read - repeated, **query}
        reply = connection.get(endpoint, asked)
        page = parse(reply.body)
        if _hides(page, items, counts, repeated):
            return None
        replies.append(reply)
        counts.append(page.count)
        for item in page.items:
            # A change can move an object to a later page. The newest reading comes first.
            items.setdefault(item_key(item), item)
        ended = page.last or len(page.items) <= repeated
        stopped = not ended and enough is not None and enough(page.items[-1], reply)
        read += len(page.items) - repeated
        repeated = 1 if enough is None else 0
    return Pages(tuple(replies), items, ended and set(counts) == {len(items)})


def _hides(
    page: ListPage, items: Mapping[str, Native], counts: Sequence[int], repeated: int
) -> bool:
    """Whether the list moved before this page, so that an object is missing between it and the last."""
    if repeated:
        return not page.items or item_key(page.items[0]) not in items
    return bool(counts) and page.count < counts[-1]
