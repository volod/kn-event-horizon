"""The objects a plan groups, and the counterpart objects it compares them with."""

from dataclasses import dataclass, field

from kn.interchange.inventree.export.choose import Candidate
from kn.interchange.ledger.keys import value_text
from kn.interchange.model import InterchangeContract
from kn.interchange.sync.echo import echoes


@dataclass(frozen=True, slots=True)
class Link:
    """The counterpart object that a reference names."""

    resource: str
    key: str

    def document(self) -> dict[str, str]:
        """What a plan shows for an object that is not bound, so it has no KN ID."""
        return {"key": self.key, "resource": self.resource}


@dataclass(frozen=True, slots=True)
class Remote:
    """One counterpart object, with interchange values already translated."""

    resource: str
    key: str
    values: dict[str, object]
    links: dict[str, Link] = field(default_factory=dict)
    # The object that a price break, a parameter or an attachment belongs to.
    subject: Link | None = None
    # The native fields that KN sets once, when it creates the object.
    once: dict[str, object] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class Group:
    """Permitted fields of one KN object on one resource and series."""

    resource: str
    class_id: str
    kn_id: str
    series: str
    fields: tuple[Candidate, ...]
    subject_resource: str
    template: str = ""
    template_fields: tuple[Candidate, ...] = ()


def members(value: object) -> tuple[object, ...]:
    """The values of a set field: several flags are a list, one flag is its value alone."""
    if value is None:
        return ()
    return tuple(value) if isinstance(value, list) else (value,)


def holds(
    contract: InterchangeContract,
    field_id: str,
    wanted: object,
    current: object,
    scale: int | None,
) -> bool:
    """The counterpart value is already KN's value, perhaps in another representation."""
    if current is None:
        return False
    if value_text(current) == value_text(wanted):
        return True
    spec = contract.fields_by_id.get(field_id)
    if isinstance(current, list) and (spec is None or spec.value_kind != "json"):
        # Several flags of one field are set. KN's value is one of them, or some of them.
        flags = (
            isinstance(wanted, list) and spec is not None and spec.value_kind in {"enum", "concept"}
        )
        return set(members(wanted)) <= set(current) if flags else wanted in current
    return echoes(
        wanted,
        current,
        value_kind=None if spec is None else spec.value_kind,
        unit=None if spec is None else spec.unit,
        scale=scale,
    )


def rights(group: Group) -> str:
    """The rights of the first field. A synthesized object has none of its own."""
    return group.fields[0].rights if group.fields else "owner_private"
