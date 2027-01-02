"""The declared pairs of entity classes that one object cannot have together."""

import json

import pytest

from kn.contracts.diagnostics import ContractError
from kn.interchange.load import load
from kn.interchange.model import document_name
from kn.quality.project_root import discover_project_root
from kn.semantic import Snapshot, validate_model
from kn.semantic.disjoint import CORE_SEEDS, disjoint_pairs
from tests.semantic.conftest import REFERENCES

ORGANIZATION, PART = "core.organization", "core.manufacturer_part"


@pytest.mark.parametrize(
    ("change", "rule"),
    [
        ({"class_id": "space.demo.Satellite", "other_id": "space.demo.Organization"}, "disjoint"),
        ({"other_id": "space.demo.Organization"}, "disjoint"),
        ({"other_id": "space.demo.unknown"}, "endpoint"),
    ],
)
def test_a_pair_names_two_known_classes_in_one_order(
    model: Snapshot, change: dict[str, str], rule: str
) -> None:
    model["disjoint_classes"][0].update(change)
    with pytest.raises(ContractError, match=rf"semantic\.{rule}"):
        validate_model(model, REFERENCES)


def test_every_object_class_of_a_package_has_an_ontology_row() -> None:
    contract = load(discover_project_root())
    exported = {
        name for name in contract.classes_by_id if document_name(contract, name) == "object_record"
    }
    snapshot = json.loads(CORE_SEEDS.read_bytes())["snapshot"]
    assert exported == {row["id"] for row in snapshot["entity_classes"]}
    others = exported - {ORGANIZATION}
    assert disjoint_pairs() == {frozenset({ORGANIZATION, name}) for name in others}
