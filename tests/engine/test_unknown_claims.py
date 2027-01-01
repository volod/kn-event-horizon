"""A sweep and a rebuild refuse a withdrawal that would lose the places of its claims."""

import json
import shutil
from collections.abc import Callable
from contextlib import suppress
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest

from kn.archive import Archive
from kn.archive import retention as withdrawals
from kn.archive.rules import RULES_NAME
from kn.cli import main
from kn.engine import loader
from tests.engine.recapture_support import ENDED, Source
from tests.engine.test_recapture import source as source
from tests.engine.test_snapshot import invoke

RECEIPTS = "claim-withdrawals"


def _rebuild() -> int:
    return main(["--json", "db", "rebuild"])


@pytest.fixture
def empty(source: Source, monkeypatch: pytest.MonkeyPatch) -> Callable[[], None]:
    """A database that knows the identities of the journal and none of the claims."""

    def run() -> None:
        with monkeypatch.context() as patched:
            patched.setenv("KN_RAW_ARCHIVE_DIR", str(source.root / "not-mounted"))
            assert _rebuild() == 0
        assert source.tables()["claims"] == []

    return run


def _files(root: Path) -> dict[Path, bytes]:
    """The archive and the journal, without the locks."""
    held = (*root.glob("archive/**/*"), *root.glob("identity/**/*"))
    return {
        path: path.read_bytes() for path in held if path.is_file() and "locks" not in path.parts
    }


def _refused(source: Source, command: list[str]) -> dict[str, Any]:
    """The error of a command that has to leave the archive, the journal and the claims alone."""
    files, tables = _files(source.root), source.tables()
    assert main(["--json", *command]) == 1
    assert (_files(source.root), source.tables()) == (files, tables)
    error: dict[str, Any] = json.loads(source.caplog.messages[-1])["error"]
    assert main(command) == 1
    assert error["capture"] in source.caplog.messages[-1], "the text names the capture too"
    return error


def _sweep_at(source: Source, run: int) -> list[str]:
    return ["raw", "enforce-retention", "--at", source.expiries[run - 1].isoformat()]


def _run_of(error: dict[str, Any]) -> str:
    entry = Archive.configured()._catalog().records[error["capture"]]
    return entry.batch.run_id


def test_a_sweep_needs_the_claims_that_it_withdraws(
    source: Source, empty: Callable[[], None]
) -> None:
    first, unchanged = source.run(100000), source.run()
    empty()
    error = _refused(source, _sweep_at(source, 1))
    assert (error["code"], error["reason"]) == ("E_RAW_ARCHIVE", "claims_not_loaded")
    assert _run_of(error) == first["run_id"]
    # Nothing expires yet, so nothing is lost.
    assert source.sweep()["withdrawn"] == []
    assert _rebuild() == 0
    assert source.sweep(until=1)["copies_loaded"] == 1
    assert source.masses() == [("100000", unchanged["run_id"])]
    source.rebuilds_give_the_same()


def test_a_sweep_needs_the_places_of_earlier_withdrawals(
    source: Source, empty: Callable[[], None]
) -> None:
    source.run(100000)
    source.sweep(until=1)
    source.run()
    unchanged = source.run()
    empty()
    for command in (["raw", "enforce-retention"], _sweep_at(source, 2)):
        assert _refused(source, command)["reason"] == "claims_not_loaded"
    assert _rebuild() == 0
    source.sweep(until=2)
    assert source.masses() == [("100000", unchanged["run_id"])]
    source.rebuilds_give_the_same()


def test_a_sweep_refuses_claims_that_the_identity_journal_lost(source: Source) -> None:
    first = source.run(100000)
    shutil.rmtree(source.root / "identity")
    error = _refused(source, _sweep_at(source, 1))
    assert (error["code"], error["reason"]) == ("E_RAW_ARCHIVE", "claims_not_loaded")
    assert _run_of(error) == first["run_id"]
    assert _rebuild() == 0
    assert source.masses() == [("100000", first["run_id"])]
    source.sweep(until=1)
    assert source.tables()["claims"] == []


def test_a_sweep_waits_for_a_load_that_stopped(
    source: Source, monkeypatch: pytest.MonkeyPatch
) -> None:
    def interrupt(*args: object, **named: object) -> None:
        raise KeyboardInterrupt

    source.state(100000)
    with monkeypatch.context() as patched:
        patched.setattr(loader, "refresh", interrupt)
        with pytest.raises(KeyboardInterrupt):
            invoke(source.profile, source.caplog)
    assert source.sweep()["withdrawn"] == []
    policy = source.root / "ended.json"
    policy.write_text(json.dumps(ENDED), encoding="ascii")
    ended = ["raw", "enforce-retention", "--policy", str(policy)]
    assert _refused(source, ended)["reason"] == "claims_not_loaded"
    # A recorded rule would refuse the run that completes the load.
    assert not (source.root / "archive" / RULES_NAME).exists()
    source.run()
    assert source.sweep(policy=ENDED)["claims_updated"] > 0
    assert source.tables()["claims"] == []
    source.rebuilds_give_the_same()


def test_a_sweep_completes_one_that_stopped_between_two_captures(source: Source) -> None:
    """The recipe of a curated batch goes first, and a rebuild cannot load the rest without it."""
    source.run(100000)
    unchanged = source.run()
    persist, seen = withdrawals._persist, list[object]()

    def stop(*args: Any) -> object:
        if seen:
            raise KeyboardInterrupt
        seen.append(args)
        return persist(*args)

    # The HTTP batch has one capture, so its sweep ends.
    with patch.object(withdrawals, "_persist", side_effect=stop), suppress(KeyboardInterrupt):
        source.sweep(until=1)
    assert len(Archive.configured().tombstones()) == 1
    for _ in range(2):
        assert _rebuild() == 0
    source.sweep(until=1)
    assert source.masses() == [("100000", unchanged["run_id"])]
    source.rebuilds_give_the_same()


@pytest.mark.parametrize("mass", [100000, 200000], ids=["unchanged", "changed"])
def test_a_run_names_the_claims_that_the_database_lacks(
    source: Source, empty: Callable[[], None], mass: int
) -> None:
    source.run(100000)
    empty()
    source.state(mass)
    error = invoke(source.profile, source.caplog, exit_code=1)["error"]
    assert (error["code"], error["reason"]) == ("E_RAW_ARCHIVE", "earlier_claims_missing")
    assert _run_of(error) != source.runs[0]
    assert main(["source", "run", str(source.profile.path)]) == 1
    assert "Rebuild the database first" in source.caplog.messages[-1]
    assert source.tables()["claims"] == []
    assert _rebuild() == 0
    source.run()
    assert [value for value, _ in source.masses()] == [str(mass)]
    source.rebuilds_give_the_same()


def test_a_rebuild_needs_the_receipts_of_withdrawn_claims(source: Source) -> None:
    """A backup came back with its tombstones and without its receipts."""
    first, unchanged = source.run(100000), source.run()
    source.sweep(until=1)
    receipts, kept = source.root / "archive" / RECEIPTS, source.root / "kept"
    shutil.move(receipts, kept)
    error = _refused(source, ["db", "rebuild"])
    assert (error["code"], error["reason"]) == ("E_RAW_ARCHIVE", "claim_withdrawal_missing")
    assert _run_of(error) == first["run_id"]
    shutil.move(kept, receipts)
    assert _rebuild() == 0
    assert source.masses() == [("100000", unchanged["run_id"])]
    source.rebuilds_give_the_same()
