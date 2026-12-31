"""The one rule by which a value, an identity attribute or an identifier may leave KN.

Whatever a package or a plan states cites a claim. The audience must have the right to its source, and
a withdrawn claim is not there to cite.
"""

from collections.abc import Collection, Iterable
from dataclasses import dataclass
from typing import Any, Protocol

from kn.evidence.ranking import Audience


class Sourced(Protocol):
    @property
    def rights(self) -> str | None: ...

    @property
    def source_id(self) -> str | None: ...


def permitted(item: Sourced, audience: Audience) -> bool:
    """A missing rights token is kept only for an audience without a rights list."""
    if item.rights is None:
        return audience.rights is None
    return audience.permits(item.rights, item.source_id)


@dataclass(frozen=True, slots=True)
class Cited:
    """A stored claim whose capture stated an attribute or an identifier."""

    claim_key: str
    rights: str | None
    source_id: str | None


@dataclass(frozen=True, slots=True)
class Stated:
    """One identity attribute or identifier in wire form, and every claim that can stand for it."""

    value: dict[str, Any]
    cited: tuple[Cited, ...]
    # False when it was recorded for another object, whose merge or split gave it to this one.
    own: bool = True

    def claim(self, audience: Audience) -> str | None:
        """The first claim that the audience may read."""
        return next((item.claim_key for item in self.cited if permitted(item, audience)), None)


@dataclass(frozen=True, slots=True)
class Shown:
    """An attribute or identifier that the audience may read, and the claim behind it."""

    value: dict[str, Any]
    claim_key: str


def readable_attributes(
    stated: Iterable[Stated], blocking_keys: Collection[tuple[str, ...]], audience: Audience
) -> dict[str, Shown]:
    """The last readable statement of each field: those of the object itself, else those it took over.

    The two are never mixed, because together they could name an object that does not exist.
    """
    own: dict[str, Shown] = {}
    taken: dict[str, Shown] = {}
    for item in stated:
        claim = item.claim(audience)
        if claim is not None:
            (own if item.own else taken)[item.value["field_id"]] = Shown(item.value, claim)
    if not is_complete(own, blocking_keys) and is_complete(taken, blocking_keys):
        return taken
    return own or taken


def readable_identifiers(stated: Iterable[Stated], audience: Audience) -> list[dict[str, Any]]:
    """The readable identifiers of the object itself, else those that it took over.

    Two objects can bring the same identifier into a merge. The later statement stands.
    """
    readable = [item for item in stated if item.claim(audience) is not None]
    chosen = [item for item in readable if item.own] or readable
    latest = {(item.value["namespace"], item.value["native_id"]): item.value for item in chosen}
    return list(latest.values())


def is_complete(fields: Collection[str], blocking_keys: Collection[tuple[str, ...]]) -> bool:
    return any(all(name in fields for name in key) for key in blocking_keys)
