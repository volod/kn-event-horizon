"""The release gate reuses a group pass that tested the same content."""

from pathlib import Path

import pytest

from tests import task_gate


@pytest.mark.parametrize(("covered", "goal"), [(True, "ci-checks"), (False, "ci-local")])
def test_the_group_gate_runs_again_only_for_other_content(
    covered: bool, goal: str, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    goals: list[tuple[str, ...]] = []
    monkeypatch.setattr(task_gate, "is_covered", lambda root, data_dir: covered)
    monkeypatch.setattr(task_gate, "_make", lambda *names, **_: goals.append(names) or 0)
    monkeypatch.setattr("sys.argv", ["task_gate", "--group", "--data-dir", str(tmp_path)])
    assert task_gate.main() == 0
    assert goals == [(goal,)]


def test_a_failed_group_gate_fails_the_release(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(task_gate, "is_covered", lambda root, data_dir: False)
    monkeypatch.setattr(task_gate, "_make", lambda *names, **_: 2)
    monkeypatch.setattr("sys.argv", ["task_gate", "--group"])
    assert task_gate.main() == 2
