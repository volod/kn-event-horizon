"""Record the tested content for milestone audits and escalated checks."""

import argparse
import json
import logging
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path

from kn.quality.project_content import UNRELATED, ManifestError, content_digest, manifest
from kn.quality.project_root import discover_project_root

_LOG = logging.getLogger(__name__)

# Below DATA_DIR. The pass is evidence of one computer and never enters the repository.
PASS_FILE = Path("cache/full-suite.json")
START_FILE = Path("cache/full-suite-start")
DEFAULT_DATA_DIR = Path(".data")
FULL_SUITE_COMMAND = "make ci-local"
# What an audit and a release run: the group gate, unless its pass covers the content, and the rest.
AUDIT_COMMAND = "make ci-release"


@dataclass(frozen=True, slots=True)
class FullSuite:
    """The time and the tested content of the last successful full run."""

    passed_at: str
    # Digest of the tested tree, including data and templates under docs/.
    content: str


class FullSuiteError(Exception):
    """The recorded state cannot be read or written."""


def _data_file(root: Path, data_dir: Path | None, name: Path) -> Path:
    return root / (data_dir or DEFAULT_DATA_DIR) / name


def read_state(root: Path, data_dir: Path | None = None) -> FullSuite | None:
    """The recorded pass, or None before the first one."""
    path = _data_file(root, data_dir, PASS_FILE)
    if not path.is_file():
        return None
    try:
        return FullSuite(**json.loads(path.read_text(encoding="utf-8")))
    except (ValueError, TypeError) as error:
        raise FullSuiteError(f"{path} is not a recorded pass: {error}") from error


def current_content(root: Path) -> str:
    """Digest of the project files that the full suite tests."""
    try:
        return content_digest(manifest(root, UNRELATED, skip_prose=True))
    except ManifestError as error:
        raise FullSuiteError(str(error)) from error


def is_covered(root: Path, data_dir: Path | None = None) -> bool:
    """Whether the recorded pass tested the content that the project has now."""
    try:
        state = read_state(root, data_dir)
        return state is not None and state.content == current_content(root)
    except FullSuiteError:
        return False


def status_line(root: Path, data_dir: Path | None = None) -> str:
    """Show evidence for the next audit without scheduling work by task count."""
    try:
        state = read_state(root, data_dir)
    except FullSuiteError as error:
        return f"full suite: {error}. Run {AUDIT_COMMAND} for the milestone audit"
    if state is None:
        return "full suite: no pass recorded, required at the milestone audit"
    if is_covered(root, data_dir):
        return f"full suite: the pass covers the current content ({state.passed_at})"
    return (
        f"full suite: changed since {state.passed_at}, run {AUDIT_COMMAND} at the milestone audit"
    )


def start(root: Path, data_dir: Path | None = None) -> None:
    """Note the content that the full suite starts on."""
    path = _data_file(root, data_dir, START_FILE)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(current_content(root), encoding="utf-8")


def record(root: Path, data_dir: Path | None = None) -> FullSuite:
    """Write the pass of the full suite, which tested the content that it started on."""
    started_on = _data_file(root, data_dir, START_FILE).read_text(encoding="utf-8")
    if current_content(root) != started_on:
        raise FullSuiteError(
            "project files changed during the full suite; its pass is not recorded"
        )
    state = FullSuite(passed_at=f"{datetime.now(UTC):%Y-%m-%dT%H:%M:%SZ}", content=started_on)
    path = _data_file(root, data_dir, PASS_FILE)
    path.write_text(json.dumps(asdict(state), indent=2) + "\n", encoding="utf-8")
    return state


def main(argv: Sequence[str] | None = None) -> int:
    """Note the content before the full suite, record its pass after it, or print the state."""
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    parser = argparse.ArgumentParser(description="the last pass of the full test suite")
    parser.add_argument("command", choices=("start", "record", "status"))
    parser.add_argument("--root", type=Path, default=None)
    parser.add_argument("--data-dir", type=Path, help="default: .data in the project root")
    args = parser.parse_args(argv)
    root = args.root.resolve() if args.root else discover_project_root()
    try:
        if args.command == "start":
            start(root, args.data_dir)
            return 0
        if args.command == "record":
            record(root, args.data_dir)
    except (FullSuiteError, OSError) as error:
        _LOG.error("ERROR: %s", error)
        return 1
    _LOG.info("%s", status_line(root, args.data_dir))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
