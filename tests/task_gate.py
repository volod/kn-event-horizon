"""Run the checks of a task, and the group gate of a milestone.

A task runs the static checks, every unit test and the few database cases of the changed paths. All
other database, heavy and adapter tests wait for the milestone.
"""

import argparse
import io
import os
import subprocess
import sys
from contextlib import redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest

from kn.quality.full_suite import AUDIT_COMMAND, FULL_SUITE_COMMAND, is_covered
from kn.quality.task_tests import ChangeError, Selection, changed_paths, task_tests


def _matches(node: str, selector: str) -> bool:
    return node == selector or node.startswith((selector + "::", selector + "["))


class Probe:
    """Sorts the collected tests by the service that their fixtures and markers need."""

    def __init__(self, choice: Selection) -> None:
        self.choice = choice
        self.services: set[str] = set()
        self.heavy: set[str] = set()

    def pytest_collection_finish(self, session: pytest.Session) -> None:
        wanted = self.choice.files + self.choice.cases
        for item in session.items:
            if not any(_matches(item.nodeid, selector) for selector in wanted):
                continue
            if item.get_closest_marker("heavy"):
                self.heavy.add(item.nodeid)
            elif item.get_closest_marker("integration"):
                self.services.add(item.nodeid)

    def check_cases(self) -> None:
        for case in self.choice.cases:
            if not any(_matches(node, case) for node in self.services):
                raise ChangeError(f"no eligible test for {case}. check the path and markers")


def _collect(choice: Selection) -> Probe:
    """Resolve indirect service fixtures before starting any service."""
    probe = Probe(choice)
    paths = sorted({case.partition("::")[0] for case in choice.files + choice.cases})
    if not paths:
        return probe
    options = ["--collect-only", "-p", "no:cacheprovider", "-p", "no:tests.garbage_guard"]
    with redirect_stdout(io.StringIO()) as output:
        status = pytest.main([*options, *paths], plugins=[probe])
    if status not in (pytest.ExitCode.OK, pytest.ExitCode.NO_TESTS_COLLECTED):
        raise ChangeError(output.getvalue())
    probe.check_cases()
    return probe


def _say(text: str) -> None:
    sys.stdout.write(text + "\n")
    sys.stdout.flush()


def _make(*goals: str, **extra: str) -> int:
    return subprocess.run(
        ["make", "--no-print-directory", *goals], env={**os.environ, **extra}, check=False
    ).returncode


def run(choice: Selection, checks: bool, data_dir: Path | None) -> int:
    if not choice.code:
        _say("Prose changes only. No pytest or services.")
        return _make("lint-md", "lint-spec-plan") if checks else 0
    if checks and is_covered(Path.cwd(), data_dir):
        return group(data_dir)
    probe = _collect(choice)
    _say(f"Task checks: every unit test and {len(probe.services)} database tests of this change.")
    status = _make("ci" if checks else "test")
    if status == 0 and probe.services:
        with TemporaryDirectory() as directory:
            path = Path(directory) / "selected"
            path.write_text("".join(f"{node}\n" for node in sorted(probe.services)), "utf-8")
            status = _make("task-local", TASK_LIST=str(path))
    _report_waiting(probe)
    return status


def _report_waiting(probe: Probe) -> None:
    files = sorted({node.partition("::")[0] for node in probe.heavy})
    waiting = [f"make test-heavy TESTS={path}" for path in files]
    waiting += [f"make {name}" for name in probe.choice.adapters]
    if waiting:
        _say(f"Changed, but left to {AUDIT_COMMAND} at the milestone: {', '.join(waiting)}")
    for name in probe.choice.on_request:
        _say(f"Changed, and no gate runs it: make {name}, in the milestone audit or on request")


def group(data_dir: Path | None) -> int:
    """The group gate. A pass that tested the same content leaves only the static checks."""
    if is_covered(Path.cwd(), data_dir):
        _say("The recorded group run covers these inputs. Rechecking static rules.")
        return _make("ci-checks")
    _say("No group run covers these inputs. Running the broad checks.")
    return _make(FULL_SUITE_COMMAND.split()[-1])


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--checks", action="store_true")
    parser.add_argument("--group", action="store_true")
    parser.add_argument("--base")
    parser.add_argument("--data-dir", type=Path)
    args = parser.parse_args()
    if args.group:
        return group(args.data_dir)
    root = Path.cwd()
    try:
        return run(task_tests(root, changed_paths(root, args.base)), args.checks, args.data_dir)
    except ChangeError as error:
        sys.stderr.write(f"Task selection failed. {error}\n")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
