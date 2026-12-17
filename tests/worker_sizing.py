"""How many pytest-xdist workers this computer can run: one rule for unit and integration runs.

The count is the smallest of four limits, and never less than one:

- the CPUs this process may use (its affinity, and a cgroup CPU quota when one applies);
- the memory available, `MemAvailable` or the room left under a cgroup memory limit, whichever is
  smaller, after a reserve for the controller and the system, divided by a per-worker budget (no
  limit where the system reports neither);
- for integration runs, the free connections of the database server divided by the connections a
  worker opens at most, and the free entries of its lock table divided by the locks a worker
  holds at most (a development rebuild locks every KN table in one transaction);
- an explicit override, `PYTEST_WORKERS`, replaces the rule when it is a number.

The budgets were measured on the development host; see docs/impl/current/runtime-platform.md.
"""

import math
import os
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

GIB = 1024**3
# Memory one worker needs, about twice the measured average (record 0099, 20-CPU development
# host): unit workers peaked at 236 MB on average and 284 MB at most; integration workers at 440 MB
# on average, plus about 87 MB of PostgreSQL backend memory each, which the database container
# holds. The largest integration worker, the 50,000-object scale test, reached 2.0 GB; it is a
# serial test that runs alone at the end, and the reserve covers it.
UNIT_WORKER_BYTES = GIB // 2
INTEGRATION_WORKER_BYTES = 1 * GIB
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
NO_CGROUP_LIMIT = "max"


@dataclass(frozen=True)
class Resources:
    """What the computer offers this run. Byte counts; None where a limit does not apply."""

    cpus: int
    # MemAvailable; None where the system does not report it (no /proc/meminfo).
    memory_available: int | None
    cgroup_memory_room: int | None = None
    free_connections: int | None = None
    free_locks: int | None = None


@dataclass(frozen=True)
class Sizing:
    workers: int
    # The resource that set the count: cpu, memory, connections, locks, override, or floor.
    limited_by: str
    resources: Resources

    def describe(self) -> str:
        usable = usable_memory(self.resources)
        memory = "unknown" if usable is None else f"{usable / GIB:.1f} GiB"
        connections, locks = self.resources.free_connections, self.resources.free_locks
        return (
            f"{self.workers} workers, limited by {self.limited_by} "
            f"(cpus {self.resources.cpus}, usable memory {memory}, "
            f"free database connections {_shown(connections)}, free locks {_shown(locks)})"
        )


def _shown(value: int | None) -> str:
    return "n/a" if value is None else str(value)


def usable_memory(resources: Resources) -> int | None:
    """Memory left for workers after the reserve, or None when the system reports none."""
    known = [
        value
        for value in (resources.memory_available, resources.cgroup_memory_room)
        if value is not None
    ]
    if not known:
        return None
    return max(min(known) - MEMORY_RESERVE_BYTES, 0)


def size_workers(resources: Resources, *, integration: bool, override: str | None = None) -> Sizing:
    """The worker count for `resources`; an integer override wins, zero meaning one process."""
    if override is not None and override.strip().isdigit():
        return Sizing(int(override), "override", resources)
    budget = INTEGRATION_WORKER_BYTES if integration else UNIT_WORKER_BYTES
    limits = {"cpu": resources.cpus}
    usable = usable_memory(resources)
    if usable is not None:
        limits["memory"] = usable // budget
    if integration and resources.free_connections is not None:
        free = resources.free_connections - CONNECTION_RESERVE
        limits["connections"] = free // CONNECTIONS_PER_WORKER
    if integration and resources.free_locks is not None:
        limits["locks"] = resources.free_locks // LOCKS_PER_WORKER
    limited_by = min(limits, key=lambda name: limits[name])
    if limits[limited_by] < 1:
        return Sizing(1, "floor", resources)
    return Sizing(int(limits[limited_by]), limited_by, resources)


def meminfo_available(meminfo: str) -> int:
    for line in meminfo.splitlines():
        name, _, value = line.partition(":")
        if name == "MemAvailable":
            return int(value.split()[0]) * 1024
    raise ValueError("MemAvailable is missing from /proc/meminfo")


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
    return Resources(
        cpus=min(cpus or 1, quota or cpus or 1),
        memory_available=meminfo_available(meminfo) if meminfo else None,
        cgroup_memory_room=cgroup_memory_room(directory, cgroup_root),
        free_connections=free_connections,
        free_locks=free_locks,
    )


def override_from(environ: Mapping[str, str]) -> str | None:
    value = environ.get(OVERRIDE_VARIABLE, "").strip()
    return value or None
