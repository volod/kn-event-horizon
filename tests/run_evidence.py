"""The record of one test run: worker count, host resources, duration, outcomes, peak memory.

`write_evidence` writes `<directory>/<run-id>/run.json`. Peak memory covers the controller, each
worker (reported through pytest-xdist), and the cgroup of the run when the kernel reports it, for
example a systemd scope that limits the run's memory.
"""

import json
import resource
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import pytest

from tests.worker_sizing import Sizing, cgroup_directory, host_resources

OUTCOMES = ("passed", "failed", "error", "skipped", "deselected", "xfailed", "xpassed")
EVIDENCE_NAME = "run.json"
CGROUP_ROOT = Path("/sys/fs/cgroup")


@dataclass(frozen=True)
class RunFacts:
    """What the plugin observed during the run."""

    duration_seconds: float
    worker_peaks: Sequence[int]
    sizing: Sizing | None
    # pytest-xdist workers deselect on their own and do not report it; each collects the whole
    # suite, so each reports the same count.
    worker_deselected: Sequence[int] = ()


def peak_rss(who: int = resource.RUSAGE_SELF) -> int:
    # Linux reports ru_maxrss in KiB.
    return resource.getrusage(who).ru_maxrss * 1024


def cgroup_peak(proc_cgroup: Path = Path("/proc/self/cgroup")) -> dict[str, object] | None:
    try:
        entry = proc_cgroup.read_text(encoding="ascii")
    except OSError:
        return None
    directory = cgroup_directory(entry, CGROUP_ROOT)
    if directory is None:
        return None
    try:
        peak = int((directory / "memory.peak").read_text(encoding="ascii"))
    except (OSError, ValueError):
        return None
    return {"cgroup": f"/{directory.relative_to(CGROUP_ROOT)}", "memory_peak_bytes": peak}


def outcome_counts(config: pytest.Config, worker_deselected: Sequence[int] = ()) -> dict[str, int]:
    reporter = config.pluginmanager.get_plugin("terminalreporter")
    stats = getattr(reporter, "stats", {})
    counts = {outcome: len(stats.get(outcome, ())) for outcome in OUTCOMES}
    if worker_deselected:
        counts["deselected"] = max(worker_deselected)
    return counts


def write_evidence(config: pytest.Config, directory: Path, facts: RunFacts) -> Path:
    """Write the record of this run and return its path."""
    run_id = f"{datetime.now(UTC):%Y%m%dT%H%M%SZ}-{uuid.uuid4().hex[:8]}"
    record: dict[str, object] = {
        "run_id": run_id,
        "markexpr": config.option.markexpr,
        "workers": getattr(config.option, "numprocesses", None) or 0,
        "duration_seconds": round(facts.duration_seconds, 1),
        "outcomes": outcome_counts(config, facts.worker_deselected),
        "host": vars(host_resources()),
        "peak_memory": {
            "controller_rss_bytes": peak_rss(),
            "largest_worker_rss_bytes": max(facts.worker_peaks, default=None),
            "worker_rss_bytes_total": sum(facts.worker_peaks),
            "cgroup": cgroup_peak(),
        },
    }
    if facts.sizing is not None:
        record["sizing"] = {
            "limited_by": facts.sizing.limited_by,
            "resources": vars(facts.sizing.resources),
        }
    target = directory / run_id
    target.mkdir(parents=True, exist_ok=True)
    path = target / EVIDENCE_NAME
    path.write_text(json.dumps(record, indent=2, sort_keys=True) + "\n", encoding="ascii")
    return path
