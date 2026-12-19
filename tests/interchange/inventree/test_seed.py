"""The seed loads the catalogue once, by natural keys, and checks it against the API."""

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from kn.interchange.inventree.seed import KINDS, SeedError, load_catalogue, seed, verify

CATALOGUE = (
    Path(__file__).resolve().parents[2] / "fixtures" / "inventree" / "seed" / "catalogue.json"
)
# How the fake API answers a filter: the field of the stored object that it compares.
FILTER_FIELDS = {"model_type": "model_type", "model_id": "model_id", "template": "template"}


class FakeApi:
    """An in-memory stand-in for the list and create endpoints that the seed uses."""

    def __init__(self) -> None:
        self.objects: dict[str, list[dict[str, Any]]] = {kind.path: [] for kind in KINDS}
        self.created = 0

    def items(self, path: str, **filters: str | int) -> Iterator[dict[str, Any]]:
        for obj in self.objects[path]:
            if all(obj.get(FILTER_FIELDS.get(key, key)) == value for key, value in filters.items()):
                yield obj

    def create(self, path: str, body: dict[str, Any]) -> dict[str, Any]:
        self.created += 1
        obj = dict(body, pk=self.created)
        self.objects[path].append(obj)
        return obj

    def get(self, path: str, **_filters: str | int) -> dict[str, Any]:
        prefix, _, key = path.rstrip("/").rpartition("/")
        return next(item for item in self.objects[prefix + "/"] if item["pk"] == int(key))

    def update(self, path: str, body: dict[str, Any]) -> dict[str, Any]:
        found = self.get(path)
        found.update(body)
        return found


def test_the_catalogue_is_created_once_and_verified() -> None:
    catalogue = load_catalogue(CATALOGUE)
    api = FakeApi()
    summary = seed(api, catalogue)  # type: ignore[arg-type]
    expected = {section: len(items) for section, items in catalogue.items()}
    assert {section: created for section, (created, _) in summary.items()} == expected
    assert verify(api, catalogue) == expected  # type: ignore[arg-type]
    rerun = seed(api, catalogue)  # type: ignore[arg-type]
    assert {created for created, _ in rerun.values()} == {0}
    assert api.created == sum(expected.values())


def test_references_resolve_to_the_created_objects() -> None:
    api = FakeApi()
    seed(api, load_catalogue(CATALOGUE))  # type: ignore[arg-type]
    categories = {c["name"]: c for c in api.objects["/api/part/category/"]}
    assert categories["Resistors"]["parent"] == categories["Passives"]["pk"]
    supplier_parts = {s["SKU"]: s for s in api.objects["/api/company/part/"]}
    breaks = [
        b
        for b in api.objects["/api/company/price-break/"]
        if b["part"] == supplier_parts["SSX-0001"]["pk"]
    ]
    assert sorted(b["quantity"] for b in breaks) == [1, 100]


def test_a_missing_object_fails_the_verification() -> None:
    catalogue = load_catalogue(CATALOGUE)
    api = FakeApi()
    seed(api, catalogue)  # type: ignore[arg-type]
    api.objects["/api/attachment/"].pop()
    with pytest.raises(SeedError, match="attachments: 0 objects match"):
        verify(api, catalogue)  # type: ignore[arg-type]


def test_a_duplicate_object_stops_the_seed() -> None:
    catalogue = load_catalogue(CATALOGUE)
    api = FakeApi()
    seed(api, catalogue)  # type: ignore[arg-type]
    api.objects["/api/company/"].append(dict(api.objects["/api/company/"][0], pk=999))
    with pytest.raises(SeedError, match="companies: 2 objects match"):
        seed(api, catalogue)  # type: ignore[arg-type]


def test_an_unknown_reference_and_a_missing_section_are_refused(tmp_path: Path) -> None:
    catalogue = load_catalogue(CATALOGUE)
    catalogue["parts"][0]["category"] = "nowhere"
    with pytest.raises(SeedError, match="unknown categories 'nowhere'"):
        seed(FakeApi(), catalogue)  # type: ignore[arg-type]
    path = tmp_path / "catalogue.json"
    path.write_text('{"categories": []}', encoding="utf-8")
    with pytest.raises(SeedError, match="missing sections"):
        load_catalogue(path)
