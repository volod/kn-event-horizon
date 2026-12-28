"""Each source record names the relation its claims belong to, so a part keeps every substitute."""

from collections.abc import Sequence

import pytest

from kn.identity.model import SourceKey
from kn.interchange.export.model import ExportLoss, RelationSnapshot
from kn.interchange.export.observations import TARGET_REASON, Statement, collect_observations
from kn.interchange.export.ties import DISPUTED
from kn.interchange.package_records import field_record, record_source, stating_record
from tests.interchange.builders import OTHER_PART, PART, SUCCESSOR
from tests.interchange.test_interchange_key_independence import (
    _CLASSES,
    CONTRACT,
    EARLY,
    LATE,
    NOT_FOUND,
    _reading,
)
from tests.key_schemes import SCHEMES, keys_from

RELATION = "core.substitute_relation"
TARGET = "substitute.target_part"
KIND = "substitute.kind"
DECLARER = "substitute.declared_by"
LATER = "2026-07-01T00:00:00Z"
UNKNOWN_PART = "kn:019b76da-a800-7000-8000-0000000000ff"

type Claimed = tuple[str, str, object, str]
type Relation = dict[str, object]


def _statements(*claimed: Claimed) -> list[Statement]:
    """One claim for each record, field, value and time, in the order of their claim keys."""
    found = [
        Statement(
            PART,
            RELATION,
            field_id,
            {},
            _reading(f"{record}/{field_id}/{value}", field_id, value, at),
            SourceKey(source="fixture", key=record),
        )
        for record, field_id, value, at in claimed
    ]
    return sorted(found, key=lambda item: str((item.reading.provenance or {})["claim_key"]))


def _declared(record: str, target: object, kind: str, declarer: str, at: str) -> list[Claimed]:
    return [
        (record, TARGET, target, at),
        (record, KIND, kind, at),
        (record, DECLARER, declarer, at),
    ]


def _collected(statements: Sequence[Statement]) -> tuple[list[Relation], list[ExportLoss]]:
    _, relations, omissions = collect_observations(statements, _CLASSES, CONTRACT)
    return [_shown(item) for item in relations], list(omissions)


def _shown(item: RelationSnapshot) -> Relation:
    values = {reading.field_id: reading.value for reading in item.readings}
    assert values.pop(TARGET) == item.target_kn_id
    return {"target": item.target_kn_id, "revised": item.revised_at, **values}


def _relation(target: str, kind: str, declarer: str, at: str) -> Relation:
    return {"target": target, "revised": at, KIND: kind, DECLARER: declarer}


FIRST = _declared("a", OTHER_PART, "drop_in", "manufacturer", LATE)
FIRST_RELATION = _relation(OTHER_PART, "drop_in", "manufacturer", LATE)


@pytest.mark.parametrize("scheme", SCHEMES)
@pytest.mark.parametrize("at", [LATE, EARLY], ids=["one-time", "different-times"])
def test_two_substitutes_keep_their_own_kind_and_declarer(scheme: str, at: str) -> None:
    with keys_from(scheme):
        found = _collected(
            _statements(*FIRST, *_declared("b", SUCCESSOR, "upgrade", "distributor", at))
        )
    second = _relation(SUCCESSOR, "upgrade", "distributor", at)
    assert found == ([FIRST_RELATION, second], [])


@pytest.mark.parametrize("scheme", SCHEMES)
def test_records_that_state_one_target_are_one_relation(scheme: str) -> None:
    other = _declared("c", SUCCESSOR, "upgrade", "distributor", LATE)
    with keys_from(scheme):
        later = _collected(
            _statements(
                *FIRST, *other, *_declared("b", OTHER_PART, "cross_reference", "analyst", EARLY)
            )
        )
        disputed = _collected(
            _statements(
                *FIRST, *other, *_declared("b", OTHER_PART, "cross_reference", "manufacturer", LATE)
            )
        )
    kept = _relation(SUCCESSOR, "upgrade", "distributor", LATE)
    assert later == ([FIRST_RELATION, kept], [])
    assert disputed == ([kept], [ExportLoss(DISPUTED, RELATION, PART, KIND)])


def test_equal_statements_of_two_records_cite_the_first_journaled() -> None:
    """The records interleave, so the order of the records is not the order of the statements."""
    kinds = [item for name in ("b", "a") for item in _statements((name, KIND, "drop_in", LATE))]
    targets = [
        item for name in ("a", "b") for item in _statements((name, TARGET, OTHER_PART, LATE))
    ]
    _, (relation,), _ = collect_observations([*targets, *kinds], _CLASSES, CONTRACT)
    cited = {item.field_id: item.provenance for item in relation.readings}
    assert cited == {
        TARGET: targets[0].reading.provenance,
        KIND: kinds[0].reading.provenance,
    }


@pytest.mark.parametrize("scheme", SCHEMES)
@pytest.mark.parametrize("at", [LATE, EARLY], ids=["one-time", "set-that-grew"])
def test_two_targets_of_one_record_are_a_conflict_beside_another_substitute(
    scheme: str, at: str
) -> None:
    """Only the members of a set are current together; a scalar supersedes its earlier value."""
    unclear = [("b", TARGET, OTHER_PART, at), ("b", TARGET, SUCCESSOR, LATE)]
    with keys_from(scheme):
        found = _collected(_statements(*FIRST, *unclear, ("b", KIND, "upgrade", LATE)))
    assert found == ([FIRST_RELATION], [ExportLoss(DISPUTED, RELATION, PART, TARGET)])


def test_a_set_that_lost_a_target_keeps_the_one_it_still_states() -> None:
    found = _collected(_statements(*FIRST, ("a", TARGET, None, LATER)))
    assert found == ([FIRST_RELATION], [])


@pytest.mark.parametrize("scheme", SCHEMES)
@pytest.mark.parametrize("target", [None, NOT_FOUND, UNKNOWN_PART, PART])
def test_a_record_without_a_usable_target_leaves_other_substitutes_alone(
    scheme: str, target: object
) -> None:
    with keys_from(scheme):
        found = _collected(
            _statements(*FIRST, *_declared("b", target, "upgrade", "distributor", LATER))
        )
    assert found == ([FIRST_RELATION], [ExportLoss(TARGET_REASON, RELATION, PART)])


def test_two_records_without_a_target_are_two_losses() -> None:
    found = _collected(
        _statements(
            *_declared("a", None, "drop_in", "manufacturer", LATE),
            *_declared("b", None, "upgrade", "distributor", LATE),
        )
    )
    assert found == ([], [ExportLoss(TARGET_REASON, RELATION, PART)] * 2)


def test_the_fields_of_one_package_record_name_that_record() -> None:
    def relation(target: str) -> SourceKey:
        document = {"class": RELATION, "source_kn_id": PART, "target_kn_id": target, "fields": []}
        return record_source("other", document)

    first, second = relation(OTHER_PART), relation(SUCCESSOR)
    assert first != second
    for field_id in (TARGET, KIND):
        assert stating_record(field_record(first, field_id), field_id) == first
        assert stating_record(field_record(second, field_id), field_id) == second
    # A record of another source is one record, whatever its key looks like.
    native = SourceKey(source="supplier:api", key=f"LM358#{KIND}")
    assert stating_record(native, KIND) == native
    assert stating_record(first, KIND) == first
