"""An owner moves a price or a parameter of KN, and KN gets the whole reading at its new place."""

from datetime import UTC, datetime
from typing import Any

import httpx
import pytest
import sqlalchemy as sa

from kn.identity import lifecycle
from kn.identity.journal import Journal
from kn.identity.lifecycle_reviews import ReviewDetails
from kn.identity.model import Merge
from tests.integration.test_identity_lifecycle import REVIEWER
from tests.interchange.inventree.detail_support import (
    CLASS,
    KN_VALUE,
    NAMED,
    TEMPLATE,
    VALUE,
    WRITTEN,
    Runner,
    adds_nothing,
    exported,
    journals,
    observed,
    repeats,
)
from tests.interchange.inventree.import_support import (
    SOURCE,
    ProfileFile,
    claims,
    facts,
    rebuild_all,
    run,
)
from tests.interchange.inventree.instance_site import InstanceSite
from tests.interchange.inventree.planted import bind, text, vendor, write
from tests.interchange.inventree.price_support import (
    BREAK,
    OTHER,
    PRICE,
    bound_to,
    prices,
    written_price,
)

KN_BREAK = ["0.1", "1", "USD"]
WHOLE = {VALUE: KN_VALUE, **NAMED, **WRITTEN}
NEW_NAME = "KN Seed Limit"
RENAMED = {**WHOLE, "parameter.native_name": NEW_NAME}
# The share of the metadata is a tenth: four of the eight objects, so every second run reads the
# details of the parameter.
BUDGET, RUNS = 40, 2


@pytest.fixture
def imported(
    import_engine: sa.Engine,
    instance_profile: ProfileFile,
    instance_site: InstanceSite,
    caplog: pytest.LogCaptureFixture,
) -> Runner:
    return lambda *arguments, **options: run(instance_profile, caplog, *arguments, **options)


class Offers:
    """The prices of the first two offers, as an export reads them and as the facts show them."""

    def __init__(self, engine: sa.Engine, profile: ProfileFile) -> None:
        self.engine, self.profile = engine, profile
        self.ids = [bound_to(profile, "supplier_part", key) for key in ("1", "2")]

    def show(self, first: list[list[str]], second: list[list[str]]) -> None:
        for offer, expected in zip(self.ids, (first, second), strict=True):
            found = prices(self.engine, self.profile, offer).get(SOURCE, [])
            assert [item for item in found if item[2] == "USD"] == expected
            assert len(_current(self.engine, offer, PRICE, '"USD"')) == len(expected)


def _current(engine: sa.Engine, kn_id: str, field_id: str, condition: str = "") -> list[Any]:
    """The facts in force. A value that its source emptied stays disputed until its review."""
    return [
        row
        for row in facts(engine, kn_id, field_id)
        if row["knowledge_to"] is None
        and row["verification_state"] != "disputed"
        and condition in row["conditions_json"]
    ]


def _merge(engine: sa.Engine, profile: ProfileFile, kn_id: str, survivor: str) -> None:
    at = datetime.now(UTC)
    details = ReviewDetails(
        request_id=at.isoformat(), performed_at=at, reason="Fixture", evidence="archive:r"
    )
    with engine.begin() as connection:
        lifecycle.submit(
            connection,
            Journal(profile.data_dir),
            Merge(kn_id=kn_id, survivor=survivor),
            details,
            lambda: REVIEWER,
            lambda: at,
        )


def test_a_price_of_kn_follows_its_offer_until_it_is_moved_back(
    import_engine: sa.Engine,
    instance_profile: ProfileFile,
    instance_site: InstanceSite,
    imported: Runner,
) -> None:
    _, price = written_price(instance_profile, instance_site, imported)
    offers = Offers(import_engine, instance_profile)
    edited = ["0.2", "1", "USD"]
    steps: list[tuple[dict[str, Any], list[list[str]], list[list[str]]]] = [
        ({}, [OTHER], []),
        ({"part": 2}, [OTHER], [KN_BREAK]),
        ({"part": 1}, [OTHER], []),
        ({"price": 0.2}, [OTHER, edited], []),
        ({"part": 2}, [OTHER], [edited]),
        ({"price": 0.1}, [OTHER], [KN_BREAK]),
        ({"part": 1}, [OTHER], []),
    ]
    for change, first, second in steps:
        price.update(change)
        assert imported()["status"] == "success"
        offers.show(first, second)
        repeats(instance_profile, imported)
    adds_nothing(import_engine, instance_profile, imported)


def test_a_price_of_the_owner_follows_its_offer(
    import_engine: sa.Engine,
    instance_profile: ProfileFile,
    instance_site: InstanceSite,
    imported: Runner,
) -> None:
    imported()
    offers = Offers(import_engine, instance_profile)
    offers.show([OTHER, KN_BREAK], [])
    for key, first, second in ((2, [OTHER], [KN_BREAK]), (1, [OTHER, KN_BREAK], [])):
        instance_site.one(BREAK, 1)["part"] = key
        imported()
        offers.show(first, second)
        adds_nothing(import_engine, instance_profile, imported)


@pytest.mark.parametrize(
    ("change", "reason"),
    [({"quantity": 2.5}, "value_invalid"), ({}, "subject_unresolved")],
    ids=["unreadable", "no offer"],
)
def test_nothing_of_a_moved_price_stays_when_kn_cannot_place_it(
    import_engine: sa.Engine,
    instance_profile: ProfileFile,
    instance_site: InstanceSite,
    imported: Runner,
    change: dict[str, Any],
    reason: str,
) -> None:
    imported()
    offers = Offers(import_engine, instance_profile)
    unnamed = instance_site.add("supplier_part", like=1, SKU="")
    target = 2 if change else unnamed["pk"]
    instance_site.one(BREAK, 1).update({"part": target, **change})
    assert imported()["exchange"]["skipped"][reason] == 1
    offers.show([OTHER], [])
    repeats(instance_profile, imported)
    instance_site.one(BREAK, 1).update(part=1, quantity=1.0)
    imported()
    offers.show([OTHER, KN_BREAK], [])
    adds_nothing(import_engine, instance_profile, imported)


@pytest.mark.parametrize("moved", [False, True])
def test_a_merge_moves_no_price_and_keeps_the_move_before_it(
    import_engine: sa.Engine,
    instance_profile: ProfileFile,
    instance_site: InstanceSite,
    imported: Runner,
    moved: bool,
) -> None:
    offer, price = written_price(instance_profile, instance_site, imported)
    # The offer that a merge joins with the one of KN: that of a vendor, or the one of the move.
    duplicate = {"offer.sku": text("SSX-0001")}
    survivor = (
        bound_to(instance_profile, "supplier_part", "2")
        if moved
        else vendor(import_engine, instance_profile, "core.supplier_offer", "offer", duplicate)
    )
    price["part"] = 2 if moved else 1
    shown = [OTHER, KN_BREAK] if moved else [OTHER]
    assert bool(imported()["claim_count"]) == moved
    _merge(import_engine, instance_profile, offer, survivor)
    price["updated"] = "2026-12-30 09:00"
    skipped = imported()["exchange"]["skipped"]
    assert ("subject_unresolved" in skipped) == moved, "two supplier parts of one offer wait"
    found = prices(import_engine, instance_profile, survivor)[SOURCE]
    assert [item for item in found if item[2] == "USD"] == shown
    repeats(instance_profile, imported)

    def stated() -> list[dict[str, Any]]:
        # The offer of the vendor is in no archive, so a rebuild cannot give it.
        return [row for row in claims(import_engine) if row["source_id"] == SOURCE]

    before, journal = stated(), journals(instance_profile)
    rebuild_all(import_engine, instance_profile.data_dir)
    assert (stated(), journals(instance_profile)) == (before, journal)


def _second_template(profile: ProfileFile, site: InstanceSite) -> int:
    """Another template of KN with the same unit."""
    added = site.add("parameter_template", like=1, name=NEW_NAME)
    key = str(added["pk"])
    binding = bind(profile, "parameter_template", CLASS, key, None, series="rating.p2")
    for field_id, value in {**NAMED, "parameter.native_name": NEW_NAME}.items():
        write(profile, binding, field_id, value, datetime.now(UTC))
    return int(added["pk"])


def test_a_parameter_of_kn_follows_its_part_and_its_template_until_it_is_moved_back(
    import_engine: sa.Engine,
    instance_profile: ProfileFile,
    instance_site: InstanceSite,
    imported: Runner,
) -> None:
    part = exported(instance_profile, instance_site, imported)
    parameter = instance_site.one("parameter", 1)
    template = _second_template(instance_profile, instance_site)
    imported()
    other = bound_to(instance_profile, "part", "2")
    places = [(part, TEMPLATE), (part, NEW_NAME), (other, TEMPLATE), (other, NEW_NAME)]
    steps: list[tuple[dict[str, Any], dict[tuple[str, str], dict[str, Any]]]] = [
        ({}, {}),
        ({"template": template}, {(part, NEW_NAME): RENAMED}),
        ({"template": 1}, {}),
        ({"model_id": 2}, {(other, TEMPLATE): WHOLE}),
        ({"template": template}, {(other, NEW_NAME): RENAMED}),
        ({"template": 1, "model_id": 1}, {}),
    ]
    for change, expected in steps:
        parameter.update(change)
        imported()
        found = {
            place: shown
            for place in places
            if (shown := observed(import_engine, instance_profile, *place))
        }
        assert found == expected
        repeats(instance_profile, imported)
    adds_nothing(import_engine, instance_profile, imported)


def test_no_detail_stays_at_the_old_place_until_its_turn(
    import_engine: sa.Engine,
    instance_profile: ProfileFile,
    instance_site: InstanceSite,
    imported: Runner,
) -> None:
    instance_profile.config["access"]["request_budget"]["max_requests"] = BUDGET
    instance_profile.save()
    part = exported(instance_profile, instance_site, imported)
    parameter = instance_site.one("parameter", 1)
    template = _second_template(instance_profile, instance_site)

    def shown(*expected: dict[str, Any]) -> None:
        """What KN holds under each template after a run without the details."""
        reads = instance_site.paths()["/api/metadata/parameter/1/"]
        imported()
        assert instance_site.paths()["/api/metadata/parameter/1/"] == reads
        names = (TEMPLATE, NEW_NAME)
        assert (
            tuple(observed(import_engine, instance_profile, part, name) for name in names)
            == expected
        )

    for _ in range(RUNS):
        imported()
    parameter["template"] = template
    shown({}, {VALUE: KN_VALUE, **NAMED, "parameter.native_name": NEW_NAME})
    imported()
    assert observed(import_engine, instance_profile, part, NEW_NAME) == RENAMED
    parameter["template"] = 1
    shown({}, {})
    imported()
    assert observed(import_engine, instance_profile, part) == {}
    adds_nothing(import_engine, instance_profile, imported, RUNS)


def test_a_field_of_an_object_that_kn_wrote_as_a_parameter_follows_the_parameter(
    import_engine: sa.Engine,
    instance_profile: ProfileFile,
    instance_site: InstanceSite,
    imported: Runner,
) -> None:
    status = "compliance.rohs_status"
    imported()
    first, second = (bound_to(instance_profile, "manufacturer_part", key) for key in ("2", "3"))
    template = instance_site.add("parameter_template", like=1, name=status, units="")
    place = {"model_type": "company.manufacturerpart", "model_id": 2, "data": "compliant"}
    parameter = instance_site.add("parameter", like=1, template=template["pk"], **place)
    key, named = str(parameter["pk"]), str(template["pk"])
    binding = bind(
        instance_profile, "parameter", CLASS, key, first, series=status, template_key=named
    )
    write(instance_profile, binding, VALUE, "compliant", datetime.now(UTC))

    def current() -> set[str]:
        return {kn_id for kn_id in (first, second) if _current(import_engine, kn_id, status)}

    imported()
    assert current() == set()
    parameter["model_id"] = 3
    imported()
    assert current() == {second}
    # Another template says that the value is no status at all.
    parameter["template"] = 3
    imported()
    assert current() == set()
    adds_nothing(import_engine, instance_profile, imported)


def _stop_the_cursor(site: InstanceSite) -> None:
    """The owner changed two other parameters later, so that a page with one of them ends a list."""
    for key, day in (("1", 10), ("3", 20), ("4", 21)):
        site.one("parameter", int(key))["updated"] = f"2026-12-{day} 09:00"


@pytest.fixture
def cursor(instance_profile: ProfileFile, instance_site: InstanceSite) -> None:
    """Parameters that an import lists only after a change of their own."""
    for resource in ("supplier_part", "parameter"):
        for item in instance_site.objects[resource]:
            item["updated"] = f"2026-12-{item['pk']:02d} 09:00"
    instance_profile.config["access"]["pagination"]["page_size"] = 1
    instance_profile.config["cursor"] = {
        "strategy": "updated_since",
        "field": "updated",
        "overlap_seconds": 60,
        "backfill_namespace": "history",
    }
    instance_profile.save()


@pytest.mark.usefixtures("cursor")
def test_a_changed_template_reaches_every_parameter_that_the_cursor_leaves_out(
    import_engine: sa.Engine,
    instance_profile: ProfileFile,
    instance_site: InstanceSite,
    imported: Runner,
) -> None:
    part = exported(instance_profile, instance_site, imported)
    # The owner entered the parameter of another part with the same template.
    entered = instance_site.add(
        "parameter", like=1, model_id=2, data="47", updated="2026-12-09 09:00"
    )
    _stop_the_cursor(instance_site)
    other = bound_to(instance_profile, "part", "2")
    imported()
    shared, count = (
        instance_site.one("parameter_template", 1),
        len(instance_site.objects["parameter"]),
    )

    def listed() -> int:
        instance_site.requests.clear()
        imported()
        return instance_site.paths()["/api/parameter/"]

    assert listed() < count, "the cursor ends the list early"
    for unit in ("kohm", ""):
        shared["units"] = unit
        assert listed() == count
        stated = {"parameter.unit": unit} if unit else {}
        kept = {name: value for name, value in WHOLE.items() if name != "parameter.unit"}
        assert observed(import_engine, instance_profile, part) == {**kept, **stated}
        assert observed(import_engine, instance_profile, other) == {
            VALUE: entered["data"],
            "parameter.native_name": TEMPLATE,
            **stated,
        }
        assert listed() < count
    shared.update(units="ohm", name=NEW_NAME)
    assert listed() == count
    assert observed(import_engine, instance_profile, part, NEW_NAME) == RENAMED
    assert observed(import_engine, instance_profile, part) == {}
    shared["name"] = TEMPLATE
    assert listed() == count
    assert observed(import_engine, instance_profile, part) == {}
    assert observed(import_engine, instance_profile, other)[VALUE] == entered["data"]
    adds_nothing(import_engine, instance_profile, imported)


@pytest.mark.usefixtures("cursor")
def test_a_failed_import_leaves_a_changed_template_to_the_next_one(
    import_engine: sa.Engine,
    instance_profile: ProfileFile,
    instance_site: InstanceSite,
    imported: Runner,
) -> None:
    exported(instance_profile, instance_site, imported)
    # No turn of its details reads this one, so only the list can show its new unit.
    instance_site.add("parameter", like=1, model_id=2, data="47", updated="2026-12-09 09:00")
    _stop_the_cursor(instance_site)
    other = bound_to(instance_profile, "part", "2")
    imported()
    instance_site.one("parameter_template", 1)["units"] = "kohm"
    before = len(claims(import_engine))
    instance_site.before = lambda request: (
        httpx.Response(403) if request.url.path == "/api/attachment/" else None
    )
    imported(exit_code=1)
    assert len(claims(import_engine)) == before
    instance_site.before = lambda _request: None
    imported()
    assert observed(import_engine, instance_profile, other)["parameter.unit"] == "kohm"
