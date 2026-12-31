"""A stored InvenTree plan holds contract values and is refused after its evidence was withdrawn."""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path

import pytest
import sqlalchemy as sa
from sqlalchemy.engine import Connection

from kn.archive import Archive
from kn.db.rebuild import rebuild
from kn.engine.retention import enforce_retention
from kn.evidence.availability import ClaimEvidenceStatus
from kn.evidence.ranking import Audience
from kn.evidence.read import claims
from kn.evidence.store import evidence_tables, record
from kn.identity import store
from kn.interchange.claim_reference import locator
from kn.interchange.export.model import Snapshot
from kn.interchange.field_values import fetched_at
from kn.interchange.inventree.export.current import WITHDRAWN, read_known, require_evidence
from kn.interchange.inventree.export.errors import ExportError
from kn.interchange.inventree.export.model import ExportPlan, plan_from_document
from kn.interchange.inventree.export.profile import ExportProfile
from kn.interchange.inventree.export.store import load_plan, save_plan
from tests.evidence.fixtures import claim
from tests.integration.stated_records import offer, organization, part, price, stated
from tests.integration.stated_source import (
    CONTRACT,
    StatedSource,
    complete_record,
    delivery,
    ready_source,
)
from tests.integration.test_rebuild_locks import WAIT_SECONDS, _pid, _wait_until_blocked
from tests.integration.test_review_operator import Engine
from tests.integration.test_stated_observations import THIRD, _archived, objects
from tests.integration.test_withdrawn_export import ENDED
from tests.interchange.builders import OFFER, PART, attribute, provenance
from tests.interchange.inventree.test_write_export import (
    INSTANCE,
    SOURCE,
    Memory,
    _apply,
    _binding,
    _listed,
    _plan,
)
from tests.sample_keys import archive_id, sample_key


@pytest.fixture
def source(
    seeded_connection: Connection, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> StatedSource:
    return ready_source(seeded_connection, monkeypatch, tmp_path)


def _planned(source: StatedSource) -> ExportPlan:
    known = read_known(Engine(source.connection), source.data, INSTANCE, "internal", SOURCE)
    bound = _binding("supplier_part", "core.supplier_offer", OFFER, "7")
    return _plan(known.snapshot, bindings=(bound,), remotes=_listed(bound))


def _cited(field_id: str) -> dict[str, str]:
    return {**provenance(), "claim_key": sample_key("claim", field_id)}


def _names(plan: ExportPlan) -> list[object]:
    """The names of the companies that the plan creates or changes."""
    changes = [item for change in plan.objects for item in change.fields]
    return [item.after for item in changes if item.field_id == "organization.name"]


def _sweep(source: StatedSource) -> None:
    at = fetched_at(THIRD)
    enforce_retention(source.connection, Archive.configured(), source.data, at, ENDED)


def test_a_plan_with_a_stored_price_is_saved_and_loaded(source: StatedSource) -> None:
    """PostgreSQL returns a number as a Decimal, which a stored plan cannot hold."""
    limited = offer(CONTRACT)
    limited["fields"] = [*limited["fields"], stated("offer.minimum_order_quantity", 5)]
    source.load(*objects()[:2], limited, price(10, "0.420"))
    plan = _planned(source)
    fields = [field for item in plan.objects for field in item.fields]
    prices = {field.field_id: field.after for field in fields if field.field_id.startswith("price")}
    assert prices == {
        "price.currency": "USD",
        "price.quantity": 10,
        "price.unit_price": "0.42",
    }
    parameters = {item.after for item in fields if item.field_id == "parameter.raw_value"}
    assert parameters == {"FI", "5"}
    save_plan(source.data, plan)
    assert load_plan(source.data, plan.plan_id) == plan


def test_a_value_that_cites_another_instance_does_not_block_its_plan(source: StatedSource) -> None:
    """The provenance names the claim of the producer, and only the claim of KN can be withdrawn."""
    source.load(*(item | {"fields": []} for item in objects()), capture=archive_id("imported"))
    for row in (*map(complete_record, objects()), price(10, "0.42")):
        found = delivery(row, "", archive_id("imported"))
        statements = tuple(
            item.model_copy(update={"locator": locator(_cited(item.field_id))})
            for item in found.statements
        )
        source.deliver(found.model_copy(update={"statements": statements}))
    plan = _planned(source)
    changes = [item for change in plan.objects for item in change.fields]
    assert {"0.42", "Example Instruments"} <= {
        item.after for item in changes if item.after != ["x"]
    }
    require_evidence(Engine(source.connection), plan)
    stored = {item.key for item in claims(source.connection, evidence_tables())}
    cited = {_cited(item.field_id)["claim_key"] for item in changes}
    assert plan.claims and set(plan.claims) <= stored and not cited & stored


def test_a_plan_is_not_applied_after_its_evidence_was_withdrawn(source: StatedSource) -> None:
    source.load(organization(CONTRACT), capture=_archived(Archive.configured()))
    plan = _planned(source)
    assert _names(plan) == ["Example Instruments"]
    engine = Engine(source.connection)
    require_evidence(engine, plan)
    _sweep(source)
    writer = Memory()
    with pytest.raises(ExportError, match=WITHDRAWN):
        _apply(source.data, plan, writer, require_current=lambda: require_evidence(engine, plan))
    assert (writer.created, writer.writes) == ([], [])
    assert _names(_planned(source)) == []


def test_a_withdrawal_of_other_evidence_leaves_the_plan(source: StatedSource) -> None:
    source.load(organization(CONTRACT))
    source.load(part(CONTRACT, PART, "LM358DR"), capture=_archived(Archive.configured()))
    plan = _planned(source)
    assert _names(plan) == ["Example Instruments"] and plan.blocked
    assert plan_from_document(plan.document()) == plan
    _sweep(source)
    require_evidence(Engine(source.connection), plan)


def test_a_plan_is_not_applied_after_the_evidence_of_a_part_number_was_withdrawn(
    source: StatedSource,
) -> None:
    """The offer is created only for its price, and its stock number is no field of the plan."""
    source.load(organization(CONTRACT), part(CONTRACT, PART, "LM358DR"))
    named = offer(CONTRACT)
    variant = attribute(CONTRACT, "core.supplier_offer", "offer.variant", PART)
    named["identity_attributes"] = [*named["identity_attributes"], variant]
    source.load(named, capture=_archived(Archive.configured()))
    source.load(price(10, "0.42"))
    known = read_known(Engine(source.connection), source.data, INSTANCE, "internal", SOURCE)
    owned = replace(
        known.snapshot,
        objects=tuple(
            replace(item, readings=()) if item.kn_id == OFFER else item
            for item in known.snapshot.objects
        ),
    )
    plan = _plan(owned, ExportProfile(profile_id="supply", create_parts=True))
    (created,) = (item for item in plan.objects if item.resource == "supplier_part")
    assert (created.fields, created.wire["SKU"]) == ((), "296-1395-1-ND")
    engine = Engine(source.connection)
    require_evidence(engine, plan)
    _sweep(source)
    writer = Memory()
    with pytest.raises(ExportError, match=WITHDRAWN):
        _apply(source.data, plan, writer, require_current=lambda: require_evidence(engine, plan))
    assert (writer.created, writer.writes) == ([], [])


def test_a_plan_leaves_out_an_object_that_its_audience_may_not_name(source: StatedSource) -> None:
    source.load(*objects(), price(10, "0.42"))
    known = read_known(Engine(source.connection), source.data, INSTANCE, "internal", SOURCE)
    profile = ExportProfile(profile_id="supply", create_parts=True)
    assert _plan(known.snapshot, profile).objects
    plan = _plan(known.snapshot, profile, audience=Audience(rights=frozenset({"other"})))
    assert plan.objects == () and plan.claims == ()
    assert not any(name in str(plan.document()) for name in ("LM358DR", "Example Instruments"))


def test_a_rebuilt_database_still_refuses_the_plan(source: StatedSource) -> None:
    source.load(organization(CONTRACT), capture=_archived(Archive.configured()))
    plan = _planned(source)
    _sweep(source)
    source.deliveries.clear()
    source.rebuild()
    with pytest.raises(ExportError, match=WITHDRAWN):
        require_evidence(Engine(source.connection), plan)


def test_the_check_waits_for_a_sweep_that_has_begun(
    committed_engine: sa.Engine, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("KN_ENVIRONMENT", "development")
    item = claim()
    available = ClaimEvidenceStatus.available(item)
    with committed_engine.begin() as connection:
        rebuild(connection, data_dir=tmp_path)
        record(connection, [item, available])
    plan = replace(_plan(Snapshot("2026-06-15T00:00:00Z")), claims=(item.key,))
    withdrawn = available.withdraw(archive_id("sweep"), datetime(2026, 6, 15, tzinfo=UTC))
    status = evidence_tables()[ClaimEvidenceStatus.TABLE]

    def check(connection: Connection) -> None:
        with connection.begin():
            require_evidence(Engine(connection), plan)

    with (
        ThreadPoolExecutor(max_workers=1) as pool,
        committed_engine.connect() as late,
        committed_engine.connect() as sweep,
    ):
        check(late)
        with sweep.begin():
            store.lock(sweep)
            sweep.execute(sa.update(status).values(**withdrawn.columns()))
            work = pool.submit(check, late)
            _wait_until_blocked(committed_engine, _pid(late), work)
        with pytest.raises(ExportError, match=WITHDRAWN):
            work.result(timeout=WAIT_SECONDS)
