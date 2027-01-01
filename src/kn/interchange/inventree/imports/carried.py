"""The fields that KN keeps in the metadata of an object, as native values of their own.

`{"fields": {"part.description_long": ...}}` holds them beside the KN binding. A field that KN wrote or
that the owner stated before, and that the metadata lacks now, is empty: the owner removed it.

The details of a parameter carry the condition of its value, so both make one observation, which is the
owner's or KN's as a whole (`edits`).
"""

from collections.abc import Iterator
from dataclasses import dataclass, replace

from kn.identity.model import SourceKey
from kn.interchange.inventree.imports.batch import Collected, Item
from kn.interchange.inventree.imports.edits import (
    FIELDS,
    ParameterEdits,
    detail_mappings,
    shown_fields,
    value_mapping,
)
from kn.interchange.inventree.imports.gaps import METADATA_PART
from kn.interchange.inventree.imports.identify import Resolved
from kn.interchange.inventree.imports.matched import delivered, source_key
from kn.interchange.inventree.imports.objects import Matcher
from kn.interchange.inventree.imports.report import ImportReport
from kn.interchange.inventree.imports.scope import PARAMETER, TEMPLATE
from kn.interchange.inventree.imports.statements import VALUE, Reading, StatementBuilder

PARAMETER_CONDITION = "parameter"


@dataclass(frozen=True, slots=True)
class Carried:
    """What the metadata of one object states, as a record with its own capture."""

    subject: Resolved
    item: Item
    reading: Reading
    record: SourceKey
    conditions: dict[str, str]


def carried(
    collected: Collected, matcher: Matcher, builder: StatementBuilder, edits: ParameterEdits
) -> Iterator[Carried]:
    """One entry for each object whose metadata states a field that KN did not write."""
    report = builder.report
    # The next import reads the fields of other objects, so their problems stand apart.
    apart = replace(
        builder, report=ImportReport(echoes=report.echoes, unread=report.unread_metadata)
    )
    for key, item in collected.carried.items():
        found = _described(collected, matcher, item)
        record = source_key(collected.key.source_id, *key, METADATA_PART)
        if found is None or (
            matcher.settled and delivered(matcher.resolver.state(), record, item.capture) is None
        ):
            continue
        mapping = collected.adapter.resource(item.resource)
        assert mapping is not None
        shown = shown_fields(builder, item, mapping, record)
        if shown is None:
            apart.report.ignore(*key, FIELDS, VALUE)
            continue
        fields = detail_mappings(mapping)
        if item.resource == PARAMETER:
            # A parameter without a value has nothing that its details could describe.
            valued = builder.has_value(collected.items[PARAMETER][key[1]], value_mapping(mapping))
            edited = valued and edits.is_edited(key[1])
            reading = apart.observe(shown, fields, record, edited=edited)
        else:
            reading = apart.read(shown, fields, record)
        if reading.stated:
            yield Carried(found[0], shown, reading, record, found[1])


def template_name(collected: Collected, parameter: Item) -> str:
    """The name of a parameter, which its template holds. Empty when the import does not know it."""
    template = collected.items.get(TEMPLATE, {}).get(str(parameter.native.get("template")))
    return "" if template is None else str(template.native.get("name") or "").strip()


def _described(
    collected: Collected, matcher: Matcher, item: Item
) -> tuple[Resolved, dict[str, str]] | None:
    """The object that the metadata of `item` is about, and the conditions of its fields.

    A parameter without either is reported with its value."""
    if item.resource != PARAMETER:
        found = matcher.loaded((item.resource, item.key), item)
        return None if found is None else (found, {})
    parameter = collected.items.get(PARAMETER, {}).get(item.key)
    if parameter is None or not (name := template_name(collected, parameter)):
        return None
    subject = matcher.subject(parameter)
    return None if isinstance(subject, str) else (subject[1], {PARAMETER_CONDITION: name})
