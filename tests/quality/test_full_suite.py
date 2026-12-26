"""Reusable evidence for group audits."""

import logging
import os
import subprocess
from pathlib import Path

import pytest

from kn.quality.full_suite import (
    PASS_FILE,
    START_FILE,
    FullSuite,
    is_covered,
    main,
    read_state,
    record,
    start,
    status_line,
)
from tests.quality.test_plan_diff import GIT_IDENTITY


def _write_record(root: Path, number: int, status: str = "accepted.") -> None:
    path = root / f"docs/impl/records/{number:04d}-feature-task.md"
    path.write_text(f"# Task\n\nStatus: {status}\n", encoding="utf-8")


@pytest.fixture
def project(tmp_path: Path) -> Path:
    (tmp_path / "docs/impl/records").mkdir(parents=True)
    (tmp_path / ".gitignore").write_text(".data/\n", encoding="utf-8")
    (tmp_path / "docs/impl/records/README.md").write_text("Status: accepted.\n", encoding="utf-8")
    env = {**os.environ, **GIT_IDENTITY, "GIT_CONFIG_GLOBAL": os.devnull}
    for command in (["init", "--quiet"], ["add", "."], ["commit", "--quiet", "-m", "base"]):
        subprocess.run(["git", *command], cwd=tmp_path, env=env, check=True)
    return tmp_path


def _record(root: Path) -> FullSuite:
    start(root)
    return record(root)


def test_finished_tasks_do_not_force_a_full_run(project: Path) -> None:
    assert "no pass recorded" in status_line(project)
    state = _record(project)
    assert read_state(project) == state
    for number in range(1, 10):
        _write_record(project, number)
    assert is_covered(project)
    (project / "docs" / "template.yaml").touch()
    assert "group audit" in status_line(project)
    assert "DUE" not in status_line(project)


@pytest.mark.parametrize("content", ["", "[]", '{"passed_at": "x"}'])
def test_a_damaged_state_cannot_authorize_reuse(project: Path, content: str) -> None:
    path = project / ".data" / PASS_FILE
    path.parent.mkdir(parents=True)
    path.write_text(content, encoding="utf-8")
    assert not is_covered(project)
    assert "is not a recorded pass" in status_line(project)


def test_a_pass_covers_its_content_until_a_tested_file_changes(project: Path) -> None:
    module = project / "module.py"
    module.write_text("A = 1\n", encoding="utf-8")
    assert not is_covered(project)
    _record(project)
    _write_record(project, 1)
    assert is_covered(project)
    assert "the pass covers the current content" in status_line(project)
    module.write_text("A = 2\n", encoding="utf-8")
    assert not is_covered(project)
    assert "group audit" in status_line(project)
    module.write_text("A = 1\n", encoding="utf-8")
    assert is_covered(project)


def test_the_command_records_the_content_that_the_suite_started_on(
    project: Path, tmp_path_factory: pytest.TempPathFactory, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO)
    data_dir = tmp_path_factory.mktemp("data")
    options = ["--root", str(project), "--data-dir", str(data_dir)]
    assert main(["status", *options]) == 0
    assert main(["record", *options]) == 1
    assert main(["start", *options]) == 0
    (project / "module.py").write_text("", encoding="utf-8")
    assert main(["record", *options]) == 1
    assert "changed during the full suite" in caplog.messages[-1]
    assert not (data_dir / PASS_FILE).exists()
    assert main(["start", *options]) == 0
    assert main(["record", *options]) == 0
    assert "covers the current content" in caplog.messages[-1]
    assert is_covered(project, data_dir)
    assert not is_covered(project)


def test_a_pass_adds_no_file_to_the_repository(project: Path) -> None:
    _record(project)
    command = ["git", "status", "--porcelain"]
    status = subprocess.run(command, cwd=project, capture_output=True, text=True, check=True)
    assert status.stdout == ""


def test_a_pass_outside_a_repository_is_not_recorded(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    started = tmp_path / ".data" / START_FILE
    started.parent.mkdir(parents=True)
    started.write_text("content", encoding="utf-8")
    assert main(["start", "--root", str(tmp_path)]) == 1
    assert main(["record", "--root", str(tmp_path)]) == 1
    assert caplog.messages[-1].startswith("ERROR: ")
