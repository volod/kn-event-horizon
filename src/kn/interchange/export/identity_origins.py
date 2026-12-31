"""Which capture and source record stand behind each identity attribute and identifier of the journal.

The journal keeps an attribute after its capture was withdrawn, because matching still reads it. An
export asks for a claim that the same capture made for it. Neither a withdrawn capture has one, nor a
page that only repeats what KN wrote to the counterpart or what was purged before.
"""

import json
from collections import defaultdict
from collections.abc import Callable, Collection, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from kn.evidence.lineage import instant
from kn.identity.events import QUEUE_REF, Event
from kn.identity.issuers import IdentifierKey
from kn.identity.model import SourceKey
from kn.instants import utc
from kn.interchange.export.evidenced import Cited, Stated

AUTHORITATIVE = "authoritative_key"
type Row = Mapping[str, Any]


@dataclass(frozen=True, slots=True)
class Origin:
    """A statement of a record in one capture. An identifier names no field."""

    capture: str
    record_id: str
    field_id: str | None = None


# The claims that stand for these statements. One that has none is absent.
type FindEvidence = Callable[[Collection[Origin]], Mapping[Origin, Cited]]


@dataclass(frozen=True, slots=True)
class Entry:
    """One identity event as the storage or the journal holds it."""

    event_id: str
    payload: Row
    evidence: str
    decided: bool

    @classmethod
    def of(cls, item: Row | Event) -> "Entry":
        document = item.model_dump(mode="json") if isinstance(item, Event) else _document(item)
        reference = document.get("decision_ref") or ""
        return cls(
            str(document["event_id"]),
            document["payload"],
            str(document["evidence"]),
            str(reference).startswith(QUEUE_REF),
        )


@dataclass(slots=True)
class _Statement:
    """The latest statement of an attribute by one record, or of an identifier."""

    entry: Entry
    place: int
    # What the statement says. Another value starts anew, so a replaced one does not return.
    said: str
    origins: list[Origin]


@dataclass(frozen=True, slots=True)
class Identities:
    """The attributes and identifiers of each object that some evidence stands for."""

    attributes: Mapping[str, tuple[Stated, ...]]
    identifiers: Mapping[str, tuple[Stated, ...]]


def identities(
    entries: Sequence[Entry],
    attribute_rows: Iterable[Row],
    identifier_rows: Iterable[Row],
    find: FindEvidence,
) -> Identities:
    """What each object states. The rows name the object that holds an entry since a merge or split."""
    origins = _Origins()
    for place, entry in enumerate(entries):
        origins.read(place, entry)
    holders = {str(row["attribute_id"]): str(row["kn_id"]) for row in attribute_rows}
    holders |= {str(row["identifier_id"]): str(row["kn_id"]) for row in identifier_rows}
    identifiers = {
        key: _Statement(item.entry, item.place, "", origins.of_identifier(key, item, holders))
        for key, item in origins.identifiers.items()
    }
    attributes = list(origins.attributes.values())
    wanted = {origin for item in (*attributes, *identifiers.values()) for origin in item.origins}
    found = find(wanted) if wanted else {}
    return Identities(
        _by_object(attributes, holders, found, _attribute),
        _by_object(identifiers.values(), holders, found, _identifier),
    )


class _Origins:
    """Reads the journal once and keeps the latest statements with everything that supports them."""

    def __init__(self) -> None:
        self.attributes: dict[tuple[str, str, str], _Statement] = {}
        self.identifiers: dict[tuple[str, IdentifierKey], _Statement] = {}
        # The records that a match linked by an identifier, by the object and the identifier.
        self.matched: dict[tuple[str, IdentifierKey], list[Origin]] = defaultdict(list)
        # What a person was asked: the statement of a record, and that of an identifier.
        self.asked: dict[str, Origin] = {}
        self.asked_keys: dict[IdentifierKey, Origin] = {}
        self.record_ids: dict[tuple[str, str], str] = {}
        # The latest match and the place of the last event that belongs to it.
        self.match: tuple[Origin, int] | None = None

    def read(self, place: int, entry: Entry) -> None:
        kind = entry.payload["kind"]
        if kind == "match_recorded":
            self._match(place, entry)
        elif kind == "attribute_recorded":
            self._attribute(place, entry)
        elif kind == "identifier_recorded":
            self._identifier(place, entry)

    def of_identifier(
        self, key: tuple[str, IdentifierKey], item: _Statement, holders: Mapping[str, str]
    ) -> list[Origin]:
        """Its own origin, and each record that a match linked to the object by it."""
        kn_id, name = key
        objects = {kn_id, holders.get(item.entry.event_id, kn_id)}
        return [
            *item.origins,
            *(o for owner in objects for o in self.matched.get((owner, name), ())),
        ]

    def _record_id(self, record: Row) -> str:
        key = str(record["source"]), str(record["key"])
        if key not in self.record_ids:
            self.record_ids[key] = SourceKey(source=key[0], key=key[1]).record_id
        return self.record_ids[key]

    def _match(self, place: int, entry: Entry) -> None:
        payload = entry.payload
        origin = Origin(entry.evidence, self._record_id(payload["record"]))
        self.match = origin, place + int(payload["trace"].get("followup_count", 0))
        self.asked[origin.record_id] = origin
        if payload.get("review_observation") is not None:
            for key in json.loads(payload["review_observation"])["authoritative"]:
                self.asked_keys[str(key["namespace"]), str(key["value"])] = origin
        for candidate in payload["candidates"]:
            if candidate["kn_id"] == payload["selected"]:
                for key in _linked_by(candidate):
                    self.matched[candidate["kn_id"], key].append(origin)

    def _attribute(self, place: int, entry: Entry) -> None:
        payload = entry.payload
        record_id, field_id = self._record_id(payload["record"]), str(payload["field_id"])
        asked = self.asked.get(record_id)
        capture = asked.capture if entry.decided and asked is not None else entry.evidence
        slot, said = (str(payload["kn_id"]), record_id, field_id), str(payload["original"])
        held = self.attributes.get(slot)
        earlier = held.origins if held is not None and held.said == said else []
        origins = [*earlier, Origin(capture, record_id, field_id)]
        self.attributes[slot] = _Statement(entry, place, said, origins)

    def _identifier(self, place: int, entry: Entry) -> None:
        """A decision or the match before it names the record. Else the next match does."""
        payload = entry.payload
        name = str(payload["namespace"]), str(payload["value"])
        key = str(payload["kn_id"]), name
        origin = self.asked_keys.get(name) if entry.decided else None
        if not entry.decided and self.match is not None and place <= self.match[1]:
            origin = self.match[0]
        held = self.identifiers.get(key)
        origins = [*(held.origins if held is not None else ()), *([origin] if origin else ())]
        self.identifiers[key] = _Statement(entry, place, "", origins)


def _linked_by(candidate: Row) -> Iterator[IdentifierKey]:
    for feature in candidate["features"]:
        if feature["field_id"] == AUTHORITATIVE:
            namespace, _issuer, value = json.loads(feature["left"])
            yield str(namespace), str(value)


def _by_object(
    statements: Iterable[_Statement],
    holders: Mapping[str, str],
    found: Mapping[Origin, Cited],
    form: Callable[[Row], dict[str, Any]],
) -> dict[str, tuple[Stated, ...]]:
    """In journal order, so that the last statement is the current one."""
    result: dict[str, list[Stated]] = defaultdict(list)
    for item in sorted(statements, key=lambda item: item.place):
        cited = tuple(dict.fromkeys(found[key] for key in item.origins if key in found))
        if not cited:
            continue
        payload = item.entry.payload
        recorded = str(payload["kn_id"])
        result[recorded].append(Stated(form(payload), cited))
        holder = holders.get(item.entry.event_id, recorded)
        if holder != recorded:
            result[holder].append(Stated(form(payload), cited, own=False))
    return {kn_id: tuple(items) for kn_id, items in result.items()}


def _attribute(payload: Row) -> dict[str, Any]:
    names = ("field_id", "normalizer", "normalized", "original")
    return {name: str(payload[name]) for name in names}


def _identifier(payload: Row) -> dict[str, Any]:
    item = {
        "authority": str(payload["authority"]),
        "namespace": str(payload["namespace"]),
        "native_id": str(payload["value"]),
    }
    for name in ("valid_from", "valid_to"):
        if payload.get(name) is not None:
            item[name] = instant(utc(payload[name]))
    return item


def _document(row: Row) -> dict[str, Any]:
    document = json.loads(str(row["event_json"]))
    if not isinstance(document["payload"], dict):
        raise ValueError("identity event payload must be an object")
    return {**document, "event_id": row["event_id"]}
