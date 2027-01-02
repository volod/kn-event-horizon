"""The role flags of a company, and the parts that need them.

InvenTree refuses a part whose company does not have the flag of its role. A part that a plan writes
therefore gives its company the flag, whatever the roles in KN say. A flag that InvenTree once had
and no longer has was removed by the owner: it is a conflict, and the parts that need it are blocked.
Each flag is decided on its own. All flags of a company are one field, so one write names each flag
that KN has set. The next import then reads none of them as a role that the owner stated.
"""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field

from kn.interchange.inventree.export.choose import NATIVE, Candidate
from kn.interchange.inventree.export.compare import Compared, settled
from kn.interchange.inventree.export.model import (
    NO_ROLE,
    FieldChange,
    ObjectChange,
    PlanConflict,
)
from kn.interchange.inventree.export.shapes import Group, Remote, members
from kn.interchange.inventree.mapping import FieldMapping
from kn.interchange.inventree.profiles import InventreeProfile
from kn.semantic.classification import classification_field

COMPANY = "company"
ROLE = classification_field("core.organization_roles.scheme")
# The reference to a company, and the flag without which InvenTree does not find that company.
_FLAGS = {"part.manufacturer": "is_manufacturer", "offer.supplier": "is_supplier"}

type Needs = dict[str, set[object]]


def role_flags(adapter: InventreeProfile) -> tuple[FieldMapping, ...]:
    mapping = adapter.resource(COMPANY)
    fields = () if mapping is None else mapping.fields
    return tuple(item for item in fields if item.field_id == ROLE and item.values)


def needed_role(adapter: InventreeProfile, reference: str) -> object | None:
    """The role that a company needs before the field `reference` may name it."""
    native = _FLAGS.get(reference)
    return next((item.values[0] for item in role_flags(adapter) if item.native == native), None)


def named_companies(adapter: InventreeProfile, item: ObjectChange) -> tuple[tuple[str, str], ...]:
    """The reference field and the KN ID of each company that this write names."""
    mapping = adapter.resource(item.resource)
    fields = () if mapping is None else mapping.fields
    natives = {row.native: row.field_id for row in fields if row.field_id in _FLAGS}
    if item.action == "create":
        named = ((natives.get(name), value) for name, value in item.wire.items())
        return tuple(
            (field_id, str(value["kn_id"]))
            for field_id, value in named
            if field_id is not None and isinstance(value, dict)
        )
    return tuple((row.field_id, str(row.after)) for row in item.fields if row.field_id in _FLAGS)


def checked_companies(adapter: InventreeProfile, objects: Iterable[ObjectChange]) -> int:
    """How many existing companies apply reads once, before it writes their first part."""
    planned = tuple(objects)
    new = {item.kn_id for item in planned if (item.resource, item.action) == (COMPANY, "create")}
    named = {kn_id for item in planned for _, kn_id in named_companies(adapter, item)}
    return len(named - new)


def linked_roles(
    adapter: InventreeProfile, remotes: Iterable[Remote]
) -> dict[str, frozenset[object]]:
    """The roles that a company once had, by its key: InvenTree let a part name it."""
    found: Needs = {}
    for remote in remotes:
        for field_id, link in remote.links.items():
            role = needed_role(adapter, field_id)
            if role is not None:
                found.setdefault(link.key, set()).add(role)
    return {key: frozenset(roles) for key, roles in found.items()}


@dataclass(slots=True)
class Roles:
    """The flags of the companies while a plan is built.

    `needed` holds the roles that the parts asked for the last time that the plan was built. It is None
    the first time, which supposes every flag. `asked` collects the roles of this time.
    """

    adapter: InventreeProfile
    # False when the instance profile gives the field to the counterpart.
    owned: bool
    former: Mapping[str, frozenset[object]]
    imported: Mapping[str, frozenset[str]]
    held: Needs
    needed: Needs | None = None
    asked: Needs = field(default_factory=dict)

    def refused(self, reference: str, company: str) -> str | None:
        """Why the company cannot be named in this field, or none. Ask only for a part to write."""
        role = needed_role(self.adapter, reference)
        if role is None:
            return None
        self.asked.setdefault(company, set()).add(role)
        if self.needed is None or role in self.held.get(company, ()):
            return None
        return NO_ROLE + reference

    def missing(self) -> tuple[str, ...]:
        """The companies that lack a role which a part needs and KN may set."""
        if not self.owned or self.needed is None:
            return ()
        return tuple(
            kn_id for kn_id, roles in self.needed.items() if roles - self.held.get(kn_id, set())
        )

    def created(self, kn_id: str, stated: tuple[Candidate, ...]) -> tuple[FieldChange, ...]:
        """The roles of a new company."""
        roles = {item.value for item in stated} | self._needed(kn_id)
        self._hold(kn_id, roles)
        return (self._write(roles, None),) if roles else ()

    def compared(
        self,
        group: Group,
        remote: Remote,
        key: str,
        stated: tuple[Candidate, ...],
        compared: Compared,
    ) -> tuple[tuple[FieldChange, ...], tuple[PlanConflict, ...]]:
        """The write and the conflicts of the flags that an existing company lacks."""
        target = (COMPANY, key, ROLE)
        sent = compared.last_writes.get(target, ())
        current = remote.values.get(ROLE)
        held = set(members(current))
        roles: set[object] = set()
        conflicts: list[PlanConflict] = []
        decision: str | None = None
        by_role = {item.value: item for item in stated}
        for role in self._ordered({*by_role, *self._needed(group.kn_id)} - held):
            item = by_role.get(role) or self._candidate(group, role)
            removed = self._removed(item, remote.key, compared)
            if not removed and not (sent and role in by_role):
                # Nothing says that InvenTree had this flag, so it is an empty field to fill in.
                roles.add(role)
                continue
            found = settled(group, key, item, current, compared, removed=removed)
            if isinstance(found, FieldChange):
                roles.add(role)
                decision = decision or found.decision
            elif isinstance(found, PlanConflict):
                conflicts.append(found)
        self._hold(group.kn_id, held | roles)
        if not roles:
            return (), tuple(conflicts)
        written = {value for write in sent for value in members(write.value)}
        written |= compared.history.landed.get(target, frozenset())
        receipt = compared.history.receipts.get(target)
        change = self._write(roles | (held & written), current, receipt, decision)
        return (change,), tuple(conflicts)

    def _removed(self, item: Candidate, key: str, compared: Compared) -> bool:
        """InvenTree had the flag: KN set it, an import read it, or a part still names the company."""
        return (
            item.value in compared.history.landed.get((COMPANY, key, ROLE), ())
            or item.value in self.imported.get(item.kn_id, ())
            or item.value in self.former.get(key, ())
            or (item.source_id is not None and item.source_id == compared.source)
        )

    def _needed(self, kn_id: str) -> set[object]:
        return set() if not self.owned or self.needed is None else self.needed.get(kn_id, set())

    def _hold(self, kn_id: str, roles: set[object]) -> None:
        self.held[kn_id] = roles

    def _ordered(self, roles: set[object]) -> list[object]:
        return [item.values[0] for item in role_flags(self.adapter) if item.values[0] in roles]

    def _native(self, roles: set[object]) -> str:
        flags = role_flags(self.adapter)
        return ", ".join(item.native for item in flags if item.values[0] in roles)

    def _candidate(self, group: Group, role: object) -> Candidate:
        """A role that only a part of the plan states."""
        return Candidate(
            COMPANY,
            group.class_id,
            group.kn_id,
            "",
            ROLE,
            self._native({role}),
            role,
            None,
            NATIVE,
            "owner_private",
            None,
            "",
            group.kn_id,
            None,
        )

    def _write(
        self,
        roles: set[object],
        before: object,
        receipt: str | None = None,
        decision: str | None = None,
    ) -> FieldChange:
        ordered = self._ordered(roles)
        after = ordered[0] if len(ordered) == 1 else ordered
        native = self._native(roles)
        return FieldChange(ROLE, native, "kn", before, after, None, NATIVE, receipt, decision)
