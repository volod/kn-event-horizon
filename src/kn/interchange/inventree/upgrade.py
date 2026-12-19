"""Check a candidate InvenTree release against the joint target.

The command starts the candidate stack, seeds it, captures and diffs the schema, reports a token
format change, runs the import and export suite, and writes a compatibility report. It never
changes a live instance or a tracked snapshot.
"""

import argparse
import os
from pathlib import Path
from uuid import uuid4

from kn.archive import Archive
from kn.i18n import Translator
from kn.i18n.parser import OperatorParser
from kn.interchange.inventree.capture import SCHEMA_BATCH, archive_probe
from kn.interchange.inventree.client import ClientError, read_token
from kn.interchange.inventree.instance import resolve_instance
from kn.interchange.inventree.release import load_release
from kn.interchange.inventree.session import InstanceError, probe
from kn.interchange.inventree.snapshots import SNAPSHOT_NAME, load_stored, mapped, write_snapshot
from kn.interchange.inventree.upgrade_report import (
    TARGET_TOKEN_FORMAT,
    compare_candidate,
    token_format,
    write_report,
)
from kn.interchange.inventree.upgrade_stack import StackError, start_candidate
from kn.interchange.inventree.upgrade_suite import SEED_TOKEN, run_suite
from kn.quality.project_root import discover_project_root

CANDIDATE = "kn-inventree-candidate"
RUNS = Path("exchange") / "upgrade-check"
REPORT_NAME = "report.json"
TEST_TOKEN = Path("inventree-test") / "secrets" / "token"
CANDIDATE_SECRETS = Path("inventree-candidate") / "secrets"


def add_parser(
    actions: "argparse._SubParsersAction[OperatorParser]",
    translator: Translator,
) -> None:
    """Register `kn inventree upgrade-check`."""
    checking = actions.add_parser(
        "upgrade-check", help=translator.text("cli.inventree_upgrade_help")
    )
    checking.add_argument(
        "--release",
        required=True,
        metavar="TAG",
        help=translator.text("cli.inventree_release_help"),
    )
    checking.add_argument("--data-dir", type=Path, help=translator.text("cli.data_dir_help"))


def upgrade_operation(args: argparse.Namespace) -> dict[str, object]:
    """Run the upgrade check. The caller maps declared errors to the InvenTree diagnostic."""
    root = discover_project_root()
    data_dir = root / (args.data_dir or os.environ.get("DATA_DIR") or ".data")
    return upgrade_check(root, data_dir, args.release)


def upgrade_check(root: Path, data_dir: Path, release: str) -> dict[str, object]:
    """Start the candidate, capture its schema, run the suite, and write the report."""
    start_candidate(root, release)
    target_release = load_release(root)
    target = load_stored(root, str(target_release.api_version))
    if target is None:
        raise StackError("capture the target snapshot first")
    instance = resolve_instance(root, data_dir, CANDIDATE)
    run_id = str(uuid4())
    run_dir = data_dir / RUNS / run_id
    found = probe(instance)
    archive = Archive.configured(root, use_index=False)
    archive_probe(archive, instance, run_id, found)
    snapshot = found.snapshot()
    write_snapshot(run_dir / SNAPSHOT_NAME, snapshot)
    token_after = _token_format(instance.token_file)
    token_before = _target_token_format(data_dir)
    profile = mapped(root, target)
    passed, failures = run_suite(root, instance, profile, data_dir / CANDIDATE_SECRETS / SEED_TOKEN)
    report = compare_candidate(
        root,
        target,
        snapshot,
        token_before=token_before,
        token_after=token_after,
        suite_passed=passed,
        suite_failures=failures,
    )
    report.update(
        {
            "release": release,
            "version": found.version,
            "api_version": found.api_version,
            "target_version": target_release.version,
            "target_api_version": str(target_release.api_version),
            "run_id": run_id,
            "path": _shown(root, run_dir / REPORT_NAME),
            "snapshot": _shown(root, run_dir / SNAPSHOT_NAME),
            "archive_batch": SCHEMA_BATCH,
        }
    )
    write_report(run_dir / REPORT_NAME, report)
    return report


def _shown(root: Path, path: Path) -> str:
    return str(path.relative_to(root) if path.is_relative_to(root) else path)


def _token_format(path: Path) -> str:
    try:
        return token_format(read_token(path))
    except (ClientError, OSError) as error:
        raise InstanceError("auth_failed", f"check the token file {path}") from error


def _target_token_format(data_dir: Path) -> str:
    path = data_dir / TEST_TOKEN
    if not path.is_file():
        return TARGET_TOKEN_FORMAT
    try:
        return token_format(read_token(path))
    except (ClientError, OSError):
        return TARGET_TOKEN_FORMAT
