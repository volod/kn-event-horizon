"""Pytest plugin: parallel workers wait before a test while the computer is short of memory.

The worker count is chosen when a run starts, but other programs can take memory later. Before each
test a worker reads the free memory. With less than the budget of one worker (`tests/worker_sizing`)
it waits until memory is free again, or until it holds the one permit to run without it. So the run
slows down to one test after another instead of ending with killed processes, and it never stops.
Tests that already run finish.
"""

import fcntl
import time
from collections.abc import Callable, Generator, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any, TextIO

import pytest

from tests.garbage_guard import is_worker
from tests.parallel_runs import has_database, run_load
from tests.worker_sizing import GIB, free_memory, host_resources

POLL_SECONDS = 0.5
PERMIT_NAME = "low-memory-permit"
PERMIT_INPUT = "kn_low_memory_permit"
WAITS_OUTPUT = "memory_waits"
_PAUSE = pytest.StashKey["MemoryPause"]()
_WAITS = pytest.StashKey[int]()


@dataclass
class MemoryPause:
    """Admits a test while memory is free, and otherwise one waiting test at a time."""

    permit: Path
    needed: int
    free: Callable[[], int | None]
    sleep: Callable[[float], None] = time.sleep
    waits: int = 0

    def _enough(self) -> bool:
        free = self.free()
        return free is None or free >= self.needed

    @contextmanager
    def room(self) -> Iterator[None]:
        if self._enough():
            yield
            return
        self.waits += 1
        with self.permit.open("a", encoding="ascii") as handle:
            while not self._enough():
                if _take(handle):
                    break
                self.sleep(POLL_SECONDS)
            # Closing the file gives the permit back.
            yield


def _take(handle: TextIO) -> bool:
    try:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        return False
    return True


def _free() -> int | None:
    return free_memory(host_resources())


@pytest.hookimpl(optionalhook=True)
def pytest_configure_node(node: Any) -> None:
    # pytest-xdist: runs in the controller, whose basetemp exists as long as the session.
    base = Path(node.config.option.basetemp)
    node.workerinput[PERMIT_INPUT] = str(base.parent / PERMIT_NAME)


# Last, because tests.parallel_runs finds the database of the run in its own hook.
@pytest.hookimpl(trylast=True)
def pytest_configure(config: pytest.Config) -> None:
    config.stash[_WAITS] = 0
    if not is_worker(config):
        return
    permit = config.workerinput.get(PERMIT_INPUT)  # type: ignore[attr-defined]
    if permit:
        load = run_load(has_database(config), config.option.markexpr or "")
        config.stash[_PAUSE] = MemoryPause(Path(permit), load.worker_bytes, _free)


# Outermost, so a waiting test holds none of the locks that other tests need.
@pytest.hookimpl(wrapper=True, tryfirst=True)
def pytest_runtest_protocol(item: pytest.Item) -> Generator[None, object, object]:
    pause = item.config.stash.get(_PAUSE, None)
    if pause is None:
        return (yield)
    with pause.room():
        return (yield)


def pytest_sessionfinish(session: pytest.Session) -> None:
    output = getattr(session.config, "workeroutput", None)
    pause = session.config.stash.get(_PAUSE, None)
    if output is not None and pause is not None:
        output[WAITS_OUTPUT] = pause.waits


@pytest.hookimpl(optionalhook=True)
def pytest_testnodedown(node: Any, error: object) -> None:
    waits = getattr(node, "workeroutput", {}).get(WAITS_OUTPUT, 0)
    node.config.stash[_WAITS] += waits


def pytest_terminal_summary(
    terminalreporter: pytest.TerminalReporter, config: pytest.Config
) -> None:
    waits = config.stash.get(_WAITS, 0)
    if waits:
        free = _free()
        shown = "unknown" if free is None else f"{free / GIB:.1f} GiB"
        terminalreporter.write_line(
            f"{waits} tests waited because memory was short (free now: {shown}); close programs or "
            "stop containers that you do not need to make the run faster"
        )
