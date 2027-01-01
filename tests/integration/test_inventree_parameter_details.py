"""An import tells what KN wrote as a parameter from what its owner entered there."""

from datetime import UTC, datetime

import pytest
import sqlalchemy as sa

from tests.interchange.inventree.detail_support import (
    CLASS,
    CONDITIONS,
    KN_VALUE,
    MAX,
    MIN,
    NAMED,
    QUALIFIER,
    TEMPLATE,
    TYP,
    VALUE,
    WRITTEN,
    Runner,
    adds_nothing,
    exported,
    journals,
    observed,
    stated,
)
from tests.interchange.inventree.import_support import ProfileFile, claims, current_ledger, run
from tests.interchange.inventree.instance_site import InstanceSite
from tests.interchange.inventree.planted import bind, write


@pytest.fixture
def imported(
    import_engine: sa.Engine,
    instance_profile: ProfileFile,
    instance_site: InstanceSite,
    caplog: pytest.LogCaptureFixture,
) -> Runner:
    return lambda *arguments, **options: run(instance_profile, caplog, *arguments, **options)


def test_kn_details_are_echoes_and_owner_edits_are_one_observation(
    import_engine: sa.Engine,
    instance_profile: ProfileFile,
    instance_site: InstanceSite,
    imported: Runner,
) -> None:
    part = exported(instance_profile, instance_site, imported)
    result = imported()
    assert result["exchange"]["echoes"] == len(WRITTEN) + 1, "its value and its details"
    assert result["metadata_reads"]["objects"] == 7 + 1, "the other five parameters hold no detail"
    assert [stated(import_engine, name) for name in WRITTEN] == [[]] * len(WRITTEN)
    before = journals(instance_profile)
    assert imported()["status"] == "not_modified"
    assert journals(instance_profile) == before

    fields = instance_site.metadata["parameter", 1]["fields"]
    edited = {"temperature_k": 398.15, "load": 2, "rail": ["io", 1.5]}
    fields.update({QUALIFIER: "recommended_operating", CONDITIONS: edited, MAX: 10500, TYP: "many"})
    del fields[MIN]
    result = imported()
    assert result["exchange"]["unread_metadata"] == [f"parameter:1 {TYP}"]
    named = f'{{"parameter":"{TEMPLATE}"}}'
    # As for a native field, the owner empties only what the instance stated before: not `MIN`.
    assert {name: stated(import_engine, name) for name in WRITTEN} == {
        QUALIFIER: [("recommended_operating", named)],
        CONDITIONS: [('{"load":2,"rail":["io",1.5],"temperature_k":398.15}', named)],
        MIN: [],
        MAX: [("10500", named)],
        "parameter.normalized_unit": [("ohm", named)],
    }

    held = observed(import_engine, instance_profile, part)
    assert held == {
        VALUE: KN_VALUE,
        **NAMED,
        QUALIFIER: "recommended_operating",
        CONDITIONS: edited,
        MAX: "10500",
        "parameter.normalized_unit": "ohm",
    }

    adds_nothing(import_engine, instance_profile, imported)
    del fields[QUALIFIER]
    imported()
    assert [value for value, _ in stated(import_engine, QUALIFIER)][1:] == [None]
    left = observed(import_engine, instance_profile, part)
    assert left == {name: value for name, value in held.items() if name != QUALIFIER}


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
    exported(instance_profile, instance_site, imported)
    imported()
    assert stated(import_engine, QUALIFIER) == []
    instance_site.metadata["parameter", 1]["fields"][QUALIFIER] = "measured"
    instance_site.requests.clear()
    imported()
    assert instance_site.paths()["/api/parameter/1/"] == 1
    assert stated(import_engine, QUALIFIER) == [("measured", f'{{"parameter":"{TEMPLATE}"}}')]
    before = journals(instance_profile)
    assert imported()["status"] == "not_modified"
    assert journals(instance_profile) == before


def test_a_field_of_an_object_that_kn_wrote_as_a_parameter_is_an_echo(
    import_engine: sa.Engine,
    instance_profile: ProfileFile,
    instance_site: InstanceSite,
    imported: Runner,
) -> None:
    """InvenTree has no such field, so the parameter is named after it."""
    status = "compliance.rohs_status"
    imported()
    part = next(
        row.kn_id
        for row in current_ledger(instance_profile).bindings
        if (row.resource, row.counterpart_key) == ("manufacturer_part", "2")
    )
    assert part is not None
    template = instance_site.add("parameter_template", like=1, name=status, units="")
    parameter = instance_site.add(
        "parameter",
        like=1,
        template=template["pk"],
        model_type="company.manufacturerpart",
        model_id=2,
        data="compliant",
    )
    binding = bind(instance_profile, "parameter", CLASS, str(parameter["pk"]), part, series=status)
    write(instance_profile, binding, VALUE, "compliant", datetime.now(UTC))

    def values() -> list[str]:
        found = [row for row in claims(import_engine) if row["field_id"] == status]
        return [row["value_text"] for row in sorted(found, key=lambda row: row["recorded_at"])]

    assert imported()["exchange"]["echoes"] == 1
    assert values() == []
    parameter["data"] = "not_compliant"
    imported()
    assert values() == ["not_compliant"]
    # As for a native field, the value that is set back replaces the one that the owner took back.
    parameter["data"] = "compliant"
    imported()
    assert values() == ["not_compliant", "compliant"]
    adds_nothing(import_engine, instance_profile, imported)
