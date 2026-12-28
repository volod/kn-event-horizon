"""Pytest plugin: a test session leaves no temporary files on the system.

Every session gets a private directory, ``<system temp>/kn-tests-<uid>/session-<pid>-<suffix>/``,
outside any checkout (code under test discovers the project root by walking up from a path):

- ``tmp/`` becomes ``TMPDIR`` and ``tempfile.tempdir``, so the temporary files of the tests and of
  the programs they start land there. It must be empty when the session ends: leftovers fail the
  session, are listed, and are removed.
- ``basetemp/`` holds pytest's ``tmp_path`` directories (unless ``--basetemp`` is given).

A passed session removes its directory, and the ``kn-tests-<uid>`` directory once it is empty. A
failed session keeps ``basetemp/`` for inspection until the next session starts, which removes the
directories of every session that no longer runs. pytest's own ``pytest-of-<user>`` directories are
never created.

A subprocess started with a scrubbed environment must pass ``TMPDIR`` on (see ``tmp_environment``).
With pytest-xdist the controller owns the session: workers inherit its ``TMPDIR`` and get their
``basetemp`` below its own, and the controller checks for leftovers after every worker has ended.
"""

import contextlib
import fcntl
import os
import shutil
import stat
import tempfile
from collections.abc import Iterator
from pathlib import Path

import pytest

GUARD_PREFIX = "kn-tests-"
SESSION_PREFIX = "session-"
TMP_NAME = "tmp"
BASETEMP_NAME = "basetemp"
_OWNER = "owner.lock"
PRIVATE_MODE = 0o700
# Session results after which the session directory is removed; others keep basetemp/.
CLEAN_EXIT = (pytest.ExitCode.OK, pytest.ExitCode.NO_TESTS_COLLECTED)
_SESSION_KEY = pytest.StashKey[Path]()


class GuardError(RuntimeError):
    """The shared guard directory cannot be trusted."""


def guard_root(system_tmp: Path) -> Path:
    """The private guard directory of this user in the system temporary directory.

    It is created with mode 700; an existing one must be a real directory owned by this user, so
    another user of a shared /tmp cannot plant it.
    """
    root = system_tmp / f"{GUARD_PREFIX}{os.getuid()}"
    try:
        root.mkdir(mode=PRIVATE_MODE)
    except FileExistsError:
        info = root.lstat()
        if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid():
            raise GuardError(f"{root} is not a directory owned by this user") from None
        root.chmod(PRIVATE_MODE)
    return root


def session_running(directory: Path) -> bool:
    """A controller can hold the directory open from another PID namespace."""
    try:
        with (directory / _OWNER).open("rb") as owner:
            fcntl.flock(owner, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return False
    except BlockingIOError:
        return True
    except FileNotFoundError:
        # Sessions started by a checkout without the lock still use a PID.
        return _pid_running(directory)


def _pid_running(directory: Path) -> bool:
    try:
        pid = int(directory.name.removeprefix(SESSION_PREFIX).split("-", 1)[0])
    except ValueError:
        return False
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def remove_finished_sessions(root: Path) -> list[Path]:
    """Remove the directories of sessions that no longer run; return what was removed."""
    removed = []
    for directory in sorted(root.glob(f"{SESSION_PREFIX}*")):
        if directory.is_dir() and not session_running(directory):
            shutil.rmtree(directory, ignore_errors=True)
            removed.append(directory)
    return removed


def leftovers(directory: Path) -> list[str]:
    """Entries left in a session's temporary directory, as sorted relative paths."""
    if not directory.is_dir():
        return []
    return sorted(str(path.relative_to(directory)) for path in directory.iterdir())


def is_worker(config: pytest.Config) -> bool:
    """Whether this process is a pytest-xdist worker, which the controller's session covers."""
    return hasattr(config, "workerinput")


def tmp_environment() -> dict[str, str]:
    """The TMPDIR entry to pass to a subprocess that gets a scrubbed environment."""
    return {"TMPDIR": tempfile.gettempdir()}


@contextlib.contextmanager
def nested_session_environment() -> Iterator[dict[str, str]]:
    """The TMPDIR entry for a nested pytest session: a directory of its own, removed afterwards.

    A nested session that fails, as many deliberately do, keeps its basetemp; this removes it.
    """
    with tempfile.TemporaryDirectory(prefix="nested-pytest-") as directory:
        yield {"TMPDIR": directory}


@pytest.hookimpl(tryfirst=True)
def pytest_configure(config: pytest.Config) -> None:
    # tryfirst: runs before pytest's tmp_path plugin reads --basetemp.
    if is_worker(config):
        return
    root = guard_root(Path(tempfile.gettempdir()))
    remove_finished_sessions(root)
    # Publish the directory to other controllers only after taking its lifetime lock.
    staging = Path(tempfile.mkdtemp(prefix="starting-", dir=root))
    owner = (staging / _OWNER).open("xb")
    config.add_cleanup(owner.close)
    fcntl.flock(owner, fcntl.LOCK_EX)
    suffix = staging.name.removeprefix("starting-")
    session = staging.rename(root / f"{SESSION_PREFIX}{os.getpid()}-{suffix}")
    private_tmp = session / TMP_NAME
    private_tmp.mkdir(mode=PRIVATE_MODE)
    os.environ["TMPDIR"] = str(private_tmp)
    tempfile.tempdir = str(private_tmp)
    if config.option.basetemp is None:
        config.option.basetemp = str(session / BASETEMP_NAME)
    config.stash[_SESSION_KEY] = session


@pytest.hookimpl(trylast=True)
def pytest_sessionfinish(session: pytest.Session, exitstatus: int) -> None:
    directory = session.config.stash.get(_SESSION_KEY, None)
    if directory is None:
        return
    left = leftovers(directory / TMP_NAME)
    if left:
        reporter = session.config.pluginmanager.get_plugin("terminalreporter")
        message = (
            f"temporary files left behind by the tests (removed now): {', '.join(left)}. "
            "Remove them in the test or the code that created them."
        )
        if reporter is not None:
            reporter.write("\n")
            reporter.write_line(f"ERROR: {message}", red=True)
        session.exitstatus = pytest.ExitCode.TESTS_FAILED
        shutil.rmtree(directory / TMP_NAME, ignore_errors=True)
    if session.exitstatus in CLEAN_EXIT:
        shutil.rmtree(directory, ignore_errors=True)
        # Fails while another session uses the directory or keeps a failed basetemp/.
        with contextlib.suppress(OSError):
            directory.parent.rmdir()
