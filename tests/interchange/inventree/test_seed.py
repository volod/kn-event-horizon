"""The seed loads the catalogue once, by natural keys, and checks it against the API."""

from collections.abc import Iterator
from pathlib import Path
from typing import Any

from kn.interchange.inventree.seed import KINDS, load_catalogue, seed, verify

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
