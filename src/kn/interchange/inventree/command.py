"""Operator entry for `kn inventree probe`, `schema`, `profile` and `upgrade-check`."""

import argparse
import os
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from kn.archive import Archive
from kn.contracts.diagnostics import ContractError
from kn.i18n import Translator
from kn.i18n.parser import OperatorParser
from kn.interchange.evolution.command import change_rows
from kn.interchange.evolution.facts import diff_schemas
from kn.interchange.evolution.facts_model import SchemaSnapshot
from kn.interchange.inventree.access import AccessError
from kn.interchange.inventree.capture import capture
from kn.interchange.inventree.export.command import add_parsers as add_export_parsers
from kn.interchange.inventree.export.command import export_operation
from kn.interchange.inventree.export.errors import ExportError
from kn.interchange.inventree.instance import resolve_instance
from kn.interchange.inventree.losses import counts, loss_report
from kn.interchange.inventree.policy import allowed
from kn.interchange.inventree.profile_checks import check_profile
from kn.interchange.inventree.profiles import PROFILES, load_profile
from kn.interchange.inventree.release import ReleaseError, load_release
from kn.interchange.inventree.session import InstanceError, probe
from kn.interchange.inventree.snapshots import (
    Comparison,
    compare,
    load_stored,
    mapped,
    read_sealed,
)
from kn.interchange.inventree.upgrade import add_parser as add_upgrade_parser
from kn.interchange.inventree.upgrade import upgrade_operation
from kn.interchange.inventree.upgrade_stack import StackError
from kn.interchange.ledger.errors import LedgerError
from kn.interchange.load import load
from kn.quality.project_root import discover_project_root

CONFIGURATION = "configuration"


class InventreeError(RuntimeError):
    """A declared ingestion error code, or `configuration` before any request."""

    def __init__(self, reason: str, hint: str) -> None:
        super().__init__(f"{reason}: {hint}")
        self.reason = reason
        self.hint = hint

    def diagnostic(self) -> dict[str, str]:
        return {"reason": self.reason, "hint": self.hint}


def add_parser(
    subcommands: "argparse._SubParsersAction[OperatorParser]",
    parser_class: type[OperatorParser],
    translator: Translator,
) -> None:
    """Register `kn inventree`."""
    command = subcommands.add_parser("inventree", help=translator.text("cli.inventree_help"))
    actions = command.add_subparsers(
        dest="action",
        required=True,
        title=translator.text("cli.commands"),
        parser_class=parser_class,
    )
    probing = actions.add_parser("probe", help=translator.text("cli.inventree_probe_help"))
    schema = actions.add_parser("schema", help=translator.text("cli.inventree_schema_help"))
    schemas = schema.add_subparsers(
        dest="schema_action",
        required=True,
        title=translator.text("cli.commands"),
        parser_class=parser_class,
    )
    capturing = schemas.add_parser("capture", help=translator.text("cli.inventree_capture_help"))
    for action in (probing, capturing):
        action.add_argument(
            "--instance",
            required=True,
            metavar="ID",
            help=translator.text("cli.inventree_instance_help"),
        )
        action.add_argument("--data-dir", type=Path, help=translator.text("cli.data_dir_help"))
    diff = schemas.add_parser("diff", help=translator.text("cli.inventree_diff_help"))
    diff.add_argument("before", help=translator.text("cli.inventree_before_help"))
    diff.add_argument("after", help=translator.text("cli.inventree_after_help"))
    diff.add_argument("--profile", type=Path, help=translator.text("cli.inventree_profile_help"))
    profile = actions.add_parser("profile", help=translator.text("cli.inventree_mapping_help"))
    profile.add_argument(
        "profile_id", nargs="?", metavar="ID", help=translator.text("cli.inventree_mapping_id_help")
    )
    add_export_parsers(actions, translator)
    add_upgrade_parser(actions, translator)


def inventree_operation(args: argparse.Namespace) -> dict[str, object]:
    """Run one `kn inventree` action."""
    root = discover_project_root()
    with _declared_errors():
        if args.action == "schema" and args.schema_action == "diff":
            return _diff(root, args.before, args.after, args.profile)
        if args.action == "profile":
            return _profile(root, args.profile_id)
        data_dir = root / (args.data_dir or os.environ.get("DATA_DIR") or ".data")
        if args.action in {"plan", "apply"}:
            return export_operation(args)
        if args.action == "upgrade-check":
            return upgrade_operation(args)
        if args.action == "probe":
            return _probe(root, data_dir, args.instance)
        return _capture(root, data_dir, args.instance)


@contextmanager
def _declared_errors() -> Iterator[None]:
    try:
        yield
    except InstanceError as error:
        raise InventreeError(error.code, error.hint) from error
    except ExportError as error:
        raise InventreeError(error.reason, error.hint) from error
    except LedgerError as error:
        raise InventreeError("payload_invalid", "the exchange ledger refused a row") from error
    except (AccessError, ReleaseError, StackError) as error:
        raise InventreeError(CONFIGURATION, str(error)) from error


def _probe(root: Path, data_dir: Path, instance_id: str) -> dict[str, object]:
    """Report the versions and the schema's relation to the reviewed snapshot. Stores nothing."""
    release = load_release(root)
    instance = resolve_instance(root, data_dir, instance_id)
    found = probe(instance)
    snapshot = found.snapshot()
    comparison = compare(root, snapshot, str(release.api_version))
    profile = None if comparison is None else comparison.profile
    return {
        "instance": instance_id,
        "url": instance.url,
        "version": found.version,
        "api_version": found.api_version,
        "digest": snapshot.digest,
        "profile": None if profile is None else profile.profile_id,
        "target_version": release.version,
        "target_api_version": str(release.api_version),
        "schema_allows": list(allowed(comparison)),
        "status": "unreviewed" if comparison is None else comparison.status,
        **_report(comparison),
    }


def _capture(root: Path, data_dir: Path, instance_id: str) -> dict[str, object]:
    release = load_release(root)
    instance = resolve_instance(root, data_dir, instance_id)
    archive = Archive.configured(root, use_index=False)
    result = capture(root, data_dir, archive, instance, str(release.api_version))
    inside = result.path.is_relative_to(root)
    return {
        "instance": instance_id,
        "version": result.probe.version,
        "api_version": result.probe.api_version,
        "digest": result.snapshot.digest,
        "run_id": result.run_id,
        "path": str(result.path.relative_to(root) if inside else result.path),
        "status": result.status,
        **_report(result.comparison),
    }


def _diff(root: Path, before: str, after: str, profile: Path | None) -> dict[str, object]:
    earlier, later = _snapshot(root, before), _snapshot(root, after)
    subset = load_profile(profile) if profile else mapped(root, earlier)
    report = diff_schemas(earlier, later, subset)
    return {
        "from_version": report.from_version,
        "to_version": report.to_version,
        "classification": report.classification,
        "changes": change_rows(report.changes),
        "status": "classified",
    }


def _profile(root: Path, profile_id: str | None) -> dict[str, object]:
    """Check one profile, by default that of the target release, and derive its loss report."""
    if profile_id is None:
        profile = mapped(root, _snapshot(root, str(load_release(root).api_version)))
    else:
        profile = load_profile(_profile_path(root, profile_id))
    contract = load(root)
    check_profile(profile, _snapshot(root, profile.api_version), contract)
    report = loss_report(profile, contract)
    return {
        "profile": profile.profile_id,
        "api_version": profile.api_version,
        "contract_version": contract.version,
        "counts": counts(report),
        "fields": [item.row() for item in report],
        "undeclared": list(profile.undeclared),
        "status": "valid",
    }


def _profile_path(root: Path, profile_id: str) -> Path:
    path = root / PROFILES / f"{profile_id}.yaml"
    if path.parent != root / PROFILES or not path.is_file():
        raise InventreeError(CONFIGURATION, f"no adapter profile of that ID in {PROFILES}")
    return path


def _snapshot(root: Path, reference: str) -> SchemaSnapshot:
    """The tracked snapshot of an API version, or any stored snapshot by path."""
    if not reference.isdecimal():
        return read_sealed(Path(reference))
    stored = load_stored(root, reference)
    if stored is None:
        raise ContractError((), "snapshot", "capture this API version first")
    return stored


def _report(comparison: Comparison | None) -> dict[str, object]:
    report = None if comparison is None else comparison.report
    return {
        "classification": None if report is None else report.classification,
        "compared_with": None if report is None else report.from_version,
        "changes": [] if report is None else change_rows(report.changes),
    }
