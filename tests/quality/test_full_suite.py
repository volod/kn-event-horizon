"""The recorded pass of the full suite, and when the next one is due."""

import logging
import os
import subprocess
from pathlib import Path

import pytest

from kn.quality.full_suite import (
    STATE_DOC,
    TASK_LIMIT,
    current_content,
    finished_since,
    is_covered,
    is_due,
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


def test_before_the_first_pass_every_finished_task_counts(project: Path) -> None:
    assert status_line(project) == (
        f"full suite: 0 of {TASK_LIMIT} tasks finished; no pass is recorded; "
        "due at the next group audit"
    )
    for number in range(1, TASK_LIMIT + 1):
        assert not is_due(project)
        _write_record(project, number)
    assert is_due(project)
    assert f"DUE, run make ci-local; {TASK_LIMIT} of {TASK_LIMIT}" in status_line(project)


@pytest.mark.parametrize(
    ("line", "finished"),
    [
        ("Status: accepted.", 1),
        ("- Status: accepted on 2026-12-25.", 1),
        ("Accepted. All gates passed.", 1),
        ("Status: open.", 0),
        ("- Accepted limitations are listed below.", 0),
        ("The proposal was\naccepted in part.", 0),
    ],
)
def test_the_wordings_of_an_accepted_record(project: Path, line: str, finished: int) -> None:
    record(project, current_content(project))
    path = project / "docs/impl/records/0001-feature-task.md"
    path.write_text(f"# Task\n\n{line}\n", encoding="utf-8")
    assert len(finished_since(project, read_state(project))) == finished


def test_it_is_due_again_after_the_limit_of_finished_tasks(project: Path) -> None:
    _write_record(project, 1)
    state = record(project, current_content(project))
    assert read_state(project) == state
    assert state.last_record == "0001" and state.uncommitted_changes
    for number in range(2, TASK_LIMIT + 1):
        _write_record(project, number)
    _write_record(project, 50, "open.")
    assert len(finished_since(project, state)) == TASK_LIMIT - 1
    assert not is_due(project)
    assert "DUE" not in status_line(project)
    _write_record(project, 50)
    assert not is_due(project)
    # The limit counts only once a file that the suite tests differs from the pass.
    (project / "module.py").write_text("", encoding="utf-8")
    assert is_due(project)
    assert f"DUE, run make ci-local; {TASK_LIMIT} of {TASK_LIMIT} tasks" in status_line(project)
    record(project, current_content(project))
    assert not is_due(project)


def test_a_task_that_was_open_at_the_pass_counts_when_it_finishes(project: Path) -> None:
    _write_record(project, 1, "open. One gate is left.")
    _write_record(project, 2)
    state = record(project, current_content(project))
    assert state.open_records == ("0001",)
    _write_record(project, 1, "accepted on 2026-12-25.")
    assert finished_since(project, state) == ["0001"]


@pytest.mark.parametrize("content", ["", "[]", '{"passed_at": "x"}'])
def test_a_damaged_state_is_due_and_says_so(project: Path, content: str) -> None:
    (project / STATE_DOC).write_text(content, encoding="utf-8")
    assert is_due(project)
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
    assert "due at the next group audit" in status_line(project)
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
    assert "0 of 5 tasks finished" in caplog.messages[-1]
    with pytest.raises(SystemExit):
        main(["record", "--root", str(project)])


def test_a_pass_outside_a_repository_is_not_recorded(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    started = tmp_path / "started"
    started.write_text("content", encoding="utf-8")
    assert main(["record", "--root", str(tmp_path), "--started", str(started)]) == 1
    assert caplog.messages[-1].startswith("ERROR: ")
