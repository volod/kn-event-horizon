"""What KN wrote in InvenTree and has no value for any more.

KN deletes nothing there, so its last value stays and looks current: a price that its vendor took back,
or a limit whose source was withdrawn. A plan has nothing to write in its place, so it names the field
until the owner clears it or deletes the object. A value that the owner put there is not KN's.
"""

from collections import defaultdict
from collections.abc import Collection, Iterable, Iterator, Mapping

from kn.interchange.inventree.export.choose import Candidate
from kn.interchange.inventree.export.grouping import groups_of
from kn.interchange.inventree.export.model import OUTDATED, Blocked
from kn.interchange.inventree.export.parameters import TEMPLATE
from kn.interchange.inventree.export.roles import ROLE
from kn.interchange.inventree.export.shapes import Link, Remote, holds
from kn.interchange.ledger.model import Binding, FieldOwner
from kn.interchange.model import InterchangeContract
from kn.interchange.sync.sent import SentValues

# A resource, a KN ID and a series, as a binding and a group have them.
type Place = tuple[str, str, str]
# The fields without a value of KN, by the place of their object.
type Ended = Mapping[Place, tuple[str, ...]]


def ended_fields(
    chosen: tuple[Candidate, ...],
    bindings: Collection[Binding],
    last_writes: SentValues,
    owners: Iterable[FieldOwner],
) -> Ended:
    """The fields of bound objects that KN owns and wrote, and has no value to send for.

    The name and the unit of a template come from its parameters, and the flags of a company have
    rules of their own (`roles`).
    """
    owned = {(row.resource, row.field_id) for row in owners if row.owner == "kn"}
    sent: dict[tuple[str, str], list[str]] = defaultdict(list)
    for resource, key, field_id in last_writes:
        if resource != TEMPLATE and field_id != ROLE and (resource, field_id) in owned:
            sent[resource, key].append(field_id)
    stated = {
        (group.resource, group.kn_id, group.series): {item.field_id for item in group.fields}
        for group in groups_of(chosen)
    }
    found: dict[Place, tuple[str, ...]] = {}
    for item in bindings:
        place = (item.resource, item.subject, item.series)
        held = sent.get((item.resource, item.counterpart_key), [])
        ended = sorted(set(held) - stated.get(place, set()))
        if item.ended_at is None and ended:
            found[place] = tuple(ended)
    return found


def outdated(
    ended: Ended,
    bound: Mapping[Place, Binding],
    remotes: Mapping[tuple[str, str], Remote],
    last_writes: SentValues,
    owners: Mapping[Link, str],
    contract: InterchangeContract,
) -> Iterator[Blocked]:
    """The ended fields in which InvenTree still shows what KN left there."""
    for place, fields in sorted(ended.items()):
        key = bound[place].counterpart_key
        remote = remotes.get((place[0], key))
        if remote is None:
            continue
        left = [
            field_id
            for field_id in fields
            if any(
                _shows(contract, remote, field_id, item.value, owners)
                for item in last_writes[place[0], key, field_id]
            )
        ]
        if left:
            yield Blocked(*place, f"{OUTDATED}{', '.join(left)} (key {key})")


def _shows(
    contract: InterchangeContract,
    remote: Remote,
    field_id: str,
    sent: object,
    owners: Mapping[Link, str],
) -> bool:
    if sent is None:
        return False
    link = remote.links.get(field_id)
    current = remote.values.get(field_id) if link is None else owners.get(link)
    return holds(contract, field_id, sent, current, None)
