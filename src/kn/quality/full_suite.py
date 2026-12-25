"""Record the last pass of the full suite, and tell when the next one is due.

Tasks run the unit tests and a few database tests. `make ci-local` runs every test that is not heavy
and then writes `docs/impl/full-suite.json`, which is committed, so every computer and
agent sees the same state. The full suite is due at each group audit, and after TASK_LIMIT finished
tasks: accepted task records that the recorded pass did not cover.

The state names the content that passed: every project file except the documentation. While that content
stays the same, the pass still holds, and neither an audit nor the limit asks for another run.
"""

import argparse
import json
import logging
import re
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
RECORDS_DIR = Path("docs/impl/records")
FULL_SUITE_COMMAND = "make ci-local"
TASK_LIMIT = 5
_RECORD = re.compile(r"^(\d{4})-.+\.md$")
_ACCEPTED = re.compile(r"^(?:(?:- )?Status: accepted|Accepted)\b", re.MULTILINE)


@dataclass(frozen=True, slots=True)
class FullSuite:
    """The last pass: when, on which commit and computer, and the task records it covers."""

    passed_at: str
    revision: str
    # Digest of every project file that a test can read, without the documentation.
    content: str
    uncommitted_changes: bool
    memory_gib: float | None
    last_record: str
    # Records up to the last one that were not accepted yet, so their tasks count when they finish.
    open_records: tuple[str, ...]


class FullSuiteError(Exception):
    """The recorded state cannot be read or written."""


def _records(root: Path) -> dict[str, bool]:
    """Record numbers, and whether each record is accepted."""
    found = {}
    for path in sorted((root / RECORDS_DIR).glob("*.md")):
        matched = _RECORD.match(path.name)
        if matched:
            accepted = _ACCEPTED.search(path.read_text(encoding="utf-8")) is not None
            found[matched.group(1)] = accepted
    return found


def read_state(root: Path) -> FullSuite | None:
    """The recorded pass, or None before the first one."""
    path = root / STATE_DOC
    if not path.is_file():
        return None
    try:
        state = json.loads(path.read_text(encoding="utf-8"))
        return FullSuite(**{**state, "open_records": tuple(state["open_records"])})
    except (ValueError, TypeError, KeyError) as error:
        raise FullSuiteError(f"{STATE_DOC} is not a recorded pass: {error}") from error


def current_content(root: Path) -> str:
    """Digest of the project files that the full suite tests."""
    try:
        return content_digest(manifest(root, UNRELATED))
    except ManifestError as error:
        raise FullSuiteError(str(error)) from error


def is_covered(root: Path) -> bool:
    """Whether the recorded pass tested the content that the project has now."""
    try:
        state = read_state(root)
        return state is not None and state.content == current_content(root)
    except FullSuiteError:
        return False


def finished_since(root: Path, state: FullSuite | None) -> list[str]:
    """Numbers of the accepted records that no pass covers: all of them before the first pass."""
    return [
        number
        for number, accepted in _records(root).items()
        if accepted
        and (state is None or number > state.last_record or number in state.open_records)
    ]


def is_due(root: Path) -> bool:
    """Whether TASK_LIMIT tasks finished without a full run, or the state cannot be read."""
    try:
        state = read_state(root)
    except FullSuiteError:
        return True
    return len(finished_since(root, state)) >= TASK_LIMIT and not is_covered(root)


def status_line(root: Path) -> str:
    """One line for the plan summary: the last pass, the tasks since, and whether a run is due."""
    try:
        state = read_state(root)
    except FullSuiteError as error:
        return f"full suite: DUE, run {FULL_SUITE_COMMAND}; {error}"
    count = len(finished_since(root, state))
    since = (
        "; no pass is recorded" if state is None else f" since the pass of {state.passed_at[:10]}"
    )
    facts = f"{count} of {TASK_LIMIT} tasks finished{since}"
    if is_due(root):
        return f"full suite: DUE, run {FULL_SUITE_COMMAND}; {facts}"
    if is_covered(root):
        return f"full suite: {facts}; the pass covers the current content"
    return f"full suite: {facts}; due at the next group audit"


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
    records = _records(root)
    memory = total_memory()
    state = FullSuite(
        passed_at=f"{datetime.now(UTC):%Y-%m-%dT%H:%M:%SZ}",
        revision=_git(root, "rev-parse", "HEAD"),
        content=started_on,
        uncommitted_changes=bool(_git(root, "status", "--porcelain")),
        memory_gib=None if memory is None else round(memory / GIB, 1),
        last_record=max(records, default="0000"),
        open_records=tuple(number for number, accepted in records.items() if not accepted),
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
