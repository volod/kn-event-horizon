"""The objects that InvenTree refused, and those that apply leaves out because they refer to one.

A plan cannot know every rule of an instance: its owner adds units, choices and plugins. HTTP 400 is
an answer about the values of one object, so apply leaves that object out and continues. What refers to
an object that is not there is left out too. So is a new parameter of a template whose change was
refused, because the template says what its value means. Any other object that InvenTree still has can
be named as before.
"""

import json
import re
from dataclasses import dataclass, field

from kn.interchange.inventree.export.model import ObjectChange
from kn.interchange.inventree.export.parameters import TEMPLATE
from kn.interchange.inventree.export.place import is_placed, object_key
from kn.interchange.inventree.export.unflagged import LeftObject
from kn.interchange.inventree.profiles import InventreeProfile

_FIELD = re.compile(r"[a-z][a-z0-9_]{0,63}", re.IGNORECASE)
# What the API calls an answer that is about no single field.
_NO_FIELD = frozenset({"detail", "error", "non_field_errors"})

type Key = tuple[str, str, str]


@dataclass(frozen=True, slots=True)
class RefusedObject:
    """An object that InvenTree refused to create or to change, and the native fields that it names."""

    resource: str
    kn_id: str
    series: str
    fields: tuple[str, ...]


@dataclass(slots=True)
class Refused:
    """What one apply leaves out. `keys` holds the counterpart keys of all placed objects."""

    adapter: InventreeProfile
    keys: dict[Key, str]
    objects: list[RefusedObject] = field(default_factory=list)
    waiting: list[LeftObject] = field(default_factory=list)
    _out: set[Key] = field(default_factory=set)

    def refuse(self, item: ObjectChange, fields: tuple[str, ...]) -> None:
        self.objects.append(RefusedObject(*object_key(item), fields))
        self._leave(item)

    def leaves(self, item: ObjectChange) -> bool:
        """Whether the object names one that is left out."""
        if self._out.isdisjoint(_references(self.adapter, item)):
            return False
        self.waiting.append(LeftObject(*object_key(item)))
        self._leave(item)
        return True

    def _leave(self, item: ObjectChange) -> None:
        if item.resource == TEMPLATE or not is_placed(item, self.keys):
            self._out.add(object_key(item))


def named_fields(answer: bytes) -> tuple[str, ...] | None:
    """The fields that a refusal names, never what it says about them.

    None when the answer is not one of the API, such as the page of a proxy."""
    try:
        found = json.loads(answer)
    except (ValueError, RecursionError):
        return None
    if isinstance(found, list):
        return ()
    if not isinstance(found, dict):
        return None
    return tuple(sorted(name for name in found if _FIELD.fullmatch(name) and name not in _NO_FIELD))


def _references(adapter: InventreeProfile, item: ObjectChange) -> set[Key]:
    """The objects that a create or an update names."""
    named = {
        (str(value["resource"]), str(value["kn_id"]), str(value["series"]))
        for value in item.wire.values()
        if isinstance(value, dict)
    }
    mapping = adapter.resource(item.resource)
    targets = {} if mapping is None else {row.field_id: row.reference for row in mapping.fields}
    for change in item.fields:
        target = targets.get(change.field_id)
        if target is not None:
            named.add((target, str(change.after), ""))
    return named
