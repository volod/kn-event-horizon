"""The queue items of records that their reclassified object keeps out.

No object of the stated class exists, so the item has no candidate to accept. It names the changes
that settle it. The first match that left the record out gives the item, so later fetches of the same
record do not ask again, and a rejection stays.
"""

from collections.abc import Iterator

from kn.identity.events import Event
from kn.identity.matching.former import record_owners, takers
from kn.identity.model import Match
from kn.identity.state import RecordKey, State, record_key


def reclassified_records(state: State) -> Iterator[tuple[Event, dict[str, object]]]:
    """The match that opens each item, with what the queue shows about it."""
    opened: dict[RecordKey, Event] = {}
    ended: list[Event] = []
    for event in state.events:
        if not isinstance(match := event.payload, Match):
            continue
        key = record_key(match.record)
        if match.trace.route == "reclassified":
            opened.setdefault(key, event)
        elif key in opened:
            ended.append(opened.pop(key))
    for event in ended:
        yield event, {"settled": True}
    for event in opened.values():
        yield event, _open(state, event)


def _open(state: State, event: Event) -> dict[str, object]:
    match = event.payload
    assert isinstance(match, Match) and match.stated_class is not None
    owners = record_owners(state, match.record)
    return {
        "reason": "object_reclassified",
        "stated_class": match.stated_class,
        "objects": [{"kn_id": key, "class": state.objects[key].entity_class} for key in owners],
        "settled": bool(takers(state, match.record, match.stated_class)),
        "settled_by": (
            f"Remove {match.record.key} from {match.record.source}, or reclassify the object to "
            f"{match.stated_class} in KN. Reject this item when the record is removed or stays out."
        ),
    }
