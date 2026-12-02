"""Exercise the real catalogue rebuild and failure paths in PostgreSQL."""

import shutil
from collections import Counter
from pathlib import Path

import pytest
from sqlalchemy import select
from sqlalchemy.engine import Connection

from kn.contracts.diagnostics import ContractError
from kn.db.platform import role_name
from kn.db.rebuild import rebuild
from kn.db.seeds import load_reviewed_seeds
from kn.db.statements import ResetRole, SetRole
from kn.sources import seeds
from kn.sources.catalogue import catalogue_table, list_sources, load_reviewed_catalogue
from tests.sources.lifecycle_support import SOURCE, stage_profile, stage_registry


def test_rebuild_loads_and_lists_all_proposal_sources(rebuild_connection: Connection) -> None:
    connection = rebuild_connection
    rebuild(connection)
    connection.execute(SetRole(role_name("system", "reader")))
    listed = list_sources(connection)
    table = catalogue_table()
    proposal_ids = set(
        connection.scalars(select(table.c.source_id).where(table.c.proposal_row.is_not(None)))
    )
    proposals = [row for row in listed if row["source_id"] in proposal_ids]
    assert Counter(row["domain"] for row in proposals) == {
        "space": 37,
        "microelectronics": 65,
        "gdelt": 17,
    }
    assert {row["access_verification"] for row in listed} == {"unverified"}
    assert len({row["source_id"] for row in listed}) == len(listed)
    assert all(row["access_notes"] for row in proposals)
    connection.execute(ResetRole())
    load_reviewed_seeds(connection)
    assert list_sources(connection) == listed
    rebuild(connection)
    assert list_sources(connection) == listed


def test_reapplying_changed_seeds_refuses_and_rolls_back_partial_inserts(
    rebuild_connection: Connection,
) -> None:
    connection = rebuild_connection
    rebuild(connection)
    table = catalogue_table()
    initial_count = len(list_sources(connection))
    connection.execute(table.delete().where(table.c.source_id == "gdelt:row-5"))
    changed = table.c.source_id == "space:row-4"
    connection.execute(table.update().where(changed).values(label="sentinel"))
    with pytest.raises(ValueError, match=r"conflicts.*system\.source_catalogue"):
        load_reviewed_catalogue(connection)
    assert connection.scalar(select(table.c.label).where(changed)) == "sentinel"
    assert len(list_sources(connection)) == initial_count - 1


def test_unknown_rank_override_rolls_back_the_catalogue_rebuild(
    rebuild_connection: Connection, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    connection = rebuild_connection
    rebuild(connection)
    table = catalogue_table()
    initial_count = len(list_sources(connection))
    source_id = "space:row-4"
    connection.execute(
        table.update().where(table.c.source_id == source_id).values(label="sentinel")
    )
    resources = tmp_path / "resources"
    shutil.copytree(seeds.RESOURCES, resources)
    (resources / "source-ranks.yaml").write_text(
        "overrides:\n  - {source_id: 'space:D01', rank: first_party}\n", encoding="ascii"
    )
    monkeypatch.setattr(seeds, "RESOURCES", resources)
    with pytest.raises(ContractError, match="sourceId"):
        rebuild(connection)
    assert (
        connection.scalar(select(table.c.label).where(table.c.source_id == source_id)) == "sentinel"
    )
    assert len(list_sources(connection)) == initial_count


def test_two_rebuilds_preserve_every_reviewed_state_and_registered_metadata(
    rebuild_connection: Connection, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    stage_profile(tmp_path)
    stage_registry(tmp_path, monkeypatch)
    connection = rebuild_connection
    rebuild(connection)
    table = catalogue_table()
    query = select(table).order_by(table.c.source_id)
    all_fields = connection.execute(query).all()
    connection.execute(SetRole(role_name("system", "reader")))
    listed = list_sources(connection)
    connection.execute(ResetRole())
    assert len(listed) == 120
    assert {item["lifecycle_state"] for item in listed} == {
        "candidate",
        "investigating",
        "sampling_authorized",
        "approved",
        "enabled",
        "paused",
        "retired",
        "rejected",
    }
    sources = {row["source_id"]: row for row in listed}
    assert sources[SOURCE]["registration"] == {
        "approver": "fixture-approver",
        "reference": "fixture-registration",
        "date": "2026-11-23",
    }
    assert sources["space:row-9"]["lifecycle_decision"] == {
        "approver": "fixture-approver",
        "reference": "reject-9",
        "date": "2026-11-23",
        "state": "rejected",
        "reason": "Permission could not be confirmed.",
    }
    rebuild(connection)
    assert list_sources(connection) == listed
    assert connection.execute(query).all() == all_fields
