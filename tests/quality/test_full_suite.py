"""Reusable evidence for group audits."""

import logging
import os
import subprocess
from pathlib import Path

import pytest

from kn.quality.full_suite import (
    STATE_DOC,
    current_content,
    is_covered,
    main,
    read_state,
    record,
    status_line,
)
from tests.quality.test_plan_diff import GIT_IDENTITY


def _write_record(root: Path, number: int, status: str = "accepted.") -> None:
    path = root / f"docs/impl/records/{number:04d}-feature-task.md"
    path.write_text(f"# Task\n\nStatus: {status}\n", encoding="utf-8")


@pytest.fixture
def project(tmp_path: Path) -> Path:
    (tmp_path / "docs/impl/records").mkdir(parents=True)
    (tmp_path / "docs/impl/records/README.md").write_text("Status: accepted.\n", encoding="utf-8")
    env = {**os.environ, **GIT_IDENTITY, "GIT_CONFIG_GLOBAL": os.devnull}
    for command in (["init", "--quiet"], ["add", "."], ["commit", "--quiet", "-m", "base"]):
        subprocess.run(["git", *command], cwd=tmp_path, env=env, check=True)
    return tmp_path


def test_finished_tasks_do_not_force_a_full_run(project: Path) -> None:
    assert "no pass recorded" in status_line(project)
    state = record(project, current_content(project))
    assert read_state(project) == state
    for number in range(1, 10):
        _write_record(project, number)
    assert is_covered(project)
    (project / "docs" / "template.yaml").touch()
    assert "group audit" in status_line(project)
    assert "DUE" not in status_line(project)


@pytest.mark.parametrize("content", ["", "[]", '{"passed_at": "x"}'])
def test_a_damaged_state_cannot_authorize_reuse(project: Path, content: str) -> None:
    (project / STATE_DOC).write_text(content, encoding="utf-8")
    assert not is_covered(project)
    assert "is not a recorded pass" in status_line(project)


def test_a_pass_covers_its_content_until_a_tested_file_changes(project: Path) -> None:
    module = project / "module.py"
    module.write_text("A = 1\n", encoding="utf-8")
    assert not is_covered(project)
    record(project, current_content(project))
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
    options = ["--root", str(project), "--started", str(tmp_path_factory.mktemp("cache") / "a/b")]
    assert main(["status", "--root", str(project)]) == 0
    assert main(["record", *options]) == 1
    assert main(["start", *options]) == 0
    (project / "module.py").write_text("", encoding="utf-8")
    assert main(["record", *options]) == 1
    assert "changed during the full suite" in caplog.messages[-1]
    assert not (project / STATE_DOC).exists()
    assert main(["start", *options]) == 0
    assert main(["record", *options]) == 0
    assert "covers the current content" in caplog.messages[-1]
    with pytest.raises(SystemExit):
        main(["record", "--root", str(project)])


def test_a_pass_outside_a_repository_is_not_recorded(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    started = tmp_path / "started"
    started.write_text("content", encoding="utf-8")
    assert main(["record", "--root", str(tmp_path), "--started", str(started)]) == 1
    assert caplog.messages[-1].startswith("ERROR: ")
