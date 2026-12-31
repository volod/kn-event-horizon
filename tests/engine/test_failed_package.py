"""A rebuild after a package whose load failed gives the live database, and never stops at that package."""

import json
from dataclasses import replace
from typing import Any

import pytest
import yaml
from sqlalchemy.engine import Connection

from kn.archive import Archive
from kn.contracts import load_contract
from kn.engine.attempts import Attempt
from kn.engine.checkpoints import DEFAULT_SCOPE, LIVE_NAMESPACE, StreamKey, latest_checkpoint
from kn.engine.packages import relational
from kn.engine.packages import runner as packages
from kn.engine.packages.loaded import loaded_path, loaded_runs
from kn.engine.snapshot_state import loaded_batches, register_batch
from tests.books.test_archive_load import invoke
from tests.engine.test_package_layout import FIXTURE
from tests.engine.test_package_recapture import Datasets
from tests.engine.test_package_recapture import datasets as datasets
from tests.engine.test_prefetched_run import GAUGES
from tests.engine.test_prefetched_run import database as database
from tests.engine.test_unchanged_replay import Packages, _stage
from tests.engine.test_unchanged_replay import gauges as gauges

type State = tuple[dict[str, list[tuple[object, ...]]], dict[str, Any] | None]


def _state(datasets: Datasets) -> State:
    """The rows of every package and the checkpoint of the gauges, without its load time."""
    stream = StreamKey(GAUGES, DEFAULT_SCOPE, LIVE_NAMESPACE)
    with datasets.engine.connect() as connection:
        found = latest_checkpoint(connection, stream)
    names = ("revision", "cursor_token")
    return datasets.rows(), None if found is None else {name: found[name] for name in names}


def _rebuilds_give(datasets: Datasets, live: State) -> None:
    for _ in range(2):
        invoke(datasets.caplog, "db", "rebuild")
        assert _state(datasets) == live


def _named() -> frozenset[str] | None:
    return loaded_runs(Archive.configured().root, GAUGES)


def _forget_history() -> None:
    loaded_path(Archive.configured().root, GAUGES).unlink(missing_ok=True)


def _edit_profile(datasets: Datasets, **changes: Any) -> None:
    path = datasets.profiles[GAUGES]
    config = yaml.safe_load(path.read_bytes())
    for block, values in changes.items():
        config[block].update(values)
    path.write_text(yaml.safe_dump(config), encoding="ascii")


def _drifts(datasets: Datasets, monkeypatch: pytest.MonkeyPatch) -> str:
    """A run of the loaded files under the next version of their contract."""
    *others, contract = relational.deployed_contracts()
    document = json.loads((FIXTURE.parent / "gauges-contract.json").read_bytes())
    document["version"] = "1.1.0"
    path = datasets.root / "gauges-contract.json"
    path.write_text(json.dumps(document), encoding="ascii")
    following = load_contract(path)
    monkeypatch.setattr(relational, "deployed_contracts", lambda: (*others, contract, following))
    config = yaml.safe_load(datasets.profiles[GAUGES].read_bytes())
    package = config["access"]["package"]
    package["dataset_contract"]["version"] = following.version
    _edit_profile(
        datasets, access={"package": package}, parse={"schema_fingerprint": following.digest}
    )
    result = datasets.run(code=1)
    assert (result["status"], result["error_code"]) == ("failed", "schema_drift")
    return str(result["run_id"])


def test_a_failed_package_stays_out_of_a_rebuild(
    gauges: Packages, monkeypatch: pytest.MonkeyPatch
) -> None:
    _stage(gauges, "January")
    failed = gauges.fails(monkeypatch, "February")
    assert _stage(gauges, "January")["status"] == "not_modified"
    _rebuilds_give(gauges.datasets, _state(gauges.datasets))
    gauges.is_skipped(failed)


def test_a_failed_package_that_was_replayed_is_restored(
    gauges: Packages, monkeypatch: pytest.MonkeyPatch
) -> None:
    _stage(gauges, "January")
    failed = gauges.fails(monkeypatch, "February")
    assert gauges.replay(failed)["checkpoint_revision"] == 2
    live = _state(gauges.datasets)
    _rebuilds_give(gauges.datasets, live)
    assert len({row[1] for row in live[0]["dataset_imports"] if row[0] == GAUGES}) == 2


def test_a_first_package_that_failed_stays_out(
    gauges: Packages, monkeypatch: pytest.MonkeyPatch
) -> None:
    failed = gauges.fails(monkeypatch, "February")
    live = _state(gauges.datasets)
    assert live[1] is None
    _rebuilds_give(gauges.datasets, live)
    assert gauges.replay(failed)["status"] == "success"


@pytest.mark.parametrize("history", [True, False], ids=["history", "no-history"])
def test_a_package_that_drifted_stops_no_rebuild(
    datasets: Datasets, monkeypatch: pytest.MonkeyPatch, history: bool
) -> None:
    loaded = datasets.run()
    _drifts(datasets, monkeypatch)
    live = _state(datasets)
    if not history:
        _forget_history()
    _rebuilds_give(datasets, live)
    assert datasets.cited()[GAUGES] == loaded["archive_record_id"]


def test_a_refused_commit_takes_the_name_back(
    gauges: Packages, monkeypatch: pytest.MonkeyPatch
) -> None:
    first = _stage(gauges, "January")
    gauges.stage("February")

    def orphan(connection: Connection, attempt: Attempt, *given: Any) -> None:
        # The reference to the attempt is checked at the commit, after the load named its package.
        register_batch(connection, replace(attempt, number=99), *given)

    with monkeypatch.context() as patch:
        patch.setattr(packages, "register_batch", orphan)
        profile = str(gauges.datasets.profiles[GAUGES])
        invoke(gauges.datasets.caplog, "source", "run", profile, code=1)
    assert _named() == {first["run_id"]}
    _rebuilds_give(gauges.datasets, _state(gauges.datasets))


def test_a_load_that_stopped_after_its_name_is_completed(
    gauges: Packages, monkeypatch: pytest.MonkeyPatch
) -> None:
    first = _stage(gauges, "January")
    gauges.stage("February")
    finish = packages._name_loads

    def stop(connection: Connection, archive: Archive, source_id: str) -> None:
        finish(connection, archive, source_id)
        if len(loaded_batches(connection, source_id)) > 1:
            raise KeyboardInterrupt

    with monkeypatch.context() as patch:
        patch.setattr(packages, "_name_loads", stop)
        with pytest.raises(KeyboardInterrupt):
            gauges.datasets.run()
    names = _named()
    assert names is not None and len(names - {first["run_id"]}) == 1
    resumed = gauges.datasets.run()
    assert (resumed["status"], resumed["attempt"]) == ("success", 2)
    assert _named() == names == {first["run_id"], resumed["run_id"]}
    _rebuilds_give(gauges.datasets, _state(gauges.datasets))


def test_an_archive_without_a_history_is_loaded_as_a_whole(
    gauges: Packages, monkeypatch: pytest.MonkeyPatch
) -> None:
    first = _stage(gauges, "January")
    failed = gauges.fails(monkeypatch, "February")
    _forget_history()
    invoke(gauges.datasets.caplog, "db", "rebuild")
    assert gauges.replay(failed)["status"] == "skipped"
    third = _stage(gauges, "March")
    assert (third["status"], third["checkpoint_revision"]) == ("success", 3)
    assert _named() == {first["run_id"], failed, third["run_id"]}
    _rebuilds_give(gauges.datasets, _state(gauges.datasets))


def test_rows_go_with_the_last_capture_that_was_loaded(
    datasets: Datasets, monkeypatch: pytest.MonkeyPatch
) -> None:
    alone = datasets.rows()
    first = datasets.run()
    _drifts(datasets, monkeypatch)
    datasets.expire(first["archive_record_id"])
    assert datasets.rows() == alone
    datasets.rebuilds_give_the_same()
    assert datasets.run()["status"] == "success"


def test_unreadable_names_stop_a_load_and_a_rebuild(gauges: Packages) -> None:
    first = _stage(gauges, "January")
    live = _state(gauges.datasets)
    path = loaded_path(Archive.configured().root, GAUGES)
    path.write_text("{", encoding="ascii")
    captures = Archive.configured().verify()["captures"]
    gauges.stage("February")
    result = gauges.datasets.run(code=1)
    assert (result["status"], result["error_code"]) == ("failed", "integrity_lost")
    assert Archive.configured().verify()["captures"] == captures
    error = invoke(gauges.datasets.caplog, "db", "rebuild", code=1)["error"]
    assert (error["code"], error["reason"]) == ("E_RAW_ARCHIVE", "loaded_packages")
    assert _state(gauges.datasets) == live
    path.unlink()
    second = gauges.datasets.run()
    assert second["status"] == "success"
    assert _named() == {first["run_id"], second["run_id"]}
    _rebuilds_give(gauges.datasets, _state(gauges.datasets))
