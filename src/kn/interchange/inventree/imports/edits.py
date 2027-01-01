"""Decide whether a price break or a parameter says what KN wrote, or something of its owner.

Such an observation is one reading: a value with its conditions, its unit and its details. An owner who
changed one part of it stated all of it, so the parts that still equal KN's last write are claims as
well. When every part is KN's again, the reading of the owner ends.

The name and the unit of a parameter are in its template, which each import lists. Its details are in its
metadata, which an import reads only in the turn of the parameter. Until the next turn the claims tell
what the last one found.
"""

from collections.abc import Iterable
from dataclasses import dataclass, replace

from kn.identity.model import SourceKey
from kn.identity.tracking.order import Observation
from kn.identity.tracking.slots import Fields
from kn.interchange.inventree.imports.batch import Collected, Item
from kn.interchange.inventree.imports.gaps import METADATA_PART
from kn.interchange.inventree.imports.matched import source_key
from kn.interchange.inventree.imports.scope import PARAMETER, TEMPLATE
from kn.interchange.inventree.imports.statements import StatementBuilder
from kn.interchange.inventree.mapping import FieldMapping, ResourceMapping

FIELDS = "fields"
RAW_VALUE = "parameter.raw_value"


def is_edited(builder: StatementBuilder, item: Item, mappings: Iterable[FieldMapping]) -> bool:
    """Whether a field that KN writes holds something else than KN left there."""
    return any(builder.is_changed(item, entry) for entry in mappings if entry.owner == "kn")


@dataclass(frozen=True, slots=True)
class ParameterEdits:
    """Tells the parameters of KN from those with an edit of their owner."""

    collected: Collected
    builder: StatementBuilder

    def is_edited(self, key: str) -> bool:
        """Whether the value, the name, the unit or a detail of a listed parameter is the owner's."""
        parameter = self.collected.items[PARAMETER][key]
        if self.builder.is_changed(parameter, value_mapping(self._mapping(PARAMETER))):
            return True
        template = self.collected.items.get(TEMPLATE, {}).get(str(parameter.native.get("template")))
        if template is not None and is_edited(
            self.builder, template, self._mapping(TEMPLATE).fields
        ):
            return True
        details = self._details(key)
        if details is None:
            return self._was_edited(key)
        return is_edited(self.builder, details, detail_mappings(self._mapping(PARAMETER)))

    def _details(self, key: str) -> Item | None:
        """What the metadata of the parameter holds, when this import read it."""
        item = self.collected.carried.get((PARAMETER, key))
        if item is None:
            return None
        return shown_fields(self.builder, item, self._mapping(PARAMETER), self._record(key, True))

    def _was_edited(self, key: str) -> bool:
        """Whether the last turn of the parameter left it with its owner.

        A turn without an edit ends the value together with the details. So a value that has been a
        claim since before the last turn stood in an edited parameter then.
        """
        state = self.builder.echoes.state
        turns = self._history(key, True).timeline
        since = None
        for item in reversed(self._history(key, False).timeline):
            if not _has_value(item):
                break
            since = state.positions[item.event_id]
        return since is not None and bool(turns) and state.positions[turns[-1].event_id] > since

    def _history(self, key: str, metadata: bool) -> Fields:
        return self.builder.echoes.history(self._record(key, metadata), self.builder.before)

    def _record(self, key: str, metadata: bool) -> SourceKey:
        part = METADATA_PART if metadata else ""
        return source_key(self.collected.key.source_id, PARAMETER, key, part)

    def _mapping(self, resource: str) -> ResourceMapping:
        mapping = self.collected.adapter.resource(resource)
        assert mapping is not None
        return mapping


def value_mapping(mapping: ResourceMapping) -> FieldMapping:
    """The field that holds the value of a parameter."""
    return next(entry for entry in mapping.fields if entry.field_id == RAW_VALUE)


def detail_mappings(mapping: ResourceMapping) -> tuple[FieldMapping, ...]:
    """The fields in the metadata of an object. Each stands under its own field ID."""
    return tuple(FieldMapping(native=name, field_id=name, owner="kn") for name in mapping.metadata)


def shown_fields(
    builder: StatementBuilder, item: Item, mapping: ResourceMapping, record: SourceKey
) -> Item | None:
    """The metadata as an object with these fields, or None when they are no JSON object.

    A field that KN wrote or that the owner stated before, and that the metadata lacks, is empty."""
    held = item.native.get(FIELDS)
    if held is None:
        held = {}
    if not isinstance(held, dict):
        return None
    history = builder.echoes.history(record, builder.before)
    native = {
        name: held.get(name)
        for name in mapping.metadata
        if name in held
        or history.latest(name)
        or builder.echoes.is_left(item.resource, item.key, name)
    }
    return replace(item, native=native, pointer=f"{item.pointer}/{FIELDS}")


def _has_value(item: Observation) -> bool:
    """Whether an observation of a parameter stated its value, which is a set of one member."""
    stated = item.version.stated(RAW_VALUE)
    return stated is not None and bool(stated.items)
