"""A rebuild replays packages again while a record waits for another one."""

from pathlib import Path
from typing import Any, cast

import pytest

from kn.archive import Archive
from kn.archive.model import ArchiveError
from kn.engine import replay
from kn.interchange import importer
from tests.engine.test_replay_order import _capture


@pytest.mark.parametrize(
    ("rounds", "refused"),
    [([], False), ([(2, 1), (1, 0), (0,)], False), ([(2, 1), (2, 1)], True), ([(None,)], True)],
)
def test_waiting_packages_replay_until_a_round_restores_none(
    monkeypatch: pytest.MonkeyPatch, rounds: list[tuple[int | None, ...]], refused: bool
) -> None:
    left = iter([count for counts in rounds for count in counts])
    monkeypatch.setattr(importer, "replay_interchange", lambda *_: next(left))
    packages = [_capture("a", 1), _capture("b", 2)] if rounds else []

    def run() -> None:
        replay._replay_deferred(cast(Any, None), Path(), cast(Archive, None), packages)

    if refused:
        with pytest.raises(ArchiveError, match="replay_predecessor"):
            run()
    else:
        run()
    assert next(left, None) is None
