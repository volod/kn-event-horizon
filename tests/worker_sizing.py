"""How many pytest-xdist workers this computer can run: one rule for every kind of run.

A run is `UNIT`, `INTEGRATION` or `HEAVY`, by the tests its -m expression can select. A heavy run
uses one worker on a small computer, one with less memory than WEAK_HOST_BYTES (kn.quality.host) in total: its tests
then run one after another. Otherwise the count is the smallest of four limits, and never less than
one:

- the CPUs this process may use (its affinity, and a cgroup CPU quota when one applies);
- the memory available, `MemAvailable` or the room left under a cgroup memory limit, whichever is
  smaller, after a reserve for the controller and the system, divided by a per-worker budget (no
  limit where the system reports neither);
- for integration runs, the free connections of the database server divided by the connections a
  worker opens at most, and the free entries of its lock table divided by the locks a worker
  holds at most (a development rebuild locks every KN table in one transaction);
- an explicit override, `PYTEST_WORKERS`, replaces the rule when it is a number.

`PYTEST_SHARE=<percent>` gives a run a part of the computer while other runs use the rest. Runs that
start together would otherwise all count the same free memory. `can_share` tells whether every part
is large enough.

`shortage` refuses a database or heavy run that has no memory for even one worker.

The budgets were measured on the development host; see docs/impl/current/runtime-platform.md.
"""

import math
import os
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, replace
from pathlib import Path

from kn.quality.host import GIB, is_weak, meminfo_bytes

# Memory one worker needs, about twice the measured average (record 0099, 20-CPU development
# host): unit workers peaked at 236 MB on average and 284 MB at most; integration workers at 440 MB
# on average, plus about 87 MB of PostgreSQL backend memory each, which the database container
# holds. The largest heavy worker, the 50,000-object scale test, reached 2.1 GB.
UNIT_WORKER_BYTES = GIB // 2
INTEGRATION_WORKER_BYTES = 1 * GIB
HEAVY_WORKER_BYTES = 5 * GIB // 2
# A database or heavy run needs one worker budget and this much for the controller process.
CONTROLLER_BYTES = GIB // 2
# Kept free for the controller process, one large serial test, and the rest of the system.
MEMORY_RESERVE_BYTES = 2 * GIB
# Connections one integration worker holds at once, at most: its database, an administrative
# connection, a per-test database, and the pools and subprocesses of a test. Rounded up.
CONNECTIONS_PER_WORKER = 6
# Connections kept free on the server for other clients, such as psql and the services.
CONNECTION_RESERVE = 5
# Locks one integration worker holds at once, at most: a rebuild of every KN schema holds about
# 4,400 in its transaction. Rounded up for a test that holds a second transaction.
LOCKS_PER_WORKER = 6000
OVERRIDE_VARIABLE = "PYTEST_WORKERS"
SHARE_VARIABLE = "PYTEST_SHARE"
WHOLE = 100
NO_CGROUP_LIMIT = "max"


@dataclass(frozen=True)
class Load:
    """One kind of test run: its name and the memory budget of a worker."""

    name: str
    worker_bytes: int
    # Whether the tests use the database, so its connections and locks limit the count.
    database: bool


UNIT = Load("unit", UNIT_WORKER_BYTES, database=False)
INTEGRATION = Load("integration", INTEGRATION_WORKER_BYTES, database=True)
HEAVY = Load("heavy", HEAVY_WORKER_BYTES, database=True)


@dataclass(frozen=True)
class Resources:
    """What the computer offers this run. Byte counts; None where a limit does not apply."""

    cpus: int
    # MemAvailable; None where the system does not report it (no /proc/meminfo).
    memory_available: int | None
    cgroup_memory_room: int | None = None
    free_connections: int | None = None
    free_locks: int | None = None
    # MemTotal, or the tightest cgroup memory limit when that is smaller.
    memory_total: int | None = None


@dataclass(frozen=True)
class Sizing:
    workers: int
    # What set the count: cpu, memory, connections, locks, small host, override, or floor.
    limited_by: str
    resources: Resources

    def describe(self) -> str:
        usable = usable_memory(self.resources)
        memory = "unknown" if usable is None else f"{usable / GIB:.1f} GiB"
        connections, locks = self.resources.free_connections, self.resources.free_locks
        total = self.resources.memory_total
        of_total = "" if total is None else f" of {total / GIB:.1f} GiB"
        return (
            f"{self.workers} workers, limited by {self.limited_by} "
            f"(cpus {self.resources.cpus}, usable memory {memory}{of_total}, "
            f"free database connections {_shown(connections)}, free locks {_shown(locks)})"
        )


def _shown(value: int | None) -> str:
    return "n/a" if value is None else str(value)


def usable_memory(resources: Resources) -> int | None:
    """Memory left for workers after the reserve, or None when the system reports none."""
    free = free_memory(resources)
    return None if free is None else max(free - MEMORY_RESERVE_BYTES, 0)


def free_memory(resources: Resources) -> int | None:
    """Memory that a new process can use, within a cgroup limit; None when unknown."""
    return _smallest(resources.memory_available, resources.cgroup_memory_room)


def _smallest(*values: int | None) -> int | None:
    return min((value for value in values if value is not None), default=None)


def is_small_host(resources: Resources) -> bool:
    return is_weak(resources.memory_total)


def selects_heavy(markexpr: str) -> bool:
    """Whether a -m expression of the Makefile can select heavy tests; without one, all run."""
    return "not heavy" not in markexpr


def shortage(resources: Resources, load: Load, *, override: str | None = None) -> str | None:
    """Why a database or heavy run must not start now, or None when it can."""
    free = free_memory(resources)
    needed = load.worker_bytes + CONTROLLER_BYTES
    if not load.database or _is_count(override) or free is None or free >= needed:
        return None
    return (
        f"not enough free memory for {load.name} tests: {free / GIB:.1f} GiB is available and one "
        f"worker needs {needed / GIB:.1f} GiB. Close programs or stop containers that you do not "
        "need, such as the InvenTree stacks, or set PYTEST_WORKERS to run anyway."
    )


def shared(resources: Resources, percent: int) -> Resources:
    """The part of the computer that a run with this share may use."""

    def part(value: int | None) -> int | None:
        return None if value is None else value * percent // WHOLE

    return replace(
        resources,
        cpus=max(resources.cpus * percent // WHOLE, 1),
        memory_available=part(resources.memory_available),
        cgroup_memory_room=part(resources.cgroup_memory_room),
        free_connections=part(resources.free_connections),
        free_locks=part(resources.free_locks),
    )


def can_share(resources: Resources, shares: Iterable[int]) -> bool:
    """Whether every share has room for a heavy worker. Unknown memory is not enough."""
    free = free_memory(shared(resources, min(shares)))
    needed = HEAVY_WORKER_BYTES + CONTROLLER_BYTES + MEMORY_RESERVE_BYTES
    return free is not None and free >= needed and not is_small_host(resources)


def _is_count(override: str | None) -> bool:
    return override is not None and override.strip().isdigit()


def size_workers(resources: Resources, load: Load, *, override: str | None = None) -> Sizing:
    """The worker count for `resources`; an integer override wins, zero meaning one process."""
    if override is not None and _is_count(override):
        return Sizing(int(override), "override", resources)
    if load is HEAVY and is_small_host(resources):
        return Sizing(1, "small host", resources)
    limits = {"cpu": resources.cpus}
    usable = usable_memory(resources)
    if usable is not None:
        limits["memory"] = usable // load.worker_bytes
    if load.database and resources.free_connections is not None:
        free = resources.free_connections - CONNECTION_RESERVE
        limits["connections"] = free // CONNECTIONS_PER_WORKER
    if load.database and resources.free_locks is not None:
        limits["locks"] = resources.free_locks // LOCKS_PER_WORKER
    limited_by = min(limits, key=lambda name: limits[name])
    if limits[limited_by] < 1:
        return Sizing(1, "floor", resources)
    return Sizing(int(limits[limited_by]), limited_by, resources)


def _read(path: Path) -> str | None:
    try:
        return path.read_text(encoding="ascii").strip()
    except OSError:
        return None


def cgroup_directory(proc_cgroup: str, root: Path) -> Path | None:
    """The cgroup v2 directory of a process, from its /proc/<pid>/cgroup entry `0::<path>`."""
    for line in proc_cgroup.splitlines():
        if line.startswith("0::"):
            return root / line.removeprefix("0::").lstrip("/")
    return None


def cgroup_memory_room(directory: Path | None, root: Path) -> int | None:
    """The smallest room left under a memory limit of this cgroup or one of its ancestors."""
    room: int | None = None
    while directory is not None and directory.is_relative_to(root):
        limit, current = _read(directory / "memory.max"), _read(directory / "memory.current")
        if limit not in (None, NO_CGROUP_LIMIT) and current is not None:
            left = max(int(limit) - int(current), 0)
            room = left if room is None else min(room, left)
        directory = None if directory == root else directory.parent
    return room


def cgroup_memory_limit(directory: Path | None, root: Path) -> int | None:
    """The tightest memory limit of this cgroup or one of its ancestors."""
    limit: int | None = None
    while directory is not None and directory.is_relative_to(root):
        value = _read(directory / "memory.max")
        if value not in (None, "", NO_CGROUP_LIMIT):
            limit = _smallest(limit, int(value))
        directory = None if directory == root else directory.parent
    return limit


def cgroup_cpu_quota(directory: Path | None, root: Path) -> int | None:
    """CPUs granted by the tightest `cpu.max` quota of this cgroup or its ancestors."""
    quota: int | None = None
    while directory is not None and directory.is_relative_to(root):
        value = (_read(directory / "cpu.max") or NO_CGROUP_LIMIT).split()
        if value and value[0] != NO_CGROUP_LIMIT:
            granted = max(math.ceil(int(value[0]) / int(value[1])), 1)
            quota = granted if quota is None else min(quota, granted)
        directory = None if directory == root else directory.parent
    return quota


def host_resources(
    free_connections: int | None = None,
    free_locks: int | None = None,
    *,
    proc: Path = Path("/proc"),
    cgroup_root: Path = Path("/sys/fs/cgroup"),
) -> Resources:
    """Read the resources of this computer and process (Linux; elsewhere only CPUs and memory)."""
    cpus = len(os.sched_getaffinity(0)) if hasattr(os, "sched_getaffinity") else os.cpu_count()
    directory = cgroup_directory(_read(proc / "self/cgroup") or "", cgroup_root)
    quota = cgroup_cpu_quota(directory, cgroup_root)
    meminfo = _read(proc / "meminfo")
    total = meminfo_bytes(meminfo, "MemTotal") if meminfo else None
    return Resources(
        cpus=min(cpus or 1, quota or cpus or 1),
        memory_available=meminfo_bytes(meminfo, "MemAvailable") if meminfo else None,
        cgroup_memory_room=cgroup_memory_room(directory, cgroup_root),
        free_connections=free_connections,
        free_locks=free_locks,
        memory_total=_smallest(total, cgroup_memory_limit(directory, cgroup_root)),
    )


def override_from(environ: Mapping[str, str]) -> str | None:
    value = environ.get(OVERRIDE_VARIABLE, "").strip()
    return value or None


def share_from(environ: Mapping[str, str]) -> int:
    """The percentage of the computer that this run may use; all of it without `PYTEST_SHARE`."""
    value = environ.get(SHARE_VARIABLE, "").strip()
    if not value:
        return WHOLE
    if not value.isdigit() or not 0 < int(value) <= WHOLE:
        raise ValueError(f"{SHARE_VARIABLE} must be a percentage from 1 to {WHOLE}, got {value!r}")
    return int(value)
