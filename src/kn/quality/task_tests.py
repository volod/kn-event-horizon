"""Resolve a Git change to a task gate. Pytest resolves fixture and marker dependencies."""

import subprocess
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from kn.quality.project_content import prose
from kn.quality.task_policy import BOUNDARIES, FULL, LOCAL_ADAPTERS, UNITS

SOURCE = "src/kn/"


@dataclass(frozen=True)
class Selection:
    mode: str
    units: tuple[str, ...] = ()
    files: tuple[str, ...] = ()
    boundaries: tuple[str, ...] = ()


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


def _impact(path: str) -> tuple[str, tuple[str, ...]] | None:
    if path.startswith(FULL) or Path(path).name == "journal.py":
        return None
    for prefix, suite in UNITS.items():
        if path.startswith(prefix):
            return suite, ()
    for prefix, cases in BOUNDARIES.items():
        if path.startswith(SOURCE + prefix) and cases:
            return "tests/" + prefix.partition("/")[0], cases
    return None


def adapters(changed: Sequence[str]) -> tuple[str, ...]:
    """Disposable services needed even if the broader group gate runs."""
    return tuple(
        name for name, paths in LOCAL_ADAPTERS.items() if any(p.startswith(paths) for p in changed)
    )


def _separate(path: str) -> bool:
    return prose(path) or (path.startswith("tests/") and bool(adapters([path])))


def _is_test(root: Path, path: str) -> bool:
    return path.startswith("tests/") and Path(path).match("test_*.py") and (root / path).is_file()


def _broad(files: set[str]) -> Selection:
    """Every unit test and every named transaction case. The group gate runs the other services."""
    named = {case for cases in BOUNDARIES.values() for case in cases}
    return Selection("broad", ("tests",), tuple(sorted(files)), tuple(sorted(named)))


def _focused(files: set[str], impacts: Sequence[tuple[str, tuple[str, ...]]]) -> Selection:
    suites = {suite for suite, _ in impacts}
    cases = {case for _, named in impacts for case in named}
    return Selection("focused", tuple(sorted(suites)), tuple(sorted(files)), tuple(sorted(cases)))


def task_tests(root: Path, changed: Sequence[str]) -> Selection:
    """No diff, deleted tests, shared setup and unknown impact call for the broad selection."""
    relevant = [path for path in changed if not _separate(path)]
    files = {path for path in relevant if _is_test(root, path)}
    impacts = [_impact(path) for path in relevant if path not in files]
    if not changed or None in impacts:
        return _broad(files)
    if not relevant:
        return Selection("adapter" if adapters(changed) else "docs")
    return _focused(files, [impact for impact in impacts if impact])
