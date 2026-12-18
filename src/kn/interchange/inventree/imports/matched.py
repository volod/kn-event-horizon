"""The objects that one import resolved, and the source records that stand for them."""

from dataclasses import dataclass, field

from kn.archive.model import Metadata
from kn.identity.model import SourceKey
from kn.identity.state import State
from kn.interchange.inventree.imports.acquire import ObjectKey
from kn.interchange.inventree.imports.batch import Item
from kn.interchange.inventree.imports.identify import Resolved
from kn.interchange.inventree.imports.ledger import Bound


@dataclass(slots=True)
class Matched:
    """The resolved objects of one import. A variant and a product page have no binding."""

    objects: dict[ObjectKey, Resolved] = field(default_factory=dict)
    # By supplier part key. Offers of one part in the same packaging share a variant.
    variants: dict[str, Resolved] = field(default_factory=dict)
    # The supplier part that first states a variant, by the variant's record key.
    variant_items: dict[str, Item] = field(default_factory=dict)
    pages: dict[str, Resolved] = field(default_factory=dict)
    unlisted: dict[ObjectKey, Resolved] = field(default_factory=dict)
    reasons: dict[ObjectKey, str] = field(default_factory=dict)
    copies: list[Bound] = field(default_factory=list)


def source_key(source_id: str, resource: str, key: str, part: str = "") -> SourceKey:
    """`<resource>:<pk>`, so a record is `inventree:<instance>:<model>:<pk>` by its source."""
    return SourceKey(source=source_id, key=f"{resource}:{key}{part}")


def delivered(state: State, record: SourceKey, capture: Metadata) -> int | None:
    """The journal position at which this capture of the record was tracked."""
    version = state.version_keys.get((record.source, record.key, capture.fetch_id))
    if version is not None:
        return state.positions[version]
    sightings = (
        state.sightings.get((item, capture.fetch_id))
        for item in state.record_versions.get(record.record_id, ())
    )
    return next((at for at in sightings if at is not None), None)
