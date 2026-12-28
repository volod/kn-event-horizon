"""Whether a package came from this instance when it was imported.

The instance ID of the environment can change after an import, and the `--producer` flag can name
another one. The rights of the claims and the owner of each package ID follow from the answer, so a
replay takes it from the import.
"""

from kn.identity.events import Event
from kn.identity.model import Link, Mint
from kn.identity.state import RecordKey, State, record_key
from kn.interchange.errors import InterchangeError
from kn.interchange.import_identity import object_source, owner_id
from kn.interchange.import_model import ACTOR, FOREIGN_CODE, OWN_CODE, OpenedPackage


def own_import(
    code_sha256: str, state: State, opened: OpenedPackage, record_id: str, fallback: bool
) -> bool:
    """Whether the capture was imported as a package of this instance.

    A capture of an earlier rule does not name it, but its import can have left events that only one
    kind of import writes. Without them, own objects of an earlier package of the same producer
    decide, and otherwise `fallback`, which compares the producer with the present instance ID.
    """
    if code_sha256 in {OWN_CODE, FOREIGN_CODE}:
        return code_sha256 == OWN_CODE
    marks = _marks(state, opened)
    written = {own for own, evidence in marks if evidence == record_id}
    if written:
        return True in written
    return fallback or any(own for own, _ in marks)


def _marks(state: State, opened: OpenedPackage) -> list[tuple[bool, str]]:
    """The kind of import that gave each package ID its object, and the package that was imported."""
    producer = str(opened.manifest["producer_instance_id"])
    named: dict[RecordKey, str] = {}
    for record in opened.records:
        try:
            kn_id = owner_id(record)
        except InterchangeError:
            continue
        named[record_key(object_source(producer, kn_id))] = kn_id
    first: dict[RecordKey, Event] = {}
    for item in state.events:
        if isinstance(item.payload, Mint | Link):
            source = item.payload.anchor if isinstance(item.payload, Mint) else item.payload.record
            if (key := record_key(source)) in named:
                first.setdefault(key, item)
    found = ((_own(state, named[key], item), item.evidence) for key, item in first.items())
    return [(own, evidence) for own, evidence in found if own is not None]


def _own(state: State, kn_id: str, item: Event) -> bool | None:
    """What the first event of a package object tells, or None when both kinds can write it."""
    payload = item.payload
    if item.actor != ACTOR or not isinstance(payload, Mint | Link):
        return None
    # The importer mints or links an own object itself. A link of the matching engine names its match.
    if payload.kn_id == kn_id:
        return True if isinstance(payload, Mint) or payload.match_id is None else None
    # An own import leaves each ID that it lists as an object of this instance.
    return None if kn_id in state.objects else False
