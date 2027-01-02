"""Claims and typed space rows stay equal when a batch stops between them or a version comes late."""

from typing import Any

import pytest

from kn.evidence.store import evidence_tables
from kn.identity.model import Merge
from kn.review import facts
from tests.engine.space_source import SpaceSource, number, only
from tests.engine.test_curated_run import profile as profile
from tests.engine.test_retired_records import _change
from tests.engine.test_snapshot import rows
from tests.engine.test_space_rows import _again, _ended, _with
from tests.engine.test_space_rows import source as source

TARIFF = "tariff_observation"
CONTENT = ("recurring_amount", "promotion", "valid_from", "valid_to")


def _stops(source: SpaceSource, monkeypatch: pytest.MonkeyPatch, change: Any) -> None:
    """The change stops after its claims and facts are written and before its rows are."""

    def stop(*_: object, **__: object) -> None:
        raise KeyboardInterrupt

    before = source.tables(), _claims(source)
    with monkeypatch.context() as patch:
        patch.setattr(facts, "project", stop)
        with pytest.raises(KeyboardInterrupt):
            change()
    assert (source.tables(), _claims(source)) == before


def _claims(source: SpaceSource) -> list[str]:
    return [
        row["claim_key"] for row in rows(source.engine, evidence_tables()["claims"], "claim_key")
    ]


@pytest.mark.heavy
def test_a_change_that_stops_between_claims_and_rows_is_completed(
    source: SpaceSource, monkeypatch: pytest.MonkeyPatch
) -> None:
    other = _again("organization", "organization-2", legal_name="Other") | {"object": "second"}
    records = [*only(TARIFF, "organization_alias"), other]
    _stops(source, monkeypatch, lambda: source.load(records))
    assert _ended(source.load(records)) == ("success", [])
    assert len(source.tables()[TARIFF]) == 1

    corrected = _with(records, TARIFF, recurring_amount=60)
    corrected = _with(corrected, "organization", legal_name="Renamed")
    _stops(source, monkeypatch, lambda: source.load(corrected))
    assert _ended(source.load(corrected)) == ("success", [])
    assert [row["recurring_amount"] for row in source.tables()[TARIFF]] == [60]

    # The journal already has the merge, and the next load completes it.
    kept, merged = source.owner("organization"), source.owner("organization-2")
    merge = Merge(kn_id=merged, survivor=kept)
    _stops(source, monkeypatch, lambda: _change(source.engine, source.root, merge))
    source.load(_with(corrected, TARIFF, recurring_amount=70))
    assert [row["kn_id"] for row in source.tables()["organization"]] == [kept]
    assert [row["recurring_amount"] for row in source.tables()[TARIFF]] == [70]
    source.rebuilds_alike()


VERSIONS: dict[int, dict[str, Any]] = {
    1: {"recurring_amount": 50, "promotion": None, "start": "2026-01-01", "end": "2026-06-30"},
    # A late correction of the first version, which names the tax rule that no later one repeats.
    2: {"recurring_amount": 55, "tax_inclusion": "net", "start": "2026-02-01", "end": "2026-06-30"},
    3: {
        **{"recurring_amount": 70, "promotion": "Three months free", "start": "2026-07-01"},
        "revision_kind": "scheduled",
    },
}


@pytest.mark.heavy
@pytest.mark.parametrize("arrival", [(1, 2, 3), (1, 3, 2), (3, 2, 1)])
def test_a_late_version_gives_the_readings_of_an_arrival_in_order(
    source: SpaceSource, arrival: tuple[int, ...]
) -> None:
    mapping = source.profile.config["mapping"]
    mapping["version_field"] = "version"
    times = {"start": "valid_from", "end": "valid_to"}
    mapping["time_fields"] = [
        {"native": name, "semantics": slot, "timezone": "UTC"} for name, slot in times.items()
    ]
    columns = {f"{TARIFF}.valid_from", f"{TARIFF}.valid_to"}
    mapping["fields"] = [item for item in mapping["fields"] if item["native"] not in columns]
    source.profile.save()
    for version in arrival:
        source.load([_versioned(item, version) for item in only(TARIFF)])
    found = [
        tuple(row[name] if name not in times.values() else _day(row[name]) for name in CONTENT)
        for row in source.tables()[TARIFF]
    ]
    assert sorted(found) == [
        (number(55), None, "2026-02-01", "2026-06-30"),
        (number(70), "Three months free", "2026-07-01", None),
    ]
    assert {row["tax_inclusion"] for row in source.tables()[TARIFF]} == {"net"}
    source.rebuilds_alike()


@pytest.mark.parametrize("more", [{}, {"tariff_plan.named_offer": "Late name"}])
def test_a_late_version_without_a_new_observed_value_adds_its_reading(
    source: SpaceSource, monkeypatch: pytest.MonkeyPatch, more: dict[str, Any]
) -> None:
    """It repeats what the newer version states, and can state something about an object too."""
    source.profile.config["mapping"]["version_field"] = "version"
    source.profile.save()
    newer = [
        {**item, "version": "2" if item["id"] == TARIFF else "1", "revision_kind": "scheduled"}
        for item in only(TARIFF)
    ]
    late = [
        {**{name: value for name, value in item.items() if name != f"{TARIFF}.promotion"}, **more}
        | {"version": "1"}
        for item in newer
        if item["id"] == TARIFF
    ]
    source.load(newer)
    _stops(source, monkeypatch, lambda: source.load(late))
    assert _ended(source.load(late)) == ("success", [])
    found = {row["promotion"] for row in source.tables()[TARIFF]}
    assert found == {None, f"{TARIFF} promotion"}
    source.rebuilds_alike()


def _versioned(item: dict[str, Any], version: int) -> dict[str, Any]:
    """The tariff record as this version states it. The other records have one version."""
    if item["id"] != TARIFF:
        return {**item, "version": "1"}
    optional = {f"{TARIFF}.{name}" for name in ("promotion", "tax_inclusion")}
    stated = {name: value for name, value in item.items() if name not in optional}
    own = {"start", "end", "revision_kind"}
    values = VERSIONS[version].items()
    named = {name if name in own else f"{TARIFF}.{name}": value for name, value in values}
    return {**stated, **named, "version": str(version)}


def _day(value: Any) -> str | None:
    return None if value is None else value.date().isoformat()
