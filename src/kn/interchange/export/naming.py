"""The objects that an audience may read by name. A package and a plan leave out every other one."""

from collections.abc import Mapping

from kn.evidence.ranking import Audience
from kn.interchange.export.evidenced import Shown, is_complete, readable_attributes
from kn.interchange.export.model import Snapshot
from kn.interchange.model import InterchangeContract

# The readable identity attributes by field, for each object that has a complete key among them.
type Named = Mapping[tuple[str, str], Mapping[str, Shown]]


def named_objects(snapshot: Snapshot, contract: InterchangeContract, audience: Audience) -> Named:
    """By class and KN ID. An object has one entry for each class that it is complete in."""
    found: dict[tuple[str, str], Mapping[str, Shown]] = {}
    for item in snapshot.objects:
        spec = contract.classes_by_id.get(item.class_id)
        if spec is None:
            continue
        shown = readable_attributes(item.attributes, spec.blocking_keys, audience)
        if is_complete(shown, spec.blocking_keys):
            found[item.class_id, item.kn_id] = shown
    return found
