"""A rebuild after a book whose load failed gives the items, reports and checkpoint of the live database."""

from pathlib import Path
from typing import Any

import pytest

from kn.archive import Archive
from kn.engine.checkpoints import DEFAULT_SCOPE, LIVE_NAMESPACE, StreamKey, latest_checkpoint
from kn.engine.outcomes import RunFailure
from kn.engine.packages import runner as packages
from tests.books.conftest import SOURCE, invoke, projection
from tests.books.conftest import database as database
from tests.books.test_withdrawal import RELATIONS, Book
from tests.books.test_withdrawal import book as book


def _refuse(_archive: Archive, _source_id: str) -> None:
    raise RunFailure("integrity_lost")


def _state(book: Book) -> tuple[Any, list[Path], tuple[int, str]]:
    with book.engine.connect() as connection:
        found = latest_checkpoint(connection, StreamKey(SOURCE, DEFAULT_SCOPE, LIVE_NAMESPACE))
    assert found is not None
    return projection(book.engine), book.reports(), (found["revision"], found["cursor_token"])


@pytest.mark.parametrize("replayed", [False, True], ids=["failed", "replayed"])
def test_a_rebuild_follows_the_loads_of_a_book(
    book: Book, monkeypatch: pytest.MonkeyPatch, replayed: bool
) -> None:
    book.run()
    book.another_configuration()
    with monkeypatch.context() as patch:
        patch.setattr(packages, "check_retained_source", _refuse)
        failed = invoke(book.caplog, "source", "run", str(book.source), code=1)
    assert (failed["status"], failed["error_code"]) == ("failed", "integrity_lost")
    replay = ("source", "replay", str(book.source), "--archive-run-id", failed["run_id"])
    if replayed:
        assert invoke(book.caplog, *replay)["status"] == "success"
    live = _state(book)
    assert len(live[0][1]) == RELATIONS * (1 + replayed)
    for _ in range(2):
        for report in live[1]:
            report.unlink(missing_ok=True)
        invoke(book.caplog, "db", "rebuild")
        assert _state(book) == live
    assert invoke(book.caplog, *replay)["status"] == ("skipped" if replayed else "success")
