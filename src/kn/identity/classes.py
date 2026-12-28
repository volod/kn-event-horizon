"""The entity classes of each object, one statement for each class and source record that states it.

A merge or a split closes the statements of its object and opens them at the objects that take them
over, so the old object still shows the classes that it had.
"""

from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import datetime

from kn.identity.events import Event
from kn.identity.model import SourceKey

type StatementKey = tuple[str, str]


@dataclass
class ClassStatement:
    # The event that states the class, with the evidence and the start of the validity.
    stated: Event
    kn_id: str
    entity_class: str
    # None when a reviewed reclassification added the class.
    record: SourceKey | None
    # The journal position from which this object has the statement.
    since: int
    ended: Event | None = None

    @property
    def valid_to(self) -> datetime | None:
        """A review can take place before the time at which a source states its record."""
        return None if self.ended is None else max(self.ended.occurred_at, self.stated.occurred_at)

    @property
    def key(self) -> StatementKey:
        return self.stated.event_id, self.kn_id

    def was_active(self, before: int) -> bool:
        return self.since < before and (self.ended is None or self.ended.sequence >= before)


@dataclass
class ClassIndex:
    statements: dict[StatementKey, ClassStatement] = field(default_factory=dict)
    # The open statements of each object by class. An object without one has no class.
    _open: dict[str, dict[str, dict[StatementKey, None]]] = field(default_factory=dict)
    # The classes that a merged or split object had until then.
    _former: dict[str, tuple[str, ...]] = field(default_factory=dict)
    _by_record: dict[str, list[StatementKey]] = field(default_factory=dict)

    def of(self, kn_id: str) -> tuple[str, ...]:
        """The classes of an object. Every class has the same rank, so they are sorted."""
        return tuple(sorted(self._open.get(kn_id, ()))) or self._former.get(kn_id, ())

    def has(self, kn_id: str, entity_class: str) -> bool:
        return entity_class in self._open.get(kn_id, ())

    def held(self, kn_id: str) -> list[ClassStatement]:
        """The open statements of an object."""
        return [self.statements[key] for keys in self._open.get(kn_id, {}).values() for key in keys]

    def stated(
        self, record: SourceKey, kn_id: str, before: int | None = None
    ) -> tuple[ClassStatement, ...]:
        """What a record states about an object, now or immediately before a journal position."""
        found = (self.statements[key] for key in self._by_record.get(record.record_id, ()))
        return tuple(
            item
            for item in found
            if item.kn_id == kn_id
            and (item.ended is None if before is None else item.was_active(before))
        )

    def states(
        self, record: SourceKey, kn_id: str, entity_class: str, before: int | None = None
    ) -> bool:
        return any(item.entity_class == entity_class for item in self.stated(record, kn_id, before))

    def open(self, statement: ClassStatement) -> None:
        self.statements[statement.key] = statement
        classes = self._open.setdefault(statement.kn_id, {})
        classes.setdefault(statement.entity_class, {})[statement.key] = None
        if statement.record is not None:
            self._by_record.setdefault(statement.record.record_id, []).append(statement.key)

    def close(self, statement: ClassStatement, event: Event) -> None:
        statement.ended = event
        classes = self._open[statement.kn_id]
        del classes[statement.entity_class][statement.key]
        if not classes[statement.entity_class]:
            del classes[statement.entity_class]

    def hand_over(
        self, moved: Iterable[tuple[ClassStatement, str | None]], kn_id: str, event: Event
    ) -> list[StatementKey]:
        """Close every statement of an object, and open each at the object that takes it over.

        A statement without a taker ends. One that the taker already has from the same record is
        opened once.
        """
        self._former[kn_id] = self.of(kn_id)
        touched: list[StatementKey] = []
        for item, taker in moved:
            self.close(item, event)
            touched.append(item.key)
            if taker is None or self._has_equal(item, taker):
                continue
            passed = ClassStatement(
                item.stated, taker, item.entity_class, item.record, event.sequence
            )
            self.open(passed)
            touched.append(passed.key)
        return touched

    def _has_equal(self, item: ClassStatement, kn_id: str) -> bool:
        return item.record is not None and self.states(item.record, kn_id, item.entity_class)
