"""Run the task gate. Resolve indirect service fixtures before starting any service."""

import argparse
import io
import os
import subprocess
import sys
from contextlib import redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest

from kn.quality.full_suite import FULL_SUITE_COMMAND, is_covered
from kn.quality.task_tests import ChangeError, Selection, adapters, changed_paths, task_tests


def _matches(node: str, selector: str) -> bool:
    return node == selector or node.startswith((selector + "::", selector + "[", selector + "/"))


def _includes(node: str, paths: tuple[str, ...]) -> bool:
    return any(_matches(node, case) for case in paths)


class Probe:
    def __init__(self, choice: Selection) -> None:
        self.choice = choice
        self.services: set[str] = set()
        self.units: set[str] = set()
        self.heavy: set[str] = set()

    def pytest_collection_finish(self, session: pytest.Session) -> None:
        # Collect whole files once even when paths and required cases overlap.
        explicit = self.choice.files + self.choice.boundaries
        for item in session.items:
            if item.get_closest_marker("heavy"):
                if item.nodeid.partition("::")[0] in self.choice.files:
                    self.heavy.add(item.nodeid)
                continue
            if item.get_closest_marker("integration"):
                if _includes(item.nodeid, explicit):
                    self.services.add(item.nodeid)
            elif _includes(item.nodeid, self.choice.units + self.choice.files):
                self.units.add(item.nodeid)

    def selected(self) -> list[str]:
        selected = self.services | self.units
        for cases, actual in (
            (self.choice.units, self.units),
            (self.choice.boundaries, self.services),
            (self.choice.files, selected | self.heavy),
        ):
            for case in cases:
                if not any(_matches(node, case) for node in actual):
                    raise ChangeError(f"no eligible test for {case}. check the path and markers")
        return sorted(selected)


def _collect(choice: Selection) -> Probe:
    paths = {case.partition("::")[0] for case in choice.units + choice.files + choice.boundaries}
    paths = {p for p in paths if not any(p.startswith(q + "/") for q in paths)}
    probe = Probe(choice)
    with redirect_stdout(io.StringIO()) as output:
        status = pytest.main(
            [
                "--collect-only",
                "-p",
                "no:cacheprovider",
                "-p",
                "no:tests.garbage_guard",
                *sorted(paths),
            ],
            plugins=[probe],
        )
    if status:
        raise ChangeError(output.getvalue())
    return probe


def _make(*goals: str, **extra: str) -> int:
    return subprocess.run(
        ["make", "--no-print-directory", *goals], env={**os.environ, **extra}, check=False
    ).returncode


def run(choice: Selection, checks: bool, data_dir: Path | None) -> int:
    if choice.mode == "adapter":
        return _make("ci-checks") if checks else 0
    if choice.mode == "docs":
        sys.stdout.write("Prose changes only. No pytest or services.\n")
        return _make("lint-md", "lint-spec-plan") if checks else 0
    if choice.mode == "broad":
        if checks and is_covered(Path.cwd(), data_dir):
            return group(data_dir)
        sys.stdout.write("Shared or unknown impact. Every unit test and named service case runs.\n")
    return _focused(_collect(choice), checks)


def group(data_dir: Path | None) -> int:
    """The group gate. A pass that tested the same content leaves only the static checks."""
    if is_covered(Path.cwd(), data_dir):
        sys.stdout.write("The recorded group run covers these inputs. Rechecking static rules.\n")
        sys.stdout.flush()
        return _make("ci-checks")
    sys.stdout.write("No group run covers these inputs. Running the broad checks.\n")
    sys.stdout.flush()
    return _make(FULL_SUITE_COMMAND.split()[-1])


def _focused(probe: Probe, checks: bool) -> int:
    nodes = probe.selected()
    goals = ["ci-checks"] if checks else []
    if nodes:
        goals.append("task-local" if probe.services else "task-unit")
    sys.stdout.write(
        f"Task checks include {len(probe.units)} units, {len(probe.services)} service tests "
        f"and {len(probe.heavy)} heavy tests in changed files.\n"
    )
    sys.stdout.flush()
    with TemporaryDirectory() as directory:
        path = Path(directory) / "selected"
        path.write_text("".join(node + "\n" for node in nodes), encoding="utf-8")
        status = _make(*goals, TASK_LIST=str(path)) if goals else 0
        if status or not probe.heavy:
            return status
        path.write_text("".join(node + "\n" for node in sorted(probe.heavy)), encoding="utf-8")
        return _make("task-heavy", TASK_LIST=str(path))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--checks", action="store_true")
    parser.add_argument("--group", action="store_true")
    parser.add_argument("--base")
    parser.add_argument("--data-dir", type=Path)
    args = parser.parse_args()
    root = Path.cwd()
    if args.group:
        return group(args.data_dir)
    try:
        changed = changed_paths(root, args.base)
        status = run(task_tests(root, changed), args.checks, args.data_dir)
        for target in adapters(changed):
            if status:
                break
            status = _make(target)
        return status
    except ChangeError as error:
        sys.stderr.write(f"Task selection failed. {error}\n")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
