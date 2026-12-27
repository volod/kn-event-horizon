"""The garbage guard: a test session keeps its temporary files private and leaves none behind."""

import os
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

from tests.garbage_guard import (
    BASETEMP_NAME,
    GUARD_PREFIX,
    SESSION_PREFIX,
    TMP_NAME,
    GuardError,
    guard_root,
    leftovers,
    remove_finished_sessions,
    session_running,
    tmp_environment,
)

ROOT = Path(__file__).resolve().parents[1]
LEAKY_TEST = """
import subprocess
import tempfile


def test_leaves_files_behind(tmp_path):
    (tmp_path / "kept-for-inspection").write_text("x")
    tempfile.mkstemp(prefix="leak-")
    subprocess.run(["mktemp", "-d", "-t", "shell-leak.XXXXXX"], check=True)
"""
CLEAN_TEST = """
import tempfile
from pathlib import Path


def test_cleans_up(tmp_path):
    with tempfile.TemporaryDirectory() as scratch:
        Path(scratch, "file").write_text("x")
    (tmp_path / "kept-by-pytest").write_text("x")
"""


def _finished_pid() -> int:
    process = subprocess.Popen(["true"])
    process.wait()
    return process.pid


def _nested_session(
    tmp_path: Path, source: str, *options: str
) -> tuple[subprocess.CompletedProcess[str], Path]:
    """Run one test file in a nested session whose system temporary directory is ``system-tmp``."""
    project = tmp_path / "project"
    project.mkdir()
    (project / "test_case.py").write_text(source)
    system_tmp = tmp_path / "system-tmp"
    system_tmp.mkdir()
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "pytest",
            "-q",
            "-p",
            "no:cacheprovider",
            "-p",
            "tests.garbage_guard",
            *options,
        ],
        env={
            "PATH": os.environ["PATH"],
            "PYTHONPATH": str(ROOT),
            "PYTHONDONTWRITEBYTECODE": "1",
            "TMPDIR": str(system_tmp),
        },
        cwd=project,
        capture_output=True,
        text=True,
        check=False,
    )
    return result, system_tmp


def test_this_session_uses_a_private_temporary_directory(tmp_path: Path) -> None:
    private = Path(tempfile.gettempdir())
    session = private.parent
    assert private.name == TMP_NAME
    # The session belongs to this process, or to the controller of this pytest-xdist worker.
    assert session.name.startswith(SESSION_PREFIX)
    assert session_running(session)
    assert session.parent.name == f"{GUARD_PREFIX}{os.getuid()}"
    assert not (ROOT / "pyproject.toml").is_relative_to(session)
    assert not session.is_relative_to(ROOT)
    assert os.environ["TMPDIR"] == str(private)
    assert tmp_path.is_relative_to(session / BASETEMP_NAME)
    assert tmp_environment() == {"TMPDIR": str(private)}


def test_the_guard_directory_is_private_and_cannot_be_planted(tmp_path: Path) -> None:
    root = guard_root(tmp_path)
    assert root.stat().st_mode & 0o777 == 0o700
    assert guard_root(tmp_path) == root

    planted = tmp_path / "planted"
    planted.mkdir()
    root.rmdir()
    root.symlink_to(planted)
    with pytest.raises(GuardError, match="not a directory owned by this user"):
        guard_root(tmp_path)


def test_only_sessions_that_no_longer_run_are_removed(tmp_path: Path) -> None:
    live = tmp_path / f"{SESSION_PREFIX}{os.getpid()}-live"
    finished = tmp_path / f"{SESSION_PREFIX}{_finished_pid()}-done"
    malformed = tmp_path / f"{SESSION_PREFIX}not-a-pid"
    for directory in (live, finished, malformed):
        (directory / BASETEMP_NAME).mkdir(parents=True)

    assert session_running(live)
    assert not session_running(finished)
    assert remove_finished_sessions(tmp_path) == sorted([finished, malformed])
    assert [path.name for path in tmp_path.iterdir()] == [live.name]


def test_leftovers_lists_what_is_left(tmp_path: Path) -> None:
    assert leftovers(tmp_path / "missing") == []
    (tmp_path / "b").mkdir()
    (tmp_path / "a").write_text("x")
    assert leftovers(tmp_path) == ["a", "b"]


@pytest.mark.parametrize("options", [(), ("-n", "2")], ids=["one-process", "xdist-workers"])
def test_a_session_that_leaves_files_fails_and_is_cleaned(
    tmp_path: Path, options: tuple[str, ...]
) -> None:
    result, system_tmp = _nested_session(tmp_path, LEAKY_TEST, *options)

    assert result.returncode == 1, result.stdout + result.stderr
    assert "\nERROR: temporary files left behind by the tests" in result.stdout
    assert "leak-" in result.stdout and "shell-leak." in result.stdout
    sessions = list((system_tmp / f"{GUARD_PREFIX}{os.getuid()}").iterdir())
    assert len(sessions) == 1, sessions
    assert not (sessions[0] / TMP_NAME).exists()
    assert (sessions[0] / BASETEMP_NAME).is_dir()
    assert remove_finished_sessions(sessions[0].parent) == sessions


@pytest.mark.parametrize("options", [(), ("-n", "2")], ids=["one-process", "xdist-workers"])
def test_a_clean_session_leaves_nothing(tmp_path: Path, options: tuple[str, ...]) -> None:
    result, system_tmp = _nested_session(tmp_path, CLEAN_TEST, *options)

    assert result.returncode == 0, result.stdout + result.stderr
    assert list(system_tmp.iterdir()) == []


def test_cleanup_preserves_a_session_whose_process_is_invisible(tmp_path: Path) -> None:
    source = """
import tempfile
from pathlib import Path

from tests import garbage_guard


def test_other_namespace(monkeypatch):
    session = Path(tempfile.gettempdir()).parent
    def invisible(pid, signal):
        raise ProcessLookupError
    monkeypatch.setattr(garbage_guard.os, "kill", invisible)
    assert garbage_guard.remove_finished_sessions(session.parent) == []
    assert session.is_dir()
"""
    result, system_tmp = _nested_session(tmp_path, source)
    assert result.returncode == 0, result.stdout + result.stderr
    assert list(system_tmp.iterdir()) == []
