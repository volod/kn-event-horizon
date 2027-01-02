"""A price break or a parameter of KN that its owner moved to another object, or to another template.

It holds the owner's statement about that object now, so a value of KN about the first one would be
wrong there. KN writes nothing to it, moves nothing back and creates no second one.
"""

from collections.abc import Callable, Iterable, Mapping

from kn.interchange.inventree.export.choose import PARAMETER
from kn.interchange.inventree.export.model import ObjectChange
from kn.interchange.inventree.export.parameters import FIELD
from kn.interchange.inventree.export.shapes import Link
from kn.interchange.ledger.model import Binding

MOVABLE = frozenset({"supplier_price_break", PARAMETER})


def is_moved(
    binding: Binding,
    subject: Link | None,
    links: Mapping[str, Link],
    owner: Callable[[Link], str | None],
) -> bool:
    """Whether an object stands elsewhere than KN put it. `owner` gives the KN ID of an object."""
    if binding.resource not in MOVABLE:
        return False
    template = links.get(FIELD)
    if template is not None and binding.template_key not in (None, template.key):
        return True
    return subject is not None and owner(subject) != binding.kn_id


def place_checks(objects: Iterable[ObjectChange]) -> int:
    """The requests by which apply sees that an object still stands where the plan found it."""
    return sum(
        len(item.fields) for item in objects if item.action == "update" and item.resource in MOVABLE
    )
