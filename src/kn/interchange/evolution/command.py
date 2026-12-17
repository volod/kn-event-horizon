"""Operator entry for `kn interchange diff`."""

import argparse
from pathlib import Path

from kn.contracts.diagnostics import ContractError
from kn.i18n import Translator
from kn.i18n.parser import OperatorParser
from kn.interchange.evolution.contract import classify
from kn.interchange.evolution.facts import diff_schemas
from kn.interchange.evolution.facts_model import load_profile, load_snapshot
from kn.interchange.evolution.model import Change, ContractReport, ExternalReport
from kn.interchange.evolution.snapshot import load_contract_view
from kn.interchange.export.command import add_package_parsers


def add_parser(
    subcommands: "argparse._SubParsersAction[OperatorParser]",
    parser_class: type[OperatorParser],
    translator: Translator,
) -> None:
    """Register `kn interchange diff`."""
    command = subcommands.add_parser("interchange", help=translator.text("cli.interchange_help"))
    actions = command.add_subparsers(
        dest="action",
        required=True,
        title=translator.text("cli.commands"),
        parser_class=parser_class,
    )
    diff = actions.add_parser("diff", help=translator.text("cli.interchange_diff_help"))
    diff.add_argument("before", type=Path, help=translator.text("cli.interchange_before_help"))
    diff.add_argument("after", type=Path, help=translator.text("cli.interchange_after_help"))
    diff.add_argument(
        "--check", action="store_true", help=translator.text("cli.interchange_check_help")
    )
    diff.add_argument(
        "--external", action="store_true", help=translator.text("cli.interchange_external_help")
    )
    diff.add_argument("--profile", type=Path, help=translator.text("cli.interchange_profile_help"))
    add_package_parsers(actions, translator)


def operation(
    action: str,
    before: Path,
    after: Path,
    *,
    check: bool,
    external: bool,
    profile: Path | None,
) -> dict[str, object]:
    """Classify a contract diff, or a profile-limited schema diff."""
    if action != "diff":
        raise ContractError((), "arguments", "use interchange diff")
    if external:
        return _external_operation(before, after, check=check, profile=profile)
    if profile is not None:
        raise ContractError((), "profile", "compare schemas with --external")
    report = classify(load_contract_view(before), load_contract_view(after))
    status = "undersized" if check and not report.bump_ok else "classified"
    return _contract_payload(report, status)


def _external_operation(
    before: Path, after: Path, *, check: bool, profile: Path | None
) -> dict[str, object]:
    if check:
        raise ContractError((), "version", "check a contract version bump")
    if profile is None:
        raise ContractError((), "profile", "name the adapter profile")
    report = diff_schemas(load_snapshot(before), load_snapshot(after), load_profile(profile))
    return _external_payload(report)


def _contract_payload(report: ContractReport, status: str) -> dict[str, object]:
    return {
        "actual_bump": report.actual_bump,
        "bump_ok": report.bump_ok,
        "changes": change_rows(report.changes),
        "classification": report.classification,
        "from_version": report.from_version,
        "required_bump": report.required_bump,
        "status": status,
        "to_version": report.to_version,
    }


def _external_payload(report: ExternalReport) -> dict[str, object]:
    return {
        "changes": change_rows(report.changes),
        "classification": report.classification,
        "from_version": report.from_version,
        "status": "classified",
        "to_version": report.to_version,
    }


def change_rows(changes: tuple[Change, ...]) -> list[dict[str, str]]:
    """One output row for each change."""
    return [
        {"change": item.change, "classification": item.classification, "key": item.key}
        for item in changes
    ]
