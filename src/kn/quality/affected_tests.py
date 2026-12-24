"""Choose the database and heavy tests that a change can affect, for a run during a task.

A test file is affected when it, or a test helper it uses, changed or imports the changed `kn`
package. Packages that only a production module imports are not followed: every rebuild reaches all
of them, so nearly every test would run. The full suite, `make ci-local`, covers those effects.
"""

import argparse
import ast
import logging
import subprocess
import sys
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from kn.quality.plan_diff import DEFAULT_BRANCH
from kn.quality.project_root import discover_project_root

_LOG = logging.getLogger(__name__)

SOURCE = "src/kn/"
TESTS = "tests/"
ALL = "."
# Every database test depends on these: the database layer, the services, and the test harness.
SHARED = (
    "src/kn/contracts/",
    "src/kn/db/",
    "generated/contracts/",
    "deploy/",
    "scripts/shared/",
    "tests/conftest.py",
    "tests/integration/conftest.py",
    "tests/integration/harness.py",
    "tests/integration/worker_databases.py",
    "tests/parallel_runs.py",
    "tests/worker_sizing.py",
    "Makefile",
    "pyproject.toml",
    "uv.lock",
)
# Changes here can alter stored data, rebuilds or memory use, so heavy tests run for them too.
STORAGE = (
    *SHARED,
    "src/kn/archive/",
    "src/kn/engine/",
    "src/kn/evidence/",
    "src/kn/identity/",
    "src/kn/interchange/",
    "src/kn/review/",
)
# No database test reads these.
UNRELATED = ("docs/", ".github/", "scripts/human/", "README.md", "AGENTS.md", "CLAUDE.md")
# A test file with one of these can hold database or heavy tests.
LOCAL_MARKS = ("integration_database", "mark.integration", "mark.heavy", "mark.inventree")
HEAVY_MARK = "mark.heavy"


class ChangeError(Exception):
    """The changed files cannot be read from Git."""


@dataclass(frozen=True)
class Scope:
    """Paths to pass to pytest for each selection; ALL stands for the whole suite."""

    database: tuple[str, ...]
    heavy: tuple[str, ...]


def _git(root: Path, *args: str) -> str:
    result = subprocess.run(["git", *args], cwd=root, capture_output=True, text=True, check=False)
    if result.returncode != 0:
        raise ChangeError(result.stderr.strip() or f"git {' '.join(args)} failed")
    return result.stdout


def changed_paths(root: Path, base: str | None = None) -> list[str]:
    """Paths that differ from `base`, by default where the branch left main, and new files."""
    start = base or _git(root, "merge-base", "HEAD", DEFAULT_BRANCH).strip()
    changed = _git(root, "diff", "--name-only", "--no-renames", "--relative", "-z", start)
    new = _git(root, "ls-files", "--others", "--exclude-standard", "-z")
    return sorted({path for path in (changed + new).split("\0") if path})


def _imports(source: str) -> set[str]:
    """Absolute modules a file imports, with `from a import b` read as both `a` and `a.b`."""
    names: set[str] = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and not node.level:
            names.add(node.module)
            names.update(f"{node.module}.{alias.name}" for alias in node.names)
    return names


def _package(parts: Sequence[str]) -> str:
    """The first level below `kn`. The checks in `kn.quality` are unrelated, so each is its own."""
    return ".".join(parts[: 2 if parts[0] == "quality" else 1])


class _TestFiles:
    """The test sources of a project, with the helpers and `kn` packages each one uses."""

    def __init__(self, root: Path) -> None:
        self.sources = {
            path.relative_to(root).as_posix(): path.read_text(encoding="utf-8")
            for path in sorted((root / TESTS).rglob("*.py"))
        }
        self._imports: Mapping[str, set[str]] = {
            path: _imports(source) for path, source in self.sources.items()
        }

    def helpers(self, path: str) -> set[str]:
        """The file, the test modules it imports, and the conftest files that apply to it.

        Shared test infrastructure is left out: a change to it already selects every test.
        """
        found: set[str] = set()
        waiting = [path]
        while waiting:
            current = waiting.pop()
            if current in found or current not in self.sources or current.startswith(SHARED):
                continue
            found.add(current)
            waiting.extend(
                f"{parent.as_posix()}/conftest.py" for parent in Path(current).parents[:-1]
            )
            for name in self._imports[current]:
                stem = name.replace(".", "/")
                waiting += [f"{stem}.py", f"{stem}/__init__.py"]
        return found

    def packages(self, files: Iterable[str]) -> set[str]:
        """The `kn` packages that the files import, as `_package` names them."""
        names = (name for path in files for name in self._imports[path])
        return {_package(name.split(".")[1:]) for name in names if name.startswith("kn.")}

    def local(self, path: str, files: Iterable[str]) -> bool:
        if path.startswith("tests/integration/"):
            return True
        return any(mark in self.sources[name] for name in files for mark in LOCAL_MARKS)


def _affected(files: _TestFiles, changed: Sequence[str]) -> tuple[str, ...]:
    """Local test files that a change to these paths can affect."""
    # A path outside the sources and tests is of an unknown kind: no rule says which tests read it.
    if any(path.startswith(SHARED) or not path.startswith((SOURCE, TESTS)) for path in changed):
        return (ALL,)
    packages = {
        _package(path.removeprefix(SOURCE).removesuffix(".py").split("/"))
        for path in changed
        if path.startswith(SOURCE)
    }
    tests = {path for path in changed if path.startswith(TESTS)}
    return tuple(
        path
        for path in files.sources
        if Path(path).name.startswith("test_") and _uses(files, path, packages, tests)
    )


def _uses(files: _TestFiles, path: str, packages: set[str], tests: set[str]) -> bool:
    """Whether a local test file uses a changed package, test module, or fixture beside it."""
    helpers = files.helpers(path)
    if not files.local(path, helpers):
        return False
    directory = f"{Path(path).parent.as_posix()}/"
    fixture = any(name.startswith(directory) and not name.endswith(".py") for name in tests)
    return fixture or bool(helpers & tests) or bool(files.packages(helpers) & packages)


def scope(root: Path, changed: Sequence[str]) -> Scope:
    """Database tests for every related change; heavy tests for storage changes and changed tests."""
    related = [path for path in changed if not path.startswith(UNRELATED)]
    files = _TestFiles(root)
    storage = [path for path in related if path.startswith((*STORAGE, TESTS))]
    heavy = tuple(
        path
        for path in _affected(files, storage)
        if path == ALL or HEAVY_MARK in files.sources[path]
    )
    return Scope(_affected(files, related), heavy)


def main(argv: Sequence[str] | None = None) -> int:
    """Print the pytest paths of one selection, one per line; nothing when none is affected."""
    parser = argparse.ArgumentParser(description="list the local-only tests a change can affect")
    parser.add_argument("selection", choices=("database", "heavy"))
    parser.add_argument("--root", type=Path, default=None)
    parser.add_argument("--base", default=None, help="revision to compare with")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    root = args.root.resolve() if args.root else discover_project_root()
    try:
        chosen = scope(root, changed_paths(root, args.base or None))
    except ChangeError as error:
        _LOG.error("ERROR: %s", error)
        return 1
    paths = chosen.database if args.selection == "database" else chosen.heavy
    if paths:
        # The Makefile captures standard output as the pytest arguments.
        sys.stdout.write("\n".join(paths) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
