"""Declare a KN kind: an explicit recipe of stable field IDs, kept apart from its vectors.

kn-ontology owns the recipe language, the canonical bytes and the derivation. A recipe names every
identifying field. Nothing here reads a table, so a new or renamed column never changes a key.
"""

from dataclasses import dataclass
from typing import Final

from kn_ontology.contracts.key_registry import (
    Kind,
    Member,
    Negative,
    Positive,
    TimePolicy,
    Value,
)

OWNER: Final = "kn-event-horizon"
FIRST_CODE: Final = 0x200
LAST_CODE: Final = 0x3FF
KN_ID_PREFIX: Final = "kn:"
ARCHIVE_PREFIX: Final = "urn:uuid:"
# `NUMERIC(38,18)`, the widest number a KN column stores.
NUMBER_DIGITS: Final = 38
STAGED_FETCH: Final = "stagedfetch"

TEXT: Final = Value(type="string")
# A `BIGINT` column holds values that a JSON number does not keep exactly.
COUNT: Final = Value(type="large_integer")
NUMBER: Final = Value(type="decimal", digits=NUMBER_DIGITS)
FLAG: Final = Value(type="boolean")
INSTANT: Final = Value(type="microsecond")
DIGEST: Final = Value(type="digest")
KN_ID: Final = Value(type="opaque", prefix=KN_ID_PREFIX)
ARCHIVE_ID: Final = Value(type="archive", prefix=ARCHIVE_PREFIX)


def key(*labels: str) -> Value:
    """A reference to a content key of one of these kinds."""
    return Value(type="reference", accepts=labels)


# The two forms of a fetch reference. The `archive` type refuses every spelling, UUID version and
# variant but its own, so KN adds no check.
FETCH: Final = Value(
    type="union",
    members=(
        Member(name="archive", field_id="fetch.archive", value=ARCHIVE_ID),
        Member(name="staged", field_id="fetch.staged", value=key(STAGED_FETCH)),
    ),
)


def member(name: str, field_id: str, value: Value = TEXT) -> Member:
    return Member(name=name, field_id=field_id, value=value)


def optional(name: str, field_id: str, value: Value = TEXT) -> Member:
    """An absent and a null value are both omitted, so they give one key."""
    return Member(name=name, field_id=field_id, value=value, required=False)


@dataclass(frozen=True)
class Daily:
    """The identifying instant of an append-heavy kind, which selects the day-bucketed layout T."""

    member: str
    source: str
    # Ten million keys a day: about 3e-15 chance of a shared key that day, 1e-10 over a century.
    peak_per_day: int = 10_000_000

    def policy(self) -> TimePolicy:
        return TimePolicy(
            member=self.member,
            source=self.source,
            precision="microsecond",
            peak_per_day=self.peak_per_day,
            budget="n^2/2^95 a day; at most 1e-9 over the lifetime of the kind",
            append_heavy=True,
            immutable=True,
        )


@dataclass(frozen=True)
class Vectors:
    """Reviewed examples with their keys, and inputs that the recipe refuses."""

    positive: tuple[Positive, ...]
    negative: tuple[Negative, ...]


@dataclass(frozen=True)
class Recipe:
    """One KN kind. `table` is the `<contract>/<table>` whose rows it keys, when one stores them."""

    code: int
    label: str
    meaning: str
    members: tuple[Member, ...]
    daily: Daily | None = None
    table: str | None = None

    def kind(self, vectors: Vectors) -> Kind:
        """The registered kind with its reviewed conformance vectors."""
        return Kind(
            code=self.code,
            label=self.label,
            owner=OWNER,
            meaning=self.meaning,
            members=self.members,
            layout="T" if self.daily else "P",
            time=self.daily.policy() if self.daily else None,
            positive=vectors.positive,
            negative=vectors.negative,
        )
