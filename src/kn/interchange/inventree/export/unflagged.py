"""The parts that apply leaves out, because their company lost its role after the plan was made.

InvenTree refuses such a part, and a refusal would end the apply. Apply therefore reads the flags of a
company that already existed once, right before it writes the first part that names it.
"""

import json
from dataclasses import dataclass, field

from kn.interchange.inventree.export.model import ObjectChange
from kn.interchange.inventree.export.place import Placed, Writer, is_placed, object_key
from kn.interchange.inventree.export.roles import COMPANY, ROLE, named_companies, needed_role
from kn.interchange.inventree.export.shapes import members
from kn.interchange.inventree.export.stale import ChangedField
from kn.interchange.inventree.profiles import InventreeProfile


@dataclass(frozen=True, slots=True)
class LeftObject:
    """An object that apply did not create. It names no value."""

    resource: str
    kn_id: str
    series: str


@dataclass(slots=True)
class Unflagged:
    """What one apply leaves out. `keys` holds the counterpart keys of all placed objects."""

    writer: Writer
    adapter: InventreeProfile
    keys: dict[tuple[str, str, str], str]
    left: list[LeftObject] = field(default_factory=list)
    # The role of a company that the owner removed.
    changed: list[ChangedField] = field(default_factory=list)
    _left: set[tuple[str, str, str]] = field(default_factory=set)
    _roles: dict[str, tuple[object, ...]] = field(default_factory=dict)
    # This apply has created these companies with the flags of its plan.
    _new: set[str] = field(default_factory=set)

    def placed(self, item: ObjectChange, placed: Placed) -> None:
        if item.resource == COMPANY and placed.created:
            self._new.add(item.kn_id)

    def leaves(self, item: ObjectChange) -> bool:
        """Whether a new object cannot be created: its company or its parent is not there for it."""
        if item.action != "create" or is_placed(item, self.keys):
            return False
        if not self._waits(item) and not any(
            self.lost(reference, kn_id) for reference, kn_id in named_companies(self.adapter, item)
        ):
            return False
        self._left.add(object_key(item))
        self.left.append(LeftObject(item.resource, item.kn_id, item.series))
        return True

    def lost(self, reference: str, kn_id: object) -> bool:
        """Whether the company that this field is to name lacks the role that InvenTree asks for."""
        role = needed_role(self.adapter, reference)
        company = str(kn_id)
        key = self.keys.get((COMPANY, company, ""))
        if role is None or key is None or company in self._new:
            return False
        if company not in self._roles:
            text = self.writer.current(COMPANY, key, ROLE, "")
            self._roles[company] = members(json.loads(text))
        if role in self._roles[company]:
            return False
        found = ChangedField(COMPANY, key, company, "", ROLE)
        if found not in self.changed:
            self.changed.append(found)
        return True

    def _waits(self, item: ObjectChange) -> bool:
        """Whether the new object names one that this apply left out."""
        return any(
            (str(value["resource"]), str(value["kn_id"]), str(value["series"])) in self._left
            for value in item.wire.values()
            if isinstance(value, dict)
        )
