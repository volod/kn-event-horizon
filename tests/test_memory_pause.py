"""Workers wait before a test while memory is short, and one of them always goes on."""

from pathlib import Path

import pytest

from tests.memory_pause import MemoryPause

NEEDED = 100


def _pause(tmp_path: Path, free: list[int | None]) -> tuple[MemoryPause, list[float]]:
    """A worker that reads these amounts of free memory in turn; the last one stays."""
    slept: list[float] = []
    pause = MemoryPause(
        tmp_path / "permit",
        NEEDED,
        lambda: free.pop(0) if len(free) > 1 else free[0],
        slept.append,
    )
    return pause, slept


@pytest.mark.parametrize("free", [NEEDED, None])
def test_a_test_starts_at_once_with_enough_or_unknown_memory(
    tmp_path: Path, free: int | None
) -> None:
    pause, slept = _pause(tmp_path, [free])
    with pause.room():
        assert not (tmp_path / "permit").exists()
    assert (pause.waits, slept) == (0, [])


def test_one_worker_goes_on_while_memory_stays_short(tmp_path: Path) -> None:
    first, _ = _pause(tmp_path, [0])
    # The second worker reads too little three times, and then finds memory again.
    second, slept = _pause(tmp_path, [0, 0, 0, NEEDED])
    with first.room(), second.room():
        assert len(slept) == 2
    assert (first.waits, second.waits) == (1, 1)


def test_the_permit_returns_after_the_test_also_when_it_fails(tmp_path: Path) -> None:
    first, _ = _pause(tmp_path, [0])
    with pytest.raises(RuntimeError), first.room():
        raise RuntimeError
    second, slept = _pause(tmp_path, [0])
    with second.room():
        assert slept == []
