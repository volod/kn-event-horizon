"""The declared pairs of entity classes that one object cannot have together."""

import json
from collections.abc import Iterator
from pathlib import Path

import pytest

from kn.contracts.diagnostics import ContractError
from kn.identity.disjoint import excluded
from kn.identity.events import Event
from kn.identity.model import ClassStated, Link, Mint
from kn.identity.state import State, replay
from kn.interchange.load import load
from kn.interchange.model import document_name
from kn.quality.project_root import discover_project_root
from kn.semantic import Snapshot, disjoint, validate_model
from kn.semantic.disjoint import CORE_SEEDS, disjoint_pairs
from tests.identity.fixtures import KEY, OTHER, A
from tests.identity.test_state import append
from tests.semantic.conftest import REFERENCES

ORGANIZATION, PART = "core.organization", "core.manufacturer_part"
NEW = "core.test_fixture"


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


@pytest.fixture
def extended(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """The packaged ontology with one new class that is disjoint from a part."""
    document = json.loads(CORE_SEEDS.read_bytes())
    document["snapshot"]["entity_classes"].append({"id": NEW, "parent_id": None})
    document["snapshot"]["disjoint_classes"].append({"class_id": PART, "other_id": NEW})
    path = tmp_path / "core.json"
    path.write_text(json.dumps(document), "ascii")
    monkeypatch.setattr(disjoint, "CORE_SEEDS", path)
    disjoint_pairs.cache_clear()
    yield
    disjoint_pairs.cache_clear()


def test_a_new_ontology_row_takes_effect_without_a_code_change(extended: None) -> None:
    state = _organization_and_new()
    assert state.classes.of(A) == (ORGANIZATION, NEW)
    assert excluded(state, A, PART)
    assert not excluded(state, A, NEW)


def test_a_class_without_a_pair_excludes_nothing() -> None:
    assert not excluded(_organization_and_new(), A, "core.another_fixture")


def _organization_and_new() -> State:
    events: tuple[Event, ...] = ()
    for payload in (
        Mint(kn_id=A, entity_class=ORGANIZATION, anchor=KEY),
        Link(record=OTHER, kn_id=A, method="existing_link"),
        ClassStated(kn_id=A, entity_class=NEW, record=OTHER),
    ):
        events = append(events, payload)
    return replay(events)
