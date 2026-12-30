"""The fields that KN keeps in the metadata of an object, as native values of their own.

`{"fields": {"part.description_long": ...}}` holds them beside the KN binding. A field that KN wrote or
that the owner stated before, and that the metadata lacks now, is empty: the owner removed it.
"""

from collections.abc import Iterator
from dataclasses import replace

from kn.identity.model import SourceKey
from kn.identity.tracking.slots import Fields
from kn.interchange.inventree.imports.batch import Collected, Item
from kn.interchange.inventree.imports.identify import Resolved
from kn.interchange.inventree.imports.matched import delivered, source_key
from kn.interchange.inventree.imports.objects import Matcher
from kn.interchange.inventree.imports.report import ImportReport
from kn.interchange.inventree.imports.statements import VALUE, Reading, StatementBuilder
from kn.interchange.inventree.mapping import FieldMapping, ResourceMapping
from kn.interchange.sync.sent import SentValues

FIELDS = "fields"


def carried(
    collected: Collected, matcher: Matcher, builder: StatementBuilder
) -> Iterator[tuple[Resolved, Item, Reading, SourceKey]]:
    """What the metadata of each object states: a record of its own, with its own capture."""
    report = builder.report
    # The next import reads the fields of other objects, so their problems stand apart.
    apart = replace(
        builder, report=ImportReport(echoes=report.echoes, unread=report.unread_metadata)
    )
    for key, item in collected.carried.items():
        subject = matcher.loaded(key, item)
        record = source_key(collected.key.source_id, *key, "/metadata")
        if subject is None or (
            matcher.settled and delivered(matcher.resolver.state(), record, item.capture) is None
        ):
            continue
        mapping = collected.adapter.resource(item.resource)
        assert mapping is not None
        history = builder.echoes.history(record, builder.before)
        shown = _fields(item, mapping, history, builder.echoes.writes)
        if shown is None:
            apart.report.ignore(*key, FIELDS, VALUE)
            continue
        reading = apart.read(shown, _mappings(mapping), record)
        if reading.stated:
            yield subject, shown, reading, record


def _mappings(mapping: ResourceMapping) -> tuple[FieldMapping, ...]:
    """Each field stands under its own field ID."""
    return tuple(FieldMapping(native=name, field_id=name, owner="kn") for name in mapping.metadata)


def _fields(
    item: Item, mapping: ResourceMapping, history: Fields, writes: SentValues
) -> Item | None:
    """The metadata as an object with these fields, or None when they are no JSON object."""
    held = item.native.get(FIELDS)
    if held is None:
        held = {}
    if not isinstance(held, dict):
        return None
    native = {
        name: held.get(name)
        for name in mapping.metadata
        if name in held or history.latest(name) or _written(item, name, writes)
    }
    return replace(item, native=native, pointer=f"{item.pointer}/{FIELDS}")


def _written(item: Item, name: str, writes: SentValues) -> bool:
    """Whether KN surely left a value there. An unconfirmed first write can have failed."""
    sent = writes.get((item.resource, item.key, name), ())
    return bool(sent) and all(entry.value is not None for entry in sent)
