"""An owner changes the value of a limit that KN wrote, and its details stay with it."""

from datetime import UTC, datetime
from typing import Any

import pytest
import sqlalchemy as sa

from tests.interchange.inventree.detail_support import (
    KN_VALUE,
    MIN,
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
from tests.interchange.inventree.import_support import ProfileFile, current_ledger, run
from tests.interchange.inventree.instance_site import InstanceSite
from tests.interchange.inventree.planted import write

NEW = "12000"
NAMED = {"parameter.native_name": TEMPLATE, "parameter.unit": "ohm"}
EDITED = {VALUE: NEW, **NAMED, **WRITTEN}
# A tenth of it is the share of the metadata: four of the eight objects. The parameter comes last.
BUDGET, RUNS = 40, 2


@pytest.fixture
def imported(
    import_engine: sa.Engine,
    instance_profile: ProfileFile,
    instance_site: InstanceSite,
    caplog: pytest.LogCaptureFixture,
) -> Runner:
    return lambda *arguments, **options: run(instance_profile, caplog, *arguments, **options)


def _current(engine: sa.Engine) -> dict[str, list[Any]]:
    """Each claim of the value and of the details that the instance has stated."""
    return {
        name: found
        for name in (VALUE, *WRITTEN)
        if (found := [value for value, _ in stated(engine, name)])
    }


def test_a_changed_value_keeps_the_details_beside_it_until_it_is_set_back(
    import_engine: sa.Engine,
    instance_profile: ProfileFile,
    instance_site: InstanceSite,
    imported: Runner,
) -> None:
    part = exported(instance_profile, instance_site, imported)
    parameter = instance_site.one("parameter", 1)
    imported()
    assert observed(import_engine, instance_profile, part) == {}, "KN's own values give no claim"

    parameter["data"] = NEW
    imported()
    assert observed(import_engine, instance_profile, part) == EDITED
    adds_nothing(import_engine, instance_profile, imported)

    parameter["data"] = KN_VALUE
    imported()
    assert observed(import_engine, instance_profile, part) == {}, "only KN's own limit is left"
    adds_nothing(import_engine, instance_profile, imported)

    parameter["data"] = "13000"
    imported()
    assert observed(import_engine, instance_profile, part) == {**EDITED, VALUE: "13000"}
    # A person rejects the edit, and an approved plan writes KN's value again.
    binding = next(
        row for row in current_ledger(instance_profile).bindings if row.resource == "parameter"
    )
    write(instance_profile, binding, VALUE, KN_VALUE, datetime.now(UTC))
    parameter["data"] = KN_VALUE
    imported()
    assert observed(import_engine, instance_profile, part) == {}
    adds_nothing(import_engine, instance_profile, imported)


def test_the_details_follow_when_their_turn_comes_in_a_later_run(
    import_engine: sa.Engine,
    instance_profile: ProfileFile,
    instance_site: InstanceSite,
    imported: Runner,
) -> None:
    instance_profile.config["access"]["request_budget"]["max_requests"] = BUDGET
    instance_profile.save()
    part = exported(instance_profile, instance_site, imported)
    parameter = instance_site.one("parameter", 1)

    def turns(first: dict[str, Any], last: dict[str, Any]) -> None:
        """The first run reads the metadata of other objects, and the second that of the parameter."""
        for expected in (first, last):
            assert imported()["metadata_reads"] == {"objects": 8, "read": 4, "runs": RUNS}
            assert observed(import_engine, instance_profile, part) == expected

    turns({}, {})
    parameter["data"] = NEW
    turns({VALUE: NEW, **NAMED}, EDITED)
    adds_nothing(import_engine, instance_profile, imported, RUNS)
    parameter["data"] = KN_VALUE
    # Without their value the details say nothing, and their turn takes them back as well.
    turns(WRITTEN, {})
    adds_nothing(import_engine, instance_profile, imported, RUNS)


def test_an_edited_detail_stays_when_only_the_value_is_set_back(
    import_engine: sa.Engine,
    instance_profile: ProfileFile,
    instance_site: InstanceSite,
    imported: Runner,
) -> None:
    part = exported(instance_profile, instance_site, imported)
    parameter = instance_site.one("parameter", 1)
    fields = instance_site.metadata["parameter", 1]["fields"]
    parameter["data"] = NEW
    fields.update({QUALIFIER: "recommended_operating", TYP: "many"})
    del fields[MIN]
    result = imported()
    assert result["exchange"]["unread_metadata"] == [f"parameter:1 {TYP}"]
    kept = {name: value for name, value in EDITED.items() if name != MIN}
    changed = {QUALIFIER: "recommended_operating"}
    assert observed(import_engine, instance_profile, part) == {**kept, **changed}

    parameter["data"] = KN_VALUE
    imported()
    assert observed(import_engine, instance_profile, part) == changed
    adds_nothing(import_engine, instance_profile, imported)
    fields[QUALIFIER] = WRITTEN[QUALIFIER]
    imported()
    assert observed(import_engine, instance_profile, part) == {}
    adds_nothing(import_engine, instance_profile, imported)


def test_an_empty_value_takes_no_details_with_it(
    import_engine: sa.Engine,
    instance_profile: ProfileFile,
    instance_site: InstanceSite,
    imported: Runner,
) -> None:
    part = exported(instance_profile, instance_site, imported)
    instance_site.one("parameter", 1)["data"] = ""
    imported()
    assert observed(import_engine, instance_profile, part) == NAMED
    assert _current(import_engine).keys() <= {VALUE}


def test_a_value_without_details_that_is_set_back_stays_a_claim(
    import_engine: sa.Engine,
    instance_profile: ProfileFile,
    instance_site: InstanceSite,
    imported: Runner,
) -> None:
    part = exported(instance_profile, instance_site, imported, details={})
    parameter = instance_site.one("parameter", 1)
    parameter["data"] = NEW
    imported()
    parameter["data"] = KN_VALUE
    imported()
    assert observed(import_engine, instance_profile, part) == {VALUE: KN_VALUE, **NAMED}
    before = journals(instance_profile)
    assert imported()["status"] == "not_modified"
    assert journals(instance_profile) == before
