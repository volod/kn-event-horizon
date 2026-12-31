"""An import reads the details that KN keeps in the metadata of a parameter."""

from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

import pytest
import sqlalchemy as sa

from kn.contracts.model import decimal_text
from kn.identity.journal import Journal
from kn.interchange.inventree.export.current import read_known
from tests.interchange.inventree.import_support import (
    INSTANCE,
    SOURCE,
    ProfileFile,
    claims,
    current_ledger,
    rebuild_all,
    run,
    signature,
)
from tests.interchange.inventree.instance_site import InstanceSite
from tests.interchange.inventree.planted import bind, write

CLASS = "core.parameter_observation"
QUALIFIER, CONDITIONS = "parameter.qualifier", "parameter.conditions"
MIN, TYP, MAX = "parameter.min", "parameter.typ", "parameter.max"
TEMPLATE = "KN Seed Resistance"
WRITTEN: dict[str, Any] = {
    QUALIFIER: "absolute_maximum",
    CONDITIONS: {"temperature_k": 298.15, "supply": {"unit": "V", "value": "3.30"}},
    MIN: "9000",
    MAX: "11000",
    "parameter.normalized_unit": "ohm",
}

type Runner = Callable[..., dict[str, Any]]


@pytest.fixture
def imported(
    import_engine: sa.Engine,
    instance_profile: ProfileFile,
    instance_site: InstanceSite,
    caplog: pytest.LogCaptureFixture,
) -> Runner:
    return lambda *arguments, **options: run(instance_profile, caplog, *arguments, **options)


def _export(profile: ProfileFile, site: InstanceSite, key: str = "1") -> str:
    """KN has written a parameter of the first part with its details. Returns the part's KN ID."""
    rows = current_ledger(profile).bindings
    part = next(row.kn_id for row in rows if (row.resource, row.counterpart_key) == ("part", "1"))
    assert part is not None
    binding = bind(profile, "parameter", CLASS, key, part, series=f"rating.p{key}")
    for field_id, value in WRITTEN.items():
        write(profile, binding, field_id, value, datetime.now(UTC))
    site.metadata["parameter", int(key)] = {"fields": dict(WRITTEN)}
    return part


def _stated(engine: sa.Engine, field_id: str) -> list[tuple[Any, str]]:
    """The value and the conditions of each claim that the instance states for a field."""
    found = [
        row for row in claims(engine) if (row["source_id"], row["field_id"]) == (SOURCE, field_id)
    ]
    return [
        (
            row["value_text"] if row["value_number"] is None else decimal_text(row["value_number"]),
            row["conditions_json"],
        )
        for row in sorted(found, key=lambda row: row["recorded_at"])
    ]


def _observed(engine: sa.Engine, profile: ProfileFile, part: str) -> dict[str, Any]:
    """The one observation of the exported parameter that a plan and a package read."""
    known = read_known(engine, profile.data_dir, INSTANCE, "internal", SOURCE)
    (found,) = (
        {item.field_id: item.value for item in observed.readings if item.has_value}
        for observed in known.snapshot.observations
        if observed.subject_kn_id == part
        and any(item.value == TEMPLATE for item in observed.readings)
    )
    return found


def _journals(profile: ProfileFile) -> tuple[bytes, bytes]:
    ledger = profile.data_dir / "exchange" / INSTANCE / "ledger-v1.jsonl"
    return Journal(profile.data_dir).path.read_bytes(), ledger.read_bytes()


def _adds_nothing(engine: sa.Engine, profile: ProfileFile, imported: Runner) -> None:
    """A repeated import and a rebuild keep the claims and the journals as they are."""
    expected, before = signature(engine), _journals(profile)
    assert imported()["claim_count"] == 0
    assert _journals(profile) == before
    rebuild_all(engine, profile.data_dir)
    assert signature(engine) == expected
    assert _journals(profile) == before


def test_kn_details_are_echoes_and_owner_edits_join_the_parameter(
    import_engine: sa.Engine,
    instance_profile: ProfileFile,
    instance_site: InstanceSite,
    imported: Runner,
) -> None:
    imported()
    part = _export(instance_profile, instance_site)
    result = imported()
    assert result["exchange"]["echoes"] == len(WRITTEN)
    assert result["metadata_reads"]["objects"] == 7 + 1, "the other five parameters hold no detail"
    assert [_stated(import_engine, name) for name in WRITTEN] == [[]] * len(WRITTEN)
    before = _journals(instance_profile)
    assert imported()["status"] == "not_modified"
    assert _journals(instance_profile) == before

    fields = instance_site.metadata["parameter", 1]["fields"]
    edited = {"temperature_k": 398.15, "load": 2, "rail": ["io", 1.5]}
    fields.update({QUALIFIER: "recommended_operating", CONDITIONS: edited, MAX: 10500, TYP: "many"})
    del fields[MIN]
    result = imported()
    assert result["exchange"]["unread_metadata"] == [f"parameter:1 {TYP}"]
    named = f'{{"parameter":"{TEMPLATE}"}}'
    # As for a native field, the owner empties only what the instance stated before: not `MIN`.
    assert {name: _stated(import_engine, name) for name in WRITTEN} == {
        QUALIFIER: [("recommended_operating", named)],
        CONDITIONS: [('{"load":2,"rail":["io",1.5],"temperature_k":398.15}', named)],
        MIN: [],
        MAX: [("10500", named)],
        "parameter.normalized_unit": [],
    }

    observed = _observed(import_engine, instance_profile, part)
    assert observed["parameter.raw_value"] == "10000"
    assert (observed[QUALIFIER], observed[CONDITIONS]) == ("recommended_operating", edited)
    assert observed[MAX] == "10500" and MIN not in observed

    _adds_nothing(import_engine, instance_profile, imported)
    del fields[QUALIFIER]
    imported()
    assert [value for value, _ in _stated(import_engine, QUALIFIER)][1:] == [None]
    left = _observed(import_engine, instance_profile, part)
    assert left == {name: value for name, value in observed.items() if name != QUALIFIER}


def test_an_update_cursor_still_reads_an_edited_detail(
    import_engine: sa.Engine,
    instance_profile: ProfileFile,
    instance_site: InstanceSite,
    imported: Runner,
) -> None:
    """The list leaves an old parameter out, and only the parameter says what it describes."""
    instance_profile.config["access"]["pagination"]["page_size"] = 1
    instance_profile.config["cursor"] = {
        "strategy": "updated_since",
        "field": "updated",
        "overlap_seconds": 0,
        "backfill_namespace": "history",
    }
    instance_profile.save()
    for item in instance_site.objects["parameter"]:
        item["updated"] = f"2026-12-{item['pk']:02d} 09:00"
    imported()
    _export(instance_profile, instance_site)
    imported()
    assert _stated(import_engine, QUALIFIER) == []
    instance_site.metadata["parameter", 1]["fields"][QUALIFIER] = "measured"
    instance_site.requests.clear()
    imported()
    assert instance_site.paths()["/api/parameter/1/"] == 1
    assert _stated(import_engine, QUALIFIER) == [("measured", f'{{"parameter":"{TEMPLATE}"}}')]
    before = _journals(instance_profile)
    assert imported()["status"] == "not_modified"
    assert _journals(instance_profile) == before
