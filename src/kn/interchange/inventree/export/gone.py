"""Observations and templates that the owner deleted in InvenTree.

An import ends the binding of every other object that is gone. It has no request that tells it so for
these, and the plan and its apply settle them: the plan names the gone object that a create replaces,
and apply ends its binding (`place`). An object that is deleted after the plan was made is left out.
"""

from dataclasses import dataclass, field

from kn.interchange.inventree.export.model import ObjectChange
from kn.interchange.inventree.export.parameters import TEMPLATE
from kn.interchange.inventree.export.place import Placed, Writer, is_placed, object_key
from kn.interchange.inventree.export.unflagged import LeftObject

REPLACED = frozenset({"supplier_price_break", "parameter", TEMPLATE})


@dataclass(slots=True)
class Gone:
    """What one apply leaves out. `keys` holds the counterpart keys of all placed objects."""

    writer: Writer
    keys: dict[tuple[str, str, str], str]
    left: list[LeftObject] = field(default_factory=list)
    # Whether each template that a new parameter names is there, by its counterpart key.
    _templates: dict[str, bool] = field(default_factory=dict)

    def placed(self, item: ObjectChange, placed: Placed) -> None:
        if item.resource == TEMPLATE and placed.created:
            self._templates[placed.binding.counterpart_key] = True

    def leaves(self, item: ObjectChange) -> bool:
        """Whether a new parameter cannot be created, because its template was deleted."""
        template = template_of(item)
        if template is None or is_placed(item, self.keys):
            return False
        key = self.keys.get(template)
        if key is None:
            return False
        if key not in self._templates:
            self._templates[key] = self.writer.exists(TEMPLATE, key)
        if self._templates[key]:
            return False
        self.leave(item)
        return True

    def leave(self, item: ObjectChange) -> None:
        self.left.append(LeftObject(*object_key(item)))


def template_of(item: ObjectChange) -> tuple[str, str, str] | None:
    """The template that a new parameter names."""
    named = item.wire.get("template") if item.action == "create" else None
    if not isinstance(named, dict):
        return None
    return (str(named["resource"]), str(named["kn_id"]), str(named["series"]))


def checks(objects: tuple[ObjectChange, ...]) -> int:
    """The requests that apply adds: is the replaced object gone, does another one stand in its place,
    and is each template there that a new parameter names and the plan does not create."""
    created = {object_key(item) for item in objects if item.action == "create"}
    replacing = sum(
        item.action == "create" and item.counterpart_key is not None for item in objects
    )
    named = {template for item in objects if (template := template_of(item)) is not None}
    return 2 * replacing + len(named - created)
