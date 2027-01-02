"""An owner changes one part of a limit that KN wrote, and KN gets the whole limit."""

from datetime import UTC, datetime
from typing import Any

import pytest
import sqlalchemy as sa

from kn.interchange.inventree.imports.rotation import keep_position
from tests.interchange.inventree.detail_support import (
    KN_VALUE,
    MIN,
    NAMED,
    QUALIFIER,
    TYP,
    VALUE,
    WRITTEN,
    Runner,
    adds_nothing,
    exported,
    observed,
    repeats,
    stated,
)
from tests.interchange.inventree.import_support import INSTANCE, ProfileFile, current_ledger, run
from tests.interchange.inventree.instance_site import InstanceSite
from tests.interchange.inventree.planted import write

NEW = "12000"
EDITED = {VALUE: NEW, **NAMED, **WRITTEN}
# The limit as KN wrote it.
WHOLE = {**EDITED, VALUE: KN_VALUE}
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


class Turns:
    """An import reads the metadata of four of the eight objects, and that of the parameter in every
    second run."""

    def __init__(
        self, engine: sa.Engine, profile: ProfileFile, site: InstanceSite, imported: Runner
    ) -> None:
        profile.config["access"]["request_budget"]["max_requests"] = BUDGET
        profile.save()
        self.engine, self.profile, self.imported = engine, profile, imported
        self.part = exported(profile, site, imported)
        self({}, {})

    def __call__(self, first: dict[str, Any], last: dict[str, Any]) -> None:
        """What KN holds after a run without the details and after one with them. Two more runs add
        nothing."""
        for expected in (first, last):
            assert self.imported()["metadata_reads"] == {"objects": 8, "read": 4, "runs": RUNS}
            assert observed(self.engine, self.profile, self.part) == expected
        repeats(self.profile, self.imported, RUNS)


def test_the_details_follow_when_their_turn_comes_in_a_later_run(
    import_engine: sa.Engine,
    instance_profile: ProfileFile,
    instance_site: InstanceSite,
    imported: Runner,
) -> None:
    turns = Turns(import_engine, instance_profile, instance_site, imported)
    parameter = instance_site.one("parameter", 1)
    parameter["data"] = NEW
    turns({VALUE: NEW, **NAMED}, EDITED)
    parameter["data"] = KN_VALUE
    # Only the turn of the details tells that they have no edit. Until then the limit stays whole.
    turns(WHOLE, {})
    adds_nothing(import_engine, instance_profile, imported, RUNS)


def test_an_edited_detail_keeps_its_value_in_the_runs_that_do_not_read_it(
    import_engine: sa.Engine,
    instance_profile: ProfileFile,
    instance_site: InstanceSite,
    imported: Runner,
) -> None:
    turns = Turns(import_engine, instance_profile, instance_site, imported)
    fields = instance_site.metadata["parameter", 1]["fields"]
    fields[QUALIFIER] = "measured"
    turns({}, {**WHOLE, QUALIFIER: "measured"})
    fields[QUALIFIER] = WRITTEN[QUALIFIER]
    turns({**WHOLE, QUALIFIER: "measured"}, {})
    adds_nothing(import_engine, instance_profile, imported, RUNS)


def test_a_limit_without_any_detail_keeps_its_value_in_the_runs_that_do_not_read_it(
    import_engine: sa.Engine,
    instance_profile: ProfileFile,
    instance_site: InstanceSite,
    imported: Runner,
) -> None:
    turns = Turns(import_engine, instance_profile, instance_site, imported)
    parameter, metadata = instance_site.one("parameter", 1), instance_site.metadata["parameter", 1]
    plain = {VALUE: KN_VALUE, **NAMED}
    metadata["fields"] = {}
    turns({}, plain)
    parameter["data"] = NEW
    turns({**plain, VALUE: NEW}, {**plain, VALUE: NEW})
    parameter["data"] = KN_VALUE
    turns(plain, plain)
    metadata["fields"] = dict(WRITTEN)
    turns(plain, {})
    adds_nothing(import_engine, instance_profile, imported, RUNS)


def test_a_value_that_is_set_back_before_the_turn_leaves_nothing(
    import_engine: sa.Engine,
    instance_profile: ProfileFile,
    instance_site: InstanceSite,
    imported: Runner,
) -> None:
    """The last turn came before the edit, so it says nothing about the details since."""
    instance_profile.config["access"]["request_budget"]["max_requests"] = BUDGET - 2
    instance_profile.save()
    part = exported(instance_profile, instance_site, imported)
    parameter = instance_site.one("parameter", 1)

    def until_turn() -> None:
        before = _metadata_reads(instance_site)
        while _metadata_reads(instance_site) == before:
            assert imported()["metadata_reads"] == {"objects": 8, "read": 3, "runs": 3}

    # An earlier edit that ended leaves a turn in the history.
    for value, expected in ((NEW, EDITED), (KN_VALUE, {})):
        parameter["data"] = value
        until_turn()
        assert observed(import_engine, instance_profile, part) == expected
    # The next turns start right after the parameter, so that two runs leave it out.
    keep_position(instance_profile.data_dir, INSTANCE, ("parameter", "1"))
    turns = _metadata_reads(instance_site)
    for value, expected in (("13000", {VALUE: "13000", **NAMED}), (KN_VALUE, {})):
        parameter["data"] = value
        imported()
        assert observed(import_engine, instance_profile, part) == expected
    assert _metadata_reads(instance_site) == turns, "both runs came between two turns"
    adds_nothing(import_engine, instance_profile, imported, 3)


def _metadata_reads(site: InstanceSite) -> int:
    return site.paths()["/api/metadata/parameter/1/"]


WITHOUT = {name: value for name, value in WRITTEN.items() if name != QUALIFIER}
UNREAD = {name: value for name, value in WRITTEN.items() if name != MIN}


@pytest.mark.parametrize(
    ("fields", "template", "expected"),
    [
        ({**WRITTEN, QUALIFIER: "measured"}, {}, {**WHOLE, QUALIFIER: "measured"}),
        (WITHOUT, {}, {VALUE: KN_VALUE, **NAMED, **WITHOUT}),
        ({**WRITTEN, TYP: "10000"}, {}, {**WHOLE, TYP: "10000"}),
        ({**WRITTEN, MIN: "many"}, {}, {VALUE: KN_VALUE, **NAMED, **UNREAD}),
        (WRITTEN, {"units": "kohm"}, {**WHOLE, "parameter.unit": "kohm"}),
        (WRITTEN, {"name": "Limit"}, {**WHOLE, "parameter.native_name": "Limit"}),
    ],
    ids=["changed", "removed", "added", "unreadable", "unit", "name"],
)
def test_a_changed_detail_unit_or_name_gives_the_whole_limit_until_it_is_set_back(
    import_engine: sa.Engine,
    instance_profile: ProfileFile,
    instance_site: InstanceSite,
    imported: Runner,
    fields: dict[str, Any],
    template: dict[str, str],
    expected: dict[str, Any],
) -> None:
    part = exported(instance_profile, instance_site, imported)
    shared = instance_site.one("parameter_template", 1)
    metadata, kept = instance_site.metadata["parameter", 1], dict(shared)
    name = expected["parameter.native_name"]
    imported()
    metadata["fields"] = dict(fields)
    shared.update(template)
    unread = [f"parameter:1 {MIN}"] if fields.get(MIN) == "many" else []
    assert imported()["exchange"]["unread_metadata"] == unread
    assert observed(import_engine, instance_profile, part, name) == expected
    repeats(instance_profile, imported)
    metadata["fields"] = dict(WRITTEN)
    shared.update(kept)
    imported()
    assert observed(import_engine, instance_profile, part, name) == {}
    assert observed(import_engine, instance_profile, part) == {}
    adds_nothing(import_engine, instance_profile, imported)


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
    assert observed(import_engine, instance_profile, part) == {**kept, **changed, VALUE: KN_VALUE}
    adds_nothing(import_engine, instance_profile, imported)
    del fields[TYP]
    fields.update(WRITTEN)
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


def test_a_value_without_details_that_is_set_back_leaves_nothing(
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
    assert observed(import_engine, instance_profile, part) == {}
    adds_nothing(import_engine, instance_profile, imported)
