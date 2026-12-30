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
from kn.evidence.store import evidence_tables, record
from kn.identity import store
from kn.identity.journal import Journal
from kn.interchange.claim_reference import locator
from kn.interchange.export.model import Snapshot
from kn.interchange.field_values import fetched_at
from kn.interchange.inventree.export.current import WITHDRAWN, read_known, require_evidence
from kn.interchange.inventree.export.errors import ExportError
from kn.interchange.inventree.export.model import ExportPlan, plan_from_document
from kn.interchange.inventree.export.store import load_plan, save_plan
from tests.evidence.fixtures import claim
from tests.integration.stated_records import offer, organization, part, price, stated
from tests.integration.stated_source import CONTRACT, StatedSource, delivery, ready_source
from tests.integration.test_rebuild_locks import WAIT_SECONDS, _pid, _wait_until_blocked
from tests.integration.test_review_operator import Engine
from tests.integration.test_stated_observations import THIRD, _archived, objects
from tests.integration.test_withdrawn_export import ENDED
from tests.interchange.builders import OFFER, PART, provenance
from tests.interchange.inventree.test_write_export import INSTANCE, Memory, _apply, _binding, _plan
from tests.sample_keys import archive_id, sample_key


@pytest.fixture
def source(
    seeded_connection: Connection, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> StatedSource:
    return ready_source(seeded_connection, monkeypatch, tmp_path)


def _planned(source: StatedSource) -> ExportPlan:
    known = read_known(Engine(source.connection), source.data, INSTANCE, "internal")
    bound = _binding("supplier_part", "core.supplier_offer", OFFER, "7")
    return _plan(known.snapshot, bindings=(bound,))


def _cited(field_id: str) -> dict[str, str]:
    return {**provenance(), "claim_key": sample_key("claim", field_id)}


def _names(plan: ExportPlan) -> list[object]:
    return [item.after for change in plan.objects for item in change.fields]


def _sweep(source: StatedSource) -> None:
    journal, at = Journal(source.data), fetched_at(THIRD)
    enforce_retention(source.connection, Archive.configured(), journal, at, ENDED)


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
    assert [field.after for field in fields if field.field_id == "parameter.raw_value"] == ["5"]
    save_plan(source.data, plan)
    assert load_plan(source.data, plan.plan_id) == plan


def test_a_value_that_cites_another_instance_does_not_block_its_plan(source: StatedSource) -> None:
    """The provenance names the claim of the producer, and only the claim of KN can be withdrawn."""
    source.load(*(record | {"fields": []} for record in objects()))
    for row in (organization(CONTRACT), price(10, "0.42")):
        found = delivery(row, "", archive_id("imported"))
        statements = tuple(
            item.model_copy(update={"locator": locator(_cited(item.field_id))})
            for item in found.statements
        )
        source.deliver(found.model_copy(update={"statements": statements}))
    plan = _planned(source)
    assert "0.42" in _names(plan) and "Example Instruments" in _names(plan)
    require_evidence(Engine(source.connection), plan)
    cited = {
        _cited(item.field_id)["claim_key"] for change in plan.objects for item in change.fields
    }
    assert len(plan.claims) == len(cited) and not cited & set(plan.claims)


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
