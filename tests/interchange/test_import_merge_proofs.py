"""A reader of an export makes each merge that the exported identifiers prove."""

import pytest

from kn.evidence.ranking import Audience
from kn.interchange.errors import InterchangeError
from kn.interchange.export.model import Snapshot
from kn.interchange.export.package import build_package
from kn.interchange.import_read import open_package
from kn.interchange.load import load
from kn.quality.project_root import discover_project_root
from tests.interchange.builders import ORG, OTHER_PART, PART
from tests.interchange.test_export_identifiers import (
    ENDED,
    MERGED,
    PRIVATE,
    _key,
    _merge,
    _snapshot,
)


def _open(snapshot: Snapshot) -> dict[str, tuple[str, tuple[tuple[str, str], ...]]]:
    """The merges that a reader of the package accepts."""
    contract = load(discover_project_root())
    payload = build_package(
        snapshot, contract, Audience(), producer_instance_id="fixture", watermark=None
    )
    merges = open_package(payload, contract).merges
    return {key: (merge.survivor, merge.shared) for key, merge in merges.items()}


@pytest.mark.parametrize("survivor_holds", [False, True])
def test_a_reader_makes_a_merge_from_the_proof_on_either_object(survivor_holds: bool) -> None:
    value, other = ("1", ORG) if not survivor_holds else ("2", PART)
    snapshot = _snapshot(
        _key(PART, "1"), _key(ORG, "2"), _merge(PART, ORG, _key(other, value, MERGED))
    )
    assert _open(snapshot) == {PART: (ORG, (("gtin", value),))}


def test_a_reader_joins_a_chain_in_its_last_survivor() -> None:
    snapshot = _snapshot(
        _key(PART, "1"),
        _key(ORG, "2"),
        _key(OTHER_PART, "3"),
        _merge(PART, ORG, _key(ORG, "1", MERGED)),
        _merge(ORG, OTHER_PART, _key(OTHER_PART, "2", MERGED)),
    )
    survivors = {key: merge[0] for key, merge in _open(snapshot).items()}
    assert survivors == {PART: OTHER_PART, ORG: OTHER_PART}


def test_a_reader_refuses_a_merge_without_a_current_proof() -> None:
    unproven = _snapshot(_key(PART, "1"), _key(ORG, "2"), _merge(PART, ORG))
    events = [
        _key(PART, "1", valid_to=ENDED),
        _key(ORG, "2"),
        _merge(PART, ORG, _key(ORG, "1", MERGED)),
    ]
    for snapshot in (unproven, _snapshot(*events)):
        with pytest.raises(InterchangeError, match="shared authoritative identifier"):
            _open(snapshot)
    assert _open(_snapshot(*events, _key(ORG, "1", ENDED))) == {PART: (ORG, (("gtin", "1"),))}


def test_a_private_proof_beside_the_value_of_another_issuer_is_enough() -> None:
    private = {"namespace": PRIVATE}
    snapshot = _snapshot(
        _key(OTHER_PART, "42", **private | {"issuer": "other"}),
        _key(PART, "42", **private),
        _key(ORG, "2"),
        _merge(PART, ORG, _key(ORG, "42", MERGED, **private)),
    )
    assert _open(snapshot) == {PART: (ORG, ((PRIVATE, "42"),))}
