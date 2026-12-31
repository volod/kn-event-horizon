"""Group the permitted values of a plan by the counterpart object that holds them."""

from kn.interchange.inventree.export.choose import PARAMETER, Candidate
from kn.interchange.inventree.export.model import ORDER
from kn.interchange.inventree.export.parameters import TEMPLATE, parameter_group
from kn.interchange.inventree.export.shapes import Group


def groups_of(chosen: tuple[Candidate, ...]) -> tuple[Group, ...]:
    """One group for each object and series, in the order in which apply writes them."""
    grouped: dict[tuple[str, str, str], list[Candidate]] = {}
    for item in chosen:
        resource = PARAMETER if item.resource == TEMPLATE else item.resource
        grouped.setdefault((resource, item.kn_id, item.series), []).append(item)
    groups = [
        parameter_group(items)
        if resource == PARAMETER
        else Group(
            resource,
            items[0].class_id,
            kn_id,
            series,
            tuple(sorted(items, key=lambda item: (item.field_id, item.native))),
            items[0].subject_resource,
        )
        for (resource, kn_id, series), items in grouped.items()
    ]
    return tuple(sorted(groups, key=lambda item: order_key(item.resource, item.kn_id, item.series)))


def order_key(resource: str, kn_id: str, series: str) -> tuple[int, str, str, str]:
    rank = ORDER.index(resource) if resource in ORDER else len(ORDER)
    return (rank, kn_id, series, resource)
