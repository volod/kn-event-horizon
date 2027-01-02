"""Turn one listed object into claim statements through its adapter profile.

Each native value becomes the wire form of its interchange field. A value that KN wrote earlier is
left out. A value that does not fit the field is reported and left out; the other fields of the
object stay. A field that the response does not have is not stated.
"""

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field, replace
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

from pydantic import JsonValue

from kn.archive.model import Metadata
from kn.contracts.model import canonical
from kn.evidence.policy import UpdatePolicy
from kn.evidence.records import Time
from kn.identity.model import SourceKey
from kn.identity.tracking.delivery import Delivery, SetItem, SetStatement, Statement
from kn.identity.tracking.slots import Fields
from kn.interchange.field_values import typed_value
from kn.interchange.inventree.capture import RIGHTS
from kn.interchange.inventree.imports.batch import Item
from kn.interchange.inventree.imports.echo import Echoes
from kn.interchange.inventree.imports.report import ImportReport
from kn.interchange.inventree.imports.times import Clock, UnclearTime
from kn.interchange.inventree.imports.wire import Wire, wire_value
from kn.interchange.inventree.mapping import FieldMapping
from kn.interchange.model import InterchangeContract

ACCUMULATE = "accumulate"
VALUE = "value_invalid"
TIME = "time_unclear"
# The KN ID behind a reference field, or None when that object is not resolved.
type Refer = Callable[[FieldMapping, Item], str | None]


@dataclass(frozen=True, slots=True)
class Stated:
    """One stated value of one field, ready to be typed."""

    field_id: str
    wire: Wire
    locator: str
    original: str | None = None


@dataclass(slots=True)
class Reading:
    """What one object states. `echoed` fields hold what KN wrote."""

    stated: list[Stated] = field(default_factory=list)
    # Fields whose complete membership the object states, also when it is empty.
    sets: dict[str, str] = field(default_factory=dict)
    echoed: set[str] = field(default_factory=set)


def ended(item: Item, fields: Iterable[str]) -> Reading:
    """Each of these fields without a value."""
    return Reading([Stated(name, None, item.pointer or "/") for name in fields])


@dataclass(frozen=True, slots=True)
class StatementBuilder:
    contract: InterchangeContract
    policies: Mapping[str, UpdatePolicy]
    echoes: Echoes
    report: ImportReport
    refer: Refer
    adapter_digest: str
    before: int | None
    zone: ZoneInfo

    def clock(self, item: Item) -> Clock:
        return Clock(self.zone, item.capture.fetched_at)

    def read(
        self,
        item: Item,
        mappings: Iterable[FieldMapping],
        record: SourceKey,
        *,
        whole: bool = False,
    ) -> Reading:
        """The fields of one object that are evidence. `whole` takes what KN wrote there as well."""
        result = Reading()
        history = self.echoes.history(record, self.before)
        for mapping in mappings:
            if mapping.native not in item.native:
                continue
            locator = f"{item.pointer}/{mapping.native}"
            if self.is_set(mapping.field_id):
                result.sets.setdefault(mapping.field_id, locator)
            value = item.native[mapping.native]
            if mapping.values:
                # A flag states one member of a set, or nothing.
                if value is not True:
                    continue
                value = mapping.values[0]
            stated = self._stated(item, mapping, value, locator)
            if stated is None:
                result.sets.pop(mapping.field_id, None)
            elif self._left_out(item, mapping, stated, history, whole):
                result.echoed.add(mapping.field_id)
                self.report.echoes[item.resource] += 1
            else:
                result.stated.append(stated)
        for name in result.echoed - {stated.field_id for stated in result.stated}:
            result.sets.pop(name, None)
        return result

    def observe(
        self, item: Item, mappings: Iterable[FieldMapping], record: SourceKey, *, edited: bool
    ) -> Reading:
        """An observation that stands as a whole. Without an edit of the owner it is KN's own, and
        each field that the record ever stated ends."""
        entries = tuple(mappings)
        reading = self.read(item, entries, record, whole=True)
        if edited:
            return reading
        sent = {entry.field_id for entry in entries if entry.owner == "kn"}
        self.report.echoes[item.resource] += sum(
            stated.field_id in sent and stated.wire is not None for stated in reading.stated
        )
        return ended(item, sorted(self.echoes.history(record, self.before).slots))

    def is_changed(self, item: Item, mapping: FieldMapping) -> bool:
        """Whether a field holds something else than KN left there. A value that cannot be read is
        a change as well. Its own reading reports it."""
        stated = self._silent(item, mapping)
        if stated is None:
            return True
        key = (item.resource, item.key, mapping.field_id)
        if stated.wire is None:
            return self.echoes.is_left(*key)
        return not self.echoes.is_written(*key, stated.wire, mapping.scale)

    def has_value(self, item: Item, mapping: FieldMapping) -> bool:
        stated = self._silent(item, mapping)
        return stated is not None and stated.wire is not None

    def echoed_as(
        self, item: Item, mapping: FieldMapping, record: SourceKey, field_id: str
    ) -> bool:
        """Whether a field whose claims have another field ID holds what KN wrote. Counts the echo."""
        stated, history = self._silent(item, mapping), self.echoes.history(record, self.before)
        if stated is None or not self._echo(item, mapping, stated, history, field_id):
            return False
        self.report.echoes[item.resource] += 1
        return True

    def constant(self, field_id: str, value: Wire, item: Item) -> Stated:
        """A value that the adapter profile adds to every object of a kind."""
        return Stated(field_id, value, item.pointer or "/")

    def is_set(self, field_id: str) -> bool:
        policy = self.policies.get(field_id)
        return policy is not None and policy.mode == ACCUMULATE

    def delivery(
        self,
        record: SourceKey,
        capture: Metadata,
        reading: Reading,
        *,
        parent: SourceKey | None = None,
        conditions: Mapping[str, JsonValue] | None = None,
        updated: datetime | None = None,
        event: datetime | None = None,
    ) -> Delivery:
        """`event` is when an observation was made. An object's own update time is not one: it
        moves with every change, and the unchanged fields would look new."""
        context: dict[str, Any] = {"conditions": dict(conditions or {})}
        if event is not None:
            context["event"] = Time(at=event, precision="minute")
        return Delivery(
            record=record,
            parent=parent,
            source_updated_at=updated,
            ordering="fetch",
            fetch_id=capture.fetch_id,
            archive_record_id=capture.record_id,
            fetched_at=capture.fetched_at,
            origin_uri=capture.origin_uri,
            locator_kind="json_pointer",
            rights=RIGHTS,
            code_digest=capture.code_sha256,
            contract_digest=self.adapter_digest,
            assertion_type="declared",
            evidence_class="primary",
            statements=tuple(self._scalars(reading, context)),
            sets=tuple(self._sets(reading, context)),
        )

    def _silent(self, item: Item, mapping: FieldMapping) -> Stated | None:
        """The value of a field without a report of its problem, which its own reading reports."""
        silent = replace(self, report=ImportReport())
        return silent._stated(item, mapping, item.native.get(mapping.native), item.pointer)

    def _stated(
        self, item: Item, mapping: FieldMapping, value: object, locator: str
    ) -> Stated | None:
        spec = self.contract.fields_by_id[mapping.field_id]
        if mapping.reference is not None and value is not None:
            kn_id = self.refer(mapping, item)
            if kn_id is None:
                return None
            return Stated(mapping.field_id, kn_id, locator, str(value))
        try:
            wire = wire_value(value, spec, self.clock(item))
            if wire is not None:
                typed_value(wire, spec)
        except (ValueError, ArithmeticError) as error:
            reason = TIME if isinstance(error, UnclearTime) else VALUE
            self.report.ignore(item.resource, item.key, mapping.native, reason)
            return None
        original = canonical(wire) if isinstance(wire, dict) else str(value)
        return Stated(mapping.field_id, wire, locator, None if wire is None else original)

    def _left_out(
        self, item: Item, mapping: FieldMapping, stated: Stated, history: Fields, whole: bool
    ) -> bool:
        return not whole and self._echo(item, mapping, stated, history)

    def _echo(
        self,
        item: Item,
        mapping: FieldMapping,
        stated: Stated,
        history: Fields,
        claimed_as: str | None = None,
    ) -> bool:
        return self.echoes.is_echo(
            item.resource,
            item.key,
            mapping.field_id,
            stated.wire,
            mapping.scale,
            history,
            claimed_as,
        )

    def _scalars(self, reading: Reading, context: dict[str, Any]) -> Iterable[Statement]:
        for item in reading.stated:
            if not self.is_set(item.field_id):
                value = None if item.wire is None else self._typed(item)
                yield Statement(
                    field_id=item.field_id,
                    value=value,
                    original_value=item.original,
                    locator=item.locator,
                    **context,
                )

    def _sets(self, reading: Reading, context: dict[str, Any]) -> Iterable[SetStatement]:
        members: dict[str, dict[str, SetItem]] = {name: {} for name in reading.sets}
        locators = dict(reading.sets)
        for item in reading.stated:
            if not self.is_set(item.field_id):
                continue
            found = members.setdefault(item.field_id, {})
            locators.setdefault(item.field_id, item.locator)
            if item.wire is not None:
                member = SetItem(
                    value=self._typed(item),
                    original_value=item.original,
                    locator=item.locator,
                    **context,
                )
                found.setdefault(member.item_key, member)
        for name, found in members.items():
            yield SetStatement(field_id=name, locator=locators[name], items=tuple(found.values()))

    def _typed(self, item: Stated) -> Any:
        return typed_value(item.wire, self.contract.fields_by_id[item.field_id])
