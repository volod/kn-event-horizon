"""Record the tested content for group audits and escalated checks."""

import argparse
import json
import logging
import subprocess
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path

from kn.quality.host import GIB, total_memory
from kn.quality.project_content import UNRELATED, ManifestError, content_digest, manifest
from kn.quality.project_root import discover_project_root

_LOG = logging.getLogger(__name__)

STATE_DOC = Path("docs/impl/full-suite.json")
FULL_SUITE_COMMAND = "make ci-local"


@dataclass(frozen=True, slots=True)
class FullSuite:
    """The content, revision and host of the last successful full run."""

    passed_at: str
    revision: str
    # Digest of the tested tree, including data and templates under docs/.
    content: str
    uncommitted_changes: bool
    memory_gib: float | None


class FullSuiteError(Exception):
    """The recorded state cannot be read or written."""


def read_state(root: Path) -> FullSuite | None:
    """The recorded pass, or None before the first one."""
    path = root / STATE_DOC
    if not path.is_file():
        return None
    try:
        state = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(state, dict):
            raise ValueError("expected an object")
        # Older passes included a task counter.
        state.pop("last_record", None)
        state.pop("open_records", None)
        return FullSuite(**state)
    except (ValueError, TypeError, KeyError) as error:
        raise FullSuiteError(f"{STATE_DOC} is not a recorded pass: {error}") from error


def current_content(root: Path) -> str:
    """Digest of the project files that the full suite tests."""
    try:
        return content_digest(manifest(root, UNRELATED, skip_prose=True))
    except ManifestError as error:
        raise FullSuiteError(str(error)) from error


def is_covered(root: Path) -> bool:
    """Whether the recorded pass tested the content that the project has now."""
    try:
        state = read_state(root)
        return state is not None and state.content == current_content(root)
    except FullSuiteError:
        return False


def status_line(root: Path) -> str:
    """Show evidence for the next audit without scheduling work by task count."""
    try:
        state = read_state(root)
    except FullSuiteError as error:
        return f"full suite: {error}. Run {FULL_SUITE_COMMAND} for the group audit"
    if state is None:
        return "full suite: no pass recorded, required at group audit"
    if is_covered(root):
        return f"full suite: the pass covers the current content ({state.passed_at})"
    return f"full suite: changed since {state.passed_at}, run {FULL_SUITE_COMMAND} at group audit"


def _git(root: Path, *args: str) -> str:
    result = subprocess.run(["git", *args], cwd=root, capture_output=True, text=True, check=False)
    if result.returncode != 0:
        raise FullSuiteError(result.stderr.strip() or f"git {' '.join(args)} failed")
    return result.stdout.strip()


def record(root: Path, started_on: str) -> FullSuite:
    """Write the pass of the full suite, which tested the content that it started on."""
    if current_content(root) != started_on:
        raise FullSuiteError(
            "project files changed during the full suite; its pass is not recorded"
        )
    memory = total_memory()
    state = FullSuite(
        passed_at=f"{datetime.now(UTC):%Y-%m-%dT%H:%M:%SZ}",
        revision=_git(root, "rev-parse", "HEAD"),
        content=started_on,
        uncommitted_changes=bool(_git(root, "status", "--porcelain")),
        memory_gib=None if memory is None else round(memory / GIB, 1),
    )
    path = root / STATE_DOC
    path.write_text(json.dumps(asdict(state), indent=2) + "\n", encoding="utf-8")
    return state


def main(argv: Sequence[str] | None = None) -> int:
    """Note the content before the full suite, record its pass after it, or print the state."""
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    parser = argparse.ArgumentParser(description="the last pass of the full test suite")
    parser.add_argument("command", choices=("start", "record", "status"))
    parser.add_argument("--root", type=Path, default=None)
    parser.add_argument("--started", type=Path, help="file that keeps the content of the start")
    args = parser.parse_args(argv)
    root = args.root.resolve() if args.root else discover_project_root()
    if args.command != "status" and args.started is None:
        parser.error("start and record need --started")
    try:
        if args.command == "start":
            args.started.parent.mkdir(parents=True, exist_ok=True)
            args.started.write_text(current_content(root), encoding="utf-8")
            return 0
        if args.command == "record":
            record(root, args.started.read_text(encoding="utf-8"))
    except (FullSuiteError, OSError) as error:
        _LOG.error("ERROR: %s", error)
        return 1
    _LOG.info("%s", status_line(root))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
