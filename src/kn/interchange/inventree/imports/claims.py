"""Build the deliveries of one import: bound objects first, then what they were observed to have.

A price, an availability and a parameter are records of their own whose parent is the object they
describe, so each keeps its own history and gets its KN ID from the parent's link. Their claims
carry conditions, because one offer has many prices and one part has many parameters.
"""

from collections.abc import Iterator
from dataclasses import dataclass
from datetime import datetime

from kn.engine.mapping.model import MappedRecord
from kn.engine.mapping.units import unit
from kn.identity.model import SourceKey
from kn.interchange.field_values import typed_value
from kn.interchange.inventree.imports.batch import Collected, Item
from kn.interchange.inventree.imports.carried import carried
from kn.interchange.inventree.imports.edits import (
    ParameterEdits,
    is_edited,
    template_name,
    value_mapping,
)
from kn.interchange.inventree.imports.gaps import METADATA_PART
from kn.interchange.inventree.imports.identify import Resolved
from kn.interchange.inventree.imports.matched import Matched, delivered, source_key
from kn.interchange.inventree.imports.objects import Matcher
from kn.interchange.inventree.imports.places import (
    PARAMETER_CONDITION,
    TEMPLATE_NATIVE,
    Places,
)
from kn.interchange.inventree.imports.scope import (
    MANUFACTURER_PART,
    PARAMETER,
    PRICE_BREAK,
    SUPPLIER_PART,
    TEMPLATE,
)
from kn.interchange.inventree.imports.source import UPDATED
from kn.interchange.inventree.imports.statements import (
    TIME,
    VALUE,
    Reading,
    Stated,
    StatementBuilder,
    ended,
)
from kn.interchange.inventree.imports.times import UnclearTime
from kn.interchange.inventree.imports.wire import wire_value
from kn.interchange.inventree.mapping import Derived, ResourceMapping
from kn.supply.dictionary import Dictionary

PRICE = "price.unit_price"
PRICE_CONDITIONS = ("price.quantity", "price.currency", "price.customer_class")
STOCK = "stock.quantity"
STOCK_CONDITIONS = ("stock.kind",)
UNIT_MISMATCH = "unit_mismatch"


@dataclass(frozen=True, slots=True)
class ClaimBuilder:
    collected: Collected
    matcher: Matcher
    builder: StatementBuilder
    places: Places
    dictionary: Dictionary

    @property
    def matched(self) -> Matched:
        return self.matcher.result

    @property
    def edits(self) -> ParameterEdits:
        return ParameterEdits(self.collected, self.builder, self.places)

    def records(self) -> Iterator[MappedRecord]:
        """Every delivery of the import. A tracked parent comes before its fragments."""
        yield from self._objects()
        yield from self._variants()
        yield from self._derived()
        yield from self._prices()
        yield from self._parameters()
        for held in carried(self.collected, self.matcher, self.builder, self.edits):
            yield self._record(held.subject, held.item, held.reading, held.record, held.conditions)

    def _objects(self) -> Iterator[MappedRecord]:
        for (resource, key), found in self.matched.objects.items():
            item, mapping = self.collected.items[resource][key], self._mapping(resource)
            reading = self.builder.read(item, mapping.fields, found.record)
            self._constants(reading, mapping.constants, item)
            self.builder.report.loaded[resource] += 1
            yield self._record(found, item, reading, found.record)

    def _variants(self) -> Iterator[MappedRecord]:
        """The variant of an offer: its part, and the packaging that the supplier part states."""
        done: set[str] = set()
        for variant in self.matched.variants.values():
            if variant.record.key in done:
                continue
            done.add(variant.record.key)
            item = self.matched.variant_items[variant.record.key]
            part = self.matcher.reference(item, "manufacturer_part", MANUFACTURER_PART)
            pointer = f"{item.pointer}/manufacturer_part"
            stated = [Stated("variant.part", part, pointer)]
            packaging = item.native.get("packaging")
            if isinstance(packaging, str) and packaging.strip():
                pointer = f"{item.pointer}/packaging"
                stated.append(Stated("variant.packaging", packaging.strip(), pointer, packaging))
            yield self._record(variant, item, Reading(stated), variant.record)

    def _derived(self) -> Iterator[MappedRecord]:
        for key, page in self.matched.pages.items():
            item = self.collected.items[MANUFACTURER_PART][key]
            for derived in self._mapping(MANUFACTURER_PART).derived:
                reading = self.builder.read(item, derived.fields, page.record)
                self._constants(reading, derived.constants, item)
                yield self._record(page, item, reading, page.record)
        for derived in self._mapping(SUPPLIER_PART).derived if self._has(SUPPLIER_PART) else ():
            for key, item in self.collected.items[SUPPLIER_PART].items():
                offer = self.matched.objects.get((SUPPLIER_PART, key))
                if offer is not None and _availability_stated(derived, item):
                    record = source_key(self._source, SUPPLIER_PART, key, "/stock")
                    reading = self.builder.read(item, derived.fields, record)
                    self._constants(reading, derived.constants, item)
                    # An unclear time is reported with the field that states it.
                    event = self.builder.clock(item).time(item.native.get("availability_updated"))
                    yield from self._fragment(
                        offer, item, reading, record, STOCK, STOCK_CONDITIONS, event
                    )

    def _prices(self) -> Iterator[MappedRecord]:
        for item, subject in self._fragments(PRICE_BREAK):
            mapping = self._mapping(PRICE_BREAK)
            record = source_key(self._source, PRICE_BREAK, item.key)
            if subject is None:
                yield from self._lost(item, record)
                continue
            edited = self.places.is_moved(item, subject) or is_edited(
                self.builder, item, mapping.fields
            )
            reading = self.builder.observe(item, mapping.fields, record, edited=edited)
            if not edited:
                if reading.stated:
                    # Each field empties what it stated before, under the conditions of that time.
                    yield self._record(subject, item, reading, record)
                continue
            self._constants(reading, mapping.constants, item)
            event = self.builder.clock(item).time(item.native.get(UPDATED))
            found = list(
                self._fragment(subject, item, reading, record, PRICE, PRICE_CONDITIONS, event)
            )
            self.builder.report.loaded[PRICE_BREAK] += len(found)
            if not found and self.places.has_left(record, item, subject):
                yield self._ended(item, record, subject)
            yield from found

    def _fragment(
        self,
        subject: Resolved,
        item: Item,
        reading: Reading,
        record: SourceKey,
        value: str,
        names: tuple[str, ...],
        event: datetime | None,
    ) -> Iterator[MappedRecord]:
        """One observation. Without its value or a condition it says nothing."""
        found = {stated.field_id: stated.wire for stated in reading.stated}
        if value not in found or any(found.get(name) is None for name in names):
            self.builder.report.skip(item.resource, item.key, "value_invalid")
            return
        conditions = {name: str(found[name]) for name in names}
        yield self._record(subject, item, reading, record, conditions, event)

    def _parameters(self) -> Iterator[MappedRecord]:
        for item, subject in self._fragments(PARAMETER):
            record = source_key(self._source, PARAMETER, item.key)
            details = source_key(self._source, PARAMETER, item.key, METADATA_PART)
            if subject is None:
                yield from self._lost(item, record)
                yield from self._lost(item, details)
                continue
            if not (name := template_name(self.collected, item)):
                self.builder.report.skip(PARAMETER, item.key, "template_unknown")
                continue
            yield from self._parameter_records(item, name, subject, record, details)

    def _parameter_records(
        self, item: Item, name: str, subject: Resolved, record: SourceKey, details: SourceKey
    ) -> Iterator[MappedRecord]:
        """What a listed parameter says about its object, and the end of details that it left behind."""
        left = self.edits.has_left(item.key, subject)
        is_field = name in self._mapping(subject.record.key.partition(":")[0]).parameters
        if is_field:
            reading = self._carried_field(item, name, subject, record)
        else:
            reading = self._parameter(item, name, subject, record)
        self.builder.report.loaded[PARAMETER] += bool(reading.stated)
        if reading.stated or left:
            self._complete(reading, item, record, keep=not (is_field or left))
            conditions = {} if is_field else {PARAMETER_CONDITION: name}
            yield self._record(subject, item, reading, record, conditions, self._changed(item))
        unread = (PARAMETER, item.key) not in self.collected.carried
        if left and unread and self.places.earlier(details, item).live:
            # The details are read in their turn. Until then none stays where the value was.
            yield self._ended(item, details, subject)

    def _complete(self, reading: Reading, item: Item, record: SourceKey, *, keep: bool) -> None:
        """End each field that the record stated before and this reading does not have. A value that
        KN cannot read is in the report, and `keep` leaves the last one."""
        earlier = self.places.earlier(record, item)
        stated = {entry.field_id for entry in reading.stated}
        value = value_mapping(self._mapping(PARAMETER)).field_id
        if keep and value in earlier.live:
            stated.add(value)
        reading.stated += ended(item, (x for x in earlier.fields if x not in stated)).stated

    def _lost(self, item: Item, record: SourceKey) -> Iterator[MappedRecord]:
        """An observation that describes no object of KN any more. Its claims end at the last one."""
        found, named = self.places.earlier(record, item), self.matcher.named(item)
        if not found.live or found.parent is None:
            return
        resource, _, key = found.parent.key.partition(":")
        last = None if named == (resource, key) else self.matcher.loaded((resource, key), item)
        if last is not None:
            yield self._ended(item, record, last)

    def _ended(self, item: Item, record: SourceKey, subject: Resolved) -> MappedRecord:
        fields = self.places.earlier(record, item).fields
        return self._record(subject, item, ended(item, fields), record)

    def _changed(self, item: Item) -> datetime | None:
        """When a parameter changed. Only its event time shows this, so it is reported here."""
        stated = item.native.get(UPDATED)
        try:
            return None if not stated else self.builder.clock(item).exact(stated)
        except ValueError as error:
            reason = TIME if isinstance(error, UnclearTime) else VALUE
            self.builder.report.ignore(item.resource, item.key, UPDATED, reason)
            return None

    def _carried_field(
        self, item: Item, field_id: str, subject: Resolved, record: SourceKey
    ) -> Reading:
        """A field of the object itself that InvenTree can only hold as a parameter."""
        value = value_mapping(self._mapping(PARAMETER))
        moved = self.places.is_moved(item, subject)
        if not moved and self.builder.echoed_as(item, value, record, field_id):
            return Reading()
        template = self._template(item)
        spec = self.builder.contract.fields_by_id[field_id]
        data, units = item.native.get("data"), template.native.get("units")
        try:
            clock = self.builder.clock(item)
            wire = wire_value(data, spec, clock, units if isinstance(units, str) else None)
            if wire is not None:
                typed_value(wire, spec)
        except (ValueError, ArithmeticError):
            self.builder.report.skip(PARAMETER, item.key, "value_invalid")
            return Reading()
        return Reading([Stated(field_id, wire, f"{item.pointer}/data", str(data))])

    def _parameter(self, item: Item, name: str, subject: Resolved, record: SourceKey) -> Reading:
        """A parameter under its own name, and under a dictionary ID when name and unit agree."""
        edited = self.edits.is_edited(item.key, subject)
        fields = [value_mapping(self._mapping(PARAMETER))]
        reading = self.builder.observe(item, fields, record, edited=edited)
        if not edited:
            return reading
        template = self._template(item)
        reading.stated.append(Stated("parameter.native_name", name, f"{item.pointer}/template"))
        units = template.native.get("units")
        symbol = units.strip() if isinstance(units, str) else ""
        if symbol:
            reading.stated.append(Stated("parameter.unit", symbol, f"{item.pointer}/template"))
        definition = self.dictionary.parameters.get(name)
        if definition is not None:
            known = unit(symbol) if symbol else None
            if bool(definition.units or definition.by_modality) != bool(symbol) or (
                symbol and (known is None or not definition.admits(known))
            ):
                self.builder.report.ignore(PARAMETER, item.key, "template", UNIT_MISMATCH)
            else:
                stated = Stated("parameter.field_id", name, f"{item.pointer}/template")
                reading.stated.append(stated)
        return reading

    def _template(self, item: Item) -> Item:
        return self.collected.items[TEMPLATE][str(item.native[TEMPLATE_NATIVE])]

    def _fragments(self, resource: str) -> Iterator[tuple[Item, Resolved | None]]:
        """The observations of a resource with the object each one describes, if KN has it."""
        items = self.collected.items.get(resource, {})
        for key in sorted(items, key=int):
            item = items[key]
            subject = self.matcher.subject(item)
            if isinstance(subject, str):
                self.builder.report.skip(resource, key, subject)
            record = source_key(self._source, resource, key)
            state = self.matcher.resolver.state()
            if self.matcher.settled and delivered(state, record, item.capture) is None:
                # The replayed import saw only what KN wrote, or a value that it reported.
                continue
            yield item, None if isinstance(subject, str) else subject[1]

    def _record(
        self,
        subject: Resolved,
        item: Item,
        reading: Reading,
        record: SourceKey,
        conditions: dict[str, str] | None = None,
        event: datetime | None = None,
    ) -> MappedRecord:
        parent = None if record == subject.record else subject.record
        delivery = self.builder.delivery(
            record,
            item.capture,
            reading,
            parent=parent,
            conditions=conditions,
            updated=self.builder.clock(item).time(item.native.get(UPDATED)),
            event=event,
        )
        locator = item.pointer or "/"
        return MappedRecord(locator, subject.class_id, subject.observation, delivery)

    def _constants(self, reading: Reading, constants: dict[str, str], item: Item) -> None:
        for field_id, value in constants.items():
            reading.stated.append(self.builder.constant(field_id, value, item))

    def _mapping(self, resource: str) -> ResourceMapping:
        mapping = self.collected.adapter.resource(resource)
        assert mapping is not None
        return mapping

    def _has(self, resource: str) -> bool:
        return resource in self.collected.items

    @property
    def _source(self) -> str:
        return self.collected.key.source_id


def _availability_stated(derived: Derived, item: Item) -> bool:
    """A supplier part starts at zero without a time. Only a stated time makes it a reading."""
    times = [entry.native for entry in derived.fields if entry.field_id == "stock.observed_at"]
    return all(item.native.get(name) for name in times)
