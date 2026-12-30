"""An identity change moves the InvenTree bindings of an object, and an import settles the rest."""

from collections.abc import Callable
from dataclasses import replace
from datetime import UTC, datetime
from typing import Any

import pytest
import sqlalchemy as sa

from kn.engine.profile import deployed_contracts
from kn.identity import lifecycle, store
from kn.identity.journal import Journal
from kn.identity.lifecycle_reviews import Change, ReviewDetails
from kn.identity.model import Assignment, Merge, Reclassify, Restore, Retire, Split
from kn.interchange.inventree import moves
from kn.interchange.inventree.moves import open_moves, waiting
from kn.interchange.load import load
from kn.interchange.sync.compare import snapshot
from kn.interchange.sync.journal import Journal as Ledger
from kn.interchange.sync.model import Write
from kn.interchange.sync.session import Session
from kn.quality.project_root import discover_project_root
from kn.review.queue import items
from kn.review.queue_store import submit as queue_submit
from kn.review.targets import ContractResolver
from tests.integration.test_identity_lifecycle import REVIEWER
from tests.integration.test_review_queue import ACTOR, request
from tests.interchange.inventree.import_support import (
    INSTANCE,
    ProfileFile,
    current_ledger,
    rebuild_all,
    run,
    signature,
)
from tests.interchange.inventree.instance_site import InstanceSite

COMPANY, PART = "company", "manufacturer_part"
FAMILY, PART_CLASS = "core.product_family", "core.manufacturer_part"

type Submit = Callable[[Change], None]
type Imported = Callable[[], dict[str, Any]]


@pytest.fixture
def imported(
    import_engine: sa.Engine,
    instance_profile: ProfileFile,
    instance_site: InstanceSite,
    caplog: pytest.LogCaptureFixture,
) -> Imported:
    return lambda: run(instance_profile, caplog)


@pytest.fixture
def submit(import_engine: sa.Engine, instance_profile: ProfileFile) -> Submit:
    def change(value: Change) -> None:
        at = datetime.now(UTC)
        details = ReviewDetails(
            request_id=at.isoformat(), performed_at=at, reason="Fixture", evidence="archive:r"
        )
        journal = Journal(instance_profile.data_dir)
        with import_engine.begin() as connection:
            lifecycle.submit(connection, journal, value, details, lambda: REVIEWER, lambda: at)

    return change


def _bound(profile: ProfileFile) -> dict[tuple[str, str], str]:
    return {
        (row.resource, row.counterpart_key): str(row.kn_id)
        for row in current_ledger(profile).bindings
        if row.ended_at is None
    }


def _open(profile: ProfileFile) -> list[tuple[str, str, str]]:
    return [
        (row.kind, row.resource, row.counterpart_key) for row in open_moves(current_ledger(profile))
    ]


def _waiting(profile: ProfileFile) -> frozenset[str]:
    return waiting(current_ledger(profile), Journal(profile.data_dir).state())


def _rebuild_gives_the_same(engine: sa.Engine, profile: ProfileFile) -> None:
    before, ledger = signature(engine), current_ledger(profile)
    rebuild_all(engine, profile.data_dir)
    assert signature(engine) == before
    assert current_ledger(profile) == ledger


@pytest.mark.parametrize(("removed", "kept"), [("4", "3"), ("3", "4")])
def test_two_merged_companies_wait_until_the_owner_removes_one(
    import_engine: sa.Engine,
    instance_profile: ProfileFile,
    instance_site: InstanceSite,
    imported: Imported,
    submit: Submit,
    removed: str,
    kept: str,
) -> None:
    imported()
    bound = _bound(instance_profile)
    loser, survivor = bound[COMPANY, "4"], bound[COMPANY, "3"]
    _bind_parameter(instance_profile, loser)
    submit(Merge(kn_id=loser, survivor=survivor))
    assert _open(instance_profile) == [("duplicate_binding", COMPANY, "4")]
    assert _waiting(instance_profile) == {survivor}
    after = _bound(instance_profile)
    assert after == {key: kn_id for key, kn_id in bound.items() if key != (COMPANY, "4")}
    _rebuild_gives_the_same(import_engine, instance_profile)

    for item in instance_site.objects["supplier_part"]:
        item["supplier"] = int(kept)
    instance_site.delete(COMPANY, int(removed))
    imported()
    assert _open(instance_profile) == []
    assert _waiting(instance_profile) == frozenset()
    companies = {key: kn_id for key, kn_id in _bound(instance_profile).items() if key[0] == COMPANY}
    assert companies[COMPANY, kept] == survivor and (COMPANY, removed) not in companies
    # The parameter that KN wrote belongs to company 4, so it counts again only with that one.
    parameter = _bound(instance_profile).get(("parameter", "1"))
    assert parameter == (survivor if kept == "4" else None)
    _rebuild_gives_the_same(import_engine, instance_profile)


def _bind_parameter(profile: ProfileFile, kn_id: str) -> None:
    company = next(row for row in current_ledger(profile).bindings if row.kn_id == kn_id)
    bound = replace(
        company,
        resource="parameter",
        class_id="core.parameter_observation",
        counterpart_key="1",
        series="rating.a",
    )
    Ledger(profile.data_dir, INSTANCE).append([("binding", bound)])


@pytest.mark.parametrize("imported_before", [True, False])
def test_a_split_gives_a_binding_to_the_successor_that_holds_its_record(
    import_engine: sa.Engine,
    instance_profile: ProfileFile,
    instance_site: InstanceSite,
    imported: Imported,
    submit: Submit,
    imported_before: bool,
) -> None:
    for resource, found in instance_site.objects.items():
        if resource != COMPANY:
            found.clear()
    imported()
    bound = _bound(instance_profile)
    split, first, second = (bound[COMPANY, key] for key in ("1", "3", "4"))
    # The successors have no company of their own in InvenTree.
    for number in (3, 4):
        instance_site.delete(COMPANY, number)
    key = "1"
    if not imported_before:
        # KN wrote a new company for the object, and no import has seen it.
        (alpha,) = [row for row in instance_site.objects[COMPANY] if row["pk"] == 1]
        instance_site.delete(COMPANY, 1)
        imported()
        key = "9"
        instance_site.add(COMPANY, like=2, pk=9, name=alpha["name"], website="")
        lost = next(row for row in current_ledger(instance_profile).bindings if row.kn_id == split)
        created = replace(lost, counterpart_key=key, status="active", ended_at=None)
        Ledger(instance_profile.data_dir, INSTANCE).append([("binding", created)])
    else:
        imported()
    owned = Journal(instance_profile.data_dir).state().owned(split)
    assignments = tuple(Assignment(item_id=item, successor=second) for item in owned)
    submit(Split(kn_id=split, successors=(first, second), assignments=assignments))
    if not imported_before:
        assert _open(instance_profile) == [("review", COMPANY, key)]
        assert _waiting(instance_profile) == {first, second}
        _rebuild_gives_the_same(import_engine, instance_profile)
        assert imported()["status"] == "partial"
        _accept_match(import_engine, instance_profile, second)
        imported()
    assert _open(instance_profile) == []
    assert _bound(instance_profile)[COMPANY, key] == second
    _rebuild_gives_the_same(import_engine, instance_profile)


def _accept_match(engine: sa.Engine, profile: ProfileFile, kn_id: str) -> None:
    """A match by name alone is for a person to decide."""
    resolver, journal = ContractResolver.registered(deployed_contracts()), Journal(profile.data_dir)
    with engine.begin() as connection:
        found = items(connection, resolver, journal).values()
        (item,) = (row for row in found if row.kind.startswith("identity_"))
        queue_submit(
            connection,
            profile.data_dir,
            "microelectronics",
            resolver,
            request(item, kn_id, at=datetime.now(UTC)),
            lambda: ACTOR,
            lambda: datetime.now(UTC),
        )


def test_the_bindings_of_an_ended_class_open_again_with_the_next_import(
    import_engine: sa.Engine,
    instance_profile: ProfileFile,
    imported: Imported,
    submit: Submit,
) -> None:
    imported()
    # A rebuild must not load this import, which changed nothing, to place the closed binding.
    assert imported()["status"] == "not_modified"
    part = _bound(instance_profile)[PART, "1"]
    _bind_parameter(instance_profile, part)
    bound = _bound(instance_profile)
    submit(Reclassify(kn_id=part, added=FAMILY))
    assert (_bound(instance_profile), _open(instance_profile)) == (bound, [])
    submit(Reclassify(kn_id=part, ended=PART_CLASS))
    assert _open(instance_profile) == [("review", PART, "1"), ("review", "part", "1")]
    assert part not in _bound(instance_profile).values()
    _rebuild_gives_the_same(import_engine, instance_profile)

    # Nothing changed in InvenTree. The closed binding alone makes the import load the part again.
    assert imported()["status"] == "success"
    assert (_bound(instance_profile), _open(instance_profile)) == (bound, [])
    state = Journal(instance_profile.data_dir).state()
    assert state.classes.of(part) == (PART_CLASS, FAMILY)
    _rebuild_gives_the_same(import_engine, instance_profile)


def test_a_retired_part_keeps_its_binding_for_a_restoration(
    import_engine: sa.Engine,
    instance_profile: ProfileFile,
    instance_site: InstanceSite,
    imported: Imported,
    submit: Submit,
) -> None:
    imported()
    bound = _bound(instance_profile)
    submit(Retire(kn_id=bound[PART, "1"]))
    assert (_bound(instance_profile), _open(instance_profile)) == (bound, [])
    _rebuild_gives_the_same(import_engine, instance_profile)
    submit(Restore(kn_id=bound[PART, "1"]))
    instance_site.one(PART, 1)["description"] = "Changed after the restoration"
    assert imported()["status"] == "success"
    assert _bound(instance_profile) == bound
    _rebuild_gives_the_same(import_engine, instance_profile)


@pytest.mark.parametrize("next_step", ["write", "rebuild"])
def test_a_change_that_stops_before_the_ledger_is_finished_later(
    import_engine: sa.Engine,
    instance_profile: ProfileFile,
    imported: Imported,
    submit: Submit,
    monkeypatch: pytest.MonkeyPatch,
    next_step: str,
) -> None:
    imported()
    bound, before = _bound(instance_profile), signature(import_engine)
    with monkeypatch.context() as patched:
        patched.setattr(moves, "settle_bindings", _stop)
        with pytest.raises(RuntimeError, match="stopped"):
            submit(Merge(kn_id=bound[COMPANY, "4"], survivor=bound[COMPANY, "3"]))
    assert signature(import_engine) == before, "the transaction left the old data"
    assert _bound(instance_profile) == bound
    if next_step == "rebuild":
        rebuild_all(import_engine, instance_profile.data_dir)
    else:
        with import_engine.begin() as connection:
            store.apply(connection, Journal(instance_profile.data_dir), lambda _locked: None)
    assert _open(instance_profile) == [("duplicate_binding", COMPANY, "4")]
    assert bound[COMPANY, "4"] not in signature(import_engine)["objects"]
    _rebuild_gives_the_same(import_engine, instance_profile)


def _stop(*_args: object) -> int:
    raise RuntimeError("stopped")


@pytest.mark.parametrize("landed", [True, False])
def test_an_import_takes_no_stopped_write_of_kn_for_an_owner_claim(
    import_engine: sa.Engine,
    instance_profile: ProfileFile,
    instance_site: InstanceSite,
    imported: Imported,
    landed: bool,
) -> None:
    """An apply stops between its call and its receipt, and an import comes first."""
    imported()
    binding = next(
        row
        for row in current_ledger(instance_profile).bindings
        if (row.resource, row.counterpart_key) == (COMPANY, "4")
    )
    row, website = instance_site.one(COMPANY, 4), "https://kn.example"
    write = Write(
        binding,
        "organization.website",
        "kn",
        snapshot("0", None),
        snapshot("2", website),
        datetime.now(UTC),
        binding.rights,
    )
    contract = load(discover_project_root())
    session = Session(instance_profile.data_dir, INSTANCE, contract, binding.provenance)

    class Stopping:
        def write(self, *_: object) -> None:
            if landed:
                row["website"] = website
            raise ConnectionError("stopped")

        def read(self, *_: object) -> str:
            raise AssertionError("the apply has stopped")

    with pytest.raises(ConnectionError):
        session.perform(Stopping(), write)
    assert imported()["exchange"]["echoes"] == int(landed)
    assert _websites(import_engine) == []
    _rebuild_gives_the_same(import_engine, instance_profile)
    row["website"] = "https://owner.example"
    imported()
    assert _websites(import_engine) == ["https://owner.example"]


def _websites(engine: sa.Engine) -> list[str]:
    query = "SELECT value_text FROM evidence.claims WHERE field_id = 'organization.website'"
    with engine.connect() as connection:
        return list(connection.exec_driver_sql(query).scalars())
