"""A claim of another producer keeps that producer's instance, key and record version."""

from kn.interchange.export.model import ObjectSnapshot, Reading, Snapshot, attributed
from tests.interchange.builders import FETCHED, ORG
from tests.sample_keys import sample_key

REFERENCE = ("producer_instance_id", "claim_key", "record_version")


def test_an_export_names_itself_only_on_its_own_claims() -> None:
    own = {"claim_key": sample_key("claim", "own"), "record_version": "1"}
    foreign = {**own, "claim_key": sample_key("claim", "foreign"), REFERENCE[0]: "other-instance"}
    readings = tuple(
        Reading(field_id, "added", provenance=provenance)
        for field_id, provenance in (("a", own), ("b", foreign), ("c", None))
    )
    part = ObjectSnapshot(ORG, "core.organization", "active", readings=readings)
    (found,) = attributed(Snapshot(FETCHED, (part,)), "this-instance").objects
    assert [item.provenance for item in found.readings] == [
        {REFERENCE[0]: "this-instance", **own},
        foreign,
        None,
    ]
