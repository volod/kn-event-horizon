"""The objects a plan groups, and the counterpart objects it compares them with."""

from dataclasses import dataclass

from kn.interchange.inventree.export.choose import Candidate


@dataclass(frozen=True, slots=True)
class Remote:
    """One counterpart object, with interchange values already translated."""

    resource: str
    key: str
    values: dict[str, object]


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


def rights(group: Group) -> str:
    """The rights of the first field. A synthesized object has none of its own."""
    return group.fields[0].rights if group.fields else "owner_private"
