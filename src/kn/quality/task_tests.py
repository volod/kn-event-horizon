"""Resolve a Git change to its task checks. Pytest resolves fixture and marker dependencies."""

import subprocess
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from kn.quality.project_content import prose
from kn.quality.task_policy import BOUNDARIES, LOCAL_ADAPTERS, ON_REQUEST


@dataclass(frozen=True)
class Selection:
    """What a change needs beyond the static checks."""

    code: bool
    """Anything but prose changed, so every unit test runs."""
    files: tuple[str, ...] = ()
    """Changed test files. Their database tests run, and their heavy tests wait."""
    cases: tuple[str, ...] = ()
    """Database cases of the changed production paths."""
    adapters: tuple[str, ...] = ()
    """Make targets with a disposable service that wait for the milestone."""
    on_request: tuple[str, ...] = ()
    """Make targets that no gate runs. The milestone audit of this change runs them."""


class ChangeError(Exception):
    """The changed files cannot be read from Git."""


def _git(root: Path, *args: str) -> str:
    result = subprocess.run(["git", *args], cwd=root, capture_output=True, text=True, check=False)
    if result.returncode != 0:
        raise ChangeError(result.stderr.strip() or f"git {' '.join(args)} failed")
    return result.stdout


def changed_paths(root: Path, base: str | None = None) -> list[str]:
    """Paths that differ from `base`, by default the last commit, and new files."""
    if base and base.startswith("-"):
        raise ChangeError("expected a revision for BASE")
    changed = _git(
        root, "diff", "--name-only", "--no-renames", "--relative", "-z", base or "HEAD", "--"
    )
    new = _git(root, "ls-files", "--others", "--exclude-standard", "-z")
    return sorted({path for path in (changed + new).split("\0") if path})


def _cases(path: str) -> tuple[str, ...]:
    return next((cases for prefix, cases in BOUNDARIES.items() if path.startswith(prefix)), ())


def _is_test(path: str) -> bool:
    return path.startswith("tests/") and Path(path).match("test_*.py")


def _targets(policy: dict[str, tuple[str, ...]], paths: Sequence[str]) -> tuple[str, ...]:
    return tuple(
        name
        for name, prefixes in policy.items()
        if any(path.startswith(prefixes) for path in paths)
    )


def task_tests(root: Path, changed: Sequence[str]) -> Selection:
    """Every unit test for a change of code, and the database cases of the changed paths."""
    relevant = [path for path in changed if not prose(path)]
    tests = [path for path in relevant if _is_test(path)]
    return Selection(
        # Without a diff there is nothing to select from, so the unit tests run.
        code=bool(relevant) or not changed,
        files=tuple(path for path in tests if (root / path).is_file()),
        cases=tuple(
            sorted({case for path in relevant if path not in tests for case in _cases(path)})
        ),
        adapters=_targets(LOCAL_ADAPTERS, relevant),
        on_request=_targets(ON_REQUEST, relevant),
    )
