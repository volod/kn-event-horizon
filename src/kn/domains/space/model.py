"""Field and table shapes of the canonical space model."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any

from kn.domains.space.vocab import MISSING

# Derived columns of a row from its stated ones; a `ValueError` refuses the row.
type Derive = Callable[[Mapping[str, Any]], Mapping[str, Any]]


@dataclass(frozen=True)
class Field:
    name: str
    logical: str = "string"
    required: bool = False
    pk: bool = False
    enum: tuple[str, ...] | None = None
    policy: str | None = None
    unit: tuple[str, str, str, str] | None = None
    spatial: str | None = None
    partial_date: bool = False
    description: str = ""


@dataclass(frozen=True)
class Table:
    name: str
    description: str
    fields: tuple[Field, ...]
    kind: str
    entity_class: str | None = None
    match_profile: str | None = None
    identity_fields: tuple[str, ...] = ()
    presence: tuple[tuple[str, str, tuple[str, ...]], ...] = ()
    # Never unique: two records, two sources or a merge can state one grain, and both rows stay.
    indexes: tuple[tuple[str, tuple[str, ...]], ...] = ()
    derive: Derive | None = None
    # A value and the columns that say what it means. They come from a record that states the value.
    qualified: tuple[tuple[str, tuple[str, ...]], ...] = ()
    # The object table whose objects have the rows of a set table.
    owner: str | None = None


def _f(
    name: str,
    logical: str = "string",
    *,
    required: bool = False,
    pk: bool = False,
    enum: tuple[str, ...] | None = None,
    policy: str | None = None,
    unit: tuple[str, str, str, str] | None = None,
    spatial: str | None = None,
    partial_date: bool = False,
    description: str = "",
) -> Field:
    return Field(
        name,
        logical,
        required or pk,
        pk,
        enum,
        policy,
        unit,
        spatial,
        partial_date,
        description or name,
    )


def _proj(*fields: Field) -> tuple[Field, ...]:
    return (
        _f("kn_id", required=True, pk=True, description="KN ID of the object"),
        *fields,
        _f("projected_at", "timestamp", required=True, description="UTC knowledge time"),
        _f("fact_digest", required=True, description="SHA-256 of selected fact versions"),
    )


def _set(*fields: Field) -> tuple[Field, ...]:
    return (
        _f("kn_id", required=True, pk=True, description="KN ID of the object"),
        *fields,
        _f("projected_at", "timestamp", required=True, description="UTC knowledge time"),
        _f("fact_digest", required=True, description="SHA-256 of selected fact versions"),
    )


def _obs(key: str, *fields: Field) -> tuple[Field, ...]:
    return (
        _f(key, required=True, pk=True),
        *fields,
        _f("claim_id", description="Opening claim; engines check the KN claim key"),
        _f("missing_reason", enum=MISSING, description="Unknown is never stored as zero"),
        _f("source_id", required=True),
        _f("source_version_id", required=True),
        _f("evidence_id", required=True),
        _f("assertion_type", required=True, enum=("declared", "observed", "derived", "reported")),
        _f("observed_at", "timestamp", required=True),
        _f("recorded_at", "timestamp", required=True),
    )


MASS = ("kg", "kg", "mass", "identity")
LENGTH = ("m", "m", "length", "identity")
FREQ = ("Hz", "Hz", "frequency", "identity")
POWER = ("W", "W", "power", "identity")
ANGLE = ("deg", "deg", "angle", "identity")
TIME = ("s", "s", "time", "identity")
