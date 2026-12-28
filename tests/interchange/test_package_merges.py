"""The package must prove its own merges, independent of the local registry."""

import pytest

from kn.interchange.errors import InterchangeError
from kn.interchange.import_read import open_package
from kn.interchange.load import load
from kn.quality.project_root import discover_project_root
from tests.interchange.builders import FETCHED, OTHER_PART, PART, SPLIT_LEFT
from tests.interchange.test_package_import import _part, _sealed

CONTRACT = load(discover_project_root())
KEY = {"authority": "authoritative", "namespace": "gtin", "native_id": "12345678"}


@pytest.mark.parametrize(
    "change",
    [
        {"authority": "weak"},
        {"namespace": "other"},
        {"native_id": "87654321"},
        {"valid_to": FETCHED},
        {"valid_from": "2027-01-01T00:00:00Z"},
    ],
)
@pytest.mark.parametrize("side", [0, 1])
def test_both_records_need_the_same_current_authoritative_key(
    change: dict[str, str], side: int
) -> None:
    source = _part(CONTRACT) | {"lifecycle": {"state": "merged", "redirects": [OTHER_PART]}}
    target = _part(CONTRACT) | {"kn_id": OTHER_PART}
    for index, record in enumerate([source, target]):
        record["identifiers"] = [KEY | change if index == side else KEY]
    with pytest.raises(InterchangeError, match="a merge needs a shared authoritative identifier"):
        open_package(_sealed(source, target), CONTRACT)


def test_a_split_still_cannot_be_imported() -> None:
    source = _part(CONTRACT) | {
        "lifecycle": {"state": "split", "redirects": [OTHER_PART, SPLIT_LEFT]}
    }
    with pytest.raises(InterchangeError, match="split import is not supported"):
        open_package(_sealed(source), CONTRACT)


def test_a_redirect_cycle_has_no_survivor() -> None:
    source = _part(CONTRACT) | {"lifecycle": {"state": "merged", "redirects": [OTHER_PART]}}
    target = _part(CONTRACT) | {
        "kn_id": OTHER_PART,
        "lifecycle": {"state": "merged", "redirects": [PART]},
    }
    source["identifiers"] = target["identifiers"] = [KEY]
    with pytest.raises(InterchangeError, match="survivor"):
        open_package(_sealed(source, target), CONTRACT)
