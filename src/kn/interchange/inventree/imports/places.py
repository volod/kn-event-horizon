"""Where a price or a parameter stands: the object that it describes, and the template that names it.

KN knows where it put each one from the binding as of the import, so a rebuild decides the same. An
owner who moved one has stated it, although each value is still KN's. A merge or a split that gave
another KN ID to the object moves nothing.

What an observation stated in earlier imports stands at its earlier place. When it stands elsewhere
now, nothing of it stays there.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from kn.evidence.values import TextValue
from kn.identity.model import Link, SourceKey
from kn.identity.state import State
from kn.identity.tracking.delivery import SetItem
from kn.identity.tracking.slots import REMOVED, baseline
from kn.interchange.inventree.imports.batch import Item
from kn.interchange.inventree.imports.identify import Resolved
from kn.interchange.inventree.imports.matched import delivered
from kn.interchange.inventree.imports.pages import ObjectKey
from kn.interchange.ledger.model import Binding

NAME = "parameter.native_name"
PARAMETER_CONDITION = "parameter"
TEMPLATE_NATIVE = "template"


@dataclass(frozen=True, slots=True)
class Earlier:
    """What an observation stated before this import."""

    # Every field that it ever stated, and those that still have a value.
    fields: tuple[str, ...]
    live: frozenset[str]
    parent: SourceKey | None
    # The member keys of its current names.
    names: frozenset[str | None]


@dataclass(frozen=True, slots=True)
class Places:
    """The places of one import's observations. `bindings` are those that KN had made by then."""

    bindings: Mapping[ObjectKey, Sequence[Binding]]
    state: State
    before: int | None

    def is_moved(self, item: Item, subject: Resolved) -> bool:
        """Whether an observation of KN stands elsewhere than KN put it."""
        held = self.bindings.get((item.resource, item.key))
        if not held:
            return False
        placed = held[-1]
        template = placed.template_key
        if template is not None and str(item.native.get(TEMPLATE_NATIVE)) != template:
            return True
        return not (self._stands_for(placed, subject) or self._is_original(placed, subject.record))

    def _stands_for(self, placed: Binding, subject: Resolved) -> bool:
        """Whether the KN object is the one that KN chose, or what became of it."""
        if placed.kn_id not in self.state.objects:
            return False
        return subject.kn_id in self.state.resolve(placed.kn_id, self.before)

    def _is_original(self, placed: Binding, record: SourceKey) -> bool:
        """Whether the InvenTree object is the one that stood for the KN object at that time."""
        resource, _, key = record.key.partition(":")
        return any(
            row.kn_id == placed.kn_id
            and row.bound_at <= placed.bound_at
            and (row.ended_at is None or row.ended_at > placed.bound_at)
            for row in self.bindings.get((resource, key), ())
        )

    def earlier(self, record: SourceKey, item: Item) -> Earlier:
        """What a record stated before the capture of `item`, also when a load repeats it."""
        own = delivered(self.state, record, item.capture)
        history = baseline(self.state, record, self.before if own is None else own)
        live = {
            (field_id, key)
            for field_id in history.slots
            for key, claim in history.latest(field_id).items()
            if claim.digest != REMOVED
            and self.state.versions[claim.version_id].holds(field_id, key)
        }
        parent = None
        if history.timeline:
            link_id = history.timeline[-1].version.parent_link_id
            link = None if link_id is None else self.state.holdings[link_id].event.payload
            parent = link.record if isinstance(link, Link) else None
        return Earlier(
            tuple(sorted(history.slots)),
            frozenset(field_id for field_id, _ in live),
            parent,
            frozenset(key for field_id, key in live if field_id == NAME),
        )

    def has_left(self, record: SourceKey, item: Item, subject: Resolved, name: str = "") -> bool:
        """Whether claims of an observation stand for another object or under another name."""
        found = self.earlier(record, item)
        if not found.live:
            return False
        renamed = bool(name and found.names) and name_key(name) not in found.names
        return renamed or (found.parent is not None and found.parent != subject.record)


def name_key(name: str) -> str:
    """The set member that a parameter of this name states for it."""
    value = TextValue(text=name, language="und")
    return SetItem(value=value, locator="/", conditions={PARAMETER_CONDITION: name}).item_key
