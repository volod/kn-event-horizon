"""The worker-count rule over fixture resource profiles, and the reading of Linux resources."""

from pathlib import Path

import pytest

from tests.worker_sizing import (
    CONNECTION_RESERVE,
    CONNECTIONS_PER_WORKER,
    GIB,
    INTEGRATION_WORKER_BYTES,
    LOCKS_PER_WORKER,
    MEMORY_RESERVE_BYTES,
    UNIT_WORKER_BYTES,
    Resources,
    cgroup_cpu_quota,
    cgroup_directory,
    cgroup_memory_room,
    host_resources,
    meminfo_available,
    override_from,
    size_workers,
)

# The development host: 20 CPUs, 62 GB, about 40 GB available; the default connection limit and
# the raised lock table of deploy/compose.yaml.
DEVELOPMENT = Resources(cpus=20, memory_available=40 * GIB, free_connections=99, free_locks=102_391)
# The small computer: 8 CPUs, 15 GB, about 7 GB available while a desktop and a browser run.
SMALL = Resources(cpus=8, memory_available=7 * GIB, free_connections=99, free_locks=102_391)


def test_the_development_host_is_limited_by_database_connections() -> None:
    sizing = size_workers(DEVELOPMENT, integration=True)
    assert sizing.workers == (99 - CONNECTION_RESERVE) // CONNECTIONS_PER_WORKER == 15
    assert sizing.limited_by == "connections"
    assert "limited by connections" in sizing.describe()


def test_unit_runs_ignore_the_database_and_use_every_cpu() -> None:
    sizing = size_workers(DEVELOPMENT, integration=False)
    assert (sizing.workers, sizing.limited_by) == (20, "cpu")


def test_a_15_gb_computer_is_limited_by_memory() -> None:
    sizing = size_workers(SMALL, integration=True)
    usable = 7 * GIB - MEMORY_RESERVE_BYTES
    assert sizing.workers == usable // INTEGRATION_WORKER_BYTES == 5
    assert sizing.limited_by == "memory"
    unit = size_workers(SMALL, integration=False)
    assert usable // UNIT_WORKER_BYTES > SMALL.cpus
    assert (unit.workers, unit.limited_by) == (8, "cpu")


def test_a_cgroup_limit_below_mem_available_wins() -> None:
    limited = Resources(cpus=20, memory_available=40 * GIB, cgroup_memory_room=8 * GIB)
    sizing = size_workers(limited, integration=True)
    assert sizing.workers == (8 * GIB - MEMORY_RESERVE_BYTES) // INTEGRATION_WORKER_BYTES == 6
    assert sizing.limited_by == "memory"


def test_a_low_connection_limit_or_a_small_lock_table_limits_integration_runs() -> None:
    few = Resources(cpus=20, memory_available=40 * GIB, free_connections=20, free_locks=10**6)
    assert size_workers(few, integration=True).workers == 2
    default_locks = Resources(
        cpus=20, memory_available=40 * GIB, free_connections=99, free_locks=64 * 100
    )
    sizing = size_workers(default_locks, integration=True)
    assert (sizing.workers, sizing.limited_by) == (64 * 100 // LOCKS_PER_WORKER, "locks")


def test_an_override_replaces_the_rule_and_zero_means_one_process() -> None:
    assert size_workers(SMALL, integration=True, override="12").workers == 12
    assert size_workers(SMALL, integration=True, override="12").limited_by == "override"
    assert size_workers(SMALL, integration=True, override="0").workers == 0
    assert size_workers(SMALL, integration=True, override="auto").limited_by == "memory"
    assert override_from({"PYTEST_WORKERS": " 3 "}) == "3"
    assert override_from({}) is None


@pytest.mark.parametrize(
    "resources",
    [
        Resources(cpus=1, memory_available=40 * GIB),
        Resources(cpus=8, memory_available=1 * GIB),
        Resources(cpus=8, memory_available=40 * GIB, free_connections=3),
    ],
    ids=["one-cpu", "no-memory", "no-connections"],
)
def test_the_floor_is_one_worker(resources: Resources) -> None:
    sizing = size_workers(resources, integration=True)
    assert sizing.workers == 1
    assert sizing.limited_by in {"cpu", "floor"}


def test_linux_resources_are_read_from_proc_and_the_cgroup_tree(tmp_path: Path) -> None:
    proc = tmp_path / "proc"
    (proc / "self").mkdir(parents=True)
    (proc / "meminfo").write_text(
        "MemTotal:       16000000 kB\nMemAvailable:    8388608 kB\n", encoding="ascii"
    )
    (proc / "self/cgroup").write_text("0::/user.slice/tests.scope\n", encoding="ascii")
    root = tmp_path / "cgroup"
    scope = root / "user.slice/tests.scope"
    scope.mkdir(parents=True)
    (root / "user.slice/memory.max").write_text(f"{6 * GIB}\n", encoding="ascii")
    (root / "user.slice/memory.current").write_text(f"{2 * GIB}\n", encoding="ascii")
    (scope / "memory.max").write_text("max\n", encoding="ascii")
    (scope / "memory.current").write_text(f"{1 * GIB}\n", encoding="ascii")
    (scope / "cpu.max").write_text("300000 100000\n", encoding="ascii")
    resources = host_resources(50, 1000, proc=proc, cgroup_root=root)
    assert resources.memory_available == 8 * GIB
    assert resources.cgroup_memory_room == 4 * GIB
    assert resources.cpus <= 3
    assert (resources.free_connections, resources.free_locks) == (50, 1000)


def test_cgroup_helpers_without_limits() -> None:
    assert cgroup_directory("1:name=systemd:/x\n", Path("/sys/fs/cgroup")) is None
    missing = Path("/nonexistent-cgroup")
    assert cgroup_memory_room(missing / "a", missing) is None
    assert cgroup_cpu_quota(missing / "a", missing) is None
    with pytest.raises(ValueError, match="MemAvailable"):
        meminfo_available("MemTotal: 1 kB\n")


def test_unknown_memory_does_not_limit_the_count(tmp_path: Path) -> None:
    # Without /proc (not Linux), memory is unknown rather than zero.
    resources = host_resources(proc=tmp_path / "no-proc", cgroup_root=tmp_path / "no-cgroup")
    assert resources.memory_available is None
    sizing = size_workers(Resources(cpus=6, memory_available=None), integration=False)
    assert (sizing.workers, sizing.limited_by) == (6, "cpu")
    assert "usable memory unknown" in sizing.describe()
