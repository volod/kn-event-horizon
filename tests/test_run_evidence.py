"""The run record: outcomes, worker peaks, sizing, and the cgroup peak when the kernel reports it."""

import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast

import pytest

from tests import run_evidence
from tests.run_evidence import RunFacts, cgroup_peak, write_evidence
from tests.worker_sizing import GIB, Resources, Sizing


def _config(stats: dict[str, list[object]]) -> pytest.Config:
    reporter = SimpleNamespace(stats=stats)
    plugins = SimpleNamespace(get_plugin=lambda name: reporter)
    option = SimpleNamespace(markexpr="integration and not heavy", numprocesses=4)
    return cast(pytest.Config, SimpleNamespace(option=option, pluginmanager=plugins))


def test_the_record_holds_workers_outcomes_peaks_and_sizing(tmp_path: Path) -> None:
    sizing = Sizing(4, "memory", Resources(cpus=8, memory_available=10 * GIB))
    config = _config({"passed": [object()] * 3, "skipped": [object()]})

    path = write_evidence(
        config, tmp_path, RunFacts(12.34, [GIB, 2 * GIB], sizing, worker_deselected=[7, 7])
    )

    record: dict[str, Any] = json.loads(path.read_text(encoding="ascii"))
    assert path.parent.parent == tmp_path and path.name == "run.json"
    assert record["run_id"] == path.parent.name
    assert (record["workers"], record["duration_seconds"]) == (4, 12.3)
    assert record["outcomes"]["passed"] == 3 and record["outcomes"]["skipped"] == 1
    assert record["peak_memory"]["largest_worker_rss_bytes"] == 2 * GIB
    assert record["peak_memory"]["worker_rss_bytes_total"] == 3 * GIB
    assert record["sizing"]["limited_by"] == "memory"
    # Workers deselect on their own; each collects the whole suite, so each reports the same count.
    assert record["outcomes"]["deselected"] == 7
    assert record["markexpr"] == "integration and not heavy"


def test_a_single_process_run_has_no_worker_peaks_or_sizing(tmp_path: Path) -> None:
    path = write_evidence(_config({}), tmp_path, RunFacts(1.0, [], None))

    record = json.loads(path.read_text(encoding="ascii"))
    assert record["peak_memory"]["largest_worker_rss_bytes"] is None
    assert "sizing" not in record


def test_the_cgroup_peak_is_read_from_the_process_cgroup(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path / "cgroup"
    (root / "user.slice/run.scope").mkdir(parents=True)
    (root / "user.slice/run.scope/memory.peak").write_text("123\n", encoding="ascii")
    entry = tmp_path / "cgroup-entry"
    entry.write_text("0::/user.slice/run.scope\n", encoding="ascii")
    monkeypatch.setattr(run_evidence, "CGROUP_ROOT", root)

    assert cgroup_peak(entry) == {"cgroup": "/user.slice/run.scope", "memory_peak_bytes": 123}
    assert cgroup_peak(tmp_path / "missing") is None
    entry.write_text("0::/other.scope\n", encoding="ascii")
    assert cgroup_peak(entry) is None
