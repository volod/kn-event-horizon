"""List the database tests of a task: a few end-to-end tests, and the test files that it changed.

Unit tests and these few give enough assurance while a task is in work. The other database tests run
in `make ci-local`, and the heavy ones in `make ci-release`.
"""

import argparse
import logging
import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path

from kn.quality.project_root import discover_project_root

_LOG = logging.getLogger(__name__)

TESTS = "tests/"
# One test for each main path through the database. Replace a test here before adding another one.
END_TO_END = (
    # An empty database is rebuilt twice with the same schemas and seeds.
    "tests/integration/test_rebuild.py::test_rebuild_from_empty_is_identical_and_loads_seeds_as_loader",
    # Fetch, archive, load, repeat and replay a source.
    "tests/engine/test_snapshot.py::test_snapshot_is_idempotent_and_offline_replay_restores_claims",
    # Reviewed identity changes through the CLI survive rebuilds.
    "tests/integration/test_identity_lifecycle.py::test_cli_merge_split_rebuild_and_reclassify",
    # An instance import becomes objects and claims.
    "tests/integration/test_inventree_import.py::test_the_catalogue_becomes_objects_and_private_claims",
    # Imported packages, their corrections and the rebuild agree.
    "tests/integration/test_package_corrections.py::test_a_value_stated_again_is_a_sighting_and_not_a_correction",
    # A book becomes evidence and replays from the archive.
    "tests/books/test_archive_load.py::test_scan_condition_survives_archive_replay",
)


class ChangeError(Exception):
    """The changed files cannot be read from Git."""


def _git(root: Path, *args: str) -> str:
    result = subprocess.run(["git", *args], cwd=root, capture_output=True, text=True, check=False)
    if result.returncode != 0:
        raise ChangeError(result.stderr.strip() or f"git {' '.join(args)} failed")
    return result.stdout


def changed_paths(root: Path, base: str | None = None) -> list[str]:
    """Paths that differ from `base`, by default the last commit, and new files."""
    changed = _git(root, "diff", "--name-only", "--no-renames", "--relative", "-z", base or "HEAD")
    new = _git(root, "ls-files", "--others", "--exclude-standard", "-z")
    return sorted({path for path in (changed + new).split("\0") if path})


def task_tests(root: Path, changed: Sequence[str]) -> list[str]:
    """The changed test files, and the end-to-end tests that they do not contain, sorted by path."""
    files = [
        path
        for path in changed
        if path.startswith(TESTS) and Path(path).match("test_*.py") and (root / path).is_file()
    ]
    chosen = [*files, *(test for test in END_TO_END if test.partition("::")[0] not in files)]
    # pytest forgets the fixtures of a directory when its tests are not named one after the other.
    return sorted(chosen)


def main(argv: Sequence[str] | None = None) -> int:
    """Print the pytest arguments, one per line."""
    parser = argparse.ArgumentParser(description="list the database tests of a task")
    parser.add_argument("--root", type=Path, default=None)
    parser.add_argument("--base", default=None, help="revision to compare with")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    root = args.root.resolve() if args.root else discover_project_root()
    try:
        tests = task_tests(root, changed_paths(root, args.base or None))
    except ChangeError as error:
        _LOG.error("ERROR: %s", error)
        return 1
    # The Makefile captures standard output as the pytest arguments.
    sys.stdout.write("\n".join(tests) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
