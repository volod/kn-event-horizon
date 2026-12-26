"""How strong the computer at hand is, for the test runs and the choice of plan tasks."""

from pathlib import Path

GIB = 1024**3
# A computer with less memory than this in total is weak: heavy tests run one at a time there, and the
# plan offers it the tasks that need no strong one. It separates 16 GB computers, where a desktop and
# the service containers leave room for one heavy test, from those with 32 GB and more.
WEAK_HOST_BYTES = 24 * GIB
MEMINFO = Path("/proc/meminfo")


def meminfo_bytes(meminfo: str, field: str) -> int:
    for line in meminfo.splitlines():
        name, _, value = line.partition(":")
        if name == field:
            return int(value.split()[0]) * 1024
    raise ValueError(f"{field} is missing from /proc/meminfo")


def total_memory(path: Path = MEMINFO) -> int | None:
    """Memory of the computer in bytes, or None where the system does not report it."""
    try:
        return meminfo_bytes(path.read_text(encoding="ascii"), "MemTotal")
    except (OSError, ValueError):
        return None


def is_weak(total: int | None) -> bool:
    """An unknown size is not weak, so nothing is held back without a reason."""
    return total is not None and total < WEAK_HOST_BYTES
