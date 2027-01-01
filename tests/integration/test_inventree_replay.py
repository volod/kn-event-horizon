"""An operator replays an import that is older than the last one that found the instance unchanged."""

import shutil
from typing import Any

import pytest
import sqlalchemy as sa

from kn.archive import Archive
from kn.engine import loader
from kn.engine.first_runs import first_runs_path
from kn.engine.outcomes import RunFailure
from kn.engine.state import CHECKPOINTS, state_table
from kn.interchange.inventree.imports import apply
from tests.engine.test_stopped_rebuild import stops
from tests.integration.recapture_support import Instance
from tests.integration.recapture_support import instance as instance
from tests.interchange.inventree.import_support import (
    SOURCE,
    claims,
    rebuild_all,
    rows,
    run,
    signature,
)

OFFER = "supplier_part:6"
QUANTITY = "offer.pack_quantity"


def _states(instance: Instance, quantity: str, day: int) -> None:
    offer = instance.site.one("supplier_part", 6)
    offer.update(pack_quantity=quantity, updated=f"2026-12-{day} 10:00")


def _fails(instance: Instance, monkeypatch: pytest.MonkeyPatch) -> str:
    """A run that stops between its archive and its load."""

    def refuse(_archive: Archive, _source_id: str) -> None:
        raise RunFailure("integrity_lost")

    with monkeypatch.context() as patch:
        patch.setattr(apply, "check_retained_source", refuse)
        result = run(instance.profile, instance.caplog, exit_code=1)
    assert result["status"] == "failed"
    return str(result["run_id"])


def _replay(instance: Instance, run_id: str) -> dict[str, Any]:
    result: dict[str, Any] = run(instance.profile, instance.caplog, "--archive-run-id", run_id)
    return result


@pytest.mark.parametrize("rebuilt", [False, True], ids=["live", "rebuilt"])
def test_an_import_older_than_an_unchanged_one_is_not_loaded(
    instance: Instance, monkeypatch: pytest.MonkeyPatch, rebuilt: bool
) -> None:
    _states(instance, "1", 7)
    first = instance.run()
    _states(instance, "10", 20)
    failed = _fails(instance, monkeypatch)
    _states(instance, "1", 7)
    assert instance.run()["status"] == "not_modified"
    if rebuilt:
        rebuild_all(instance.engine, instance.profile.data_dir)
    before = signature(instance.engine), instance.journal(), instance.ledger()
    result = _replay(instance, failed)
    assert (result["status"], result["claim_count"]) == ("skipped", 0)
    assert result["checkpoint_revision"] == 1
    assert (signature(instance.engine), instance.journal(), instance.ledger()) == before
    assert instance.values(OFFER, QUANTITY) == {"1": first["run_id"]}
    instance.rebuilds_give_the_same()


def test_a_failed_import_is_loaded_when_the_instance_was_not_seen_since(
    instance: Instance, monkeypatch: pytest.MonkeyPatch
) -> None:
    _states(instance, "1", 7)
    first = instance.run()
    assert instance.run()["status"] == "not_modified"
    _states(instance, "10", 20)
    failed = _fails(instance, monkeypatch)
    result = _replay(instance, failed)
    assert (result["status"], result["checkpoint_revision"]) == ("success", 2)
    assert instance.values(OFFER, QUANTITY) == {"1": first["run_id"], "10": failed}
    instance.rebuilds_give_the_same()


@pytest.mark.parametrize("history", [True, False], ids=["history", "no-history"])
def test_a_first_import_that_failed_stays_out_until_its_replay(
    instance: Instance, monkeypatch: pytest.MonkeyPatch, history: bool
) -> None:
    _states(instance, "1", 7)
    failed = _fails(instance, monkeypatch)
    if not history:
        first_runs_path(instance.profile.data_dir, SOURCE).unlink()
    for _ in range(2):
        rebuild_all(instance.engine, instance.profile.data_dir)
        assert bool(claims(instance.engine)) is not history
    result = _replay(instance, failed)
    assert result["status"] == ("success" if history else "skipped")
    assert instance.values(OFFER, QUANTITY) == {"1": failed}
    instance.rebuilds_give_the_same()


# What the offer states at each import. The second import is unchanged.
QUANTITIES = ("1", "1", "10", "20")
UNCHANGED_DAY = 21


def _loses_history(instance: Instance) -> None:
    for name in ("identity", "exchange"):
        shutil.rmtree(instance.profile.data_dir / name)


def _rebuilt(instance: Instance) -> Any:
    """What a rebuild gives, without the keys of the objects that it made."""
    rebuild_all(instance.engine, instance.profile.data_dir)
    archive = Archive(instance.root / "archive")
    stated = sorted(
        (
            row["field_id"],
            str(row["original_value"]),
            archive.metadata(row["fetch_id"]).batch.run_id,
        )
        for row in claims(instance.engine)
    )
    table = state_table(CHECKPOINTS)
    found = rows(instance.engine, sa.select(table).order_by(table.c.revision))
    return stated, [(row["revision"], row["advanced_at"]) for row in found]


@pytest.mark.parametrize(
    ("instance", "stopped"),
    [*(("full", before) for before in range(1, 5)), ("cursor", 4), ("cursor", "inside-3")],
    indirect=["instance"],
)
def test_a_stopped_rebuild_of_imports_can_be_repeated(
    instance: Instance, monkeypatch: pytest.MonkeyPatch, stopped: int | str
) -> None:
    runs = []
    for day, quantity in enumerate(QUANTITIES, 20):
        if day != UNCHANGED_DAY:
            _states(instance, quantity, day)
        runs.append(instance.run())
    assert [item["status"] for item in runs].count("not_modified") == 1
    _loses_history(instance)
    expected = _rebuilt(instance)
    _loses_history(instance)
    stop: Any = (apply.ImportRun, "load", stopped)
    if stopped == "inside-3":
        stop = (loader, "track_all", 2)
    stops(monkeypatch, stop, lambda: _rebuilt(instance))
    for replay in ((), ("--archive-run-id", runs[0]["run_id"])):
        result = run(instance.profile, instance.caplog, *replay, exit_code=1)
        assert result["error"]["rule"] == "stoppedRebuild"
    for _ in range(2):
        assert _rebuilt(instance) == expected
    assert instance.run()["status"] == "not_modified"
