"""An operator replays an import that is older than the last one that found the instance unchanged."""

from typing import Any

import pytest

from kn.archive import Archive
from kn.engine.first_runs import first_runs_path
from kn.engine.outcomes import RunFailure
from kn.interchange.inventree.imports import apply
from tests.integration.recapture_support import Instance
from tests.integration.recapture_support import instance as instance
from tests.interchange.inventree.import_support import SOURCE, claims, rebuild_all, run, signature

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
